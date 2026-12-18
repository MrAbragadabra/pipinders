#!/usr/bin/env python3
"""Build a static Pages artifact without copying repository internals."""
import argparse
import hashlib
import shutil
import tempfile
from pathlib import Path
from urllib.parse import unquote, urlsplit
from html.parser import HTMLParser
import re

if __package__:
    from .build_gallery import run as build_gallery
    from .achievement_translations import write_dictionary
    from .verify_site import verify
else:
    from build_gallery import run as build_gallery
    from achievement_translations import write_dictionary
    from verify_site import verify

ROOT = Path(__file__).resolve().parent.parent
TOP_FILES = {
    "index.html", "404.html", "gallery.html", "players.html", "privacy.html", "consent.html",
    "CNAME", ".nojekyll", "robots.txt", "sitemap.xml", "site.webmanifest",
}
TOP_DIRS = {"assets", "css", "js", "gallery", "resources"}
IMAGES = {".png", ".jpg", ".jpeg", ".webp", ".svg"}
ARCHIVES = {"BACAP.zip", "KSEPSP.zip", "pipinders-plushies.zip"}
SEASONS = {"season-1", "season-2"}


def permitted(path):
    parts = path.parts
    if len(parts) == 1:
        return parts[0] in TOP_FILES
    if any(part.startswith(".") for part in parts):
        return False
    suffix = path.suffix.lower()
    if parts[0] == "css":
        return suffix == ".css"
    if parts[0] == "js":
        return suffix == ".js"
    if parts[0] == "gallery":
        return (parts == ("gallery", "manifest.json") or
                len(parts) == 3 and parts[1] in SEASONS and
                suffix in IMAGES - {".svg"})
    if parts[0] == "resources":
        return len(parts) == 2 and parts[1] in ARCHIVES
    if parts[0] == "assets" and len(parts) >= 3:
        if parts[1] in {"images", "icons"}:
            return suffix in IMAGES
        if parts[1] == "fonts":
            return len(parts) == 3 and (suffix in {".woff", ".woff2"} or
                                        parts[2] == "Monocraft-LICENSE.txt")
        if parts[1] == "history":
            return len(parts) == 3 and parts[2] in {"season-1.json", "season-2.json"}
    return False


def copy_public(source, destination):
    if source.is_symlink() or not source.is_dir():
        raise SystemExit("Missing or unsafe site source")
    for name in TOP_FILES:
        if not (source / name).is_file():
            raise SystemExit(f"Missing public file: {name}")
    for name in TOP_DIRS:
        if not (source / name).is_dir():
            raise SystemExit(f"Missing public directory: {name}")
    for path in sorted(source.rglob("*")):
        relative = path.relative_to(source)
        if path.is_symlink():
            raise SystemExit(f"Symlink forbidden: {relative}")
        if path.is_dir():
            if relative.parts[0] not in TOP_DIRS or any(p.startswith(".") for p in relative.parts):
                raise SystemExit(f"Unexpected public directory: {relative}")
            continue
        if relative.name == ".gitkeep" and relative.parts[0] == "gallery":
            continue
        if not path.is_file() or not permitted(relative):
            raise SystemExit(f"Unexpected public file: {relative}")
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)


class References(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.urls = []

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        for key in ("href", "src", "poster"):
            if values.get(key):
                self.urls.append(values[key])
        if tag == "meta" and values.get("property") == "og:image":
            self.urls.append(values.get("content", ""))


def verify_links(root):
    def check(origin, value):
        url = urlsplit(value)
        if url.scheme and url.scheme not in {"http", "https"}:
            return
        if url.netloc and url.netloc != "pipinders.ru":
            return
        if not url.path:
            return
        path = unquote(url.path, errors="strict")
        candidate = (root / path.lstrip("/") if path.startswith("/") or url.netloc
                     else origin.parent / path).resolve()
        if candidate.is_dir():
            candidate /= "index.html"
        if not candidate.is_relative_to(root) or not candidate.is_file():
            raise SystemExit(f"Broken local reference in {origin.relative_to(root)}: {value}")

    for html in root.glob("*.html"):
        parser = References()
        parser.feed(html.read_text(encoding="utf-8"))
        for url in parser.urls:
            check(html, url)
    for css in (root / "css").rglob("*.css"):
        for match in re.finditer(r"""url\(\s*(['"]?)([^'")]+)\1\s*\)""",
                                 css.read_text(encoding="utf-8")):
            check(css, match.group(2).strip())


def build(source, destination):
    copy_public(source, destination)
    write_dictionary(source, destination / "assets/achievement-translations.json")
    build_gallery(destination)
    verify(destination)
    verify_links(destination.resolve())


def fingerprint(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*") if p.is_file()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-reproducible", action="store_true")
    args = parser.parse_args()
    output = ROOT / "_site"
    if output.is_symlink() or (output.exists() and not output.is_dir()):
        raise SystemExit("Refusing to replace unsafe _site")
    with tempfile.TemporaryDirectory(prefix="pipinders-build-", dir=ROOT) as temp:
        staged = Path(temp) / "site"
        staged.mkdir()
        build(ROOT / "site", staged)
        if args.check_reproducible:
            second = Path(temp) / "repeat"
            second.mkdir()
            build(ROOT / "site", second)
            if fingerprint(staged) != fingerprint(second):
                raise SystemExit("Builds differ")
            print("Reproducibility: identical file paths and SHA-256 contents")
        if output.exists():
            shutil.rmtree(output)
        staged.rename(output)
    print("Built _site")


if __name__ == "__main__":
    main()

