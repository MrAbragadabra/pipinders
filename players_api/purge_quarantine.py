"""One-off cleanup of legacy quarantined photos in YDB and Object Storage.

Run python -m players_api.purge_quarantine to preview. Review the target and
repeat with --confirm TOKEN. Uses the same environment as the cloud API,
optionally YDB_SERVICE_ACCOUNT_KEY_FILE_CREDENTIALS as in cloud_init.
Only current objects are deleted. Historical versions and backups are separate.
"""
import argparse
import hashlib
import json
import os
from uuid import UUID

from .media import S3
from .ydb_store import YdbDirectory, YdbRecords


def candidates(db):
    return [tuple(row) for row in db.execute("""
        SELECT id,owner,quarantined_at,stored_bytes FROM photos
        WHERE state='quarantined' ORDER BY id
    """)]


def preview(store, target):
    with store.db() as db:
        rows = candidates(db)
    for key, *_ in rows:
        if str(UUID(key)) != key:
            raise ValueError("Invalid photo ID")
    token = hashlib.sha256(json.dumps([target, rows]).encode()).hexdigest()[:16]
    return rows, token


def purge(store, target, confirm):
    rows, token = preview(store, target)
    if not confirm or confirm != token:
        raise ValueError("Список или окружение изменились. Повтори просмотр.")
    if not rows:
        return []
    with store.db(True) as db:
        if candidates(db) != rows:
            raise ValueError("Карантин изменился. Повтори просмотр.")
        db.execute("""UPDATE members SET cover=NULL WHERE cover IN
                      (SELECT id FROM photos WHERE state='quarantined')""")
        db.execute("UPDATE photos SET state='deleting' WHERE state='quarantined'")
    # Commit the deletion intent first. Existing cleanup retries storage failures.
    for key, *_ in rows:
        store.remove_objects(key)
    with store.db() as db:
        remaining = {r[0] for r in db.execute("SELECT id FROM photos WHERE state='deleting'")}
    return [key for key, *_ in rows if key in remaining]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--confirm", metavar="TOKEN")
    args = parser.parse_args()
    import ydb.iam
    keyfile = os.getenv("YDB_SERVICE_ACCOUNT_KEY_FILE_CREDENTIALS")
    credentials = ydb.iam.ServiceAccountCredentials.from_file(keyfile) if keyfile else None
    target = [os.environ["YDB_ENDPOINT"], os.environ["YDB_DATABASE"],
              os.environ["S3_ENDPOINT"], os.environ["S3_BUCKET"]]
    store = YdbDirectory(YdbRecords(credentials=credentials), S3(target[-1]),
                         season=int(os.getenv("PROFILE_SEASON", "3")))
    store.direct_uploads = True
    print("YDB / S3:", *target)
    rows, token = preview(store, target)
    print("Снимков в карантине:", len(rows))
    for key, owner, _, size in rows:
        print(key, owner, size if size is not None else "?", "байт")
    if not rows:
        return
    if not args.confirm:
        print("Для удаления навсегда выполни python -m players_api.purge_quarantine --confirm", token)
        return
    pending = purge(store, target, args.confirm)
    if pending:
        raise SystemExit("Ожидают повторной очистки API: " + ", ".join(pending))
    print("Удалено снимков:", len(rows))


if __name__ == "__main__":
    main()
