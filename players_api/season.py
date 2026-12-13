"""Offline season transition. Stop API and Paper bridge before running. No automatic transition."""
import argparse
import sqlite3
import time
from pathlib import Path


def transition(database: Path, new: int, backup: Path, *, confirm=False):
    if not confirm:
        raise ValueError("Explicit --confirm is required")
    if not 1 <= new <= 999:
        raise ValueError("Season must be 1..999")
    database = database.resolve(strict=True)
    backup = backup.resolve()
    if backup.exists() or backup == database:
        raise ValueError("Choose a new backup path")
    backup.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(database, timeout=8)
    try:
        # The API must be stopped before invoking this command. Create a coherent SQLite backup.
        current = db.execute("SELECT active_season FROM settings WHERE id=1").fetchone()[0]
        if new <= current:
            raise ValueError("Choose a season greater than the active season")
        if db.execute("SELECT 1 FROM seasons WHERE id=?", (new,)).fetchone():
            raise ValueError("Season already exists")
        if db.execute("SELECT social FROM settings WHERE id=1").fetchone()[0]:
            raise ValueError("Close the social section before stopping the API")
        with sqlite3.connect(backup) as copy:
            db.backup(copy)
            if copy.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise RuntimeError("Backup integrity check failed")
        backup.chmod(0o600)
        with db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT active_season,social FROM settings WHERE id=1").fetchone() != (current,0):
                raise RuntimeError("Database changed during transition")
            now = int(time.time())
            db.execute("UPDATE seasons SET ended_at=? WHERE id=?", (now, current))
            db.execute("INSERT INTO seasons VALUES(?,?,NULL)", (new, now))
            db.execute("UPDATE settings SET active_season=?,social=0,uploads=0 WHERE id=1", (new,))
            db.execute("DELETE FROM heartbeat")
            db.execute("UPDATE players SET dimension=NULL")
            db.execute("DELETE FROM codes")
            db.execute("UPDATE award_revision SET value=value+1")
    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--new-season", type=int, required=True)
    parser.add_argument("--backup", type=Path, required=True)
    parser.add_argument("--confirm", action="store_true")
    args = parser.parse_args()
    transition(args.db, args.new_season, args.backup, confirm=args.confirm)
    print("Season prepared and social system closed. Configure PROFILE_SEASON and Paper before restarting.")
