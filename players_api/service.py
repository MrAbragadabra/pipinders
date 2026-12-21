import asyncio
import hashlib
import ipaddress
import json
import logging
import os
import secrets
import sqlite3
import time
from zipfile import ZipFile
from contextlib import contextmanager, asynccontextmanager
from contextlib import suppress
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, NonNegativeInt
from starlette.concurrency import run_in_threadpool

from . import social
from .media import Local, QUOTA, S3, encode
from .social import ADMINS
from .migrations import migrate
from .monitoring import Metrics

SESSION = 30 * 86400
STALE = 150


class Stats(BaseModel):
    ticks: NonNegativeInt
    walkCm: NonNegativeInt
    jumps: NonNegativeInt
    deaths: NonNegativeInt
    mobs: NonNegativeInt
    kills: NonNegativeInt


class Category(BaseModel):
    title: str
    total: NonNegativeInt


class Award(BaseModel):
    root: str = ""
    id: str
    title: str


def translations():
    # The included BACAP resource pack uses one JSON pair per line with # comments.
    pack = Path(__file__).resolve().parents[1] / "site/resources/BACAP.zip"
    if not pack.exists():
        return {}
    with ZipFile(pack) as archive:
        lines = archive.read("assets/minecraft/lang/ru_ru.json").decode("utf-8-sig").splitlines()
    result = {}
    for line in lines:
        if line.strip().startswith('"'):
            result.update(json.loads("{" + line.strip().rstrip(",") + "}"))
    return result


class Player(BaseModel):
    season: int = Field(default=3, ge=1, le=999)
    id: UUID
    name: str = Field(pattern=r"^[a-zA-Z0-9_]{1,16}$")
    texture: str = Field(default="", pattern=r"^([0-9a-f]{40,64})?$")
    dimension: str | None = Field(default=None, pattern=r"^(overworld|nether|end|other)$")
    stats: Stats
    achievements: list[Award] | None = Field(default=None, max_length=8192)


class Snapshot(BaseModel):
    season: int = Field(default=3, ge=1, le=999)
    players: list[Player] = Field(max_length=1000)
    categories: dict[str, Category] | None = Field(default=None, max_length=512)
    catalog: list[Award] | None = Field(default=None, max_length=8192)


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


class Directory:
    def __init__(self, path, storage, *, start_closed=False, season=3):
        self.path = path
        self.storage = storage
        self.season = season
        self.labels = translations()
        self.rarity = social.Rarity()
        with self.db() as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS players(
                    id TEXT PRIMARY KEY, name TEXT, texture TEXT, dimension TEXT, stats TEXT, awards TEXT);
                CREATE TABLE IF NOT EXISTS heartbeat(id INTEGER PRIMARY KEY, at INTEGER);
                CREATE TABLE IF NOT EXISTS codes(hash TEXT PRIMARY KEY, owner TEXT UNIQUE, expires INTEGER);
                CREATE TABLE IF NOT EXISTS sessions(hash TEXT PRIMARY KEY, owner TEXT, expires INTEGER);
                CREATE TABLE IF NOT EXISTS photos(
                    id TEXT PRIMARY KEY, owner TEXT, size INTEGER, created INTEGER, state TEXT);
                CREATE INDEX IF NOT EXISTS gallery ON photos(owner, state, created);
                CREATE TABLE IF NOT EXISTS attempts(ip TEXT PRIMARY KEY, start INTEGER, n INTEGER);
            """ + social.SCHEMA)
            db.execute("INSERT OR IGNORE INTO settings(id,social,uploads) VALUES(1,?,1)", (not start_closed,))
        with self.db(True) as db:
            migrate(db)
            if db.execute('SELECT active_season FROM settings WHERE id=1').fetchone()[0] != self.season:
                raise RuntimeError('PROFILE_SEASON does not match the database. Use the offline season transition procedure.')

    @contextmanager
    def db(self, write=False, *, skip_catalog=False):
        db = sqlite3.connect(self.path, timeout=8)
        db.row_factory = sqlite3.Row
        try:
            with db:
                if write:
                    db.execute("BEGIN IMMEDIATE")
                yield db
        finally:
            db.close()

    def save(self, db, player):
        if player.season != self.season:
            raise HTTPException(409, 'Сезон Paper и API не совпадает.')
        # A compact heartbeat omits awards. An explicit empty list clears revoked awards.
        awards = None
        if player.achievements is not None:
            unique = {a.id: a for a in player.achievements}
            awards = json.dumps([
                {"id": a.id, "title": self.labels.get(a.title, a.title), "root": a.root}
                for a in unique.values()
            ], ensure_ascii=False)
        db.execute("INSERT OR IGNORE INTO members(id) VALUES(?)", (str(player.id),))
        db.execute("""INSERT INTO players VALUES(?,?,?,?,?,?)
                      ON CONFLICT(id) DO UPDATE SET name=excluded.name, texture=excluded.texture,
                      dimension=excluded.dimension, stats=excluded.stats,
                      awards=COALESCE(excluded.awards, players.awards)""",
                   (str(player.id), player.name, player.texture, player.dimension,
                    player.stats.model_dump_json(), awards))
        db.execute("""INSERT INTO player_seasons(season,owner,stats,awards,updated_at) VALUES(?,?,?,?,?)
                      ON CONFLICT(season,owner) DO UPDATE SET stats=excluded.stats,
                      awards=COALESCE(excluded.awards,player_seasons.awards),updated_at=excluded.updated_at
                      WHERE player_seasons.stats IS NOT excluded.stats
                         OR (excluded.awards IS NOT NULL AND player_seasons.awards IS NOT excluded.awards)""",
                   (self.season, str(player.id), player.stats.model_dump_json(), awards, int(time.time())))

    def publish(self, batch, categories=None, catalog=None):
        with self.db(True, skip_catalog=catalog is None) as db:
            if not social.settings(db)["social"]:
                return False
            if categories is not None:
                db.execute("DELETE FROM categories")
                db.executemany("INSERT INTO categories VALUES(?,?,?)", [
                    (root, self.labels.get(tab.title, tab.title), tab.total)
                    for root, tab in categories.items()
                ])
                db.execute("DELETE FROM season_categories WHERE season=?", (self.season,))
                db.executemany("INSERT INTO season_categories VALUES(?,?,?,?)", [
                    (self.season, root, self.labels.get(tab.title, tab.title), tab.total)
                    for root, tab in categories.items()])
            if catalog is not None:
                db.execute("DELETE FROM achievement_catalog WHERE season=?", (self.season,))
                db.executemany("INSERT INTO achievement_catalog VALUES(?,?,?,?)", [
                    (self.season, a.id, self.labels.get(a.title, a.title), a.root)
                    for a in {a.id: a for a in catalog}.values()])
            db.execute("UPDATE players SET dimension=NULL WHERE dimension IS NOT NULL")
            for player in batch:
                self.save(db, player)
            db.execute("INSERT OR REPLACE INTO heartbeat VALUES(1,?)", (time.time(),))

        return True

    def issue(self, player):
        code = "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(10))
        with self.db(True) as db:
            social.visible(db, str(player.id), str(player.id))
            self.save(db, player)
            db.execute("DELETE FROM codes WHERE expires<=?", (time.time(),))
            db.execute("INSERT OR REPLACE INTO codes VALUES(?,?,?)",
                       (digest(code), str(player.id), time.time() + 300))
        return {"code": code}

    def redeem(self, ip, code):
        now = time.time()
        token = secrets.token_urlsafe(32)
        with self.db(True) as db:
            db.execute("DELETE FROM attempts WHERE start<=?", (now - 60,))
            db.execute("""INSERT INTO attempts VALUES(?,?,1)
                          ON CONFLICT(ip) DO UPDATE SET n=n+1""", (digest(ip), now))
            if db.execute("SELECT n FROM attempts WHERE ip=?", (digest(ip),)).fetchone()[0] > 10:
                raise HTTPException(429, "Слишком много попыток. Попробуй через минуту.")
            row = db.execute("DELETE FROM codes WHERE hash=? AND expires>? RETURNING owner",
                             (digest(code), now)).fetchone()
            if row:
                social.visible(db, row[0], row[0])
                db.execute("DELETE FROM sessions WHERE expires<=?", (now,))
                db.execute("INSERT INTO sessions VALUES(?,?,?)", (digest(token), row[0], now + SESSION))
        if not row:
            raise HTTPException(401, "Код неверный или устарел. Получи новый через /pprofile.")
        return token, row[0]

    def viewer(self, token):
        if not token:
            return None
        with self.db() as db:
            row = db.execute("SELECT owner FROM sessions WHERE hash=? AND expires>?",
                             (digest(token), time.time())).fetchone()
            return row[0] if row else None

    @staticmethod
    def used(db, owner):
        return db.execute("""SELECT COALESCE(SUM(size),0) FROM photos
                             WHERE owner=? AND state IN ('ready','pending','processing')""", (owner,)).fetchone()[0]

    def upload(self, owner, raw):
        full, thumb = encode(raw)
        size = max(len(raw), len(full))
        stored_bytes = len(full) + len(thumb)
        key = str(uuid4())
        # Reserve bytes before network I/O, even across workers and simultaneous uploads.
        with self.db(True) as db:
            social.check_size(db, len(raw))
            social.allow_upload(db, owner)
            limit = social.quota(db, owner)
            if limit is not None and self.used(db, owner) + size > limit:
                raise HTTPException(413, "Не хватает места в галерее.")
            db.execute("""INSERT INTO photos(id,owner,size,created,state,stored_bytes)
                          VALUES(?,?,?,?,'pending',?)""", (key, owner, size, time.time(), stored_bytes))
        try:
            self.storage.put(key, full)
            self.storage.put(key + "-thumb", thumb)
            with self.db(True) as db:
                social.check_size(db, len(raw))
                social.allow_upload(db, owner)
                limit = social.quota(db, owner)
                if limit is not None and self.used(db, owner) > limit:
                    raise HTTPException(413, "Квота была изменена во время загрузки.")
                db.execute("UPDATE photos SET state='ready' WHERE id=? AND state='pending'", (key,))
        except HTTPException:
            self.remove_objects(key)
            raise
        except Exception:
            self.remove_objects(key)
            raise HTTPException(503, "Не удалось сохранить снимок. Попробуй позже.") from None
        return {"id": key}

    def remove_objects(self, key):
        with self.db(True) as db:
            db.execute("UPDATE photos SET state='deleting' WHERE id=?", (key,))
        try:
            self.storage.delete(key)
            self.storage.delete(key + "-thumb")
            if getattr(self,"direct_uploads",False):
                self.storage.delete_staging(key)
        except Exception:
            logging.exception("Pending storage cleanup for %s", key)
            return
        with self.db(True) as db:
            db.execute("DELETE FROM photos WHERE id=?", (key,))

    def cleanup(self):
        from .direct_upload import PENDING_TTL, PROCESSING_TTL
        now = time.time()
        cloud = getattr(self, "direct_uploads", False)
        with self.db(True, skip_catalog=True) as db:
            db.execute("""UPDATE photos SET state='deleting' WHERE
                (state='pending' AND created<?) OR (state='processing' AND created<?)""",
                (now - (PENDING_TTL if cloud else 3600), now - (PROCESSING_TTL if cloud else 3600)))
            keys = db.execute("SELECT id FROM photos WHERE state='deleting'").fetchall()
        for row in keys:
            self.remove_objects(row[0])


def create(directory, origin, secret, *, demo=False, metrics_token=None, cloud=False):
    if len(secret) < 32 or (not demo and not origin.startswith("https://")):
        raise ValueError("Check site origin and bridge secret")
    @asynccontextmanager
    async def lifespan(app):
        async def cleanup_loop():
            while True:
                await asyncio.sleep(300)
                try:
                    await run_in_threadpool(directory.cleanup)
                except Exception:
                    logging.exception("Periodic storage cleanup failed")
        if cloud:
            yield
            return
        task = asyncio.create_task(cleanup_loop())
        try:
            yield
        finally:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=[origin], allow_credentials=True,
                       allow_methods=["GET", "POST", "DELETE"], allow_headers=["Content-Type"])
    cookie = "pp_demo" if demo else "__Host-pp"
    store = directory
    store.direct_uploads = cloud
    # A single large image can require hundreds of MiB during decoding.
    upload_slots = asyncio.Semaphore(1)
    metrics = Metrics()
    if metrics_token and len(metrics_token) < 32:
        raise ValueError('PROFILE_METRICS_TOKEN must contain at least 32 characters')

    @app.middleware("http")
    async def guard(request: Request, call_next):
        path = request.url.path
        if request.method in ("POST", "DELETE"):
            if path.startswith("/v1/bridge/"):
                auth = request.headers.get("authorization", "")
                if not secrets.compare_digest(auth.encode(), ("Bearer " + secret).encode()):
                    return Response(status_code=403)
            elif request.headers.get("origin") != origin:
                return Response(status_code=403)
            if request.method == "POST":
                limit = 4096
                if path == "/v1/photos":
                    limit = QUOTA
                elif path in ("/v1/bridge/snapshot", "/v1/bridge/code"):
                    limit = 2 * 1024**2 if cloud else 32 * 1024**2
                length = request.headers.get("content-length", "")
                if not length.isdecimal() or len(length) > 10 or int(length) > limit:
                    return Response(status_code=413)
        response = await call_next(request)
        response.headers.setdefault("Cache-Control", "no-store")
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.middleware("http")
    async def observe(request: Request, call_next):
        start = time.monotonic()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            response.headers.setdefault('Cache-Control', 'no-store')
            response.headers['X-Content-Type-Options'] = 'nosniff'
            response.headers['Referrer-Policy'] = 'no-referrer'
            return response
        finally:
            metrics.observe(request.url.path, status, time.monotonic() - start)

    @app.get("/healthz")
    def health():
        with store.db(skip_catalog=True) as db:
            db.execute("SELECT 1 FROM settings WHERE id=1").fetchone()
        return {"ok": True, **({"backend":"ydb","build":os.getenv("PROFILE_BUILD_SHA","local")} if cloud else {})}

    @app.get("/metrics")
    def prometheus(request: Request):
        if not metrics_token:
            raise HTTPException(404)
        if not secrets.compare_digest(request.headers.get("authorization", "").encode(), ("Bearer " + metrics_token).encode()):
            raise HTTPException(403)
        return Response(metrics.render(store), media_type="text/plain; version=0.0.4")

    def viewer(request: Request):
        return store.viewer(request.cookies.get(cookie))

    def owner(uid=Depends(viewer)):
        if not uid:
            raise HTTPException(401, "Войди через Minecraft.")
        # Recheck hidden state for authenticated writes even after session lookup.
        with store.db() as db:
            if db.execute('SELECT 1 FROM members WHERE id=? AND hidden', (uid,)).fetchone():
                raise HTTPException(403, 'Профиль недоступен.')
        return uid

    social.register(app, store, viewer, owner)
    if cloud:
        from .direct_upload import register
        register(app,store,owner)

        @app.post('/v1/bridge/cleanup')
        def cleanup():
            store.cleanup()
            return {'ok':True}

    @app.post("/v1/bridge/snapshot")
    def snapshot(payload: Snapshot):
        if payload.season != store.season or any(p.season != store.season for p in payload.players):
            raise HTTPException(409, "Сезон Paper и API не совпадает.")
        return {"ok": True, "social": store.publish(payload.players, payload.categories, payload.catalog), "season": store.season}

    @app.post("/v1/bridge/status")
    def bridge_status():
        with store.db(skip_catalog=True) as db:
            return {"social": social.settings(db)["social"], "season": store.season}

    @app.post("/v1/bridge/code")
    def code(player: Player):
        return store.issue(player)

    @app.post("/v1/login")
    def login(payload: dict[str, str], request: Request, response: Response):
        ip = request.client.host
        if cloud:
            # API Gateway appends the authentic address at the right edge. The
            # container must be private and callable only by the gateway SA.
            forwarded = request.headers.get("x-forwarded-for", "").split(",")[-1].strip()
            try:
                ip = str(ipaddress.ip_address(forwarded))
            except ValueError:
                pass
        token, uid = store.redeem(ip, payload.get("code", "").strip().upper())
        response.set_cookie(cookie, token, max_age=SESSION, httponly=True,
                            secure=not demo, samesite="strict", path="/")
        return {"id": uid}

    @app.post("/v1/logout")
    def logout(request: Request, response: Response):
        with store.db(True) as db:
            db.execute("DELETE FROM sessions WHERE hash=?", (digest(request.cookies.get(cookie, "")),))
        response.delete_cookie(cookie, secure=not demo, httponly=True, samesite="strict")
        return {"ok": True}

    @app.get("/v1/players")
    def players(me=Depends(viewer)):
        with store.db() as db:
            flags = social.settings(db)
            result = dict(me=me, admin=me in ADMINS, fresh=False, players=[], demo=demo, season=store.season, directUploads=cloud, **flags)
            if not flags["social"] and me not in ADMINS:
                return result
            beat = db.execute("SELECT at FROM heartbeat").fetchone()
            fresh = bool(beat and time.time() - beat[0] < STALE)
            rows = db.execute("""SELECT p.id,p.name,p.texture,p.dimension,m.title,
                                 (SELECT count(*) FROM photos WHERE owner=p.id AND state='ready') photos
                                 FROM players p JOIN members m ON m.id=p.id WHERE NOT hidden
                                 ORDER BY name COLLATE NOCASE""")
            result["fresh"] = fresh
            result["players"] = [dict(dict(row), admin=row["id"] in ADMINS,
                                      dimension=row["dimension"] if fresh else None) for row in rows]
            return result

    @app.get("/v1/players/{uid}")
    def details(uid: UUID, season: int | None = None, me=Depends(viewer)):
        key = str(uid)
        with store.db() as db:
            db.execute("BEGIN")
            social.visible(db, me, key)
            selected_season = store.season if season is None else season
            if not db.execute("SELECT 1 FROM seasons WHERE id=?", (selected_season,)).fetchone():
                raise HTTPException(404, "Сезон не найден.")
            row = db.execute("""SELECT ps.stats,ps.awards,m.title,m.cover,m.locked,m.blocked
                FROM players p JOIN members m ON m.id=p.id LEFT JOIN player_seasons ps
                ON ps.owner=p.id AND ps.season=? WHERE p.id=?""", (selected_season, key)).fetchone()
            if not row:
                raise HTTPException(404, "Игрок не найден.")
            data = dict(stats=json.loads(row["stats"]) if row["stats"] else dict(ticks=0,walkCm=0,jumps=0,deaths=0,mobs=0,kills=0),
                        title=row["title"], cover=row["cover"], season=selected_season,
                        participated=row["stats"] is not None,
                        **social.achievements(db, row["awards"], store.rarity, selected_season))
            data["videos"] = [v[0] for v in db.execute(
                "SELECT video_id FROM videos WHERE owner=? ORDER BY created DESC", (key,))]
            data["photos"] = [dict(p) for p in db.execute(
                "SELECT id,created FROM photos WHERE owner=? AND state='ready' ORDER BY created DESC", (key,))]
            if key == me:
                flags = social.settings(db)
                data.update(fileMiB=flags["file_mib"], used=store.used(db, key), limit=social.quota(db, key),
                            canEdit=flags["social"] and not row["locked"],
                            canUpload=flags["social"] and flags["uploads"] and not row["blocked"])
            return data

    @app.post("/v1/photos")
    async def upload(request: Request, uid=Depends(owner)):
        if cloud:
            raise HTTPException(405, 'Используйте прямую загрузку.')
        with store.db() as db:
            social.allow_upload(db, uid)
            maximum = social.check_size(db, int(request.headers["content-length"]))
            limit = social.quota(db, uid)
            if limit is not None and store.used(db, uid) + int(request.headers["content-length"]) > limit:
                raise HTTPException(413, "Не хватает места в галерее.")
        if upload_slots.locked():
            raise HTTPException(429, "Загрузка занята. Попробуй через несколько секунд.")
        async with upload_slots:
            data = bytearray()
            async for chunk in request.stream():
                if len(data) + len(chunk) > maximum:
                    raise HTTPException(413, "Превышен лимит размера снимка.")
                data.extend(chunk)
            return await run_in_threadpool(store.upload, uid, data)

    @app.get("/v1/photos/{photo}")
    def photo(photo: UUID, thumb: bool = False, me=Depends(viewer)):
        key = str(photo)
        with store.db() as db:
            row = db.execute("SELECT owner,state FROM photos WHERE id=?", (key,)).fetchone()
            if not row or row["state"] != "ready":
                raise HTTPException(404)
            social.visible(db, me, row["owner"])
        object_key = key + ("-thumb" if thumb else "")
        if cloud:
            from fastapi.responses import RedirectResponse
            return RedirectResponse(store.storage.download_url(object_key),status_code=307)
        return Response(store.storage.get(object_key), media_type="image/webp")

    @app.delete("/v1/photos/{photo}")
    def delete(photo: UUID, permanent: bool = False, uid=Depends(owner)):
        # Old admin tabs promised quarantine and must never trigger permanent deletion.
        if uid in ADMINS and not permanent:
            raise HTTPException(409, "Обнови страницу и подтверди удаление навсегда.")
        key = str(photo)
        with store.db(True) as db:
            social.visible(db, uid, uid)
            row = db.execute("SELECT owner FROM photos WHERE id=? AND state='ready'", (key,)).fetchone()
            if not row or (uid != row["owner"] and uid not in ADMINS):
                raise HTTPException(404, "Снимок не найден.")
            if uid in ADMINS:
                social.audit(db, uid, "Удалён снимок " + key[:8], row["owner"])
            db.execute("UPDATE photos SET state='deleting' WHERE id=?", (key,))
            db.execute("UPDATE members SET cover=NULL WHERE cover=?", (key,))
        store.remove_objects(key)
        return {"ok": True}

    return app


def production():
    if os.getenv("PROFILE_BACKEND") == "ydb":
        from .ydb_store import YdbDirectory, YdbRecords
        store = YdbDirectory(YdbRecords(), S3(os.environ["S3_BUCKET"]), season=int(os.getenv("PROFILE_SEASON","3")))
        return create(store,os.getenv("SITE_ORIGIN","https://pipinders.ru"),os.environ["PIPINDERS_BRIDGE_TOKEN"],
                      metrics_token=os.getenv("PROFILE_METRICS_TOKEN"),cloud=True)
    root = Path(os.environ["PROFILE_DATA"]).resolve()
    if root.is_relative_to(Path(__file__).resolve().parents[1]):
        raise ValueError("PROFILE_DATA must be outside the website")
    root.mkdir(exist_ok=True, parents=True)
    bucket = os.getenv("S3_BUCKET")
    store = Directory(root / "players.db", S3(bucket) if bucket else Local(root / "media"),
                      start_closed=os.getenv("PROFILE_START_CLOSED", "1") == "1",
                      season=int(os.getenv("PROFILE_SEASON", "3")))
    store.cleanup()
    return create(store, os.getenv("SITE_ORIGIN", "https://pipinders.ru"),
                  os.environ["PIPINDERS_BRIDGE_TOKEN"],
                  metrics_token=os.getenv("PROFILE_METRICS_TOKEN"))
