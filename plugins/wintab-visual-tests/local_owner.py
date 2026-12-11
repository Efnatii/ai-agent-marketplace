"""Run WinTab's MCP server independently of a desktop agent."""

import asyncio
import hmac
import re
import socket

from starlette.responses import Response
import uvicorn


TOKEN_ENV = "WINTAB_VISUAL_OWNER_TOKEN"


def serve(mcp, port: int, token: str):
    if not re.fullmatch(r"[A-Za-z0-9_-]{32,128}", token):
        raise ValueError(f"{TOKEN_ENV} must contain a random URL-safe token of 32 to 128 characters.")

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        listener.bind(("127.0.0.1", port))
        listener.listen()
        address = f"127.0.0.1:{listener.getsockname()[1]}"
        host = address.encode("ascii")
        authorization = ("Bearer " + token).encode("ascii")
        # A terminated client can no longer close its protocol session.
        mcp.settings.session_idle_timeout = 300
        app = mcp.streamable_http_app()

        async def local_app(scope, receive, send):
            if scope["type"] == "http":
                headers = scope["headers"]
                hosts = [value for key, value in headers if key == b"host"]
                if hosts != [host] or any(key == b"origin" for key, _ in headers):
                    await Response(status_code=403)(scope, receive, send)
                    return
                credentials = [value for key, value in headers if key == b"authorization"]
                if len(credentials) != 1 or not hmac.compare_digest(credentials[0], authorization):
                    await Response(status_code=401)(scope, receive, send)
                    return
            await app(scope, receive, send)

        server = uvicorn.Server(uvicorn.Config(
            local_app, access_log=False, proxy_headers=False, lifespan="on", ws="none",
        ))
        print(f"http://{address}/mcp", flush=True)
        asyncio.run(server.serve(sockets=[listener]))
