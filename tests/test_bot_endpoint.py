"""The bot engine of /extract-text, with the Telegram round trip stubbed.

Run: python tests/test_bot_endpoint.py
"""

import io
import os
import sys
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKEND_DIR = os.path.join(REPO_ROOT, "backend")
BRIDGE_DIR = os.path.join(REPO_ROOT, "bridge")
for path in (BACKEND_DIR, BRIDGE_DIR):
    if path not in sys.path:
        sys.path.insert(0, path)

import rx_bot  # noqa: E402
from bridge import BridgeError, Busy, NoReply, NotLoggedIn  # noqa: E402
from rxparse import parse_reply  # noqa: E402

import app as roshtaty  # noqa: E402

RX_ANSWER = (
    'RX_BEGIN\n{"medicines":[{"name":"Augmentin 1g","strength":"1 جم","form":"أقراص",'
    '"dose":"قرص","frequency":"كل 12 ساعة","duration":"7 أيام"}],'
    '"unclear":["سطر مش مقروء"],"notes":"راجع الطبيب"}\nRX_END'
)
PLAIN_ANSWER = "معلش، الصورة مش واضحة. جرب تصورها تاني في نور أحسن."


class FakeBridge:
    """Stands in for bridge.Bridge: records the path, returns a fixed answer."""

    def __init__(self, answer=RX_ANSWER, error=None):
        self.answer = answer
        self.error = error
        self.paths = []

    def ask(self, path):
        self.paths.append(path)
        if self.error is not None:
            raise self.error
        return self.answer


class BotEngineTests(unittest.TestCase):
    def setUp(self):
        self.saved = (
            rx_bot._bridge,
            rx_bot._parse_reply,
            rx_bot._bridge_error_class,
            rx_bot._loaded,
            rx_bot._unavailable_reason,
        )
        rx_bot._parse_reply = parse_reply
        rx_bot._bridge_error_class = BridgeError
        rx_bot._loaded = True
        self.client = roshtaty.app.test_client()

    def tearDown(self):
        (
            rx_bot._bridge,
            rx_bot._parse_reply,
            rx_bot._bridge_error_class,
            rx_bot._loaded,
            rx_bot._unavailable_reason,
        ) = self.saved

    def post(self, bridge, filename="rx.jpg"):
        rx_bot._bridge = bridge
        data = {
            "image": (io.BytesIO(b"\xff\xd8\xff\xd9"), filename),
            "ocr_engine": "telegram",
        }
        return self.client.post("/extract-text", data=data, content_type="multipart/form-data")

    def test_bot_answer_comes_back_structured(self):
        bridge = FakeBridge()
        response = self.post(bridge)
        self.assertEqual(response.status_code, 200)

        body = response.get_json()
        self.assertTrue(body["success"])
        self.assertEqual(body["ocr_engine"], "telegram")
        self.assertEqual(body["medicines"][0]["name"], "Augmentin 1g")
        self.assertEqual(body["medicines"][0]["dose"], "قرص")
        self.assertEqual(body["medicines"][0]["instructions"], "")
        self.assertTrue(body["rx"]["ok"])
        self.assertEqual(body["rx"]["unclear"], ["سطر مش مقروء"])
        self.assertIn("RX_BEGIN", body["raw_text"])
        self.assertEqual(body["patient"], {})

        self.assertEqual(len(bridge.paths), 1)
        self.assertFalse(os.path.exists(bridge.paths[0]),
                         "the uploaded photo is removed once the answer is in")

    def test_answer_in_another_shape_keeps_the_raw_text(self):
        response = self.post(FakeBridge(answer=PLAIN_ANSWER))
        self.assertEqual(response.status_code, 200)

        body = response.get_json()
        self.assertTrue(body["success"])
        self.assertEqual(body["medicines"], [])
        self.assertFalse(body["rx"]["ok"])
        self.assertEqual(body["raw_text"], PLAIN_ANSWER)
        self.assertTrue(body["rx"]["raw"])

    def test_no_reply_is_a_timeout(self):
        response = self.post(FakeBridge(error=NoReply("مردش")))
        self.assertEqual(response.status_code, 504)
        self.assertEqual(response.get_json()["code"], "bot_timeout")
        self.assertFalse(response.get_json()["success"])

    def test_second_upload_while_busy(self):
        response = self.post(FakeBridge(error=Busy("مشغول")))
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.get_json()["code"], "bot_busy")

    def test_missing_session_says_the_engine_is_unavailable(self):
        response = self.post(FakeBridge(error=NotLoggedIn("مفيش جلسة")))
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.get_json()["code"], "ocr_engine_unavailable")

    def test_without_a_bridge_the_endpoint_does_not_try(self):
        rx_bot._unavailable_reason = "بوت تليجرام مش متظبط على الجهاز ده"
        response = self.post(None)
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.get_json()["code"], "ocr_engine_unavailable")
        self.assertIn("مش متظبط", response.get_json()["error"])

    def test_validation_still_runs_before_the_bot(self):
        bridge = FakeBridge()
        response = self.post(bridge, filename="rx.exe")
        self.assertEqual(response.status_code, 415)
        self.assertEqual(bridge.paths, [], "nothing is sent for a rejected file")

    def test_health_lists_the_bot_when_it_is_available(self):
        rx_bot._bridge = FakeBridge()
        body = self.client.get("/api/health").get_json()
        self.assertIn("telegram", body["ocr_engines"])

    def test_health_hides_the_bot_when_it_is_not(self):
        rx_bot._bridge = None
        rx_bot._unavailable_reason = "مش متاح"
        body = self.client.get("/api/health").get_json()
        self.assertNotIn("telegram", body["ocr_engines"])

    def test_the_bot_engine_works_with_no_tesseract_installed(self):
        """No Tesseract anywhere: the bot engine still answers, health still lists it."""
        saved = roshtaty.tesseract_available
        roshtaty.tesseract_available = lambda: False
        rx_bot._bridge = FakeBridge()
        try:
            engines = self.client.get("/api/health").get_json()["ocr_engines"]
            self.assertEqual(engines, ["telegram"],
                             "with no Tesseract the bot is the only engine on offer")

            response = self.post(FakeBridge())
            self.assertEqual(response.status_code, 200)
            body = response.get_json()
            self.assertTrue(body["success"])
            self.assertEqual(body["medicines"][0]["name"], "Augmentin 1g")
        finally:
            roshtaty.tesseract_available = saved

    def test_tesseract_requests_still_say_it_is_missing(self):
        """Anyone without Tesseract who asks for it gets the same 503 as before."""
        saved = roshtaty.tesseract_available
        roshtaty.tesseract_available = lambda: False
        try:
            rx_bot._bridge = FakeBridge()
            data = {
                "image": (io.BytesIO(b"\xff\xd8\xff\xd9"), "rx.jpg"),
                "ocr_engine": "tesseract",
            }
            response = self.client.post("/extract-text", data=data,
                                        content_type="multipart/form-data")
            self.assertEqual(response.status_code, 503)
            self.assertEqual(response.get_json()["code"], "ocr_engine_unavailable")
        finally:
            roshtaty.tesseract_available = saved

    def test_health_still_reports_tesseract_when_it_is_there(self):
        saved = roshtaty.tesseract_available
        roshtaty.tesseract_available = lambda: True
        try:
            rx_bot._bridge = FakeBridge()
            engines = self.client.get("/api/health").get_json()["ocr_engines"]
            self.assertIn("tesseract", engines)
            self.assertIn("telegram", engines)
        finally:
            roshtaty.tesseract_available = saved

    def test_the_table_script_is_served_from_the_bridge_folder(self):
        response = self.client.get("/bridge/rx_render.js")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"RxRender", response.data)


if __name__ == "__main__":
    unittest.main(verbosity=2)
