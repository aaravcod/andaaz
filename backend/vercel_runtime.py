"""Vercel runtime settings. Only the hosted entrypoint imports this module."""
import base64
import binascii
import os
from pathlib import Path
from urllib.parse import urlsplit

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec


def configure(env, directory):
    origin = (env.get("APP_URL") or "https://" + (env.get("VERCEL_PROJECT_PRODUCTION_URL") or env.get("VERCEL_URL", ""))).rstrip("/")
    host = urlsplit(origin).hostname
    if not host or origin != "https://" + host or "." not in host:
        raise RuntimeError("Set APP_URL or enable Vercel system environment variables.")
    url = env.get("DATABASE_URL") or env.get("POSTGRES_URL") or ""
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if not url.startswith(("postgresql://", "postgresql+psycopg://")):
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
    env.update(APP_URL=origin, DATABASE_URL=url, VAPID_KEY_PATH=str(path), ANDAAZA_SERVERLESS="1")
    env.setdefault("VAPID_SUBJECT", origin)
    return host
