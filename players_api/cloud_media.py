"""Offline companion for cloud_export. Use only during a write freeze."""
import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
from uuid import UUID


def checksum(data):
    return hashlib.sha256(data).hexdigest()


def keys(dbfile):
    with closing(sqlite3.connect(dbfile.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("Database integrity failed")
        for key, state in db.execute("SELECT id,state FROM photos ORDER BY id"):
            if str(UUID(key)) != key or state not in ("ready", "quarantined"):
                raise ValueError("Finish pending operations and repeat the export")
            yield key
            yield key+"-thumb"


def capture(root, storage):
    dbfile = root/"players.db"
    manifest = {"players.db": checksum(dbfile.read_bytes())}
    media = root/"media"
    media.mkdir(mode=0o700)
    for key in keys(dbfile):
        data = storage.get(key)
        if not data:
            raise ValueError("Empty object")
        (media/key).write_bytes(data)
        manifest["media/"+key] = checksum(data)
    with (root/"manifest.json").open("x", encoding="utf8") as out:
        json.dump(manifest, out, sort_keys=True)


def verify(root):
    dbfile = root/"players.db"
    expected = json.loads((root/"manifest.json").read_text(encoding="utf8"))
    actual = {"players.db": checksum(dbfile.read_bytes())}
    for key in keys(dbfile):
        actual["media/"+key] = checksum((root/"media"/key).read_bytes())
    if actual != expected:
        raise ValueError("Snapshot mismatch")


def restore(root, target):
    verify(root)
    if target.client.list_objects_v2(Bucket=target.bucket,MaxKeys=1).get("Contents"):
        raise ValueError("Target must be empty")
    for key in keys(root/"players.db"):
        data = (root/"media"/key).read_bytes()
        target.client.put_object(**target.args(key), Body=data, ContentType="image/webp",
                                 CacheControl="no-store", IfNoneMatch="*")
        if target.get(key) != data:
            raise ValueError("Restored object mismatch")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["capture","verify","restore-test"])
    parser.add_argument("directory", type=Path)
    parser.add_argument("--target")
    args = parser.parse_args()
    root = args.directory
    if args.mode == "verify":
        verify(root)
        return
    from .media import S3
    source = os.environ["S3_BUCKET"]
    if args.mode == "capture":
        capture(root, S3(source))
        verify(root)
        return
    verify(root)
    if not args.target or args.target == source or not args.target.startswith("pipinders-restore-"):
        parser.error("Use a separate, empty pipinders-restore-* bucket")
    target = S3(args.target)
    restore(root, target)


if __name__ == "__main__":
    main()
