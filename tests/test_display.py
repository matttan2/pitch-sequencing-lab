import http.client
import threading
import unittest
from http.server import ThreadingHTTPServer

from display import Dashboard


class LocalDashboardTest(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Dashboard)
        self.server.model = None
        self.thread = threading.Thread(target=self.server.serve_forever)
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.thread.join)
        self.addCleanup(self.server.shutdown)

    def request(self, path="/api/config", **headers):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        try:
            connection.request("GET", path, headers=headers)
            response = connection.getresponse()
            response.read()
            return response.status, response.headers
        finally:
            connection.close()

    def test_same_origin_request_can_load_dashboard(self):
        for path, media_type in [
            ("/api/config", "application/json"),
            ("/", "text/html"),
            ("/chain.js", "text/javascript"),
            ("/chain.css", "text/css"),
            ("/home.css", "text/css"),
            ("/pitching-delivery.jpg", "image/jpeg"),
            ("/fonts/barlow-condensed-700.woff2", "font/woff2"),
            ("/fonts/dm-sans.woff2", "font/woff2"),
        ]:
            with self.subTest(path=path):
                status, headers = self.request(path, **{"Sec-Fetch-Site": "same-origin"})
                self.assertEqual(status, 200)
                self.assertEqual(headers.get_content_type(), media_type)
                self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])

    def test_nonlocal_host_and_cross_origin_api_requests_are_rejected(self):
        for path, headers in [
            ("/", {"Host": "example.com"}),
            ("/api/config", {"Sec-Fetch-Site": "same-site"}),
            ("/api/config", {"Sec-Fetch-Site": "cross-site"}),
        ]:
            with self.subTest(path=path, headers=headers):
                self.assertEqual(self.request(path, **headers)[0], 403)
