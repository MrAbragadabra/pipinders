"""No external calls or live applicant data are used in these tests."""
import base64
import io
import json
import os
import unittest
from contextlib import redirect_stdout
from email import policy
from email.parser import BytesParser
from urllib.error import HTTPError
from unittest.mock import patch

import index

class MinecraftLookupTests(unittest.TestCase):
    def test_upstream_results_cache_and_budget(self):
        with (patch.object(index, "lookup_cache", index.OrderedDict()),
              patch.object(index, "lookup_requests", index.deque()),
              patch.object(index, "urlopen") as upstream):
            upstream.return_value.__enter__.return_value.read.return_value = json.dumps(
                {"name": "TestPlayer", "id": "a" * 32}).encode()
            self.assertEqual(index.minecraft_profile("TestPlayer", "test-ip"), "found")
            self.assertEqual(index.minecraft_profile("TESTPLAYER", "test-ip"), "found")
            self.assertEqual(upstream.call_count, 1)
            upstream.side_effect = HTTPError("https://example.invalid", 404, "missing", {}, None)
            self.assertEqual(index.minecraft_profile("MissingName", "test-ip"), "missing")
            upstream.side_effect = HTTPError("https://example.invalid", 429, "slow down", {}, None)
            for suffix in range(5):
                self.assertEqual(index.minecraft_profile(f"Player{suffix}", "test-ip"), "unavailable")
            self.assertEqual(upstream.call_count, 6)


class HandlerTests(unittest.TestCase):
    def setUp(self):
        self.data = dict(nickname="TestPlayer", contact="@test_player", email="player@example.test",
                         about="Тестовая анкета.\nЛюблю строить.", website="",
                         captchaToken="test-token", rules=True, privacy=True)
        env = patch.dict(os.environ, {"SMTP_PASSWORD": "fake", "SMARTCAPTCHA_SERVER_KEY": "fake"}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.captcha = patch.object(index, "verify_captcha", return_value=True).start()
        self.mail = patch.object(index, "send_mail").start()
        self.lookup = patch.object(index, "minecraft_profile", return_value="found").start()
        self.addCleanup(patch.stopall)

    def event(self, **overrides):
        return {"headers": {"Origin": "https://pipinders.ru", "Content-Type": "application/json"},
                "httpMethod": "POST", "body": json.dumps(self.data),
                "requestContext": {"identity": {"sourceIp": "192.0.2.1"}}, **overrides}

    def call(self, status, **overrides):
        response = index.handler(self.event(**overrides), None)
        self.assertEqual(response["statusCode"], status)
        self.assertEqual(response["headers"]["Cache-Control"], "no-store")
        return response

    def test_valid(self):
        reply = json.loads(self.call(200)["body"])
        self.assertRegex(reply["id"], r"^[A-F0-9]{12}$")
        self.captcha.assert_called_once_with("test-token", "192.0.2.1")
        self.mail.assert_called_once_with({k:self.data[k] for k in ("nickname","contact","email","about")}, reply["id"])

    def test_base64(self):
        body = base64.b64encode(json.dumps(self.data).encode()).decode()
        self.call(200, body=body, isBase64Encoded=True)

    def test_origins_and_methods(self):
        self.assertEqual(self.call(204, httpMethod="OPTIONS")["body"], "")
        self.call(405, httpMethod="DELETE")
        response = self.call(403, headers={"Origin":"https://evil.invalid"})
        self.assertNotIn("Access-Control-Allow-Origin", response["headers"])
        self.call(415, headers={"Origin":"https://pipinders.ru","Content-Type":"text/plain"})
        self.mail.assert_not_called()

    def test_profile_lookup_and_application_fallback(self):
        unknown = self.call(200, httpMethod="GET", queryStringParameters={"nickname": "TestPlayer"})
        self.assertEqual(json.loads(unknown["body"]), {"status": "found"})
        self.call(400, httpMethod="GET", queryStringParameters={"nickname": "https://invalid"})
        self.lookup.return_value = "missing"
        self.assertEqual(json.loads(self.call(422)["body"])["error"], "minecraft_not_found")
        self.mail.assert_not_called()
        self.lookup.return_value = "unavailable"
        self.call(200)
        self.assertTrue(self.mail.call_args.args[0]["review_nickname"])

    def test_validation(self):
        original = dict(self.data)
        for key, value in [("nickname","a\nb"),("contact","hello\nBcc: other"),("about","short"),
                           ("website","bot"),("rules",False),("privacy",False),("captchaToken",None)]:
            self.data = dict(original, **{key:value})
            with self.subTest(key=key):
                self.call(400)
        self.call(413, body="x"*(index.MAX_BODY+1))
        self.call(400, body="bad base64", isBase64Encoded=True)
        self.captcha.assert_not_called()
        self.mail.assert_not_called()

    def test_captcha_fail_closed(self):
        self.captcha.return_value = False
        self.call(403)
        self.captcha.side_effect = TimeoutError("do not log token")
        with redirect_stdout(io.StringIO()) as log:
            self.call(503)
        self.assertNotIn("do not log token", log.getvalue())
        self.mail.assert_not_called()

    def test_requires_valid_reply_address(self):
        for value in (None, '', 'not-an-email', 'one@example.test,two@example.test',
                      'one@example.test\r\nBcc: other@example.test', 'a..b@example.test'):
            with self.subTest(value=value):
                self.data["email"] = value
                self.assertEqual(json.loads(self.call(400)["body"])["error"], "email")
        self.data.pop("email")
        self.call(400)
        self.captcha.assert_not_called()
        self.mail.assert_not_called()

    def test_missing_secret(self):
        del os.environ["SMTP_PASSWORD"]
        self.call(503)
        self.captcha.assert_not_called()
        self.mail.assert_not_called()

    def test_mail_failure(self):
        self.mail.side_effect = RuntimeError("private SMTP response")
        with redirect_stdout(io.StringIO()) as log:
            self.call(503)
        self.assertNotIn("private SMTP response", log.getvalue())


class MailTests(unittest.TestCase):
    def test_multipart_escape_and_palette(self):
        data = {"nickname":"TestPlayer","contact":"<img src=x onerror=alert(1)>","email":"player@example.test",
                "about":"Первая строка\r\n<script>alert(1)</script>\n& < >"}
        message = BytesParser(policy=policy.default).parsebytes(index.build_message(data,"ABC123ABC123").as_bytes())
        self.assertEqual(message.get_content_type(),"multipart/alternative")
        plain = message.get_body(("plain",)).get_content()
        html = message.get_body(("html",)).get_content()
        self.assertIn(data["contact"],plain)
        self.assertIn("&lt;img",html)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;",html)
        self.assertNotIn("<script>",html)
        self.assertNotIn("<img",html)
        self.assertIn("Первая строка<br>",html)
        self.assertIn("#ffc446",html)
        self.assertIn("#11121b",html)
        self.assertIn("24.11.2026",plain)
        self.assertIn("24.11.2026",html)
        self.assertEqual(str(message["To"]),index.MAILBOX)
        self.assertEqual(str(message["Reply-To"]),data["email"])
        self.assertIn(data["email"],plain)
        self.assertIn(data["email"],html)

    def test_smtp_tls_and_recipient(self):
        with patch.dict(os.environ, {"SMTP_PASSWORD":"fake"}), patch.object(index.smtplib,"SMTP_SSL") as smtp:
            conn = smtp.return_value.__enter__.return_value
            conn.send_message.return_value = {}
            data = {"nickname":"TestPlayer","contact":"@demo","email":"player@example.test","about":"Тестовый текст."}
            index.send_mail(data,"TEST")
            smtp.assert_called_once()
            self.assertEqual(smtp.call_args.args,("smtp.timeweb.ru",465))
            self.assertIsNotNone(smtp.call_args.kwargs["context"])
            conn.login.assert_called_once_with(index.MAILBOX,"fake")
            conn.send_message.assert_called_once()
            conn.send_message.return_value = {index.MAILBOX:(550,b"rejected")}
            with self.assertRaises(RuntimeError):
                index.send_mail(data,"TEST")

    def test_captcha_host_check(self):
        for result, expected in [({"status":"ok","host":"pipinders.ru"},True),
                                 ({"status":"ok","host":"https://www.pipinders.ru/"},True),
                                 ({"status":"ok","host":"pipinders.ru.evil.invalid"},False),
                                 ({"status":"failed","host":"pipinders.ru"},False)]:
            with self.subTest(result=result), patch.dict(os.environ,{"SMARTCAPTCHA_SERVER_KEY":"fake"}), patch.object(index,"urlopen") as url:
                url.return_value.__enter__.return_value.read.return_value = json.dumps(result).encode()
                self.assertEqual(index.verify_captcha("test","192.0.2.1"),expected)


if __name__ == "__main__":
    unittest.main()
