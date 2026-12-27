"""The desk over HTTP, with a stand-in for the language model."""

import http.server
import json
import os
from pathlib import Path
import stat
import tempfile
import threading
import unittest
from unittest import mock

from fastapi.testclient import TestClient

from src.dmaster.llm_client import CLIENT
from src.dmaster.settings import AISettings, merge_settings
from src.web.app import app

READING = {"reading": {
    "title": "A test act", "summary": "Caps rents.", "changes": [{"instrument": "rent_cap", "direction": "increase"},
                                                                {"instrument": "minimum_wage", "direction": "increase", "amount": 5000}],
    "not_modelled": ["a festival"], "voices": [{"stakeholder_id": "nobody", "supports": True, "quote": "Hello"}]}}
MONTH = {"month": {"press": [{"outlet": "The Financial & Market Daily", "headline": "H", "body": "B"}],
                   "letter": {"sender": "Ana", "text": "T"}, "chief_of_staff": "C"}}


class Model(http.server.BaseHTTPRequestHandler):
    answers: list = []
    seen: list = []
    status = 200

    def log_message(self, *args) -> None:
        pass

    def do_POST(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        Model.seen.append((self.path, dict(self.headers), body))
        answer = Model.answers.pop(0) if Model.answers else '{"ok": true}'
        self.send_response(Model.status)
        self.end_headers()
        self.wfile.write(json.dumps({"choices": [{"message": {"content": answer}}]}).encode())


class DeskCase(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        env = mock.patch.dict(os.environ, {"MANDATE_DATA_DIR": folder.name})
        env.start()
        self.addCleanup(env.stop)
        old = CLIENT.settings
        self.addCleanup(lambda: CLIENT.configure(old))
        CLIENT.configure(AISettings())
        self.client = TestClient(app)
        self.assertEqual(self.post("/reset", seed=42)["desk"]["month"], 0)

    def post(self, path, status=200, **body):
        response = self.client.post("/api" + path, json=body)
        self.assertEqual(response.status_code, status, response.text[:400])
        return response.json()


class TestDeskAPI(DeskCase):
    def test_draft_envision_decide_and_measure(self) -> None:
        made = self.post("/desk/draft", text="Raise the minimum wage by €80")
        ahead = self.post("/desk/envision", draft_id=made["draft_id"], route="decree")
        self.assertEqual(len(ahead["forecast"]["metrics"]["inflation"]["with"]), 25)
        self.assertTrue(ahead["scenes"])
        done = self.post("/desk/decide", draft_id=made["draft_id"], route="decree")
        self.assertEqual(done["decision"]["status"], "IN_FORCE")
        self.post("/desk/decide", 409, draft_id=made["draft_id"], route="decree")
        after = self.post("/step", months=1)
        record = after["desk"]["decisions"][0]
        self.assertEqual(record["months"], [1])
        self.assertIsNotNone(record["forecast"])

    def test_a_draft_does_not_outlive_its_month(self) -> None:
        made = self.post("/desk/draft", text="Raise the minimum wage by €80")
        self.post("/step", months=1)
        self.post("/desk/envision", 409, draft_id=made["draft_id"])

    def test_time_stops_at_a_new_crisis(self) -> None:
        data = self.post("/step", months=12, stop_at_crisis=True)
        self.assertLess(data["desk"]["month"], 12)
        self.assertIsNotNone(data["desk"]["dilemma"])
        self.post("/desk/dilemma", 409, key="something_else", option=0)

    def test_hidden_side_effects_are_not_sent(self) -> None:
        made = self.post("/desk/draft", text="Freeze rents")
        done = self.post("/desk/decide", draft_id=made["draft_id"], route="bill")
        self.assertNotIn("hidden_payloads", json.dumps(done))
        self.assertNotIn(":side-", json.dumps(done))

    def test_the_browser_cannot_see_how_well_a_measure_will_work(self) -> None:
        made = self.post("/desk/draft", text="Raise the minimum wage by €80")
        done = json.dumps(self.post("/desk/decide", draft_id=made["draft_id"], route="decree"))
        for secret in ("strength", "How_People_React", ":answer:", "Unseen_Consequence"):
            self.assertNotIn(secret, done)


class TestModelConnection(DeskCase):
    def setUp(self) -> None:
        super().setUp()
        Model.answers, Model.seen, Model.status = [], [], 200
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Model)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_port}/v1"

    def connect(self, **extra):
        return self.post("/ai", provider="local", model="tiny", base_url=self.url, **extra)

    def test_connect_draft_and_narrate(self) -> None:
        self.assertEqual(self.connect()["status"]["mode"], "live")
        # The first answer has no instrument in the right place, so the client asks once more.
        Model.answers = ['{"reading": {"title": 3}}', "Sure!\n```json\n" + json.dumps(READING) + "\n```"]
        made = self.post("/desk/draft", text="Make rents bearable")["draft"]
        self.assertEqual(made["reader"], "model")
        changes = {c["key"]: c for c in made["changes"]}
        self.assertEqual(set(changes), {"rent_cap", "minimum_wage"})
        self.assertIn("most one measure can do", changes["minimum_wage"]["note"])
        self.assertIn("a festival", made["not_understood"])
        self.assertNotIn("nobody", [v["stakeholder_id"] for v in made["voices"]])
        calls = len(Model.seen)
        self.post("/step", months=1)
        self.assertEqual(len(Model.seen), calls, "the simulation must not wait for a model")
        Model.answers = [json.dumps(MONTH)]
        self.assertEqual(self.post("/desk/narrate")["narration"]["letter"]["sender"], "Ana")
        self.post("/desk/narrate")
        self.assertEqual(len(Model.seen), calls + 1)

    def test_a_broken_model_falls_back_and_says_so(self) -> None:
        self.connect()
        Model.status = 429
        made = self.post("/desk/draft", text="Raise the minimum wage by €80")
        self.assertEqual(made["draft"]["reader"], "rules")
        self.assertEqual(made["ai"]["mode"], "error")
        self.assertIn("usage limit", made["ai"]["last_error"])

    def test_a_failed_test_is_not_saved(self) -> None:
        Model.status = 404
        self.post("/ai", 422, provider="local", model="tiny", base_url=self.url)
        self.assertFalse((self.folder / "ai.json").exists())

    def test_the_key_stays_private(self) -> None:
        self.connect(api_key="sk-secret")
        self.assertEqual(Model.seen[-1][1]["Authorization"], "Bearer sk-secret")
        self.assertNotIn("sk-secret", self.client.get("/api/ai").text)
        self.assertNotIn("sk-secret", self.client.post("/api/reset", json={"seed": 1}).text)
        if os.name == "posix":
            self.assertEqual(stat.S_IMODE((self.folder / "ai.json").stat().st_mode), 0o600)
        # Changing the address must not send the old key there.
        moved = merge_settings(CLIENT.settings, "local", "tiny", "https://elsewhere.example/v1")
        self.assertEqual(moved.api_key, "")

    def test_any_openai_compatible_service(self) -> None:
        # A pasted endpoint is accepted, and model names may contain slashes.
        done = self.post("/ai", provider="compatible", model="vendor/model:free",
                         base_url=self.url + "/chat/completions/", api_key="sk-secret")
        self.assertEqual(done["status"]["mode"], "live")
        self.assertEqual(done["status"]["base_url"], self.url)
        path, headers, body = Model.seen[-1]
        self.assertEqual(path, "/v1/chat/completions")
        self.assertEqual(headers["Authorization"], "Bearer sk-secret")
        self.assertEqual(body["model"], "vendor/model:free")
        self.assertNotIn("reasoning_effort", body)
        # The key is optional, never follows to another address, and the address is required.
        moved = merge_settings(CLIENT.settings, "compatible", "m", "https://elsewhere.example/v1")
        self.assertTrue(moved.configured)
        self.assertEqual(moved.api_key, "")
        self.post("/ai", 422, provider="compatible", model="m")
        self.post("/ai", 422, provider="compatible", base_url=self.url)


if __name__ == "__main__":
    unittest.main()
