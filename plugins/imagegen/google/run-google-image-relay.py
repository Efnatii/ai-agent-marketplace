"""Run the optional Google AI Mode backend on loopback for ImageGen."""

import argparse
import asyncio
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
            native_only = scope["path"] == "/generate_image" or scope["path"].startswith("/generate_image/")
            if browser and (native_only or (origin and not extension)
                            or (not extension and headers.get(b"sec-fetch-site") not in (None, b"none"))):
                await PlainTextResponse("Use the local ImageGen client or browser extension.", status_code=403)(
                    scope, receive, send
                )
                return
            if native_only and not (await self.health())["extension_connected"]:
                # Give a waking extension a short grace period without queuing a generation.
                for _ in range(24):
                    await asyncio.sleep(0.25)
                    if (await self.health())["extension_connected"]:
                        break
                else:
                    await JSONResponse({
                        "detail": "Откройте выбранный браузер с подключённым расширением Google AI Mode. Запрос не отправлен."
                    }, status_code=503)(scope, receive, send)
                    return
        await self.app(scope, receive, send)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upstream", type=Path, required=True, help="Absolute path to the reviewed upstream server")
    parser.add_argument("--port", type=int, default=15551)
    parser.add_argument("--log-file", type=Path, help="Absolute path for a background launch log")
    args = parser.parse_args()
    if not args.upstream.is_absolute() or not (args.upstream / "google_ai_scraper" / "app.py").is_file():
        parser.error("--upstream must be the absolute path to the upstream server directory")
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")
    if args.log_file:
        if not args.log_file.is_absolute():
            parser.error("--log-file must be an absolute path")
        log = args.log_file.open("a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stderr = log
    sys.path.insert(0, str(args.upstream.resolve(strict=True)))
    from google_ai_scraper.app import app, health

    server = TrustedHostMiddleware(LocalRelay(app, health), allowed_hosts=["127.0.0.1", "localhost"])
    uvicorn.run(server, host="127.0.0.1", port=args.port, access_log=False)


if __name__ == "__main__":
    main()
