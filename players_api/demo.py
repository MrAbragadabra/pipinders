"""Isolated localhost preview. No credentials, persistent data or production clients."""
import secrets
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid5, NAMESPACE_DNS

import uvicorn
from fastapi import HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .service import Directory, Local, Player, create

ROOT = Path(__file__).resolve().parents[1]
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
    achievements = ["story/root", "story/mine_stone", "story/upgrade_tools", "story/smelt_iron",
                    "story/iron_tools", "story/mine_diamond", "adventure/root", "nether/root"]
    players = []
    for i, (name, world, uid, skin) in enumerate(guests, 1):
        players.append(Player(
            id=uid or uuid5(NAMESPACE_DNS, name + ".example"), name=name, dimension=world,
            texture=next((ROOT / "assets/images/heads").glob(skin + "*.png")).stem if skin else "",
            stats=dict(ticks=8876400 // i, walkCm=26448571 // i, jumps=10458 // i,
                       mobs=1834 // i, deaths=9 + i, kills=4 * i),
            achievements=[dict(id="minecraft:" + a, title="") for a in achievements[:9-i]],
        ))
    store.publish(players)
    for i, image in enumerate(sorted((ROOT / "gallery/season-2").glob("*.png"))):
        store.upload(str(players[i // 6].id), image.read_bytes())

    @app.middleware("http")
    async def simulate(request: Request, call_next):
        if request.url.path == "/v1/players":
            store.publish(players)
        return await call_next(request)

    @app.post("/demo/code")
    def demo_code():
        return store.issue(players[0])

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
