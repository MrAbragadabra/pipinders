"""Real Chromium regression tests against an isolated, built Pages site."""
import sys
import threading
from datetime import datetime, timezone
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from xml.etree import ElementTree

from playwright.sync_api import sync_playwright, expect

ROOT = Path(sys.argv[1]).resolve()
BEFORE = datetime(2026, 12, 18, 11, tzinfo=timezone.utc)
AFTER = datetime(2026, 12, 21, 12, tzinfo=timezone.utc)
CAPTCHA = """window.smartCaptcha = {
    render(el, opts) { window.mockSolve = () => opts.callback('mock-token'); return 1; },
    subscribe() {}, getResponse() { return 'mock-token'; }, reset() {}
}; window.pipindersCaptchaInit();"""
CORS = {"access-control-allow-origin": "*",
        "access-control-allow-methods": "GET, POST, OPTIONS",
        "access-control-allow-headers": "content-type"}


class PagesHandler(SimpleHTTPRequestHandler):
    def send_error(self, code, message=None, explain=None):
        if code == 404:
            content = (ROOT / "404.html").read_bytes()
            self.send_response(404)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(content)
        else:
            super().send_error(code, message, explain)

    def log_message(self, *_):
        pass


def test_site(browser, base):
    for width, height in ((1440, 900), (768, 1024), (390, 844)):
        context = browser.new_context(viewport={"width": width, "height": height},
                                      locale="ru-RU", permissions=["clipboard-read", "clipboard-write"])
        posts = []
        errors = []
        failed = []
        expected_missing = base + "/missing-page"

        def intercept(route):
            req = route.request
            url = urlsplit(req.url)
            if req.url.startswith(base + "/"):
                if req.method not in ("GET", "HEAD"):
                    route.abort()
                else:
                    route.continue_()
            elif url.hostname == "smartcaptcha.cloud.yandex.ru" and url.path == "/captcha.js":
                route.fulfill(content_type="application/javascript", body=CAPTCHA)
            elif url.hostname == "api.mcstatus.io":
                route.fulfill(json={"online": True, "players": {"online": 3, "max": 8}}, headers=CORS)
            elif url.hostname == "functions.yandexcloud.net":
                if req.method == "OPTIONS":
                    route.fulfill(status=204, headers=CORS)
                elif req.method == "GET" and parse_qs(url.query).get("nickname") == ["TestPlayer"]:
                    route.fulfill(json={"status": "found"}, headers=CORS)
                elif req.method == "POST":
                    posts.append(req.post_data_json)
                    route.fulfill(json={"ok": True, "id": "test-only"}, headers=CORS)
                else:
                    route.abort()
            else:
                route.abort()  # No requests to production or any other external service.

        context.route("**/*", intercept)
        page = context.new_page()
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.on("response", lambda r: failed.append((r.status, r.url))
                if r.url.startswith(base + "/") and r.status >= 400 and r.url != expected_missing else None)
        page.clock.set_fixed_time(BEFORE)
        page.goto(base + "/")
        expect(page.locator("#countdown")).to_be_visible()
        expect(page.locator("#days")).to_have_text("01")
        expect(page.locator("#launch-passed")).not_to_be_visible()
        expect(page.locator(".world-canvas")).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
        expect(page.locator(".reel .frames a:nth-child(2)")).to_be_visible()
        href = page.locator(".reel .frames a:nth-child(2)").get_attribute("href")
        assert href.startswith("/gallery.html#season-")

        page.clock.set_fixed_time(AFTER)
        page.reload()
        expect(page.locator("#launch-heading")).to_have_text("Сезон открыт!")
        expect(page.locator("#countdown")).not_to_be_visible()
        expect(page.locator("#season-days")).to_have_text("2")
        expect(page.locator("#season-status")).to_have_text("Сервер онлайн")
        expect(page.locator("#season-players")).to_have_text("3 / 8")
        page.locator("#season-copy").click()
        expect(page.locator("#season-copy-note")).to_have_text("Адрес скопирован!")
        assert page.evaluate("navigator.clipboard.readText()") == "mc.pipinders.ru"
        assert "Третий сезон открыт" in page.title()

        # Both theme choices and their runtime assets; no draft exists yet.
        picker = page.locator("[data-theme-picker]").first
        picker.select_option("overworld")
        expect(page.locator("html")).to_have_attribute("data-theme", "overworld")
        expect(page.locator("#winter-snow")).to_have_count(0)
        page.locator("[data-theme-picker]").first.select_option("winter")
        expect(page.locator("html")).to_have_attribute("data-theme", "winter")
        expect(page.locator("#winter-snow")).to_have_count(1)
        expect(page.locator("#title-snow")).to_have_count(1)

        # Start and close the real canvas game.
        page.locator(".flight-trigger").click()
        expect(page.locator("#flight")).to_be_visible(timeout=15000)
        page.keyboard.press("Escape")
        expect(page.locator("#flight")).not_to_be_visible(timeout=15000)

        # The real form JS receives mocked captcha and API responses.
        expect(page.locator("#apply-submit")).to_be_disabled()
        page.wait_for_function("typeof window.mockSolve === 'function'")
        page.evaluate("window.mockSolve()")
        expect(page.locator("#apply-submit")).to_be_enabled()
        page.locator("#apply-submit").click()
        assert not posts, "Invalid form must not submit"
        page.locator("#nickname").fill("TestPlayer")
        picker.select_option("overworld")
        expect(page.locator("#decision")).to_be_visible()
        page.locator("#decision [data-cancel]").click()
        expect(picker).to_have_value("winter")
        expect(page.locator("#nickname")).to_have_value("TestPlayer")
        expect(page.locator("#nickname-lookup")).to_have_attribute("data-state", "found")
        page.locator("#contact").fill("mock@example.invalid")
        page.locator("#about-player").fill("Local regression test only")
        page.locator("#rules-ok").check()
        page.locator("#privacy-ok").check()
        page.locator("#apply-submit").click()
        expect(page.locator("#application-email")).to_be_focused()
        expect(page.locator("#application-email-error")).to_be_visible()
        assert not posts, "Application without email must not submit"
        page.locator("#application-email").fill("reply@example.invalid")
        page.locator("#apply-submit").click()
        expect(page.locator("#form-status")).to_contain_text("test-only")
        assert len(posts) == 1 and posts[0]["captchaToken"] == "mock-token"
        assert posts[0]["email"] == "reply@example.invalid"
        assert posts[0]["nickname"] == "TestPlayer" and posts[0]["rules"] and posts[0]["privacy"]

        # A homepage reel deep link opens the original screenshot.
        page.goto(base + href)
        expect(page.locator("#gallery-lightbox")).to_be_visible()
        original = page.locator("#gallery-lightbox-original").get_attribute("href")
        assert original.startswith(base + "/gallery/")
        assert page.request.get(original).ok
        page.keyboard.press("Escape")
        expect(page.locator("#gallery-lightbox")).not_to_be_visible()

        for path in ("/privacy.html", "/consent.html"):
            response = page.goto(base + path)
            assert response.ok
            expect(page.locator("main")).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
            assert page.locator('link[rel="canonical"]').get_attribute("href") == "https://pipinders.ru" + path

        response = page.goto(expected_missing)
        assert response.status == 404
        expect(page.get_by_role("heading", name="Вы погибли!")).to_be_visible()
        expect(page.get_by_role("link", name="Возродиться")).to_have_attribute("href", "/")
        assert not errors, errors
        assert not failed, failed
        print(f"PASS Chromium {width}x{height}: launch, status, clipboard, themes, game, mocked form, deep link, legal, 404, resource errors")
        context.close()

    with browser.new_context() as context:
        for path in ("/robots.txt", "/sitemap.xml", "/site.webmanifest",
                     "/assets/icons/favicon.svg", "/assets/icons/favicon-32.png",
                     "/assets/icons/apple-touch-icon.png"):
            assert context.request.get(base + path).ok, path
        sitemap = ElementTree.fromstring(context.request.get(base + "/sitemap.xml").body())
        for loc in sitemap.findall(".//{*}loc"):
            assert context.request.get(base + urlsplit(loc.text).path).ok, loc.text
        manifest = context.request.get(base + "/site.webmanifest").json()
        for icon in manifest["icons"]:
            assert context.request.get(base + icon["src"]).ok, icon
        assert "Sitemap:" in context.request.get(base + "/robots.txt").text()
        print("PASS metadata, sitemap, robots, manifest and icons")


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(PagesHandler, directory=str(ROOT)))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            test_site(browser, f"http://127.0.0.1:{server.server_port}")
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
