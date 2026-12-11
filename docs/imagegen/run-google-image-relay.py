"""Run the optional Google AI Mode backend on loopback for ImageGen."""

import argparse
from pathlib import Path
import sys

from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import JSONResponse, PlainTextResponse
import uvicorn


class LocalRelay:
    def __init__(self, app, health):
        self.app = app
        self.health = health

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            headers = dict(scope["headers"])
            origin = headers.get(b"origin", b"")
            browser = origin or b"sec-fetch-mode" in headers
            extension = origin.startswith((b"chrome-extension://", b"moz-extension://"))
            native_only = scope["path"] == "/generate_image"
            if browser and (native_only or (origin and not extension)
                            or (not extension and headers.get(b"sec-fetch-site") not in (None, b"none"))):
                await PlainTextResponse("Use the local ImageGen client or browser extension.", status_code=403)(
                    scope, receive, send
                )
                return
            if native_only and not (await self.health())["extension_connected"]:
                await JSONResponse({
                    "detail": "Откройте выбранный браузер с подключённым расширением Google AI Mode."
                }, status_code=503)(scope, receive, send)
                return
        await self.app(scope, receive, send)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upstream", type=Path, required=True, help="Absolute path to the reviewed upstream server")
    parser.add_argument("--port", type=int, default=15551)
    args = parser.parse_args()
    if not args.upstream.is_absolute() or not (args.upstream / "google_ai_scraper" / "app.py").is_file():
        parser.error("--upstream must be the absolute path to the upstream server directory")
    sys.path.insert(0, str(args.upstream.resolve(strict=True)))
    from google_ai_scraper.app import app, health

    server = TrustedHostMiddleware(LocalRelay(app, health), allowed_hosts=["127.0.0.1", "localhost"])
    uvicorn.run(server, host="127.0.0.1", port=args.port, access_log=False)


if __name__ == "__main__":
    main()
