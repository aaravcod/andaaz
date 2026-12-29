"""Railway-only entrypoint. Local Docker and staging use their existing commands."""
import base64
import binascii
import os
from ipaddress import ip_address
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

import uvicorn
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import PlainTextResponse


def configure(env, directory):
    origin = (env.get("APP_URL") or "https://" + env.get("RAILWAY_PUBLIC_DOMAIN", "")).rstrip("/")
    host = urlsplit(origin).hostname
    if not host or origin != "https://" + host or "." not in host:
        raise RuntimeError("Generate a Railway domain or set APP_URL to the public HTTPS origin.")
    if not env.get("DATABASE_URL", "").startswith(("postgresql://", "postgresql+psycopg://")):
        raise RuntimeError("Set DATABASE_URL to the PostgreSQL service reference.")
    if not env.get("SARVAM_API_KEY", "").strip():
        raise RuntimeError("Set SARVAM_API_KEY on the web service.")

    # The push library needs a PEM path. Restore the same secret on every boot.
    try:
        pem = base64.b64decode(env.get("VAPID_PRIVATE_KEY_B64", "").strip(), validate=True)
        key = serialization.load_pem_private_key(pem, password=None)
        if not isinstance(key, ec.EllipticCurvePrivateKey) or not isinstance(key.curve, ec.SECP256R1):
            raise ValueError()
    except (ValueError, TypeError, binascii.Error):
        raise RuntimeError("Set VAPID_PRIVATE_KEY_B64 to a base64-encoded P-256 PEM key.") from None
    path = Path(directory) / "vapid.pem"
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as stream:
        stream.write(pem)
    env.update(APP_URL=origin, VAPID_KEY_PATH=str(path))
    env.setdefault("VAPID_SUBJECT", origin)
    return host


class RailwayProxy:
    """Accept only the configured public host and Railway's dedicated health probe."""
    def __init__(self, app, host):
        self.app = app
        self.host = host

    async def __call__(self, scope, receive, send):
        if scope["type"] not in ("http", "websocket"):
            return await self.app(scope, receive, send)
        headers = Headers(scope=scope)
        host = headers.get("host", "").lower()
        probe = (scope.get("method") == "GET" and scope["path"] == "/api/health"
                 and host.split(":")[0] == "healthcheck.railway.app")
        public = (host in (self.host, self.host + ":443")
                  and headers.get("x-forwarded-proto") == "https")
        if not (probe or public):
            if scope["type"] == "websocket":
                return await send({"type": "websocket.close", "code": 1008})
            return await PlainTextResponse("Invalid origin", status_code=400)(scope, receive, send)

        scope = dict(scope, scheme="wss" if scope["type"] == "websocket" else "https")
        MutableHeaders(scope=scope)["host"] = self.host
        # Use Railway's edge address header for login throttling, not a client X-Forwarded-For chain.
        try:
            scope["client"] = (str(ip_address(headers.get("x-real-ip", ""))), 0)
        except ValueError:
            pass
        return await self.app(scope, receive, send)


def run():
    with TemporaryDirectory(prefix="andaaza-") as directory:
        host = configure(os.environ, directory)
        # The application reads the DB URL, allowed host and key path during import.
        from .main import app
        uvicorn.run(RailwayProxy(app, host), host="0.0.0.0",
                    port=int(os.getenv("PORT", "8000")), proxy_headers=False)


if __name__ == "__main__":
    run()
