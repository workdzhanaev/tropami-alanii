"""Regression tests using isolated sessions and a local portal double."""
import json
import sqlite3
from contextlib import closing
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import edit
import server
from portal import PortalError


class FakePortal:
    def __init__(self):
        self.sent = []

    def player(self, token):
        if token == "offline":
            raise PortalError()
        if token == "guest":
            return None
        return dict(user_id="42", name="Test", points=7)

    def login(self, token, login, password):
        if login == "known" and password == "fixture":
            return dict(self.player("known"), session_id="new-session")

    def points(self, *args):
        self.sent.append(args)
        if args[0] == "timeout":
            raise PortalError()


class Game(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.config = dict(TESTING=True, DATABASE=str(Path(tmp.name) / "qa.db"), TEACHER_IDS={"42"})
        self.api = FakePortal()
        self.client = server.create_app(self.config, self.api).test_client()

    def state(self):
        with self.client.session_transaction() as cookie:
            sid = cookie["sid"]
        with closing(sqlite3.connect(self.config["DATABASE"])) as db:
            data = json.loads(db.execute("SELECT data FROM sessions WHERE id=?", (sid,)).fetchone()[0])
        return data, data["games"][str(data["active"])]

    def fields(self):
        data, _ = self.state()
        return dict(csrf=data["csrf"], revision=data["revision"])

    def submit(self, path, **values):
        response = self.client.post(path, data=dict(self.fields(), **values), follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        return response

    def begin(self, token, mid=1):
        r = self.client.get("/start", query_string=dict(sessionId=token, missionId=mid), follow_redirects=True)
        self.assertEqual(r.status_code, 200)
        self.submit("/start", mid=mid)

    def finish(self, hints=0, skip=False):
        _, game = self.state()
        self.assertEqual(len(set(r["target"] for r in game["rounds"])), len(game["rounds"]))
        for i, r in enumerate(game["rounds"]):
            self.assertEqual(len(set(r["options"])), 4)
            if i < hints:
                self.submit("/hint")
                hidden = self.state()[1]["rounds"][i]["hidden"]
                self.assertEqual(len(hidden), 2)
                self.assertNotIn(r["target"], hidden)
            choice = -1 if skip else r["options"].index(r["target"])
            feedback = self.submit("/answer", option=choice)
            self.assertEqual(feedback.request.path, "/feedback")
            result = self.submit("/next")
        self.assertEqual(result.request.path, "/result")
        return result

    def test_all_routes(self):
        self.assertEqual(json.loads(Path(server.__file__).with_name("missions.json").read_text(encoding="utf-8")),
                         self.client.get("/missions.json").json)
        self.assertEqual(len({x[0] for r in server.load_scenes() for x in r["items"]}), 90)
        for mid, hints, points in [(1,0,3),(2,2,2),(3,3,1)]:
            self.begin("registered", mid)
            self.client.get("/play?lang=os")
            self.finish(hints)
            self.assertEqual(self.state()[1]["correct"], 30)
            self.assertEqual(self.api.sent[-1][:3], ("registered", mid, points))
            self.assertIsInstance(self.api.sent[-1][3], int)
            self.client.get("/result")
            self.assertEqual(len(self.api.sent), mid)
        self.submit("/restart", mid=3)
        self.assertEqual(self.state()[1]["correct"], 0)
        self.assertEqual(self.state()[0]["best"]["3"], 300)

    def test_replay_and_skip_guards(self):
        self.client.get("/")
        self.submit("/start", mid=1)
        self.assertEqual(self.client.get("/result").location, "/play")
        self.assertEqual(self.client.post("/next", data=self.fields()).status_code, 409)
        self.assertEqual(self.client.post("/answer", data={"option":0}).status_code, 400)
        r = self.state()[1]["rounds"][0]
        old = dict(self.fields(), option=r["options"].index(r["target"]))
        self.client.post("/answer", data=old)
        self.assertEqual(self.client.get("/play").location, "/feedback")
        self.client.post("/answer", data=old)
        self.assertEqual(self.state()[1]["correct"], 1)
        advance = self.fields()
        for _ in range(2):
            self.client.post("/next", data=advance)
        self.client.post("/answer", data=old)
        self.assertEqual(self.state()[1]["index"], 1)
        self.assertEqual(self.state()[1]["correct"], 1)
        self.assertIsNone(self.state()[1]["rounds"][1]["selected"])

    def test_guest_and_login(self):
        self.begin("guest")
        self.finish(skip=True)
        self.submit("/login", login="bad", password="bad")
        self.assertFalse(self.api.sent)
        self.submit("/login", login="known", password="fixture")
        self.assertEqual(self.api.sent[0][:3], ("new-session", 1, 0))
        self.assertNotIn("fixture", json.dumps(self.state()))

    def test_network(self):
        self.begin("offline")
        self.assertTrue(self.state()[0]["warning"])
        self.begin("timeout")
        self.finish()
        self.client.get("/start?sessionId=timeout")
        self.assertEqual(len(self.api.sent), 1)
        self.assertEqual(self.state()[1]["sync"], "unknown")

    def test_editor(self):
        c = edit.create_app(self.config, self.api).test_client()
        self.assertEqual(c.get("/").status_code, 403)
        self.assertEqual(c.get("/start?sessionId=guest").status_code, 403)
        self.assertEqual(c.get("/start?sessionId=teacher", follow_redirects=True).status_code, 200)
        with c.session_transaction() as cookie:
            data = dict(csrf=cookie["csrf"], name="Four", scene=1, item=[0,1,2,3])
        self.assertEqual(c.post("/", data=data, follow_redirects=True).status_code, 200)
        self.assertEqual(c.get("/missions.json").json, self.client.get("/missions.json").json)
        self.begin("registered", 4)
        self.finish()
        self.assertEqual(self.api.sent[0][:3], ("registered", 4, 3))


if __name__ == "__main__":
    unittest.main()
