
import hmac
import os

from starlette.responses import JSONResponse


class MCPBearerAuthMiddleware:
    """Protect the MCP endpoint with a dedicated admin bearer token."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        expected_token = os.getenv("MCP_ACCESS_TOKEN")

        if not expected_token:
            response = JSONResponse(
                {"detail": "MCP authentication is not configured"},
                status_code=503,
            )
            await response(scope, receive, send)
            return

        headers = dict(scope.get("headers", []))
        authorization = headers.get(b"authorization", b"").decode(
            "latin-1"
        )

        scheme, _, supplied_token = authorization.partition(" ")

        if (
            scheme.lower() != "bearer"
            or not supplied_token
            or not hmac.compare_digest(supplied_token, expected_token)
        ):
            response = JSONResponse(
                {"detail": "Invalid or missing MCP access token"},
                status_code=401,
                headers={"WWW-Authenticate": "Bearer"},
            )
            await response(scope, receive, send)
            return

        await self.app(scope, receive, send)
