import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

import app as hosted
from common import current_season
from pull_data import SourceError


class HostedDashboardTest(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(hosted.app)
        hosted.hosted_analysis.cache_clear()
        self.addCleanup(hosted.hosted_analysis.cache_clear)
        self.addCleanup(self.client.close)

    def test_default_dashboard_and_model_work_without_upstream_access(self):
        with patch("app.run_pipeline") as pipeline, patch("app.player_search") as search:
            self.assertEqual(self.client.get("/").status_code, 200)
            config = self.client.get("/api/config").json()
            self.assertTrue(config["hasModel"])
            self.assertEqual(config["maxSeasons"], 5)
            model = self.client.get("/api/model")
            self.assertEqual(model.status_code, 200)
            self.assertEqual(model.json()["datasets"]["all"]["n"], 4182)
            for pitcher in ("434378", "Justin Verlander", " justin verlander "):
                response = self.client.get("/api/analysis", params={
                    "pitcher": pitcher, "start": 2023, "end": 2024,
                })
                self.assertEqual(response.json(), model.json())
            pipeline.assert_not_called()
            search.assert_not_called()
        self.assertEqual(model.headers["cache-control"], "no-store")
        self.assertIn("frame-ancestors 'none'", model.headers["content-security-policy"])

    def test_all_frontend_assets_and_module_imports_are_served(self):
        from display import ASSETS
        for path, (_, media_type) in ASSETS.items():
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                # Starlette serves JavaScript under the equivalent application MIME.
                self.assertIn(response.headers["content-type"].split(";")[0],
                              {media_type, "application/javascript"} if path.endswith(".js") else {media_type})
                self.assertTrue(response.content)

    def test_invalid_or_excessive_ranges_do_not_start_downloads(self):
        defaults = {"pitcher": "660271", "start": 2023, "end": 2024}
        invalid = [
            {"start": 2007}, {"end": current_season() + 1}, {"start": 2025},
            {"start": 2010, "end": 2020}, {"start": "wrong"},
            {"min_samples": 0}, {"min_samples": 1001}, {"pitcher": " "},
            {"pitcher": "x" * 81},
        ]
        with patch("app.run_pipeline") as pipeline:
            for values in invalid:
                with self.subTest(values=values):
                    response = self.client.get("/api/analysis", params=defaults | values)
                    self.assertEqual(response.status_code, 400)
                    self.assertTrue(response.json()["error"])
            self.assertEqual(self.client.get("/api/analysis").status_code, 400)
            pipeline.assert_not_called()

    def test_live_analysis_uses_disposable_storage_and_reuses_warm_results(self):
        directories = []
        expected = {"pitcher": {"id": 660271}, "datasets": {"all": {"n": 100}}}

        def pipeline(pitcher, start, end, minimum, *, data_dir):
            self.assertEqual((pitcher, start, end, minimum), ("660271", 2020, 2024, 5))
            directory = Path(data_dir)
            self.assertTrue(directory.is_dir())
            self.assertNotEqual(directory.parent, hosted.ROOT)
            (directory / "download.csv").write_text("temporary pitch data")
            directories.append(directory)
            return expected, directory / "model.json"

        params = {"pitcher": "660271", "start": 2020, "end": 2024, "min_samples": 5}
        with patch("app.run_pipeline", side_effect=pipeline) as run, patch("app.time.time", return_value=100000):
            for _ in range(2):
                response = self.client.get("/api/analysis", params=params)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json(), expected)
            self.assertEqual(run.call_count, 1)
        self.assertFalse(directories[0].exists())
        with patch("app.run_pipeline", return_value=(expected, None)) as run:
            with patch("app.time.time", return_value=100000 + hosted.CACHE_SECONDS):
                self.assertEqual(self.client.get("/api/analysis", params=params).status_code, 200)
            run.assert_called_once()

    def test_upstream_and_storage_failures_return_json_and_allow_retry(self):
        params = {"pitcher": "660271", "start": 2023, "end": 2024}
        for failure, status in [(SourceError("MLB is unavailable."), 502), (OSError("private path"), 500)]:
            with self.subTest(status=status), patch("app.run_pipeline", side_effect=failure), patch("app.logging.exception"):
                response = self.client.get("/api/analysis", params=params)
                self.assertEqual(response.status_code, status)
                self.assertTrue(response.json()["error"])
                self.assertNotIn("private path", response.text)
        with patch("app.run_pipeline", return_value=({"ok": True}, None)):
            self.assertEqual(self.client.get("/api/analysis", params=params).json(), {"ok": True})

    def test_cross_origin_api_requests_are_rejected(self):
        with patch("app.run_pipeline") as pipeline, patch("app.player_search") as search:
            for site in ("same-site", "cross-site"):
                for path in ("/api/config", "/api/model", "/api/players?q=Justin", "/api/analysis"):
                    with self.subTest(site=site, path=path):
                        response = self.client.get(path, headers={"Sec-Fetch-Site": site})
                        self.assertEqual(response.status_code, 403)
                        self.assertTrue(response.json()["error"])
            pipeline.assert_not_called()
            search.assert_not_called()

    def test_player_lookup_and_busy_responses(self):
        with patch("app.player_search", return_value=[{"id": 1, "name": "A pitcher"}]) as search:
            response = self.client.get("/api/players", params={"q": "A pitcher"})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()[0]["id"], 1)
            search.assert_called_once_with("A pitcher")
        with patch("app.ANALYSIS_SLOTS") as slots, patch("app.run_pipeline") as pipeline:
            slots.acquire.return_value = False
            response = self.client.get("/api/analysis", params={"pitcher": "660271", "start": 2023, "end": 2024})
            self.assertEqual(response.status_code, 429)
            pipeline.assert_not_called()
            slots.release.assert_not_called()


if __name__ == "__main__":
    unittest.main()
