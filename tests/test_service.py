"""Local demo server contract; no third-party network or neural weights."""

import http.client
import json
import threading
import unittest
from http.server import ThreadingHTTPServer
from unittest.mock import patch

import simulator


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.demo_patch = patch.object(simulator, "DEMO", True)
        self.demo_patch.start()
        self.addCleanup(self.demo_patch.stop)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), simulator.Handler)
        self.server.books = {"maia-white": {}, "maia-black": {}}
        self.server.samples = {"maia-white": 0, "maia-black": 0}
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.close_server)

    def close_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def post(self, path, payload):
        client = http.client.HTTPConnection(
            "127.0.0.1", self.server.server_port, timeout=10
        )
        try:
            client.request(
                "POST", path, json.dumps(payload), {"Content-Type": "application/json"}
            )
            response = client.getresponse()
            return response.status, response.read()
        finally:
            client.close()

    def test_position_and_forecast(self):
        status, raw = self.post(
            "/position", {"opponent": "maia-white", "history": ["e2e4"]}
        )
        self.assertEqual(status, 200)
        data = json.loads(raw)
        self.assertIn("e7e5", data["legal"])
        status, raw = self.post("/forecast", {"opponent": "maia-white", "history": []})
        self.assertEqual(status, 200)
        self.assertEqual(len(json.loads(raw)["forecast"]), 8)

    def test_invalid_position_returns_bad_request(self):
        status, _ = self.post(
            "/position", {"opponent": "maia-white", "history": ["e2e5"]}
        )
        self.assertEqual(status, 400)

    def test_demo_play_returns_legal_sequence(self):
        status, raw = self.post(
            "/play", {"opponent": "maia-white", "history": [], "mode": "likely"}
        )
        self.assertEqual(status, 200)
        data = json.loads(raw)
        self.assertEqual(len(data["history"]), 1)
        self.assertIsNotNone(data["fen"])
