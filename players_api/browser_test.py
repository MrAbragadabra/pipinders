"""Browser acceptance against real localhost FastAPI demo with temporary SQLite and media."""
import io
import subprocess
import sys
import time
from urllib.request import urlopen
from PIL import Image
from playwright.sync_api import sync_playwright, expect

BASE = "http://127.0.0.1:8787"
server = subprocess.Popen([sys.executable, "-m", "players_api.demo"])
def login(page, account):
    page.locator("#signin").click()
    page.locator("#demoUser").select_option(str(account))
    page.locator("#sample").click()
    expect(page.locator("#code")).to_have_value(__import__("re").compile(r"^[A-Z0-9]{10}$"))
    page.locator("#login button").click()
    expect(page.locator("#auth")).not_to_be_visible()
    expect(page.locator("#signout")).to_be_visible()
    return page.request.get(BASE+"/v1/players").json()["me"]

def run():
    for _ in range(120):
        if server.poll() is not None: raise RuntimeError("Demo failed")
        try:
            with urlopen(BASE+"/healthz",timeout=1): break
        except OSError: time.sleep(.25)
    else: raise RuntimeError("Demo startup timeout")
    raw=io.BytesIO()
    Image.new("RGB",(64,32),"green").save(raw,"PNG")
    with sync_playwright() as pw:
        browser=pw.chromium.launch(args=["--no-sandbox"])
        for width,height in [(1440,900),(768,1024),(390,844)]:
            ctx=browser.new_context(viewport={"width":width,"height":height},locale="ru-RU")
            page=ctx.new_page()
            errors=[]
            page.on("pageerror",lambda e: errors.append(str(e)))
            page.on("dialog",lambda dialog:(errors.append("Browser dialog: " + dialog.type), dialog.dismiss()))
            page.goto(BASE+"/players.html")
            expect(page.locator("#roster .row")).to_have_count(6)
            expect(page.locator("#roster .presence svg")).to_have_count(6)
            expect(page.locator('#roster svg[data-state="offline"]')).to_have_count(2)
            expect(page.locator('#roster .offline').first).to_have_text("Не в сети")
            page.locator("#search").fill("MIKKUT")
            expect(page.locator("#roster .row")).to_have_count(1)
            page.locator("#roster .row").click()
            expect(page.locator("#nick")).to_have_text("MIKKUT")
            expect(page.locator('#presence svg[data-state="nether"]')).to_be_visible()
            expect(page.locator("#content")).to_be_visible()
            page.locator("#awardsTab").click()
            expect(page.locator("#awards .award").first).to_be_visible()
            page.locator("#findAward").fill("Каменный век")
            expect(page.locator("#awards .award b")).to_have_text("Каменный век")
            page.locator("#findAward").fill("minecraft:story/mine_stone")
            expect(page.locator("#awards .award b")).to_have_text("Каменный век")
            page.locator("#findAward").fill("zz-no-match-991")
            expect(page.locator("#awards .award")).to_have_count(0)
            page.locator("#findAward").fill("")
            page.locator("#showLocked").check()
            page.locator("#rare").click()
            page.locator("#category").select_option(index=1)
            page.locator("#category").select_option("")
            page.locator("#ratingLink").click()
            expect(page.locator("#ranking .rank")).to_have_count(6)
            for metric in ("awards","ticks","walkCm","mobs","jumps","kills"):
                page.locator("#metric").select_option(metric)
                expect(page.locator("#rankingUpdated")).to_contain_text("5 минут")
                expect(page.locator("#ranking .rank")).to_have_count(6)
            page.locator("#ranking .rank").first.click()
            expect(page.locator("#content")).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1"), f"overflow guest {width}"
            user=login(page,2)
            expect(page.locator("#nick")).to_have_text("Kedr_42")
            expect(page.locator("#customize")).to_be_visible()
            expect(page.locator("#panelLink")).not_to_be_visible()
            page.locator("#editTitle").click()
            page.locator("#titleInput").fill("Тестовый титул")
            page.locator("#titleForm button.action").click()
            expect(page.locator("#titleText")).to_have_text("Тестовый титул")
            page.locator("#files").set_input_files({"name":"browser.png","mimeType":"image/png","buffer":raw.getvalue()})
            expect(page.locator("#uploadStatus")).to_contain_text("Добавлено снимков")
            expect(page.locator("#photos button").first).to_be_visible()
            page.locator("#photos button").first.click()
            expect(page.locator("#viewer")).to_be_visible()
            page.locator("#pin").click()
            expect(page.locator("#cover")).to_be_visible()
            page.locator("#photos button").first.click()
            page.locator("#remove").click()
            expect(page.locator("#decision")).to_be_visible()
            expect(page.locator("#decision [data-cancel]")).to_be_focused()
            page.keyboard.press("Escape")
            expect(page.locator("#decision")).not_to_be_visible()
            expect(page.locator("#viewer")).to_be_visible()
            expect(page.locator("#remove")).to_be_focused()
            page.evaluate("""() => {
                const original = window.fetch;
                window.fetch = async (url, opts) => {
                    if (opts?.method === 'DELETE') {
                        window.fetch = original;
                        await new Promise(resolve => { window.releaseDelete = resolve; });
                    }
                    return original(url, opts);
                };
            }""")
            page.locator("#remove").click()
            page.locator("#decision [data-accept]").click()
            expect(page.locator("#viewer #activity")).to_contain_text("Удаляем снимок")
            expect(page.locator("#remove")).to_be_disabled()
            page.evaluate("window.releaseDelete()")
            expect(page.locator("#viewer")).not_to_be_visible()
            expect(page.locator("#uploadStatus")).to_contain_text("удалён")
            assert page.request.get(BASE+"/v1/admin").status==403
            page.locator("#signout").click()
            expect(page.locator("#signout")).not_to_be_visible()
            admin=login(page,0)
            expect(page.locator("#panelLink")).to_be_visible()
            page.locator("#panelLink").click()
            expect(page.locator("#panel")).to_be_visible()
            expect(page.locator("#member option")).to_have_count(6)
            page.locator("#member").select_option(user)
            page.locator("#memberQuota").fill("12")
            page.locator("#saveMemberQuota").click()
            expect(page.locator("#adminMessage")).to_have_text("Изменения сохранены.")
            expect(page.locator("#memberUsage")).to_contain_text("12")
            expect(page.locator("#panel")).not_to_have_attribute("inert","")
            page.locator("#uploads").uncheck()
            expect(page.locator("#uploads")).not_to_be_checked()
            expect(page.locator("#panel")).not_to_have_attribute("inert","")
            assert page.request.get(BASE+"/v1/admin").json()["settings"]["uploads"] is False
            page.locator("#uploads").check()
            expect(page.locator("#panel")).not_to_have_attribute("inert","")
            page.locator("#social").uncheck()
            page.locator("#decision [data-cancel]").click()
            expect(page.locator("#social")).to_be_checked()
            page.locator("#social").uncheck()
            with page.expect_response(lambda r: r.url.endswith("/v1/admin/settings") and r.request.method == "POST") as saved:
                page.locator("#decision [data-accept]").click()
            assert saved.value.ok
            expect(page.locator("#panel")).not_to_have_attribute("inert","")
            guest=browser.new_context()
            assert guest.request.get(BASE+"/v1/players").json()["players"]==[]
            guest.close()
            page.locator("#social").check()
            expect(page.locator("#panel")).not_to_have_attribute("inert","")
            assert page.request.get(BASE+"/v1/admin").json()["settings"]["social"] is True
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1"), f"overflow admin {width}"
            page.locator("#signout").click()
            expect(page.locator("#panelLink")).not_to_be_visible()
            expect(page.locator("#activity")).to_have_count(0)
            assert not errors,errors
            print(f"PASS Chromium {width}x{height}: guest, roster, profile, awards, 6 ratings, login, owner title/upload/cover/delete, admin quota and switches, logout, layout",flush=True)
            ctx.close()
        browser.close()
try:
    run()
finally:
    server.terminate()
    server.wait(timeout=10)
