"""Single Vercel ASGI function. The CDN serves the Vite output separately."""
import os
from tempfile import TemporaryDirectory
from threading import Lock

from starlette.concurrency import run_in_threadpool
from starlette.datastructures import QueryParams

from backend.vercel_runtime import configure

# Keep the private key directory alive for this function instance.
_keys = TemporaryDirectory(prefix="andaaza-")
configure(os.environ, _keys.name)

from backend.main import app
from backend.db import initialize


class Serverless:
    def __init__(self, app):
        self.app = app
        self.lock = Lock()
        self.ready = False

    def setup(self):
        with self.lock:
            if not self.ready:
                initialize(app.state.engine)
                self.ready = True

    async def __call__(self, scope, receive, send):
        if scope["type"] in ("http", "websocket"):
            # Vercel terminates TLS. Cookies and WebSocket Origin checks need
            # the public scheme, not the internal connection to the function.
            scope = dict(scope, scheme="https" if scope["type"] == "http" else "wss")
            # Some adapters pass the rewrite destination instead of the public
            # URL. Vercel adds the captured :path* value to its query string.
            if scope["path"] == "/api/server":
                path = QueryParams(scope["query_string"]).get("path")
                if path and path.isascii():
                    scope["path"] = "/api/" + path
                    scope["raw_path"] = scope["path"].encode("ascii")
            if not self.ready:
                await run_in_threadpool(self.setup)
        await self.app(scope, receive, send)


app.add_middleware(Serverless)
