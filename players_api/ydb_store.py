"""Bounded transactional YDB persistence for the existing Profiles SQL domain.

YDB stores individual records, not a SQLite file. SQLite is an ephemeral in-memory
query projection, never authoritative. Every read checks the durable revision;
every write commits its delta with serializable revision validation. This is a
compatibility stage, not a native YQL rewrite; measure RU before public activation.
"""
import json
import os
import re
import sqlite3
import tempfile
from contextlib import contextmanager
from pathlib import Path
from threading import RLock
from uuid import uuid4

from fastapi import HTTPException
from .service import Directory
from . import social

TABLES = {
    "media_limits": ("id",), "videos": ("owner", "video_id"),
    "players": ("id",), "heartbeat": ("id",), "codes": ("hash",),
    "sessions": ("hash",), "photos": ("id",), "attempts": ("ip",),
    "award_revision": (), "settings": ("id",), "members": ("id",),
    "categories": ("root",), "moderation": ("seq",), "seasons": ("id",),
    "player_seasons": ("season", "owner"), "season_categories": ("season", "root"),
    "achievement_catalog": ("season", "id"),
}
MAX_ROWS = 20000
MAX_BYTES = 16 * 1024**2
REVISION = "__revision__"


def catalog_size(rows):
    sizes = [len(k.encode()) + len(v.encode()) for k, v in rows.items()
             if k.startswith("achievement_catalog:")]
    return len(sizes), sum(sizes)


def catalog_budget(revision):
    # Older writers use plain UUIDs. Fall back to a complete snapshot after rollback.
    match = re.fullmatch(r"[0-9a-f]{32}:c1:([0-9]{1,5}):([0-9]{1,8})", revision or "")
    return tuple(map(int, match.groups())) if match else None


def records(db, omitted=(0, 0)):
    result = {}
    for table, keys in TABLES.items():
        for row in db.execute(f"SELECT * FROM {table}"):
            item = dict(row)
            key = table + ":" + json.dumps([item[k] for k in keys], separators=(",", ":"))
            result[key] = json.dumps(item, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    if len(result) + omitted[0] > MAX_ROWS or omitted[1] + sum(len(k.encode()) + len(v.encode()) for k,v in result.items()) > MAX_BYTES:
        raise HTTPException(503, "Достигнут предел экспериментального хранилища.")
    return result


def materialize(template, rows):
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.deserialize(template)
    # Triggers must not recompute the durable revision during reconstruction.
    triggers = [(r[0],r[1]) for r in db.execute("SELECT name,sql FROM sqlite_master WHERE type='trigger'")]
    with db:
        for name,_ in triggers:
            db.execute(f'DROP TRIGGER "{name}"')
        for table in TABLES:
            db.execute(f"DELETE FROM {table}")
        for key,payload in rows.items():
            table = key.split(":",1)[0]
            if table not in TABLES:
                raise RuntimeError("Unknown YDB record type")
            item = json.loads(payload)
            columns = {r[1] for r in db.execute(f"PRAGMA table_info({table})")}
            if set(item) != columns:
                raise RuntimeError("YDB schema mismatch")
            fields = sorted(item)
            db.execute(f"INSERT INTO {table} ({','.join(fields)}) VALUES ({','.join('?' for _ in fields)})",
                       [item[k] for k in fields])
        for _,sql in triggers:
            db.execute(sql)
    return db


def template(storage, season=3):
    with tempfile.TemporaryDirectory() as tmp:
        base = Directory(Path(tmp)/"schema.db", storage, start_closed=True, season=season)
        with base.db() as db:
            db.execute('PRAGMA journal_mode=DELETE')
            return db.serialize()


class Conflict(Exception):
    pass


class YdbRecords:
    def __init__(self, *, credentials=None, wait=10):
        import ydb
        import ydb.iam
        self.driver = ydb.Driver(endpoint=os.environ["YDB_ENDPOINT"], database=os.environ["YDB_DATABASE"],
                                 credentials=credentials if credentials is not None else ydb.iam.MetadataUrlCredentials())
        self.driver.wait(fail_fast=True, timeout=wait)
        self.pool = ydb.QuerySessionPool(self.driver, size=4)

    def schema(self):
        self.pool.execute_with_retries("""CREATE TABLE IF NOT EXISTS profiles_records (
            id Utf8 NOT NULL, payload Utf8 NOT NULL, PRIMARY KEY (id));""")

    def revision(self):
        result = self.pool.execute_with_retries(
            "SELECT payload FROM profiles_records WHERE id = '__revision__';")
        return result[0].rows[0].payload if result[0].rows else None

    def snapshot(self, *, skip_catalog=False):
        # Two disjoint primary-key ranges in the same transaction as the revision.
        query = "SELECT id,payload FROM profiles_records"
        if skip_catalog:
            query += " WHERE id < 'achievement_catalog:' OR id >= 'achievement_catalog;'"
        result = self.pool.execute_with_retries(query + ";")
        rows = {r.id:r.payload for result_set in result for r in result_set.rows}
        return rows.pop(REVISION, None), rows

    def commit(self, expected, upserts, deletes, *, catalog=None):
        # One serializable YQL request. No separate transaction commit RPC.
        # The revision is changed last, so both mutations use the same guard.
        import ydb
        new = uuid4().hex
        if catalog is not None:
            new += f":c1:{catalog[0]}:{catalog[1]}"
        rows = [{"id":k,"payload":v} for k,v in (upserts | {REVISION:new}).items()]
        if sum(len(r["id"].encode())+len(r["payload"].encode()) for r in rows) > 4*1024**2:
            raise HTTPException(503,"Изменение превышает допустимый размер транзакции.")
        query = """
            DECLARE $expected AS Utf8;
            DECLARE $initial AS Bool;
            DECLARE $rows AS List<Struct<id:Utf8,payload:Utf8>>;
            {declare_keys}
            $old = SELECT payload FROM profiles_records WHERE id = '__revision__';
            $count = SELECT COUNT(*) FROM $old;
            $matched = SELECT COUNT(*) FROM $old WHERE payload = $expected;
            $ok = (($count = 0) AND $initial) OR (($matched = 1) AND NOT $initial);
            SELECT $ok AS matched;
            {delete_keys}
            UPSERT INTO profiles_records
                SELECT id,payload FROM AS_TABLE($rows) WHERE $ok;
            """
        params = {"$expected":ydb.TypedValue(expected or "", ydb.PrimitiveType.Utf8),
                  "$initial":expected is None,
                  "$rows":ydb.TypedValue(rows, ydb.ListType(ydb.StructType().add_member("id", ydb.PrimitiveType.Utf8).add_member("payload", ydb.PrimitiveType.Utf8))) }
        declare_keys = delete_keys = ""
        if deletes:
            declare_keys = "DECLARE $keys AS List<Struct<id:Utf8>>;"
            delete_keys = "DELETE FROM profiles_records ON SELECT id FROM AS_TABLE($keys) WHERE $ok;"
            key_type = ydb.StructType().add_member("id", ydb.PrimitiveType.Utf8)
            params["$keys"] = ydb.TypedValue([{"id": k} for k in deletes], ydb.ListType(key_type))
        result = self.pool.execute_with_retries(
            query.format(declare_keys=declare_keys, delete_keys=delete_keys), params)
        if not result[0].rows[0].matched:
            raise Conflict()
        # Verify the committed revision during integration; never silently accept
        # an empty/failed transaction. Concurrent later writes are valid.
        return new


class YdbDirectory(Directory):
    def __init__(self, backend, storage, *, season=3):
        self.backend = backend
        self.storage = storage
        self.season = season
        self.path = Path("/nonexistent/profiles-ydb-projection")
        from .service import translations
        self.labels = translations()
        self.rarity = social.Rarity()
        self.lock = RLock()
        self.schema_template = template(storage)
        self.revision = None
        self.rows = {}
        self.image = None
        self.partial = False
        with self.db(skip_catalog=True) as db:
            if db.execute("SELECT active_season FROM settings WHERE id=1").fetchone()[0] != season:
                raise RuntimeError("PROFILE_SEASON mismatch")

    @contextmanager
    def db(self, write=False, *, skip_catalog=False):
        with self.lock:
            revision = self.backend.revision() if self.image is not None else None
            if self.image is None or revision != self.revision or (self.partial and not skip_catalog):
                partial = skip_catalog
                revision, rows = self.backend.snapshot(skip_catalog=partial)
                if partial and catalog_budget(revision) is None:
                    revision, rows = self.backend.snapshot()
                    partial = False
                if revision is None:
                    raise RuntimeError("YDB not initialized; run explicit import first")
                db = materialize(self.schema_template, rows)
                self.image = db.serialize()
                db.close()
                self.revision, self.rows = revision, rows
                self.partial = partial
                # A failed transaction could have cached a locally generated award revision.
                self.rarity = social.Rarity()
            db = sqlite3.connect(":memory:")
            db.row_factory = sqlite3.Row
            db.deserialize(self.image)
            try:
                with db:
                    if write:
                        db.execute("BEGIN IMMEDIATE")
                    yield db
                if write:
                    omitted = catalog_budget(self.revision) if self.partial else (0, 0)
                    current = records(db, omitted)
                    if self.partial and any(k.startswith("achievement_catalog:") for k in current):
                        raise RuntimeError("Cannot change catalog in a partial snapshot")
                    changed = {k:v for k,v in current.items() if self.rows.get(k)!=v}
                    deleted = sorted(self.rows.keys()-current.keys())
                    if changed or deleted:
                        try:
                            catalog = omitted if self.partial else catalog_size(current)
                            self.revision = self.backend.commit(self.revision, changed, deleted, catalog=catalog)
                        except Conflict:
                            self.image = None
                            raise HTTPException(503, "Конфликт обновления. Повторите запрос.") from None
                        self.rows, self.image = current, db.serialize()
            finally:
                db.close()


def initialize(backend, storage, source=None):
    """Explicit, one-time copy. Source is opened read-only; sessions are revoked."""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)/"import.db"
        if source:
            original = sqlite3.connect(Path(source).resolve().as_uri()+"?mode=ro", uri=True)
            with sqlite3.connect(path) as copy:
                original.backup(copy)
            original.close()
        store = Directory(path, storage, start_closed=True)
        with store.db(True) as db:
            db.execute("UPDATE settings SET social=0,uploads=0")
            db.execute("DELETE FROM codes")
            db.execute("DELETE FROM sessions")
            db.execute("DELETE FROM heartbeat")
            db.execute("UPDATE players SET dimension=NULL")
            data = records(db)
        backend.schema()
        if backend.revision() is not None:
            raise RuntimeError("Refusing to overwrite an initialized database")
        return backend.commit(None, data, [], catalog=catalog_size(data))
