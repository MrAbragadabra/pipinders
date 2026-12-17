"""Offline contract tests. Real YDB and Object Storage still require cloud acceptance."""
import io
import base64
import json
from unittest.mock import patch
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
    def snapshot(self):
        with self.lock: return self.rev,dict(self.rows)
    def commit(self,expected,upserts,deletes):
        with self.lock:
            if expected!=self.rev: raise Conflict()
            self.rows.update(upserts)
            for k in deletes: self.rows.pop(k,None)
            self.rev=uuid4().hex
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
    def delete_staging(self,key):
        self.staging.pop(key,None)
    def download_url(self,key):
        return "https://storage.yandexcloud.net/test/profiles/"+key+"?signed=test"

class CloudContract(unittest.TestCase):
    def test_cleanup_guard(self):
        with patch.dict("os.environ", {"PROFILE_CLEANUP_TOKEN":"c"*48}):
            self.assertEqual(self.client.post("/internal/cleanup",json={}).status_code,403)
            self.assertEqual(self.client.post("/internal/cleanup",json={},headers={"Authorization":"Bearer "+"c"*48}).status_code,200)

    def test_capacity(self):
        with patch.dict("os.environ", {"PROFILE_STORAGE_BYTES":"1"}):
            self.assertEqual(self.client.post("/v1/upload/start",json={"size":2}).status_code,507)

    def test_login_budget(self):
        for i in range(10):
            res=self.client.post("/v1/login",json={"code":"INVALID222"},headers={"X-Forwarded-For":f"192.0.2.{i}"})
        self.assertEqual(res.status_code,429)

    def test_cleanup_auth(self):
        with self.store.db(True) as db:
            db.execute("UPDATE sessions SET expires=0")
            db.execute("UPDATE attempts SET start=0")
            db.execute("INSERT INTO codes VALUES('expired',?,0)",(self.uid,))
        self.store.cleanup()
        self.store.cleanup()
        with self.store.db() as db:
            for table in ("sessions","codes","attempts"):
                self.assertEqual(db.execute("SELECT count(*) FROM "+table).fetchone()[0],0)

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
        self.assertEqual(self.client.post("/v1/upload/start",json={"size":17*1024**2}).status_code,422)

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
