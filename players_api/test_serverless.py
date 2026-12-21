"""Offline contract tests. Real YDB and Object Storage still require cloud acceptance."""
import io
import base64
import json
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4
from threading import Lock
from fastapi.testclient import TestClient
from PIL import Image

from . import service
from .media import Local
from .ydb_store import YdbDirectory, initialize, Conflict

ORIGIN = "https://pipinders.ru"
TOKEN = "serverless-test-token-" * 3

class FakeYdb:
    def __init__(self):
        self.rev=None
        self.rows={}
        self.lock=Lock()
    def schema(self): pass
    def revision(self):
        with self.lock: return self.rev
    def snapshot(self, *, skip_catalog=False):
        with self.lock:
            return self.rev, {k: v for k, v in self.rows.items()
                              if not skip_catalog or not k.startswith("achievement_catalog:")}
    def commit(self,expected,upserts,deletes, *, catalog=None):
        with self.lock:
            if expected!=self.rev: raise Conflict()
            self.rows.update(upserts)
            for k in deletes: self.rows.pop(k,None)
            self.rev=uuid4().hex
            if catalog is not None:
                self.rev += f":c1:{catalog[0]}:{catalog[1]}"
            return self.rev

class FakeS3(Local):
    def __init__(self,path):
        super().__init__(path)
        self.staging={}
    def upload_form(self,key,size,ttl):
        return {"url":"https://storage.yandexcloud.net/test","fields":{"key":"staging/"+key}}
    def read_staging(self,key,size):
        raw=self.staging[key]
        if len(raw)!=size: raise ValueError()
        return raw
    def has_staging(self,key):
        return key in self.staging
    def delete_staging(self,key):
        self.staging.pop(key,None)
    def download_url(self,key):
        return "https://storage.yandexcloud.net/test/profiles/"+key+"?signed=test"

class CloudContract(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.storage=FakeS3(Path(tmp.name)/"media")
        self.backend=FakeYdb()
        initialize(self.backend,self.storage)
        self.store=YdbDirectory(self.backend,self.storage)
        with self.store.db(True) as db:
            db.execute("UPDATE settings SET social=1,uploads=1")
        self.app=service.create(self.store,ORIGIN,TOKEN,cloud=True)
        self.client=TestClient(self.app,base_url="https://api.pipinders.ru",headers={"Origin":ORIGIN})
        self.uid=str(uuid4())
        self.player=dict(id=self.uid,name="TestPlayer",stats=dict(ticks=1,walkCm=0,jumps=0,deaths=0,mobs=0,kills=0))
        result=self.client.post("/v1/bridge/code",headers={"Authorization":"Bearer "+TOKEN},json=self.player)
        self.assertEqual(result.status_code,200,result.text)
        self.client.post("/v1/login",json={"code":result.json()["code"]}).raise_for_status()
        raw=io.BytesIO()
        Image.new("RGB",(32,32)).save(raw,"PNG")
        self.raw=raw.getvalue()

    def test_compact_restart_and_full_read(self):
        awards = [service.Award(id=f"test:{i}", title=f"Title {i}") for i in range(1000)]
        self.store.publish([], catalog=awards)
        cold = YdbDirectory(self.backend, self.storage)
        self.assertTrue(cold.partial)
        self.assertEqual(len(self.backend.rows) - len(cold.rows), 1000)
        cold.publish([service.Player(**self.player)])
        self.assertTrue(cold.partial)
        with cold.db() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM achievement_catalog").fetchone()[0], 1000)
        self.store.publish([], catalog=awards[:1])
        cold.publish([])
        self.assertTrue(cold.partial)
        with cold.db() as db:
            self.assertEqual(db.execute("SELECT id FROM achievement_catalog").fetchall()[0][0], "test:0")
        cold.publish([], catalog=[])
        self.assertFalse(any(k.startswith("achievement_catalog:") for k in self.backend.rows))

    def test_legacy_revision_and_partial_limits(self):
        self.store.publish([], catalog=[service.Award(id="test:x", title="Title")])
        self.backend.rev = uuid4().hex
        cold = YdbDirectory(self.backend, self.storage)
        self.assertFalse(cold.partial)
        cold.publish([])
        other = YdbDirectory(self.backend, self.storage)
        self.assertTrue(other.partial)
        before = self.backend.snapshot()
        for limit in ("MAX_ROWS", "MAX_BYTES"):
            bound = len(other.rows) if limit == "MAX_ROWS" else sum(
                len(k.encode()) + len(v.encode()) for k, v in other.rows.items())
            with patch("players_api.ydb_store." + limit, bound):
                with self.assertRaises(service.HTTPException) as error:
                    other.publish([])
                self.assertEqual(error.exception.status_code, 503)
        self.assertEqual(before, self.backend.snapshot())

    def test_heartbeat_preserves_unchanged_awards(self):
        player = service.Player(**self.player, achievements=[dict(id="test:a", title="Title")])
        with patch("players_api.service.time.time", return_value=100):
            self.store.publish([player])
        before = dict(self.backend.rows)
        with patch("players_api.service.time.time", return_value=200):
            self.store.publish([service.Player(**self.player)])
        self.assertEqual([k.split(":")[0] for k,v in self.backend.rows.items() if before.get(k)!=v],
                         ["heartbeat"])
        player.achievements = []
        self.store.publish([player])
        with self.store.db() as db:
            self.assertEqual(db.execute("SELECT awards FROM player_seasons").fetchone()[0], "[]")

    def test_signed_form_exact_key_and_size(self):
        from .media import S3
        with patch.dict("os.environ",{"AWS_ACCESS_KEY_ID":"fake-test-key",
            "AWS_SECRET_ACCESS_KEY":"fake-test-secret","AWS_DEFAULT_REGION":"ru-central1",
            "S3_ENDPOINT":"https://storage.yandexcloud.net"}):
            storage=S3("test-profiles")
            form=storage.upload_form("ticket-key",1234,120)
        policy=json.loads(base64.b64decode(form["fields"]["policy"]))
        self.assertIn(["content-length-range",1,1234],policy["conditions"])
        self.assertIn({"key":"staging/ticket-key"},policy["conditions"])
        self.assertEqual(form["fields"]["key"],"staging/ticket-key")
        self.assertIn("x-amz-signature",form["fields"])

    def test_persistence_restart_and_no_overwrite(self):
        second=YdbDirectory(self.backend,self.storage)
        self.client.post("/v1/me",json={"title":"Test"}).raise_for_status()
        with second.db() as db:
            self.assertEqual(db.execute("SELECT title FROM members WHERE id=?",(self.uid,)).fetchone()[0],"Test")
        with self.assertRaises(RuntimeError): initialize(self.backend,self.storage)
        self.assertTrue(any(k.startswith("members:") for k in self.backend.rows))

    def test_ticket_and_private_download(self):
        start=self.client.post("/v1/upload/start",json={"size":len(self.raw)})
        self.assertEqual(start.status_code,200,start.text)
        key=start.json()["id"]
        self.assertEqual(self.client.post("/v1/upload/start",json={"size":1}).status_code,409)
        self.assertEqual(self.client.get("/v1/photos/"+key,follow_redirects=False).status_code,404)
        self.storage.staging[key]=self.raw
        self.client.post("/v1/upload/"+key+"/finish",json={}).raise_for_status()
        reply=self.client.get("/v1/photos/"+key,follow_redirects=False)
        self.assertEqual(reply.status_code,307)
        self.assertIn("signed=",reply.headers["location"])
        self.assertNotIn(key,self.storage.staging)
        self.client.post("/v1/upload/"+key+"/finish",json={}).raise_for_status()
        self.assertEqual(self.client.post("/v1/photos",content=self.raw).status_code,405)

    def test_invalid_upload_never_public(self):
        key=self.client.post("/v1/upload/start",json={"size":4}).json()["id"]
        self.storage.staging[key]=b"fake"
        self.assertEqual(self.client.post("/v1/upload/"+key+"/finish",json={}).status_code,422)
        self.assertEqual(self.client.get("/v1/photos/"+key,follow_redirects=False).status_code,404)
        self.assertNotIn(key,self.storage.staging)
        self.assertEqual(self.client.post("/v1/upload/start",json={"size":10*1024**2+1}).status_code,413)
        self.client.post("/v1/upload/start",json={"size":10*1024**2}).raise_for_status()

    def test_interrupted_upload_recovery_and_expiry(self):
        from .direct_upload import PENDING_TTL, PROCESSING_TTL
        import time

        payload = {"size": len(self.raw)}
        start = "/v1/upload/start"
        ticket = self.client.post(start, json=payload).json()["id"]
        recover = f"/v1/upload/{ticket}/recover"
        self.assertEqual(self.client.post(recover, json={}).status_code, 409)
        self.assertEqual(self.client.post(start, json=payload).status_code, 409)
        self.storage.staging[ticket] = self.raw
        other = TestClient(self.app, base_url="https://api.pipinders.ru", headers={"Origin": ORIGIN})
        code = other.post("/v1/bridge/code", headers={"Authorization": "Bearer " + TOKEN},
                          json=self.player | {"id": str(uuid4()), "name": "OtherPlayer"}).json()["code"]
        other.post("/v1/login", json={"code": code}).raise_for_status()
        self.assertEqual(other.post(recover, json={}).status_code, 404)
        with ThreadPoolExecutor(max_workers=2) as tabs:
            results = list(tabs.map(lambda _: self.client.post(recover, json={}).status_code, range(2)))
        self.assertIn(200, results)
        self.assertLessEqual(set(results), {200, 409})
        self.assertEqual(self.client.post(recover, json={}).json(), {"id": ticket})
        expired = self.client.post(start, json=payload).json()["id"]
        with self.store.db(True) as db:
            db.execute("UPDATE photos SET created=? WHERE id=?", (time.time() - PENDING_TTL - 1, expired))
            db.execute("UPDATE settings SET default_quota_bytes=?", (2 * len(self.raw),))
        self.assertEqual(self.client.post(f"/v1/upload/{expired}/recover", json={}).status_code, 410)
        replacement = self.client.post(start, json=payload)
        replacement.raise_for_status()
        with self.store.db(True) as db:
            db.execute("UPDATE photos SET state='processing',created=? WHERE id=?",
                       (time.time() - PROCESSING_TTL - 1, replacement.json()["id"]))
        self.store.cleanup()
        self.assertEqual(self.client.get("/v1/photos/" + ticket, follow_redirects=False).status_code, 307)
        self.client.post(start, json=payload).raise_for_status()

    def test_media_restart(self):
        with self.store.db(True) as db:
            db.execute("INSERT INTO media_limits VALUES(1,2)")
        self.client.post("/v1/videos",json={"url":"https://youtube.com/watch?v=abcdefghijk"}).raise_for_status()
        reopened = YdbDirectory(self.backend,self.storage)
        with reopened.db() as db:
            self.assertEqual(service.social.file_mib(db), 2)
            self.assertEqual(db.execute("SELECT video_id FROM videos").fetchone()[0], "abcdefghijk")
        self.assertEqual(self.client.post("/v1/upload/start",json={"size":2097153}).status_code,413)
        self.assertEqual(self.client.get("/v1/players/"+self.uid).json()["videos"], ["abcdefghijk"])

    def test_legacy_purge(self):
        from .purge_quarantine import preview, purge
        old, live = str(uuid4()), str(uuid4())
        with self.store.db(True) as db:
            for key, state in [(old, "quarantined"), (live, "ready")]:
                db.execute("INSERT INTO photos(id,owner,state,size) VALUES(?,?,?,1)", (key,self.uid,state))
                self.storage.put(key,b"x")
                self.storage.put(key+"-thumb",b"y")
        rows, token = preview(self.store, "test")
        self.assertEqual([r[0] for r in rows], [old])
        with self.assertRaises(ValueError):
            purge(self.store, "different", token)
        self.assertTrue(self.storage.get(old))
        with self.store.db(True) as db:
            db.execute("UPDATE photos SET state='ready' WHERE id=?", (old,))
        with self.assertRaises(ValueError):
            purge(self.store, "test", token)
        with self.store.db(True) as db:
            db.execute("UPDATE photos SET state='quarantined' WHERE id=?", (old,))
        self.assertEqual(purge(self.store, "test", token), [])
        self.assertEqual(preview(self.store, "test")[0], [])
        for suffix in ("", "-thumb"):
            with self.assertRaises(FileNotFoundError):
                self.storage.get(old+suffix)
            self.assertTrue(self.storage.get(live+suffix))
        with YdbDirectory(self.backend,self.storage).db() as db:
            self.assertEqual([r[0] for r in db.execute("SELECT id FROM photos")], [live])

    def test_conflicting_writers(self):
        second=YdbDirectory(self.backend,self.storage)
        with self.assertRaises(Exception) as err:
            with self.store.db(True) as first:
                first.execute("UPDATE members SET title='First' WHERE id=?",(self.uid,))
                with second.db(True) as other:
                    other.execute("UPDATE members SET title='Second' WHERE id=?",(self.uid,))
        self.assertEqual(getattr(err.exception,"status_code",None),503)
        with self.store.db() as db:
            self.assertEqual(db.execute("SELECT title FROM members WHERE id=?",(self.uid,)).fetchone()[0],"Second")
