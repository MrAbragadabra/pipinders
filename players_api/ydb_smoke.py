"""Exercise the actual SDK against an isolated local YDB instance only."""
import os
import tempfile
import time
from pathlib import Path
import ydb
from .ydb_store import YdbRecords, YdbDirectory, initialize
from .media import Local
from .service import Player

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
        code=a.issue(player)["code"]
        b=YdbDirectory(YdbRecords(credentials=ydb.AnonymousCredentials()),storage)
        token,uid=b.redeem("127.0.0.1",code)
        assert a.viewer(token)==uid
        with b.db(True) as db:
            db.execute("DELETE FROM sessions WHERE owner=?",(uid,))
        assert a.viewer(token) is None
        print("PASS real YDB SDK: initialization, records, persistence, transaction deletion, cross-instance session revocation")

if __name__=="__main__": main()
