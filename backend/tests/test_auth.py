import unittest
from unittest.mock import AsyncMock, patch

import httpx
from fastapi import HTTPException

from app.api.auth import current_user, require_admin


class Request:
    def __init__(self, authorization: str | None = None):
        self.headers = {}
        if authorization:
            self.headers["authorization"] = authorization


class AuthTests(unittest.IsolatedAsyncioTestCase):
    async def test_missing_token_is_unauthorized(self):
        with self.assertRaises(HTTPException) as error:
            await current_user(Request())
        self.assertEqual(error.exception.status_code, 401)

    async def test_session_user_and_admin_roles(self):
        for role in ("user", "admin"):
            response = httpx.Response(
                200,
                json={"user": {"id": "user-1", "role": role}},
                request=httpx.Request("GET", "http://frontend/api/auth/session"),
            )
            client = AsyncMock()
            client.get.return_value = response
            context = AsyncMock()
            context.__aenter__.return_value = client
            with patch("app.api.auth.httpx.AsyncClient", return_value=context):
                user = await current_user(Request("Bearer token"))
            self.assertEqual(user, {"id": "user-1", "role": role})
            client.get.assert_awaited_once()

    async def test_invalid_role_is_forbidden(self):
        response = httpx.Response(
            200,
            json={"user": {"id": "user-1", "role": "owner"}},
            request=httpx.Request("GET", "http://frontend/api/auth/session"),
        )
        client = AsyncMock()
        client.get.return_value = response
        context = AsyncMock()
        context.__aenter__.return_value = client
        with patch("app.api.auth.httpx.AsyncClient", return_value=context):
            with self.assertRaises(HTTPException) as error:
                await current_user(Request("Bearer token"))
        self.assertEqual(error.exception.status_code, 403)

    async def test_one_slow_session_check_is_retried(self):
        response = httpx.Response(
            200, json={"user": {"id": "user-1", "role": "user"}},
            request=httpx.Request("GET", "http://frontend/api/auth/session"),
        )
        for results, status in (([httpx.ReadTimeout("slow"), response], None), ([httpx.ReadTimeout("slow")] * 2, 503)):
            context = AsyncMock()
            context.__aenter__.return_value.get.side_effect = results
            context.__aexit__.return_value = False
            with patch("app.api.auth.httpx.AsyncClient", return_value=context):
                if status is None:
                    self.assertEqual((await current_user(Request("Bearer token")))["id"], "user-1")
                else:
                    with self.assertRaises(HTTPException) as error:
                        await current_user(Request("Bearer token"))
                    self.assertEqual(error.exception.status_code, status)

    async def test_admin_requirement(self):
        await require_admin({"id": "admin", "role": "admin"})
        with self.assertRaises(HTTPException) as error:
            await require_admin({"id": "user", "role": "user"})
        self.assertEqual(error.exception.status_code, 403)
