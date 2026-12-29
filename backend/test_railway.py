import base64
import tempfile
import unittest
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from starlette.responses import PlainTextResponse
from starlette.testclient import TestClient

from .railway import RailwayProxy, configure


class RailwayTests(unittest.TestCase):
    def test_boot_settings(self):
        key = ec.generate_private_key(ec.SECP256R1()).private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
        env = dict(RAILWAY_PUBLIC_DOMAIN="demo.example.org", DATABASE_URL="postgresql://db/test",
                   SARVAM_API_KEY="dummy", VAPID_PRIVATE_KEY_B64=base64.b64encode(key).decode())
        with tempfile.TemporaryDirectory() as directory:
            for field in env:
                with self.subTest(field=field), self.assertRaises(RuntimeError):
                    configure({**env, field: ""}, directory)
            with self.assertRaises(RuntimeError):
                configure({**env, "DATABASE_URL": "sqlite:///local.db"}, directory)
            self.assertEqual(configure(env, directory), "demo.example.org")
            self.assertEqual(env["APP_URL"], "https://demo.example.org")
            self.assertEqual(Path(env["VAPID_KEY_PATH"]).read_bytes(), key)

    def test_public_origin_and_health_probe(self):
        async def inner(scope, receive, send):
            if scope["type"] == "websocket":
                await send({"type": "websocket.accept"})
                await send({"type": "websocket.send", "text": scope["scheme"]})
                return
            await PlainTextResponse(scope["scheme"])(scope, receive, send)

        client = TestClient(RailwayProxy(inner, "demo.example.org"), base_url="http://demo.example.org")
        self.addCleanup(client.close)
        probe = {"Host": "healthcheck.railway.app"}
        self.assertEqual(client.get("/api/health", headers=probe).status_code, 200)
        self.assertEqual(client.get("/", headers=probe).status_code, 400)
        self.assertEqual(client.get("/").status_code, 400)
        client.headers["X-Forwarded-Proto"] = "https"
        self.assertEqual(client.get("/").text, "https")
        self.assertEqual(client.get("/", headers={"Host":"other.example.org"}).status_code, 400)
        with client.websocket_connect("ws://demo.example.org/api/voice/turn") as ws:
            self.assertEqual(ws.receive_text(), "wss")
