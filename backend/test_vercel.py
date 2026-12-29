import base64
from pathlib import Path
import tempfile
import unittest

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from .vercel_runtime import configure


class VercelTests(unittest.TestCase):
    def setUp(self):
        self.pem = ec.generate_private_key(ec.SECP256R1()).private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
        self.env = dict(VERCEL_PROJECT_PRODUCTION_URL="demo.vercel.app", DATABASE_URL="postgres://db/test",
                        SARVAM_API_KEY="dummy", VAPID_PRIVATE_KEY_B64=base64.b64encode(self.pem).decode())

    def test_cold_start(self):
        for _ in range(2):
            with tempfile.TemporaryDirectory() as tmp:
                env = self.env.copy()
                configure(env, tmp)
                self.assertEqual(env["APP_URL"], "https://demo.vercel.app")
                self.assertEqual(env["DATABASE_URL"], "postgresql://db/test")
                self.assertEqual(Path(env["VAPID_KEY_PATH"]).read_bytes(), self.pem)

    def test_required_variables(self):
        with tempfile.TemporaryDirectory() as tmp:
            for field in self.env:
                with self.subTest(field=field), self.assertRaises(RuntimeError):
                    configure({**self.env, field: ""}, tmp)
            with self.assertRaises(RuntimeError):
                configure({**self.env, "DATABASE_URL":"sqlite:///bad.db"}, tmp)
