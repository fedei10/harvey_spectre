"""Fetch public web pages for the agent without exposing internal networks."""
import asyncio
import ipaddress
import socket
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit, urlunsplit

import httpx

MAX_BYTES = 2_000_000
MAX_PDF_BYTES = 15_000_000
MAX_PDF_PAGES = 200
MAX_REDIRECTS = 3
TEXT_TYPES = {"text/html", "application/xhtml+xml", "text/plain"}


class WebPageError(RuntimeError):
    """A failure whose message is safe to show to the model."""


@dataclass(frozen=True)
class WebPage:
    url: str
    title: str
    text: str


Resolver = Callable[[str], Awaitable[list[str]]]


async def resolve_host(host: str) -> list[str]:
    infos = await asyncio.get_running_loop().getaddrinfo(
        host, None, type=socket.SOCK_STREAM
    )
    return [info[4][0] for info in infos]


def is_public_address(address: str) -> bool:
    ip = ipaddress.ip_address(address.split("%", 1)[0])
    if ip.version == 6 and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return ip.is_global and not ip.is_multicast


class _TextExtractor(HTMLParser):
    SKIP = {"script", "style", "noscript", "template", "svg", "head", "nav", "footer"}
    BREAK = {"p", "div", "br", "li", "tr", "section", "article", "h1", "h2", "h3", "h4", "h5", "h6"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.title = ""
        self._skip = 0
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        if tag == "title":
            self._in_title = True
        elif tag in self.SKIP:
            self._skip += 1
        elif tag in self.BREAK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        elif tag in self.SKIP and self._skip:
            self._skip -= 1
        elif tag in self.BREAK:
            self.parts.append("\n")

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self._skip:
            self.parts.append(data)


def _clean(text: str) -> str:
    lines = (" ".join(line.split()) for line in text.splitlines())
    return "\n".join(line for line in lines if line)


def extract_text(body: str, content_type: str) -> tuple[str, str]:
    if content_type == "text/plain":
        return "", _clean(body)
    parser = _TextExtractor()
    parser.feed(body)
    parser.close()
    return " ".join(parser.title.split()), _clean("".join(parser.parts))


def extract_pdf(body: bytes) -> tuple[str, str]:
    import pymupdf

    try:
        with pymupdf.open(stream=body, filetype="pdf") as document:
            pages = [document[i].get_text() for i in range(min(len(document), MAX_PDF_PAGES))]
            return (document.metadata or {}).get("title") or "", _clean("\n".join(pages))
    except Exception as exc:  # malformed files raise several unrelated types
        raise WebPageError("The PDF could not be read.") from exc


def _decode(body: bytes, charset: str | None) -> str:
    try:
        return body.decode(charset or "utf-8", errors="replace")
    except LookupError:
        return body.decode("utf-8", errors="replace")


class SafeWebPageFetcher:
    def __init__(
        self,
        *,
        timeout: float = 10.0,
        resolve: Resolver = resolve_host,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._timeout = timeout
        self._resolve = resolve
        self._transport = transport

    async def _public_address(self, host: str) -> str:
        try:
            addresses = await self._resolve(host)
        except (OSError, UnicodeError) as exc:
            raise WebPageError("The host name could not be resolved.") from exc
        # Every address must be public, or a second lookup could pick a private one.
        if not addresses or not all(is_public_address(a) for a in addresses):
            raise WebPageError("Only public internet addresses can be read.")
        return addresses[0]

    async def fetch(self, url: str) -> WebPage:
        try:
            async with asyncio.timeout(self._timeout * 2):
                return await self._fetch(url)
        except TimeoutError as exc:
            raise WebPageError("The page took too long to respond.") from exc
        except httpx.HTTPError as exc:
            raise WebPageError("The page could not be downloaded.") from exc

    async def _fetch(self, url: str) -> WebPage:
        async with httpx.AsyncClient(
            timeout=self._timeout,
            trust_env=False,
            follow_redirects=False,
            transport=self._transport,
        ) as client:
            for _ in range(MAX_REDIRECTS + 1):
                parts = urlsplit(url)
                if parts.scheme not in ("http", "https") or not parts.hostname:
                    raise WebPageError("Only http and https URLs can be read.")
                if parts.username or parts.password:
                    raise WebPageError("URLs with credentials are not allowed.")
                if parts.port not in (None, 80, 443):
                    raise WebPageError("Only the standard web ports are allowed.")
                try:
                    host = parts.hostname.encode("idna").decode("ascii")
                except UnicodeError as exc:
                    raise WebPageError("The host name is invalid.") from exc
                address = await self._public_address(host)

                # Connect to the vetted address so DNS cannot change between
                # the check and the request; keep Host and TLS SNI for the site.
                literal = f"[{address}]" if ":" in address else address
                port = f":{parts.port}" if parts.port else ""
                request = client.build_request(
                    "GET",
                    urlunsplit((parts.scheme, literal + port, parts.path or "/", parts.query, "")),
                    headers={
                        "Host": host + port,
                        "Accept": "text/html,application/xhtml+xml,application/pdf,text/plain;q=0.9",
                        "User-Agent": "Mozilla/5.0 (compatible; legal-research-assistant)",
                    },
                    extensions={"sni_hostname": host} if parts.scheme == "https" else {},
                )
                response = await client.send(request, stream=True)
                try:
                    if response.is_redirect:
                        location = response.headers.get("location")
                        if not location:
                            raise WebPageError("The page redirected without a location.")
                        url = urljoin(url, location)
                        continue
                    if response.status_code >= 400:
                        raise WebPageError(f"The page returned HTTP {response.status_code}.")
                    content_type = (
                        response.headers.get("content-type", "").split(";")[0].strip().lower()
                    )
                    is_pdf = content_type == "application/pdf"
                    # Some official sites send PDFs as a generic download.
                    unknown = content_type == "application/octet-stream"
                    if not (is_pdf or unknown) and content_type not in TEXT_TYPES:
                        raise WebPageError(
                            f"Unsupported content type: {content_type or 'unknown'}."
                        )
                    body = bytearray()
                    async for chunk in response.aiter_bytes():
                        body += chunk
                        if unknown and len(body) >= 5:
                            if not body.startswith(b"%PDF-"):
                                raise WebPageError(f"Unsupported content type: {content_type}.")
                            is_pdf, unknown = True, False
                        if len(body) >= (MAX_PDF_BYTES if is_pdf else MAX_BYTES):
                            if is_pdf:  # a cut PDF cannot be parsed
                                raise WebPageError("The PDF is too large.")
                            break
                    if unknown:
                        raise WebPageError(f"Unsupported content type: {content_type}.")
                    if is_pdf:
                        title, content = await asyncio.to_thread(extract_pdf, bytes(body))
                        return WebPage(url=url, title=title, text=content)
                    text = _decode(bytes(body[:MAX_BYTES]), response.charset_encoding)
                finally:
                    await response.aclose()
                title, content = extract_text(text, content_type)
                return WebPage(url=url, title=title, text=content)
        raise WebPageError("The page redirected too many times.")
