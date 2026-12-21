"""Profile customization, moderation and server-wide statistics."""
import json
import re
from urllib.parse import parse_qs, urlsplit
from threading import Lock
import time
from time import monotonic
from uuid import UUID

from fastapi import Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt

ADMINS = {
    "38ee3bf3-bcb3-42eb-93e2-5b9d9f706356",  # MrAbragadabra
    "932f9347-3fa2-4e48-8993-777dcd2c36f7",  # MIKKUT
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS award_revision(value INTEGER NOT NULL);
INSERT INTO award_revision SELECT 0 WHERE NOT EXISTS(SELECT 1 FROM award_revision);
CREATE TRIGGER IF NOT EXISTS first_awards AFTER INSERT ON players WHEN NEW.awards IS NOT NULL
BEGIN UPDATE award_revision SET value=value+1; END;
CREATE TRIGGER IF NOT EXISTS changed_awards AFTER UPDATE OF awards ON players
WHEN NEW.awards IS NOT OLD.awards BEGIN UPDATE award_revision SET value=value+1; END;
CREATE TABLE IF NOT EXISTS media_limits(id INTEGER PRIMARY KEY CHECK(id=1), file_mib INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS videos(
    owner TEXT NOT NULL, video_id TEXT NOT NULL, created REAL NOT NULL, PRIMARY KEY(owner,video_id));
CREATE TABLE IF NOT EXISTS settings(
    id INTEGER PRIMARY KEY CHECK(id=1), social INTEGER NOT NULL, uploads INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS members(
    id TEXT PRIMARY KEY, title TEXT NOT NULL DEFAULT '', cover TEXT,
    hidden INTEGER NOT NULL DEFAULT 0, blocked INTEGER NOT NULL DEFAULT 0,
    locked INTEGER NOT NULL DEFAULT 0);
INSERT OR IGNORE INTO members(id) SELECT id FROM players;
CREATE TRIGGER IF NOT EXISTS changed_visibility AFTER UPDATE OF hidden ON members
WHEN NEW.hidden!=OLD.hidden BEGIN UPDATE award_revision SET value=value+1; END;
CREATE TABLE IF NOT EXISTS categories(root TEXT PRIMARY KEY, title TEXT, total INTEGER);
CREATE TABLE IF NOT EXISTS moderation(
    seq INTEGER PRIMARY KEY, at INTEGER, actor TEXT, subject TEXT, action TEXT);
CREATE INDEX IF NOT EXISTS recent ON photos(state, created DESC);
"""


class ProfileEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(default="", max_length=32, pattern=r"^[\p{L}\p{N} .,!?'’«»_—-]*$")
    cover: UUID | None = None


class Moderation(ProfileEdit):
    hidden: StrictBool = False
    blocked: StrictBool = False
    locked: StrictBool = False
    quota_bytes: StrictInt | None = Field(default=None, ge=0, le=10737418240)


class Switches(BaseModel):
    model_config = ConfigDict(extra="forbid")
    social: StrictBool = True
    uploads: StrictBool = True
    file_mib: StrictInt = Field(default=10, ge=1, le=100)
    default_quota_bytes: StrictInt = Field(default=104857600, ge=0, le=10737418240)


class Video(BaseModel):
    url: str = Field(max_length=2048)


def youtube_id(url):
    try:
        parts = urlsplit(url.strip())
        host = parts.netloc.lower()
        path = parts.path.strip("/").split("/")
        if parts.scheme in ("https", "http"):
            if host in ("youtu.be", "www.youtu.be") and len(path) == 1:
                key = path[0]
            elif host in ("youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"):
                if path == ["watch"]:
                    key = parse_qs(parts.query).get("v", [""])[0]
                elif len(path) == 2 and path[0] in ("shorts", "live", "embed"):
                    key = path[1]
                else:
                    key = ""
            else:
                key = ""
            if re.fullmatch(r"[a-zA-Z0-9_-]{11}", key):
                return key
    except ValueError:
        pass
    raise HTTPException(422, "Вставь ссылку на видео YouTube.")


def file_mib(db):
    row = db.execute("SELECT file_mib FROM media_limits WHERE id=1").fetchone()
    return row[0] if row else 10


def check_size(db, size):
    limit = file_mib(db)
    if size > limit * 1024**2:
        raise HTTPException(413, f"Максимальный размер снимка — {limit} МиБ.")
    return limit * 1024**2


def settings(db):
    row = db.execute("SELECT social,uploads,default_quota_bytes FROM settings WHERE id=1").fetchone()
    return dict(social=bool(row[0]), uploads=bool(row[1]), default_quota_bytes=row[2], file_mib=file_mib(db))


def quota(db, uid):
    if uid in ADMINS:
        return None
    row = db.execute("SELECT quota_bytes FROM members WHERE id=?", (uid,)).fetchone()
    return row[0] if row and row[0] is not None else settings(db)["default_quota_bytes"]


def visible(db, viewer, target=None):
    if viewer in ADMINS:
        return
    if not settings(db)["social"]:
        raise HTTPException(403, "Раздел игроков временно закрыт.")
    if target and db.execute("SELECT 1 FROM members WHERE id=? AND hidden", (target,)).fetchone():
        raise HTTPException(404, "Профиль недоступен.")


def allow_upload(db, uid):
    flags = settings(db)
    if not flags["social"] or not flags["uploads"]:
        raise HTTPException(403, "Загрузка временно отключена.")
    if db.execute("SELECT 1 FROM members WHERE id=? AND (hidden OR blocked)", (uid,)).fetchone():
        raise HTTPException(403, "Загрузка ограничена администратором.")


def audit(db, actor, action, subject=None):
    db.execute("INSERT INTO moderation(at,actor,subject,action) VALUES(?,?,?,?)",
               (time.time(), actor, subject, action))


def edit(db, actor, target, payload, moderate=False):
    if not moderate:
        visible(db, actor, target)
        if not settings(db)["social"]:
            raise HTTPException(403, "Раздел игроков временно закрыт.")
    current = db.execute("SELECT * FROM members WHERE id=?", (target,)).fetchone()
    if not current:
        raise HTTPException(404, "Профиль не найден.")
    if current["locked"] and not moderate:
        raise HTTPException(403, "Оформление профиля заблокировано.")
    changes = payload.model_dump(exclude_unset=True, mode="json")
    if "title" in changes:
        changes["title"] = " ".join(changes["title"].split())
    if changes.get("cover") and not db.execute(
            "SELECT 1 FROM photos WHERE id=? AND owner=? AND state='ready'",
            (changes["cover"], target)).fetchone():
        raise HTTPException(422, "Можно выбрать только снимок из этой галереи.")
    if moderate:
        if target in ADMINS and (any(changes.get(k) for k in ("hidden", "blocked", "locked")) or
                                 changes.get("quota_bytes") is not None):
            raise HTTPException(409, "Нельзя ограничить администратора.")
        if changes.get("hidden"):
            db.execute("DELETE FROM sessions WHERE owner=?", (target,))
            db.execute("DELETE FROM codes WHERE owner=?", (target,))
        labels = {"title": "Титул", "cover": "Обложка", "hidden": "Скрытие профиля",
                  "blocked": "Запрет загрузки", "locked": "Блокировка оформления",
                  "quota_bytes": "Персональная квота"}
        for key, value in changes.items():
            state = ("вкл." if value else "выкл.") if isinstance(value, bool) else (
                "изменено" if value else "сброс")
            if key == "quota_bytes":
                state = "по умолчанию" if value is None else str(value) + " байт"
            if current[key] != value:
                audit(db, actor, labels[key] + " · " + state, target)
    data = dict(current) | changes
    db.execute("""UPDATE members SET title=:title, cover=:cover, hidden=:hidden,
                  blocked=:blocked, locked=:locked, quota_bytes=:quota_bytes WHERE id=:id""", data)


class Rarity:
    """One aggregate per revision, shared by readers of this database in each worker."""
    def __init__(self):
        self.lock = Lock()
        self.version = -1
        self.season = None

    def totals(self, db, season):
        revision = db.execute("SELECT value FROM award_revision").fetchone()[0]
        with self.lock:
            if self.version != revision or self.season != season:
                # Archive-only participants have no members/players row and cannot
                # authenticate. Count them only in seasons I–II so historical rarity
                # remains meaningful even before every legacy account is linked.
                presence = ("(m.hidden=0 OR (m.id IS NULL AND ps.owner LIKE 'archive:%'))"
                            if season in (1, 2) else "m.hidden=0")
                self.total = db.execute(f"""SELECT count(*) FROM player_seasons ps LEFT JOIN members m ON m.id=ps.owner
                    WHERE ps.season=? AND {presence} AND ps.awards IS NOT NULL""", (season,)).fetchone()[0]
                self.counts = dict(db.execute(f"""SELECT json_extract(a.value,'$.id'),count(DISTINCT ps.owner)
                    FROM player_seasons ps LEFT JOIN members m ON m.id=ps.owner, json_each(ps.awards) a
                    WHERE ps.season=? AND {presence} GROUP BY 1""", (season,)))
                self.version = revision
                self.season = season
            return self.total, self.counts


def achievements(db, raw, rarity, season):
    denominator, counts = rarity.totals(db, season)
    awards = json.loads(raw or "[]")
    for award in awards:
        award["holders"] = counts.get(award["id"], 0)
    tabs = [dict(row) for row in db.execute("SELECT root,title,total FROM season_categories WHERE season=? ORDER BY title", (season,))]
    earned = {award['id'] for award in awards}
    catalog = [dict(row, holders=counts.get(row['id'], 0)) for row in db.execute(
        'SELECT id,title,root FROM achievement_catalog WHERE season=? ORDER BY root,id', (season,)) if row['id'] not in earned]
    return dict(achievements=awards, participants=denominator, categories=tabs, catalog=catalog)


class RankingCache:
    """Cache numeric scores only; visibility and cosmetic data are always read live."""
    def __init__(self):
        self.lock = Lock()
        self.entries = {}

    def scores(self, db, season, metric):
        key = (season, metric)
        with self.lock:
            now = monotonic()
            cached = self.entries.get(key)
            if cached is None or now - cached[0] >= 300:
                rows = db.execute("""SELECT owner,
                    CASE WHEN ?='awards' THEN json_array_length(awards)
                         ELSE json_extract(stats,?) END AS score
                    FROM player_seasons WHERE season=? AND (?!='awards' OR awards IS NOT NULL)""",
                    (metric, "$." + metric, season, metric))
                cached = (now, int(time.time()), dict(rows))
                self.entries[key] = cached
            return cached[1], cached[2]


def register(app, store, viewer, owner):
    cache = RankingCache()

    def admin(uid=Depends(owner)):
        if uid not in ADMINS:
            raise HTTPException(403, "Нужны права администратора.")
        return uid

    @app.post("/v1/me")
    def update(payload: ProfileEdit, uid=Depends(owner)):
        with store.db(True) as db:
            edit(db, uid, uid, payload)
        return {"ok": True}

    @app.get("/v1/seasons")
    def seasons(me=Depends(viewer)):
        with store.db() as db:
            visible(db, me)
            return dict(active=store.season, seasons=[dict(row) for row in
                        db.execute("SELECT * FROM seasons ORDER BY id DESC")])

    @app.get("/v1/ranking")
    def ranking(metric: str = "awards", season: int | None = None, me=Depends(viewer)):
        if metric not in {"awards", "ticks", "walkCm", "mobs", "jumps", "kills"}:
            raise HTTPException(422, "Неизвестный рейтинг.")
        selected = store.season if season is None else season
        with store.db() as db:
            visible(db, me)
            if not db.execute("SELECT 1 FROM seasons WHERE id=?", (selected,)).fetchone():
                raise HTTPException(404, "Сезон не найден.")
            updated, scores = cache.scores(db, selected, metric)
            rows = [dict(row, score=scores[row["id"]]) for row in db.execute("""
                SELECT p.id,p.name,p.texture,m.title FROM players p JOIN members m ON m.id=p.id
                WHERE NOT m.hidden""") if row["id"] in scores]
            rows.sort(key=lambda row: (-row["score"], row["name"].casefold(), row["id"]))
            entries = []
            for i, row in enumerate(rows, 1):
                if not entries or row["score"] != entries[-1]["score"]:
                    place = i
                entries.append(dict(row, rank=place, admin=row["id"] in ADMINS,
                                    updatedAt=updated, season=selected))
            return entries

    @app.post("/v1/videos")
    def add_video(body: Video, uid=Depends(owner)):
        key = youtube_id(body.url)
        with store.db(True) as db:
            allow_upload(db, uid)
            if db.execute("SELECT 1 FROM members WHERE id=? AND locked", (uid,)).fetchone():
                raise HTTPException(403, "Редактирование профиля отключено.")
            if not db.execute("INSERT OR IGNORE INTO videos VALUES(?,?,?)", (uid, key, time.time())).rowcount:
                raise HTTPException(409, "Это видео уже в профиле.")
        return {"id": key}

    @app.delete("/v1/videos/{player}/{video}")
    def delete_video(player: UUID, video: str, uid=Depends(owner)):
        target = str(player)
        with store.db(True) as db:
            visible(db, uid, target)
            if uid != target and uid not in ADMINS:
                raise HTTPException(403)
            if not db.execute("DELETE FROM videos WHERE owner=? AND video_id=?", (target, video)).rowcount:
                raise HTTPException(404, "Видео не найдено.")
            if uid in ADMINS:
                audit(db, uid, "Удалена ссылка YouTube " + video, target)
        return {"ok": True}

    @app.get("/v1/admin")
    def panel(uid=Depends(admin)):
        with store.db() as db:
            members = [dict(row, admin=row["id"] in ADMINS, limit=quota(db, row["id"])) for row in db.execute("""
                SELECT m.*,p.name,COUNT(f.id) AS photos,coalesce(SUM(f.size),0) AS used
                FROM members m JOIN players p ON p.id=m.id
                LEFT JOIN photos f ON f.owner=m.id AND f.state='ready'
                GROUP BY m.id ORDER BY p.name COLLATE NOCASE""")]
            events = [dict(row) for row in db.execute("""SELECT at, actor, subject, action
                           FROM moderation ORDER BY seq DESC LIMIT 50""")]
            storage = dict(db.execute("""SELECT COALESCE(SUM(stored_bytes),0) AS known_bytes,
                COUNT(CASE WHEN stored_bytes IS NULL THEN 1 END) AS unknown_objects,
                COUNT(CASE WHEN state='pending' THEN 1 END) AS pending FROM photos""").fetchone())
            return dict(settings=settings(db), members=members, events=events, storage=storage)

    @app.get("/v1/admin/photos")
    def feed(player: UUID | None = None, offset: int = Query(0, ge=0),
             uid=Depends(admin)):
        with store.db() as db:
            key = str(player) if player else None
            rows = db.execute("""SELECT id, owner, size, created, state FROM photos WHERE state='ready'
                AND (? IS NULL OR owner=?) ORDER BY created DESC,id LIMIT 25 OFFSET ?""",
                (key, key, offset)).fetchall()
            return dict(photos=[dict(row) for row in rows[:24]], more=len(rows) > 24)

    @app.post("/v1/admin/settings")
    def switches(payload: Switches, uid=Depends(admin)):
        with store.db(True) as db:
            before = settings(db)
            after = before | payload.model_dump(exclude_unset=True)
            db.execute("UPDATE settings SET social=:social,uploads=:uploads,default_quota_bytes=:default_quota_bytes WHERE id=1", after)
            if before["file_mib"] != after["file_mib"]:
                db.execute("INSERT OR REPLACE INTO media_limits VALUES(1,?)", (after["file_mib"],))
                audit(db, uid, f"Размер снимка · {after['file_mib']} МиБ")
            if before["default_quota_bytes"] != after["default_quota_bytes"]:
                audit(db, uid, "Общая квота · " + str(after["default_quota_bytes"]) + " байт")
            if before["social"] != after["social"]:
                db.execute("DELETE FROM heartbeat")
                db.execute("UPDATE players SET dimension=NULL")
                db.execute("DELETE FROM codes")
            for key, label in [("social", "Социальная система"), ("uploads", "Загрузка")]:
                if before[key] != after[key]:
                    audit(db, uid, label + (" · вкл." if after[key] else " · выкл."))
            return after

    @app.post("/v1/admin/members/{player}")
    def moderate(player: UUID, payload: Moderation, uid=Depends(admin)):
        with store.db(True) as db:
            edit(db, uid, str(player), payload, moderate=True)
        return {"ok": True}
