import tempfile
import unittest
from pathlib import Path

from tools.build_site import TOP_DIRS, TOP_FILES, copy_public, permitted


class PublicArtifactTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "source"
        self.destination = self.root / "output"
        self.source.mkdir()
        self.destination.mkdir()
        for name in TOP_FILES:
            (self.source / name).touch()
        for name in TOP_DIRS:
            (self.source / name).mkdir()

    def test_allowed_and_rejected_paths(self):
        for name in ("players.html", "js/players.js", "js/heads.js", "js/social.js", "css/players.css",
                     "js/scene/sky.js", "assets/history/season-1.json",
                     "resources/BACAP.zip", "gallery/season-1/001.png"):
            self.assertTrue(permitted(Path(name)), name)
        for name in ("players_api/service.py", "cloud/profiles/gateway.yaml", ".profiles-bridge-token",
                     "README.md", "js/.env", "assets/history/usercache.json",
                     "resources/private.zip", "assets/private/key.pem", "js/test.py"):
            self.assertFalse(permitted(Path(name)), name)

    def test_copy_does_not_publish_gitkeep(self):
        season = self.source / "gallery/season-1"
        season.mkdir()
        (season / ".gitkeep").touch()
        (season / "001.png").write_bytes(b"image")
        copy_public(self.source, self.destination)
        self.assertEqual((self.destination / "gallery/season-1/001.png").read_bytes(), b"image")
        self.assertFalse((self.destination / "gallery/season-1/.gitkeep").exists())

    def test_unknown_file_fails_closed(self):
        (self.source / "resources/private.zip").touch()
        with self.assertRaises(SystemExit):
            copy_public(self.source, self.destination)

    def test_symlink_fails_closed(self):
        try:
            (self.source / "js/link.js").symlink_to(self.source / "index.html")
        except OSError:
            self.skipTest("Symlink creation unavailable")
        with self.assertRaises(SystemExit):
            copy_public(self.source, self.destination)
