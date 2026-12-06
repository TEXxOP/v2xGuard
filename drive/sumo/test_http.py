"""HTTP contract checks for a public, token-protected deployment."""
import json
import os
import threading
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from unittest.mock import patch

from server import Handler


class FakeThread:
    def is_alive(self):
        return True


class FakeEngine:
    thread = FakeThread()

    def __init__(self):
        self.status = "ready"
        self.commands = []

    def read(self):
        return {"status": self.status, "vehicles": [], "conflicts": []}

    def send(self, command):
        self.commands.append(command)
        return {"ok": True}


class HTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = FakeEngine()
        Handler.engine = cls.engine
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join()
        cls.server.server_close()

    def setUp(self):
        self.engine.commands.clear()
        self.engine.status = "ready"
        self.environment = patch.dict(os.environ, {
            "DRIVEGUARD_CONTROL_TOKEN": "test-token",
            "DRIVEGUARD_ALLOW_LOCAL_ORIGINS": "0",
            "DRIVEGUARD_ALLOWED_ORIGINS": "https://demo.example",
        })
        self.environment.start()

    def tearDown(self):
        self.environment.stop()

    def request(self, method, path, body=None, headers=None):
        conn = HTTPConnection("127.0.0.1", self.server.server_port, timeout=3)
        try:
            conn.request(method, path, body=body, headers=headers or {})
            response = conn.getresponse()
            data = response.read()
            return response.status, dict(response.getheaders()), json.loads(data) if data else None
        finally:
            conn.close()

    def test_health_reflects_engine_readiness(self):
        self.assertEqual(self.request("GET", "/health")[0], 200)
        self.engine.status = "error"
        self.assertEqual(self.request("GET", "/health")[0], 503)

    def test_control_requires_token_and_json(self):
        body = json.dumps({"action": "play"})
        self.assertEqual(self.request("POST", "/api/control", body, {"Content-Type": "application/json"})[0], 401)
        self.assertEqual(self.request("POST", "/api/control", body, {"Content-Type": "application/json", "Authorization": "Bearer wrong"})[0], 401)
        self.assertEqual(self.request("POST", "/api/control", body, {"Content-Type": "text/plain", "Authorization": "Bearer test-token"})[0], 415)
        self.assertEqual(self.engine.commands, [])
        self.assertEqual(self.request("POST", "/api/control", body, {"Content-Type": "application/json", "Authorization": "Bearer test-token"})[0], 200)
        self.assertEqual(self.engine.commands, [{"action": "play"}])

    def test_cors_preflight_and_origin_enforcement(self):
        headers = {"Origin": "https://demo.example", "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "authorization,content-type"}
        status, response_headers, _ = self.request("OPTIONS", "/api/control", headers=headers)
        self.assertEqual(status, 204)
        self.assertEqual(response_headers.get("Access-Control-Allow-Origin"), "https://demo.example")
        self.assertIn("Authorization", response_headers.get("Access-Control-Allow-Headers", ""))
        self.assertEqual(self.request("OPTIONS", "/api/control", headers={"Origin": "https://untrusted.example"})[0], 403)
        body = json.dumps({"action": "play"})
        self.assertEqual(self.request("POST", "/api/control", body, {"Origin": "https://untrusted.example", "Content-Type": "application/json", "Authorization": "Bearer test-token"})[0], 403)
        self.assertEqual(self.engine.commands, [])

    def test_unknown_paths_are_not_successful(self):
        self.assertEqual(self.request("GET", "/missing")[0], 404)


if __name__ == "__main__":
    unittest.main()
