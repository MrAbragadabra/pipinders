"""Isolated localhost preview. No credentials, persistent data or production clients."""
import secrets
from .service import Category, Award
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid5, NAMESPACE_DNS

import uvicorn
from fastapi import HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .service import Directory, Local, Player, create
from tools.achievement_translations import dictionary

ROOT = Path(__file__).resolve().parents[1] / "site"
ORIGIN = "http://127.0.0.1:8787"


def preview(path):
    store = Directory(path / "preview.db", Local(path / "media"))
    app = create(store, ORIGIN, secrets.token_hex(32), demo=True)
    guests = [
        ("MrAbragadabra", "overworld", "38ee3bf3-bcb3-42eb-93e2-5b9d9f706356", "97281"),
        ("MIKKUT", "nether", "932f9347-3fa2-4e48-8993-777dcd2c36f7", "5b2ca"),
        ("Kedr_42", "end", None, None),
        ("FoxInSnow", "overworld", None, None),
        ("Taiga", None, None, None),
        ("TihiyKrot", None, None, None),
    ]
    tabs = {
        "blazeandcave:mining/root": Category(title="Mining", total=135),
        "minecraft:adventure/root": Category(title="Adventure", total=136),
        "minecraft:nether/root": Category(title="Nether", total=112),
        "blazeandcave:building/root": Category(title="Building", total=116),
    }
    mining, adventure, nether, building = tabs
    achievements = [
        ("story/mine_stone", mining, "Stone Age"), ("story/upgrade_tools", mining, "Getting an Upgrade"),
        ("adventure/root", adventure, "Adventure"), ("story/smelt_iron", mining, "Acquire Hardware"),
        ("story/iron_tools", mining, "Isn't It Iron Pick"), ("story/mine_diamond", mining, "Diamonds!"),
        ("nether/root", nether, "Nether"), ("story/enter_the_end", nether, "The End?"),
        ("blazeandcave:building/root", building, "Building"),
    ]
    players = []
    for i, (name, world, uid, skin) in enumerate(guests, 1):
        players.append(Player(
            id=uid or uuid5(NAMESPACE_DNS, name + ".example"), name=name, dimension=world,
            texture=next((ROOT / "assets/images/heads").glob(skin + "*.png")).stem if skin else "",
            stats=dict(ticks=8876400 // i, walkCm=26448571 // i, jumps=10458 // i,
                       mobs=1834 // i, deaths=9 + i, kills=4 * i),
            achievements=[dict(id=a if ":" in a else "minecraft:" + a, root=root, title=title)
                          for a, root, title in achievements[:10-i]],
        ))
    catalog = [dict(id=a if ':' in a else 'minecraft:' + a, root=root, title=title) for a, root, title in achievements]
    store.publish(players, tabs, [Award(**a) for a in catalog])
    for i, image in enumerate(sorted((ROOT / "gallery/season-2").glob("*.png"))):
        uid = str(players[0 if i < 6 else (1 if i < 8 else 2)].id)
        photo = store.upload(uid, image.read_bytes())
        if i in (0, 6, 8):
            title = {0: "Архитектор тайги", 6: "Хранитель Незера", 8: "Гроза криперов"}[i]
            with store.db(True) as db:
                db.execute("UPDATE members SET title=?, cover=? WHERE id=?", (title, photo["id"], uid))

    @app.middleware("http")
    async def simulate(request: Request, call_next):
        if request.url.path == "/v1/players":
            store.publish(players)
        return await call_next(request)

    @app.post("/demo/code")
    def demo_code(account: int = 0):
        if account not in (0, 1, 2):
            raise HTTPException(404)
        return store.issue(players[account])

    translations = dictionary(ROOT)

    @app.get("/assets/achievement-translations.json")
    def achievement_translations():
        return translations

    for folder in ("css", "js", "assets", "gallery", "resources"):
        app.mount("/" + folder, StaticFiles(directory=ROOT / folder))

    @app.get("/")
    def home():
        return FileResponse(ROOT / "index.html")

    @app.get("/{page}")
    def pages(page: str):
        if page not in {p.name for p in ROOT.glob("*.html")} | {"site.webmanifest"}:
            raise HTTPException(404)
        return FileResponse(ROOT / page)

    return app


if __name__ == "__main__":
    with TemporaryDirectory() as temp:
        print(ORIGIN + "/players.html", flush=True)
        uvicorn.run(preview(Path(temp)), host="127.0.0.1", port=8787)

