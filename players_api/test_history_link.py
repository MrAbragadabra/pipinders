import copy
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient

from . import service
from .history_link import ROOT, archive_owner, load_history, run
from .media import Local
from .test_serverless import FakeYdb
from .ydb_store import Conflict, YdbDirectory, initialize, template


class HistoryLinkTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.storage = Local(self.root / "media")
        self.schema = template(self.storage)
        self.backend = FakeYdb()
        initialize(self.backend, self.storage)
        self.store = YdbDirectory(self.backend, self.storage)
        with self.store.db(True) as db:
            db.execute("UPDATE settings SET social=1,uploads=1")
        self.history = load_history(ROOT / "site/assets/history")
        self.uid, self.other = str(uuid4()), str(uuid4())
        self.store.publish([
            service.Player(id=self.uid, name="MrAbragadabra", stats=self.stats(),
                           achievements=[service.Award(id="minecraft:story/mine_stone", title="Stone Age")]),
            service.Player(id=self.other, name="RenamedPlayer", stats=self.stats()),
        ])
        self.mapping = run(self.backend, self.schema, self.history)
        for entries in self.mapping["seasons"].values():
            for e in entries:
                e["account"] = self.uid if e["nickname"] == "MrAbragadabra" else None

    @staticmethod
    def stats():
        return dict(ticks=80, walkCm=100, jumps=3, deaths=1, mobs=4, kills=2)

    def plan(self, mapping=None):
        return run(self.backend, self.schema, self.history, mapping or self.mapping)

    def apply(self, mapping=None, name="backup.db"):
        plan = self.plan(mapping)
        return run(self.backend, self.schema, self.history, mapping or self.mapping, apply=True,
                   expected=plan["plan_sha256"], backup=self.root / name)

    def test_real_archives_and_profile_contract(self):
        before = self.backend.snapshot()
        plan = self.plan()
        self.assertEqual(self.backend.snapshot(), before)
        self.assertEqual([(s["players"], s["completions"]) for s in plan["seasons"].values()],
                         [(9, 2598), (15, 3313)])
        self.assertTrue(self.apply()["applied"])
        revision, after = self.backend.snapshot()
        for key, value in before[1].items():
            if not key.startswith("award_revision:"):
                self.assertEqual(after[key], value, key)
        with sqlite3.connect(self.root / "backup.db") as db:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(db.execute("SELECT id FROM seasons").fetchall(), [(3,)])
        self.assertEqual((self.root / "backup.db").stat().st_mode & 0o777, 0o600)
        client = TestClient(service.create(self.store, "https://pipinders.ru", "token-" * 12))
        self.assertEqual(client.get("/v1/seasons").json()["active"], 3)
        self.assertEqual({s["id"] for s in client.get("/v1/seasons").json()["seasons"]}, {1, 2, 3})
        self.assertEqual(len(client.get("/v1/players").json()["players"]), 2)
        for season, data in self.history.items():
            profile = client.get(f"/v1/players/{self.uid}?season={season}").json()
            legacy = next(p for p in data["players"] if p["nickname"] == "MrAbragadabra")
            self.assertTrue(profile["participated"])
            self.assertEqual(profile["stats"], legacy["stats"])
            self.assertEqual({a["id"] for a in profile["achievements"]}, set(legacy["earned"]))
            self.assertEqual(profile["participants"], len(data["players"]))
            for award in profile["achievements"]:
                self.assertEqual(award["holders"], sum(award["id"] in p["earned"] for p in data["players"]))
            for a in profile["catalog"]:
                self.assertFalse(data["catalog"][a["id"]]["hidden"])
            ranked = client.get(f"/v1/ranking?metric=awards&season={season}").json()
            self.assertEqual([p["id"] for p in ranked], [self.uid])
        current = client.get(f"/v1/players/{self.uid}?season=3").json()
        self.assertEqual(current["stats"], self.stats())
        self.assertEqual(len(current["achievements"]), 1)
        self.assertEqual(client.get(f"/v1/players/{self.other}?season=1").json()["participated"], False)
        self.assertFalse(self.apply(name="unused.db")["applied"])
        self.assertEqual(self.backend.snapshot(), (revision, after))
        self.assertFalse((self.root / "unused.db").exists())

    def test_compact_sync_preserves_history_and_media(self):
        with self.store.db(True) as db:
            db.execute("INSERT INTO media_limits VALUES(1,12)")
            db.execute("INSERT INTO videos VALUES(?,?,1)", (self.uid, "abcdefghijk"))
        self.apply()
        compact = YdbDirectory(self.backend, self.storage)
        self.assertTrue(compact.partial)
        compact.publish([service.Player(id=self.uid, name="MrAbragadabra", stats=self.stats())])
        with compact.db() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM achievement_catalog WHERE season IN (1,2)").fetchone()[0], 2253)
            self.assertEqual(db.execute("SELECT file_mib FROM media_limits").fetchone()[0], 12)
            self.assertEqual(db.execute("SELECT owner FROM videos").fetchone()[0], self.uid)
        self.assertEqual(self.plan()["upserts"], 0)

    def test_mapping_must_be_explicit_and_existing(self):
        review = run(self.backend, self.schema, self.history)
        candidate = next(e for e in review["seasons"]["1"] if e["nickname"] == "MrAbragadabra")
        self.assertEqual(candidate["account"], "REVIEW")
        self.assertEqual(candidate["candidates"][0]["uuid"], self.uid)
        with self.assertRaises(ValueError):
            self.plan(review)
        incorrect = copy.deepcopy(self.mapping)
        incorrect["seasons"]["1"][0]["account"] = str(uuid4())
        with self.assertRaises(ValueError):
            self.plan(incorrect)
        duplicate = copy.deepcopy(self.mapping)
        other = next(e for e in duplicate["seasons"]["1"] if e["nickname"] != "MrAbragadabra")
        other["account"] = self.uid
        with self.assertRaises(ValueError):
            self.plan(duplicate)

    def test_later_link_preserves_all_participants(self):
        self.apply()
        updated = copy.deepcopy(self.mapping)
        e = next(e for e in updated["seasons"]["1"] if e["nickname"] == "MIKKUT")
        e["account"] = self.other  # manually confirmed renamed account
        self.assertEqual(self.plan(updated)["archive_promotions"], 1)
        self.apply(updated, "later.db")
        with self.store.db() as db:
            self.assertIsNone(db.execute("SELECT 1 FROM player_seasons WHERE season=1 AND owner=?",
                                         (archive_owner(1, "MIKKUT"),)).fetchone())
            self.assertEqual(db.execute("SELECT count(*) FROM player_seasons WHERE season=1").fetchone()[0], 9)
        with self.assertRaises(ValueError):
            self.plan(self.mapping)  # cannot silently unlink or remap an existing account

    def test_conflict_and_approval_fail_closed(self):
        before = self.backend.snapshot()
        with self.assertRaises(ValueError):
            run(self.backend, self.schema, self.history, self.mapping, apply=True, expected="wrong",
                backup=self.root / "bad.db")
        self.assertFalse((self.root / "bad.db").exists())
        self.assertEqual(self.backend.snapshot(), before)
        plan = self.plan()
        original_commit = self.backend.commit
        def conflict(*_, **kwargs):
            raise Conflict()
        self.backend.commit = conflict
        try:
            with self.assertRaises(RuntimeError):
                run(self.backend, self.schema, self.history, self.mapping, apply=True,
                    expected=plan["plan_sha256"], backup=self.root / "conflict.db")
        finally:
            self.backend.commit = original_commit
        self.assertEqual(self.backend.snapshot(), before)
        self.assertTrue((self.root / "conflict.db").exists())

    def test_hidden_award_not_in_unearned_catalog(self):
        # The published archives currently have no hidden entries; exercise
        # the policy with a deliberately hidden award earned by a participant.
        history = copy.deepcopy(self.history)
        first = next(p for p in history[1]["players"] if p["nickname"] == "MrAbragadabra")
        award = first["earned"][0]
        history[1]["catalog"][award]["hidden"] = True
        plan = run(self.backend, self.schema, history, self.mapping)
        run(self.backend, self.schema, history, self.mapping, apply=True,
            expected=plan["plan_sha256"], backup=self.root / "hidden.db")
        client = TestClient(service.create(self.store, "https://pipinders.ru", "token-" * 12))
        earned = client.get(f"/v1/players/{self.uid}?season=1").json()
        unearned = client.get(f"/v1/players/{self.other}?season=1").json()
        self.assertIn(award, [a["id"] for a in earned["achievements"]])
        self.assertNotIn(award, [a["id"] for a in unearned["catalog"]])

    def test_approval_is_target_bound(self):
        plan = run(self.backend, self.schema, self.history, self.mapping, target="staging")
        before = self.backend.snapshot()
        with self.assertRaises(ValueError):
            run(self.backend, self.schema, self.history, self.mapping, apply=True,
                expected=plan["plan_sha256"], backup=self.root / "wrong-target.db", target="production")
        self.assertEqual(self.backend.snapshot(), before)
        self.assertFalse((self.root / "wrong-target.db").exists())

    def test_conflicting_existing_history_no_overwrite(self):
        with self.store.db(True) as db:
            db.execute("INSERT INTO seasons VALUES(1,123,456)")
        before = self.backend.snapshot()
        with self.assertRaises(ValueError):
            self.plan()
        self.assertEqual(self.backend.snapshot(), before)


if __name__ == "__main__":
    unittest.main()
