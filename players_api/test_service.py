import io
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi import HTTPException
from fastapi.testclient import TestClient
from PIL import Image

from . import service
from .media import Local, QUOTA

ORIGIN = "https://pipinders.ru"
TOKEN = "test." * 8
BRIDGE = {"Authorization": "Bearer " + TOKEN}


class Profiles(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.store = service.Directory(root / "test.db", Local(root / "images"))
        self.app = service.create(self.store, ORIGIN, TOKEN)
        self.api = self.client()
        self.a = dict(id=str(uuid4()), name="MrAbragadabra", dimension="nether",
                      stats=dict(ticks=54, walkCm=3, jumps=0, deaths=1, mobs=2, kills=1),
                      achievements=[dict(id="bacap:adventure/test", title="Adventuring Time")])
        self.b = dict(self.a, id=str(uuid4()), name="Other")
        stream = io.BytesIO()
        Image.new("RGB", (40, 20)).save(stream, "PNG")
        self.raw = stream.getvalue()

    def client(self):
        return TestClient(self.app, base_url="https://api.pipinders.ru", headers={"Origin": ORIGIN})

    def issue(self, player):
        return self.api.post("/v1/bridge/code", headers=BRIDGE, json=player).json()["code"]

    def login(self, client, player):
        response = client.post("/v1/login", json={"code": self.issue(player)})
        self.assertEqual(response.json(), {"id": player["id"]})
        self.assertIn("HttpOnly", response.headers["set-cookie"])
        self.assertIn("Secure", response.headers["set-cookie"])

    def test_identity_and_expiry(self):
        self.assertEqual(self.api.post("/v1/bridge/code", json=self.a).status_code, 403)
        self.assertEqual(self.api.post("/v1/login", headers={"origin": "https://other.invalid"},
                                       json={}).status_code, 403)
        old = self.issue(self.a)
        code = self.issue(self.a)
        for key, status in [(old, 401), (code, 200), (code, 401)]:
            self.assertEqual(self.api.post("/v1/login", json={"code": key}).status_code, status)
        self.api.post("/v1/logout")
        self.assertIsNone(self.api.get("/v1/players").json()["me"])
        with patch("time.time", return_value=100):
            stale = self.issue(self.a)
        self.assertEqual(self.api.post("/v1/login", json={"code": stale}).status_code, 401)

    def test_presence_admin_and_compact_updates(self):
        uid = self.a["id"]
        payload = dict(players=[self.a, dict(self.b, id=next(iter(service.ADMINS)), name="NewName")])
        self.api.post("/v1/bridge/snapshot", json=payload, headers=BRIDGE).raise_for_status()
        players = self.api.get("/v1/players").json()["players"]
        self.assertFalse(players[0]["admin"])
        self.assertTrue(players[1]["admin"])
        self.assertEqual(players[0]["dimension"], "nether")
        self.store.publish([service.Player(**dict(self.a, achievements=None))])
        data = self.api.get("/v1/players/" + uid).json()
        self.assertEqual(data["achievements"][0]["title"], "Время приключений")
        self.assertIsNone(self.api.get("/v1/players").json()["players"][1]["dimension"])
        with self.store.db(True) as db:
            db.execute("UPDATE heartbeat SET at=0")
        result = self.api.get("/v1/players").json()
        self.assertFalse(result["fresh"])
        self.assertIsNone(result["players"][0]["dimension"])

    def test_gallery_access_and_deletion(self):
        self.assertEqual(self.api.post("/v1/photos", content=self.raw).status_code, 401)
        self.login(self.api, self.a)
        self.assertEqual(self.api.post("/v1/photos", content=b"fake.png").status_code, 422)
        photo = self.api.post("/v1/photos", content=self.raw).json()["id"]
        path = "/v1/photos/" + photo
        other = self.client()
        url = "/v1/players/" + self.a["id"]
        self.assertNotIn("used", other.get(url).json())
        self.assertEqual(other.get(url).json()["photos"][0]["id"], photo)
        for suffix in ("", "?thumb=true"):
            self.assertEqual(Image.open(io.BytesIO(other.get(path + suffix).content)).format, "WEBP")
        self.login(other, self.b)
        self.assertEqual(other.delete(path).status_code, 404)
        self.assertGreater(self.api.get(url).json()["used"], 0)
        self.api.delete(path).raise_for_status()
        self.assertEqual(other.get(path).status_code, 404)
        self.assertEqual(self.api.get(url).json()["used"], 0)

    def test_concurrent_exact_quota(self):
        uid = self.a["id"]
        first = self.store.upload(uid, self.raw)
        with self.store.db(True) as db:
            size = self.store.used(db, uid)
            db.execute("UPDATE photos SET size=? WHERE id=?", (QUOTA - size, first["id"]))

        def attempt(_):
            try:
                self.store.upload(uid, self.raw)
                return 200
            except HTTPException as exc:
                return exc.status_code
        with ThreadPoolExecutor(2) as pool:
            self.assertCountEqual(pool.map(attempt, range(2)), [200, 413])
        with self.store.db() as db:
            self.assertEqual(self.store.used(db, uid), 104857600)
        self.assertEqual(self.store.upload(self.b["id"], self.raw).keys(), {"id"})

    def test_storage_error_releases_reservation(self):
        with patch.object(self.store.storage, "put", side_effect=OSError()):
            with self.assertRaises(HTTPException):
                self.store.upload(self.a["id"], self.raw)
        with self.store.db() as db:
            self.assertEqual(self.store.used(db, self.a["id"]), 0)

    def test_demo_route_absent_and_throttling(self):
        self.assertEqual(self.api.post("/demo/code").status_code, 404)
        for _ in range(10):
            self.assertEqual(self.api.post("/v1/login", json={"code": "INVALID"}).status_code, 401)
        self.assertEqual(self.api.post("/v1/login", json={"code": "INVALID"}).status_code, 429)
