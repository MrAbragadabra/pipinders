"""Exercise the actual SDK against an isolated local YDB instance only."""
import os
import tempfile
import time
from pathlib import Path
import ydb
from .ydb_store import YdbRecords, YdbDirectory, initialize, template
from .history_link import ROOT, load_history, run
from .media import Local
from .service import Award, Player

def main():
    if os.environ.get("YDB_ENDPOINT")!="grpc://localhost:2136" or os.environ.get("YDB_DATABASE")!="/local":
        raise RuntimeError("Local disposable database only")
    backend=YdbRecords(credentials=ydb.AnonymousCredentials(),wait=90)
    # Discovery may succeed seconds before the local storage pools exist.
    for attempt in range(45):
        try:
            backend.schema()
            break
        except ydb.issues.BadRequest as exc:
            if "storage pools" not in str(exc) or attempt==44: raise
            time.sleep(2)
    with tempfile.TemporaryDirectory() as temp:
        storage=Local(Path(temp))
        initialize(backend,storage)
        a=YdbDirectory(backend,storage)
        with a.db(True) as db:
            db.execute("UPDATE settings SET social=1,uploads=1")
        player=Player(id="c68c6ff8-983c-4107-8cb9-b2e44313ca91",name="CloudTest",
                     stats=dict(ticks=42,walkCm=0,jumps=0,deaths=0,mobs=0,kills=0))
        a.publish([player], catalog=[Award(id="test:key", title="Test")])
        compact = YdbDirectory(backend, storage)
        assert compact.partial and not any(k.startswith("achievement_catalog:") for k in compact.rows)
        compact.publish([player])
        assert any(k.startswith("achievement_catalog:") for k in backend.snapshot()[1])
        with compact.db() as db:
            assert db.execute("SELECT title FROM achievement_catalog").fetchone()[0] == "Test"
        code=a.issue(player)["code"]
        b=YdbDirectory(YdbRecords(credentials=ydb.AnonymousCredentials()),storage)
        token,uid=b.redeem("127.0.0.1",code)
        assert a.viewer(token)==uid
        with b.db(True) as db:
            db.execute("DELETE FROM sessions WHERE owner=?",(uid,))
        assert a.viewer(token) is None
        print("PASS real YDB SDK: initialization, records, persistence, transaction deletion, cross-instance session revocation")
        history = load_history(ROOT / "site/assets/history")
        schema = template(storage)
        mapping = run(backend, schema, history)
        for entries in mapping["seasons"].values():
            for entry in entries:
                entry["account"] = uid if entry["nickname"] == "MrAbragadabra" else None
        plan = run(backend, schema, history, mapping)
        result = run(backend, schema, history, mapping, apply=True, expected=plan["plan_sha256"],
                     backup=Path(temp) / "before-history.db")
        assert result["applied"]
        fresh = YdbDirectory(backend, storage)
        assert fresh.partial
        fresh.publish([player])
        with a.db() as db:
            assert db.execute("SELECT active_season FROM settings").fetchone()[0] == 3
            assert db.execute("SELECT count(*) FROM players").fetchone()[0] == 1
            assert db.execute("SELECT count(*) FROM player_seasons WHERE season=1").fetchone()[0] == 9
            assert db.execute("SELECT count(*) FROM player_seasons WHERE season=2").fetchone()[0] == 15
            assert a.rarity.totals(db,1)[0] == 9
            assert a.rarity.totals(db,2)[0] == 15
        again = run(backend, schema, history, mapping)
        assert not again["upserts"] and not again["deletes"]
        print("PASS real YDB SDK: full history import, historical rarity, idempotence; current season unchanged")

if __name__=="__main__": main()

