"""Isolated GitHub runner only. Two ephemeral local YDB instances, local media."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from io import BytesIO
import os
from pathlib import Path
import secrets
import sqlite3
import sys
import time

from fastapi.testclient import TestClient
from PIL import Image
import ydb

from players_api.cloud_media import capture, verify, keys
from players_api.media import Local
from players_api.service import create
from players_api.ydb_store import YdbDirectory, YdbRecords, initialize, materialize, template


def run():
    if (os.getenv("GITHUB_ACTIONS"), os.getenv("YDB_ENDPOINT"), os.getenv("YDB_DATABASE")) != (
            "true", "grpc://localhost:2136", "/local"):
        raise RuntimeError("Only disposable CI databases are allowed")
    root = Path(os.environ["RUNNER_TEMP"])/"profiles-rehearsal"
    source = sys.argv[1] == "capture"
    if source:
        root.mkdir(mode=0o700)
    backend = YdbRecords(credentials=ydb.AnonymousCredentials(), wait=90)
    for attempt in range(45):
        try:
            backend.schema()
            break
        except ydb.issues.BadRequest as exc:
            if "storage pools" not in str(exc) or attempt == 44:
                raise
            time.sleep(2)

    storage = Local(root/("original" if source else "restored"))
    dbfile = root/"players.db"
    if source:
        store = YdbDirectory(backend, storage)
        with store.db() as db:
            uid = db.execute("SELECT id FROM players WHERE name='CloudTest'").fetchone()[0]
        image = BytesIO()
        Image.new("RGB",(32,32),"green").save(image, "PNG")
        store.upload(uid, image.getvalue())
        app = create(store, "https://pipinders.ru", secrets.token_hex(32), cloud=True)
        with TestClient(app, base_url="https://api.pipinders.ru") as client:
            def read(i):
                start = time.perf_counter()
                response = client.get("/v1/players" if i%2 else "/healthz")
                response.raise_for_status()
                return 1000*(time.perf_counter()-start)
            with ThreadPoolExecutor(max_workers=4) as pool:
                timing = sorted(pool.map(read, range(100)))
            print(f"PASS local ASGI 100 requests 4 clients p50={timing[49]:.1f}ms p95={timing[94]:.1f}ms")
        _, rows = backend.snapshot()
        with closing(materialize(template(storage),rows)) as db, closing(sqlite3.connect(dbfile)) as out:
            db.backup(out)
        capture(root, storage)
        verify(root)
        print("PASS local consistent snapshot and media checksums")
    else:
        verify(root)
        names = list(keys(dbfile))
        assert len(names)==2
        for key in names:
            storage.put(key,(root/"media"/key).read_bytes())
            assert storage.get(key)==(root/"media"/key).read_bytes()
        initialize(backend,storage,dbfile)
        store = YdbDirectory(backend,storage)
        with store.db() as db:
            assert tuple(db.execute("SELECT social,uploads FROM settings").fetchone()) == (0,0)
            for table in ("sessions","codes","heartbeat"):
                assert not db.execute("SELECT 1 FROM "+table).fetchone()
            assert db.execute("SELECT count(*) FROM players WHERE name='CloudTest'").fetchone()[0]==1
            assert db.execute("SELECT count(*) FROM player_seasons").fetchone()[0]>=1
            assert db.execute("SELECT id FROM photos WHERE state='ready'").fetchone()[0]==names[0]
        print("PASS restore into second local YDB, season, media, closed flags, session reset")


if __name__ == "__main__":
    run()
