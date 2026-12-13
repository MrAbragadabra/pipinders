"""Additive, transactional SQLite migrations. Never delete existing data here."""
VERSION = 3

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

    if version < 2:
        db.execute("ALTER TABLE settings ADD COLUMN active_season INTEGER NOT NULL DEFAULT 3")
        db.execute("""CREATE TABLE seasons(
            id INTEGER PRIMARY KEY CHECK(id>0), started_at INTEGER NOT NULL, ended_at INTEGER)""")
        db.execute("INSERT INTO seasons VALUES(3,0,NULL)")
        db.execute("""CREATE TABLE player_seasons(
            season INTEGER NOT NULL, owner TEXT NOT NULL, stats TEXT NOT NULL, awards TEXT,
            updated_at INTEGER NOT NULL, PRIMARY KEY(season,owner))""")
        db.execute("""INSERT INTO player_seasons
            SELECT 3,id,stats,awards,0 FROM players""")
        db.execute("""CREATE TABLE season_categories(
            season INTEGER NOT NULL, root TEXT NOT NULL, title TEXT NOT NULL,
            total INTEGER NOT NULL, PRIMARY KEY(season,root))""")
        db.execute("""INSERT INTO season_categories
            SELECT 3,root,title,total FROM categories""")
        db.execute("""CREATE TRIGGER seasonal_award_insert AFTER INSERT ON player_seasons
            BEGIN UPDATE award_revision SET value=value+1; END""")
        db.execute("""CREATE TRIGGER seasonal_award_update AFTER UPDATE OF awards ON player_seasons
            WHEN NEW.awards IS NOT OLD.awards
            BEGIN UPDATE award_revision SET value=value+1; END""")
        db.execute("PRAGMA user_version=2")

    if version < 3:
        db.execute("""CREATE TABLE achievement_catalog(
            season INTEGER NOT NULL, id TEXT NOT NULL, title TEXT NOT NULL, root TEXT NOT NULL,
            PRIMARY KEY(season,id))""")
        db.execute("PRAGMA user_version=3")
