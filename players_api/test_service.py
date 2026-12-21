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

    def test_security_origin_cookie_and_bridge_boundaries(self):
        guest = TestClient(self.app, base_url="https://api.pipinders.ru")
        self.assertEqual(guest.post("/v1/login", json={"code": "INVALID"}).status_code, 403)
        denied = guest.post("/v1/bridge/snapshot", json={"players": []},
                            headers={"Authorization": "Bearer " + "x"*40})
        self.assertEqual(denied.status_code, 403)
        self.assertEqual(denied.headers["cache-control"], "no-store")
        self.assertEqual(guest.get("/v1/admin").status_code, 401)
        self.assertEqual(guest.get("/openapi.json").status_code, 404)
        for origin, expected in [(ORIGIN, 200), ("https://evil.invalid", 400)]:
            reply = guest.options("/v1/login", headers={
                "Origin": origin, "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type"})
            self.assertEqual(reply.status_code, expected)
            self.assertEqual(reply.headers.get("access-control-allow-origin"), ORIGIN if expected == 200 else None)
        code = self.issue(self.a)
        reply = self.api.post("/v1/login", json={"code": code})
        self.assertEqual(reply.status_code, 200)
        cookie = reply.headers["set-cookie"]
        for flag in ("__Host-pp=", "HttpOnly", "Secure", "SameSite=strict", "Path=/"):
            self.assertIn(flag, cookie)
        self.assertNotIn("Domain=", cookie)
        self.assertEqual(self.api.post("/v1/me", headers={"Origin":"https://evil.invalid"},
                                       json={"title":"CSRF"}).status_code, 403)
        self.assertEqual(self.api.post("/v1/admin/settings", json={"uploads":False}).status_code, 403)
        self.assertEqual(self.api.post("/v1/me", json={"title":"A"*5000}).status_code, 413)
        self.assertEqual(self.api.get("/v1/players").headers["cache-control"], "no-store")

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

    def admins(self):
        return [dict(self.a, id=uid, name="Admin_" + str(i)) for i, uid in enumerate(sorted(service.ADMINS))]

    def test_profile_owner_cover_and_admin_deletion(self):
        other = self.client()
        admin = self.client()
        self.login(self.api, self.a)
        self.login(other, self.b)
        self.login(admin, self.admins()[0])
        key = self.api.post("/v1/photos", content=self.raw).json()["id"]
        self.assertEqual(other.post("/v1/me", json={"cover": key}).status_code, 422)
        self.api.post("/v1/me", json={"title": "Гроза криперов", "cover": key}).raise_for_status()
        self.assertEqual(self.api.post("/v1/me", json={"admin": True}).status_code, 422)
        self.assertEqual(self.api.post("/v1/me", json={"title": "<script>"}).status_code, 422)
        url = "/v1/players/" + self.a["id"]
        self.assertEqual(other.get(url).json()["cover"], key)
        admin.delete("/v1/photos/" + key + "?permanent=true").raise_for_status()
        self.assertIsNone(other.get(url).json()["cover"])
        self.assertEqual(other.get(url).json()["title"], "Гроза криперов")
        self.assertEqual(admin.get("/v1/admin").json()["events"][0]["subject"], self.a["id"])

    def test_admin_limits_and_upload_switch(self):
        for player in self.admins():
            admin = self.client()
            self.login(admin, player)
            photo = admin.post("/v1/photos", content=self.raw).json()["id"]
            with self.store.db(True) as db:
                db.execute("UPDATE photos SET size=? WHERE id=?", (QUOTA, photo))
            admin.post("/v1/photos", content=self.raw).raise_for_status()
            info = admin.get("/v1/players/" + player["id"]).json()
            self.assertIsNone(info["limit"])
            self.assertGreater(info["used"], QUOTA)
        self.login(self.api, self.a)
        self.assertEqual(self.api.get("/v1/players/" + self.a["id"]).json()["limit"], QUOTA)
        admin.post("/v1/admin/settings", json={"uploads": False}).raise_for_status()
        for user in (admin, self.api):
            self.assertEqual(user.post("/v1/photos", content=self.raw).status_code, 403)
            user.get("/v1/photos/" + photo).raise_for_status()
        self.assertFalse(admin.get("/v1/admin").json()["settings"]["uploads"])
        admin.post("/v1/admin/settings", json={"uploads": True}).raise_for_status()
        self.api.post("/v1/photos", content=self.raw).raise_for_status()

    def test_closed_mode_and_recovery(self):
        admin, backup, guest = self.client(), self.client(), self.client()
        self.login(self.api, self.a)
        self.login(admin, self.admins()[0])
        photo = self.api.post("/v1/photos", content=self.raw).json()["id"]
        admin.post("/v1/admin/settings", json={"social": False}).raise_for_status()
        for user in (self.api, guest):
            self.assertEqual(user.get("/v1/players").json()["players"], [])
            for url in ("/v1/players/" + self.a["id"], "/v1/photos/" + photo,
                        "/v1/photos/" + photo + "?thumb=true", "/v1/ranking"):
                self.assertEqual(user.get(url).status_code, 403)
        self.assertEqual(self.api.post("/v1/me", json={"title": "Test"}).status_code, 403)
        self.assertEqual(self.api.post("/v1/bridge/code", headers=BRIDGE, json=self.a).status_code, 403)
        self.store.publish([service.Player(**self.b)])
        self.assertFalse(guest.get("/v1/players").json()["social"])
        self.login(backup, self.admins()[1])
        backup.get("/v1/admin").raise_for_status()
        self.assertEqual(backup.post("/v1/photos", content=self.raw).status_code, 403)
        backup.post("/v1/admin/settings", json={"social": True}).raise_for_status()
        guest.get("/v1/photos/" + photo).raise_for_status()
        self.assertEqual(guest.get("/v1/players/" + self.b["id"]).status_code, 404)
        self.assertFalse(guest.get("/v1/players").json()["fresh"])

    def test_moderation_and_permissions(self):
        admin, guest = self.client(), self.client()
        self.login(admin, self.admins()[0])
        self.login(self.api, self.a)
        photo = self.api.post("/v1/photos", content=self.raw).json()["id"]
        path = "/v1/admin/members/" + self.a["id"]
        for user in (self.api, guest):
            self.assertIn(user.get("/v1/admin").status_code, (401, 403))
            self.assertIn(user.get("/v1/admin/photos").status_code, (401, 403))
            self.assertIn(user.post("/v1/admin/settings", json={"social": False}).status_code, (401, 403))
            self.assertIn(user.post(path, json={"hidden": True}).status_code, (401, 403))
        self.assertEqual(admin.post("/v1/admin/members/" + self.admins()[0]["id"],
                                    json={"hidden": True}).status_code, 409)
        admin.post(path, json={"blocked": True, "locked": True, "title": "Рыбак"}).raise_for_status()
        self.assertEqual(self.api.post("/v1/me", json={"title": "foo"}).status_code, 403)
        self.assertEqual(self.api.post("/v1/photos", content=self.raw).status_code, 403)
        admin.post(path, json={"hidden": True}).raise_for_status()
        self.assertIsNone(self.api.get("/v1/players").json()["me"])
        for url in ("/v1/photos/" + photo, "/v1/players/" + self.a["id"]):
            self.assertEqual(guest.get(url).status_code, 404)
            admin.get(url).raise_for_status()
        self.assertEqual(admin.get("/v1/admin/photos?player=" + self.a["id"]).json()["photos"][0]["id"], photo)
        self.assertNotIn(self.a["id"], [r["id"] for r in guest.get("/v1/ranking").json()])
        admin.post(path, json={"hidden": False, "blocked": False, "locked": False}).raise_for_status()
        self.login(self.api, self.a)
        self.api.post("/v1/photos", content=self.raw).raise_for_status()

    def test_rarity_real_tab_and_ties(self):
        tab = "blazeandcave:mining/root"
        award = dict(id="minecraft:story/mine_diamond", title="Diamonds!", root=tab)
        a = dict(self.a, achievements=[award, award])
        b = dict(self.b, achievements=[])
        c = dict(self.b, name="Third", id=str(uuid4()), achievements=None)
        payload = dict(players=[a, b, c], categories={tab: dict(title="Mining", total=135)})
        self.api.post("/v1/bridge/snapshot", json=payload, headers=BRIDGE).raise_for_status()
        data = self.api.get("/v1/players/" + a["id"]).json()
        self.assertEqual(data["participants"], 2)
        self.assertEqual(data["categories"][0]["title"], "Шахтёрское ремесло")
        self.assertEqual(len(data["achievements"]), 1)
        self.assertEqual(data["achievements"][0]["root"], tab)
        self.assertEqual(data["achievements"][0]["holders"], 1)
        self.assertEqual([x["score"] for x in self.api.get("/v1/ranking").json()], [1, 0])
        for metric in ("ticks", "walkCm", "kills", "mobs", "jumps"):
            self.assertEqual([x["rank"] for x in self.api.get("/v1/ranking?metric=" + metric).json()], [1,1,1])
        self.assertEqual(self.api.get("/v1/ranking?metric=unknown").status_code, 422)

    def test_initial_closed_production_and_saved_switches(self):
        with tempfile.TemporaryDirectory() as root, patch.dict(service.os.environ, {
            "PROFILE_DATA": root, "PIPINDERS_BRIDGE_TOKEN": TOKEN, "S3_BUCKET": "",
            "PROFILE_START_CLOSED": "1",
        }):
            self.app = service.production()
            self.api = self.client()
            status = "/v1/bridge/status"
            self.assertEqual(self.api.post(status, json={}).status_code, 403)
            self.assertFalse(self.api.post(status, json={}, headers=BRIDGE).json()["social"])
            self.login(self.api, self.admins()[1])
            self.api.post("/v1/admin/settings", json={"social": True, "uploads": False}).raise_for_status()
            self.app = service.production()
            after = self.client()
            self.assertTrue(after.post(status, json={}, headers=BRIDGE).json()["social"])
            self.assertFalse(after.get("/v1/players").json()["uploads"])

    def test_rarity_invalidated_when_profile_hidden_or_award_revoked(self):
        admin = self.admins()[0]
        self.login(self.api, admin)
        self.store.publish([service.Player(**self.b)])
        url = "/v1/players/" + admin["id"]
        self.assertEqual(self.api.get(url).json()["achievements"][0]["holders"], 2)
        self.store.publish([service.Player(**dict(self.b, achievements=[]))])
        self.assertEqual(self.api.get(url).json()["achievements"][0]["holders"], 1)
        self.api.post("/v1/admin/members/" + self.b["id"], json={"hidden": True}).raise_for_status()
        self.assertEqual(self.api.get(url).json()["participants"], 1)

    def test_switch_during_upload(self):
        self.login(self.api, self.a)
        original = self.store.storage.put

        def pause(key, data):
            original(key, data)
            with self.store.db(True) as db:
                db.execute("UPDATE settings SET uploads=0")

        with patch.object(self.store.storage, "put", side_effect=pause):
            self.assertEqual(self.api.post("/v1/photos", content=self.raw).status_code, 403)
        self.assertEqual(list(self.store.storage.path.iterdir()), [])
        self.assertEqual(self.api.get("/v1/players/" + self.a["id"]).json()["used"], 0)

    def test_quota_override_and_admin_exemption(self):
        admin = self.client()
        self.login(admin, self.admins()[0])
        self.login(self.api, self.a)
        member = "/v1/admin/members/" + self.a["id"]
        self.assertEqual(self.api.post(member, json={"quota_bytes": 1}).status_code, 403)
        self.assertEqual(admin.post(member, json={"quota_bytes": True}).status_code, 422)
        admin.post("/v1/admin/settings", json={"default_quota_bytes": 0}).raise_for_status()
        self.assertEqual(self.api.post("/v1/photos", content=self.raw).status_code, 413)
        admin.post("/v1/photos", content=self.raw).raise_for_status()
        admin.post(member, json={"quota_bytes": QUOTA}).raise_for_status()
        self.api.post("/v1/photos", content=self.raw).raise_for_status()
        admin.post(member, json={"quota_bytes": None}).raise_for_status()
        self.assertEqual(self.api.get("/v1/players/" + self.a["id"]).json()["limit"], 0)
        self.assertEqual(self.api.post("/v1/photos", content=self.raw).status_code, 413)
        self.assertEqual(admin.post("/v1/admin/members/" + self.admins()[0]["id"],
                                   json={"quota_bytes": 0}).status_code, 409)

    def test_admin_permanent_delete(self):
        admin, guest = self.client(), self.client()
        self.login(admin, self.admins()[0])
        self.login(self.api, self.a)
        photo = self.api.post("/v1/photos", content=self.raw).json()["id"]
        path = "/v1/photos/" + photo
        self.api.post("/v1/me", json={"cover": photo}).raise_for_status()
        self.assertEqual(admin.delete(path).status_code, 409)
        admin.delete(path + "?permanent=true").raise_for_status()
        self.assertEqual(guest.get(path).status_code, 404)
        self.assertEqual(self.api.get(path).status_code, 404)
        self.assertEqual(admin.get(path).status_code, 404)
        self.assertFalse(list(self.store.storage.path.iterdir()))
        profile = self.api.get("/v1/players/" + self.a["id"]).json()
        self.assertEqual(profile["used"], 0)
        self.assertIsNone(profile["cover"])
        self.assertEqual(admin.post("/v1/admin/photos/" + photo + "/restore", json={}).status_code, 404)

    def test_file_limit(self):
        admin = self.client()
        self.login(admin, self.admins()[0])
        self.login(self.api, self.a)
        self.assertEqual(admin.get("/v1/admin").json()["settings"]["file_mib"], 10)
        for invalid in [0, 101, 2.5]:
            self.assertEqual(admin.post("/v1/admin/settings", json={"file_mib":invalid}).status_code, 422)
        admin.post("/v1/admin/settings", json={"file_mib":1}).raise_for_status()
        raw = self.raw.ljust(1024**2, b"x")
        self.api.post("/v1/photos", content=raw).raise_for_status()
        self.assertEqual(admin.post("/v1/photos", content=raw+b"x").status_code, 413)

    def test_video_permissions(self):
        self.login(self.api, self.a)
        other, admin = self.client(), self.client()
        self.login(other, self.b)
        self.login(admin, self.admins()[0])
        video = "abcdefgh_-1"
        url = "https://youtu.be/" + video + "?t=12"
        for bad in ["https://youtube.com.bad/watch?v=" + video, "javascript:alert(1)", "https://youtu.be/list"]:
            self.assertEqual(self.api.post("/v1/videos", json={"url":bad}).status_code, 422)
        self.api.post("/v1/videos", json={"url":url}).raise_for_status()
        duplicate = "https://www.youtube.com/shorts/" + video
        self.assertEqual(self.api.post("/v1/videos", json={"url":duplicate}).status_code, 409)
        path = "/v1/videos/" + self.a["id"] + "/" + video
        self.assertEqual(other.delete(path).status_code, 403)
        admin.delete(path).raise_for_status()
        self.api.post("/v1/videos", json={"url":url}).raise_for_status()
        self.api.delete(path).raise_for_status()
        admin.post("/v1/admin/settings", json={"uploads":False}).raise_for_status()
        self.assertEqual(self.api.post("/v1/videos", json={"url":url}).status_code, 403)

    def test_schema_restart_preserves_existing_data(self):
        self.login(self.api, self.a)
        key = self.api.post("/v1/photos", content=self.raw).json()["id"]
        reopened = service.Directory(self.store.path, self.store.storage)
        with reopened.db() as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 3)
            self.assertEqual(db.execute("SELECT id FROM photos").fetchone()[0], key)
            self.assertGreater(db.execute("SELECT stored_bytes FROM photos").fetchone()[0], 0)
        self.assertTrue(reopened.storage.get(key))

    def test_cleanup_retries_deleting_but_never_purges_quarantine(self):
        self.login(self.api, self.a)
        admin = self.client()
        self.login(admin, self.admins()[0])
        photo = self.api.post("/v1/photos", content=self.raw).json()["id"]
        with self.store.db(True) as db:
            db.execute("UPDATE photos SET state='quarantined' WHERE id=?", (photo,))
        self.store.cleanup()
        self.assertTrue(self.store.storage.get(photo))
        with self.store.db() as db:
            self.assertEqual(db.execute("SELECT state FROM photos WHERE id=?", (photo,)).fetchone()[0],
                             "quarantined")

    def test_season_isolation_and_offline_transition(self):
        from .season import transition
        admin = self.client()
        self.login(admin, self.admins()[0])
        self.store.publish([service.Player(**self.a)])
        self.assertEqual(self.api.get("/v1/ranking").json()[0]["season"], 3)
        admin.post("/v1/admin/settings", json={"social": False}).raise_for_status()
        backup = self.store.path.with_name("before-season.db")
        with self.assertRaises(ValueError):
            transition(self.store.path, 4, backup)
        transition(self.store.path, 4, backup, confirm=True)
        self.assertTrue(backup.is_file())
        with self.assertRaises(RuntimeError):
            service.Directory(self.store.path, self.store.storage, season=3)
        new = service.Directory(self.store.path, self.store.storage, season=4)
        self.app = service.create(new, ORIGIN, TOKEN)
        self.api = self.client()
        admin = self.client()
        with new.db(True) as db:
            db.execute("UPDATE settings SET social=1")
        self.assertEqual(self.api.get("/v1/ranking").json(), [])
        self.assertEqual(self.api.post("/v1/bridge/snapshot", json={"players":[self.a]}, headers=BRIDGE).status_code, 409)
        self.assertEqual(self.api.post("/v1/bridge/code", json=self.a, headers=BRIDGE).status_code, 409)
        current = dict(self.a, season=4, achievements=[], stats=dict(self.a["stats"], ticks=9))
        self.api.post("/v1/bridge/snapshot", json={"season":4,"players":[current]}, headers=BRIDGE).raise_for_status()
        # The previously cached empty current ranking may remain for up to five minutes.
        with patch("players_api.social.monotonic", return_value=10**12):
            self.assertEqual(self.api.get("/v1/ranking").json()[0]["score"], 0)
        url = "/v1/players/" + self.a["id"]
        self.assertEqual(self.api.get(url + "?season=3").json()["stats"]["ticks"], 54)
        self.assertEqual(len(self.api.get(url + "?season=3").json()["achievements"]), 1)
        self.assertEqual(self.api.get(url).json()["stats"]["ticks"], 9)
        self.assertEqual(self.api.get(url).json()["achievements"], [])
        self.assertEqual(self.api.get("/v1/seasons").json()["active"], 4)

    def test_cached_rank_never_reveals_hidden_member(self):
        admin = self.client()
        self.login(admin, self.admins()[0])
        self.store.publish([service.Player(**self.a), service.Player(**self.b)])
        first = self.api.get("/v1/ranking").json()
        self.assertIn(self.b["id"], [row["id"] for row in first])
        admin.post("/v1/admin/members/" + self.b["id"], json={"hidden":True}).raise_for_status()
        after = self.api.get("/v1/ranking").json()
        self.assertNotIn(self.b["id"], [row["id"] for row in after])
        self.assertEqual(first[0]["updatedAt"], after[0]["updatedAt"])

    def test_public_catalog_is_separate_from_earned_awards(self):
        tab = "bacap:mining/root"
        public = dict(id="bacap:mining/public", title="Visible", root=tab)
        secret = dict(id="bacap:mining/secret", title="Secret", root=tab)
        earned = dict(self.a, achievements=[secret])
        self.api.post("/v1/bridge/snapshot", headers=BRIDGE, json={
            "players":[earned, dict(self.b, achievements=[])], "catalog":[public],
            "categories":{tab:{"title":"Mining","total":2}}}).raise_for_status()
        first = self.api.get("/v1/players/" + self.a["id"]).json()
        other = self.api.get("/v1/players/" + self.b["id"]).json()
        self.assertEqual([x["id"] for x in first["achievements"]], [secret["id"]])
        self.assertEqual([x["id"] for x in other["catalog"]], [public["id"]])
        self.assertEqual(other["achievements"], [])
        self.api.post("/v1/bridge/snapshot", headers=BRIDGE, json={"players":[]}).raise_for_status()
        self.assertEqual(len(self.api.get("/v1/players/" + self.b["id"]).json()["catalog"]),1)

    def test_metrics_requires_separate_token(self):
        self.app = service.create(self.store, ORIGIN, TOKEN, metrics_token="m"*32)
        self.api = self.client()
        self.api.get("/healthz").raise_for_status()
        self.assertEqual(self.api.get("/metrics").status_code, 403)
        self.assertEqual(self.api.get("/metrics", headers=BRIDGE).status_code, 403)
        result = self.api.get("/metrics", headers={"Authorization":"Bearer "+"m"*32})
        result.raise_for_status()
        self.assertIn("pipinders_social_up 1", result.text)
        self.assertNotIn(self.a["id"], result.text)
        self.assertNotIn(TOKEN, result.text)
