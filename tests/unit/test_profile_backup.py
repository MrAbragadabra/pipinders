import sqlite3
from unittest.mock import Mock
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4
from players_api.cloud_media import capture, verify, restore


class BackupTest(unittest.TestCase):
    def test_backup_covers_quarantine_and_detects_changes(self):
        class Storage:
            def get(self, key):
                return key.encode()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            key = str(uuid4())
            with sqlite3.connect(root/"players.db") as db:
                db.execute("CREATE TABLE photos(id TEXT, state TEXT)")
                db.executemany("INSERT INTO photos VALUES(?,?)",
                               [(key,"quarantined"),(str(uuid4()),"ready")])
            db.close()
            capture(root, Storage())
            verify(root)
            self.assertEqual(len(list((root/"media").iterdir())),4)
            target = Mock()
            target.bucket = "pipinders-restore-test"
            target.client.list_objects_v2.return_value = {}
            target.args.side_effect = lambda name: {"Key":name}
            objects = {}
            def put(Key, Body, **kwargs):
                self.assertEqual(kwargs["IfNoneMatch"], "*")
                objects[Key] = Body
            target.client.put_object.side_effect = put
            target.get.side_effect = objects.__getitem__
            restore(root, target)
            self.assertEqual(len(objects), 4)
            self.assertEqual(objects[key], key.encode())
            target.client.list_objects_v2.return_value = {"Contents":[{}]}
            with self.assertRaises(ValueError):
                restore(root, target)
            (root/"media"/(key+"-thumb")).write_bytes(b"bad")
            with self.assertRaises(ValueError):
                verify(root)
