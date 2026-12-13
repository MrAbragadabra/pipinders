"""Additive, transactional SQLite migrations. Never delete existing data here."""
VERSION = 1

def migrate(db):
    version = db.execute("PRAGMA user_version").fetchone()[0]
    if version > VERSION:
        raise RuntimeError("Database schema is newer than this API")
    if version < 1:
        db.execute("ALTER TABLE members ADD COLUMN quota_bytes INTEGER")
        db.execute("ALTER TABLE settings ADD COLUMN default_quota_bytes INTEGER NOT NULL DEFAULT 104857600")
        db.execute("ALTER TABLE photos ADD COLUMN stored_bytes INTEGER")
        db.execute("ALTER TABLE photos ADD COLUMN quarantined_at INTEGER")
        db.execute("PRAGMA user_version=1")
