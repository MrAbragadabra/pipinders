"""End-to-end tests against a built local Pages site, in real Chromium."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright, expect

ROOT = Path(sys.argv[1]).resolve()
BASE = "http://127.0.0.1:8765"
server = subprocess.Popen([sys.executable, "-m", "http.server", "8765", "--bind", "127.0.0.1", "--directory", str(ROOT)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
def run():
    for _ in range(50):
        try:
            with urlopen(BASE + "/gallery.html", timeout=1): break
        except OSError: time.sleep(.1)
    else: raise RuntimeError("Local HTTP server failed")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH") or None, args=["--no-sandbox"])
        for width, height in [(1440,900),(768,1024),(390,844)]:
            page = browser.new_page(viewport={"width":width,"height":height}, locale="ru-RU")
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.goto(BASE+"/gallery.html")
            translations=json.loads((ROOT / "assets/achievement-translations.json").read_text())["titles"]
            for n in (1,2):
                data=json.loads((ROOT / "assets/history" / f"season-{n}.json").read_text())
                host=page.locator(f'[data-history-season="{n}"]')
                expect(host.locator(".history-heading")).to_be_visible()
                expect(host.locator(".history-ranking li")).to_have_count(len(data["players"]))
                expect(host.locator(".history-category")).to_have_count(16)
                expect(host.locator(".history-grid").first.locator(".history-card").first.locator("strong")).to_have_text(str(len(data["players"])))
                metric=host.get_by_label("Показатель",exact=True)
                for key in ("ticks","walkCm","mined","mobs","kills","jumps","deaths","awards"):
                    metric.select_option(key)
                    score=lambda p: len(p["earned"]) if key=="awards" else p["stats"][key]
                    winners={p["nickname"] for p in data["players"] if score(p)==max(map(score,data["players"]))}
                    assert host.locator(".history-rank-button strong").first.inner_text() in winners
                picker=host.get_by_label("Игрок",exact=True)
                for name in [p["nickname"] for p in data["players"]]:
                    picker.select_option(name)
                    p=next(p for p in data["players"] if p["nickname"]==name)
                    assert host.locator(".history-award").count()==min(36,len(p["earned"]))
                    assert all(x in p["earned"] for x in host.locator(".history-award").evaluate_all("(nodes)=>nodes.map(n=>n.title)"))
                    assert host.locator("progress").evaluate_all("(nodes)=>nodes.reduce((sum,n)=>sum+n.value,0)")==len(p["earned"])
                host.locator(".history-rank-button").first.click()
                chosen=picker.input_value()
                p=next(p for p in data["players"] if p["nickname"]==chosen)
                search=host.get_by_label("Поиск",exact=True)
                search.fill("zz-no-match-991")
                expect(host.locator(".history-award")).to_have_count(0)
                search.fill("")
                first_award=host.locator(".history-award").first
                if first_award.count():
                    award_id=first_award.get_attribute("title")
                    title=translations[data["catalog"][award_id]["title"]]
                    expect(first_award.locator("strong")).to_have_text(title)
                    search.fill(title)
                    expect(host.locator(".history-award").filter(has_text=title).first).to_be_visible()
                    search.fill("")
                category=host.get_by_label("Категория",exact=True)
                root=next(iter(data["categories"]))
                category.select_option(root)
                assert all(data["catalog"][x]["root"]==root for x in host.locator(".history-award").evaluate_all("(nodes)=>nodes.map(n=>n.title)"))
                category.select_option("")
                host.get_by_label("Показать неполученные открытые",exact=True).check()
                host.get_by_label("Сначала редкие",exact=True).check()
                ids=host.locator(".history-award").evaluate_all("(nodes)=>nodes.map(n=>n.title)")
                assert all(x in p["earned"] or not data["catalog"][x]["hidden"] for x in ids)
                holders=lambda x: sum(x in person["earned"] for person in data["players"])
                assert [holders(x) for x in ids]==sorted(map(holders,ids))
                more=host.get_by_role("button",name="Показать ещё")
                if more.is_visible():
                    more.click()
                    assert host.locator(".history-award").count()>36
                grid=page.locator(f"#season-{n}-grid")
                first=grid.locator(".gallery-card").first
                expect(first).to_be_visible(timeout=15000)
                first.click()
                expect(page.locator("#gallery-lightbox")).to_be_visible()
                expect(page.locator("#gallery-lightbox-image")).to_be_visible()
                page.keyboard.press("Escape")
                expect(page.locator("#gallery-lightbox")).not_to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1"), f"horizontal overflow at {width}"
            assert not errors, errors
            print(f"PASS Chromium {width}x{height}: both seasons, 8 rankings, all players, category progress, search, rarity, secret filtering, pagination, gallery, layout")
            page.close()
        page=browser.new_page()
        page.route("**/assets/history/season-1.json",lambda route:route.fulfill(status=404,body="missing"))
        page.goto(BASE+"/gallery.html")
        expect(page.locator('[data-history-season="1"] .history-status')).to_contain_text("пока недоступен")
        expect(page.locator('[data-history-season="2"] .history-heading')).to_be_visible()
        expect(page.locator("#season-1-grid .gallery-card").first).to_be_visible()
        print("PASS independent fallback on missing archive")
        browser.close()

try:
    run()
finally:
    server.terminate()
    server.wait(timeout=10)
