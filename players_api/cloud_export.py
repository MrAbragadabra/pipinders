"""Export a consistent YDB revision to a new offline SQLite backup, never overwrite."""
import argparse
import os
import sqlite3
import tempfile
from pathlib import Path
import ydb.iam
from .ydb_store import YdbRecords, materialize, template
from .media import Local

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    args=p.parse_args()
    target=args.output.resolve()
    if target.exists(): p.error("Output exists; choose a new path")
    keyfile=os.getenv("YDB_SERVICE_ACCOUNT_KEY_FILE_CREDENTIALS")
    credentials=ydb.iam.ServiceAccountCredentials.from_file(keyfile) if keyfile else None
    backend=YdbRecords(credentials=credentials)
    revision,rows=backend.snapshot()
    if not revision: raise RuntimeError("YDB is not initialized")
    fd=os.open(target,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    os.close(fd)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            db=materialize(template(Local(Path(tmp))),rows)
            try:
                with sqlite3.connect(target) as copy:
                    db.backup(copy)
                    if copy.execute("PRAGMA integrity_check").fetchone()[0]!="ok":
                        raise RuntimeError("Backup integrity failed")
            finally:
                db.close()
    except Exception:
        target.unlink(missing_ok=True)
        raise
    print("Exported consistent revision",revision,"to",target,"; media must be backed up separately")

if __name__=="__main__": main()
