import Image from "next/image"

/** `dark` forces the version for dark backgrounds; otherwise it follows the theme. */
export function Wordmark({ dark }: { dark?: boolean }) {
  const mark = (src: string, className: string) => (
    <Image
      className={`wordmark ${className}`}
      src={src}
      width={152}
      height={40}
      alt="9anounji"
      loading="eager"
    />
  )
  if (dark) return mark("/brand/wordmark-dark.svg", "")
  return (
    <>
      {mark("/brand/wordmark-light.svg", "wordmark-on-light")}
      {mark("/brand/wordmark-dark.svg", "wordmark-on-dark")}
    </>
  )
}
export function Mascot({ size = 40 }: { size?: number }) {
  return (
    <Image
      className="mascot"
      src="/brand/mascot.svg"
      width={size}
      height={size}
      alt=""
      aria-hidden="true"
    />
  )
}
