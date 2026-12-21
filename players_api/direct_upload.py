"""Direct upload protocol: private staging, bounded signed POST, server-side decode."""
import time
import logging
from uuid import UUID, uuid4

from fastapi import Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from . import social
from .media import encode

MAX_UPLOAD = 100 * 1024**2
TICKET_TTL = 120
PENDING_TTL = TICKET_TTL + 60
# The cloud handler is bounded by the container's 60-second execution timeout.
PROCESSING_TTL = 300


class Ticket(BaseModel):
    model_config = ConfigDict(extra="forbid")
    size: int = Field(strict=True, gt=0, le=MAX_UPLOAD)


def discard_unfinished(store,key):
    # A transport error may follow a committed ready transition. Do not delete
    # a verified photo solely because the client did not receive confirmation.
    try:
        with store.db(True) as db:
            row=db.execute("SELECT state FROM photos WHERE id=?",(key,)).fetchone()
            if not row or row[0]=="ready": return
            db.execute("UPDATE photos SET state='deleting' WHERE id=?",(key,))
        store.remove_objects(key)
    except Exception:
        logging.warning("Cloud upload cleanup deferred")


def register(app, store, owner):
    @app.post("/v1/upload/start")
    def start(body: Ticket, uid=Depends(owner)):
        key = str(uuid4())
        with store.db(True) as db:
            social.allow_upload(db, uid)
            social.check_size(db, body.size)
            now = time.time()
            db.execute("""UPDATE photos SET state='deleting' WHERE owner=? AND
                ((state='pending' AND created<?) OR (state='processing' AND created<?))""",
                (uid, now - PENDING_TTL, now - PROCESSING_TTL))
            if db.execute("SELECT 1 FROM photos WHERE owner=? AND state IN ('pending','processing')", (uid,)).fetchone():
                raise HTTPException(409, "Предыдущая загрузка активна. Заверши её в исходной вкладке или повтори попытку через несколько минут.")
            limit = social.quota(db, uid)
            if limit is not None and store.used(db, uid) + body.size > limit:
                raise HTTPException(413, "Не хватает места в галерее.")
            db.execute("INSERT INTO photos(id,owner,size,created,state) VALUES(?,?,?,?,'pending')",
                       (key,uid,body.size,time.time()))
        try:
            form = store.storage.upload_form(key, body.size, TICKET_TTL)
        except Exception:
            discard_unfinished(store,key)
            raise HTTPException(503,"Хранилище недоступно.") from None
        return {"id":key,"url":form["url"],"fields":form["fields"],"expiresIn":TICKET_TTL}

    @app.post("/v1/upload/{ticket}/recover")
    def recover(ticket: UUID, uid=Depends(owner)):
        key = str(ticket)
        with store.db() as db:
            social.visible(db, uid, uid)
            row = db.execute("SELECT owner,state,created FROM photos WHERE id=?", (key,)).fetchone()
            if not row or row["owner"] != uid:
                raise HTTPException(404)
            if row["state"] == "ready":
                return {"id": key}
        if row["state"] == "pending":
            if time.time() - row["created"] > PENDING_TTL:
                raise HTTPException(410, "Срок загрузки истёк. Выбери файл снова.")
            try:
                staged = store.storage.has_staging(key)
            except Exception:
                raise HTTPException(503, "Не удалось проверить временный файл.") from None
            if not staged:
                raise HTTPException(409, "Файл ещё не передан. Если вкладка закрыта, дождись окончания срока загрузки и выбери файл снова.")
        return finish(ticket, uid=uid)

    @app.post("/v1/upload/{ticket}/finish")
    def finish(ticket: UUID, uid=Depends(owner)):
        key = str(ticket)
        with store.db(True) as db:
            social.allow_upload(db, uid)
            row = db.execute("SELECT owner,size,state,created FROM photos WHERE id=?", (key,)).fetchone()
            if not row or row["owner"] != uid:
                raise HTTPException(404)
            if row["state"] == "ready":
                return {"id":key}
            if row["state"] == "deleting" or row["state"] == "pending" and time.time()-row["created"] > PENDING_TTL:
                raise HTTPException(410, "Срок загрузки истёк. Выбери файл снова.")
            if row["state"] != "pending":
                raise HTTPException(409, "Файл уже обрабатывается. Проверь результат позже.")
            reserved = row["size"]
            maximum = social.file_mib(db)
            db.execute("UPDATE photos SET state='processing',created=? WHERE id=?", (time.time(),key))
        try:
            if reserved > maximum * 1024**2:
                raise HTTPException(413, "Лимит размера снимка изменился.")
            raw = store.storage.read_staging(key, reserved)
            full, thumb = encode(raw)
            size = max(len(raw),len(full))
            with store.db(True) as db:
                if not db.execute("SELECT 1 FROM photos WHERE id=? AND state='processing'", (key,)).fetchone():
                    raise HTTPException(410, "Срок загрузки истёк.")
                social.allow_upload(db, uid)
                limit = social.quota(db, uid)
                if limit is not None and store.used(db,uid)-reserved+size > limit:
                    raise HTTPException(413,"Не хватает места в галерее.")
                db.execute("UPDATE photos SET size=?,stored_bytes=? WHERE id=? AND state='processing'",
                           (size,len(full)+len(thumb),key))
            store.storage.put(key,full)
            store.storage.put(key+"-thumb",thumb)
            with store.db(True) as db:
                social.allow_upload(db,uid)
                social.check_size(db, len(raw))
                limit = social.quota(db,uid)
                if limit is not None and store.used(db,uid)>limit:
                    raise HTTPException(413,"Квота изменилась.")
                if not db.execute("UPDATE photos SET state='ready' WHERE id=? AND state='processing'",(key,)).rowcount:
                    raise HTTPException(410, "Срок загрузки истёк.")
        except HTTPException:
            discard_unfinished(store,key)
            raise
        except Exception:
            discard_unfinished(store,key)
            raise HTTPException(503,"Не удалось обработать загрузку.") from None
        # The signed form can be replayed until expiry, but only into staging.
        # A bucket lifecycle rule must remove any replayed/orphaned staging keys.
        try:
            store.storage.delete_staging(key)
        except Exception:
            pass
        return {"id":key}
