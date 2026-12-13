"""اختبارات من غير ما تحتاج حساب تليجرام.

شغل: python test_bridge.py
"""

import asyncio
import os
import tempfile
import unittest

from bridge import (
    BadImage,
    Bridge,
    Busy,
    Config,
    NoReply,
    NotConfigured,
    NotLoggedIn,
    Reply,
    collect_replies,
    format_reply,
)
from rxparse import parse_reply

RX_ANSWER = (
    'RX_BEGIN\n{"medicines":[{"name":"Augmentin 1g","strength":"1 جم","form":"أقراص",'
    '"dose":"قرص","frequency":"كل 12 ساعة","duration":"7 أيام"}],'
    '"unclear":["سطر مش مقروء"],"notes":"راجع الطبيب"}\nRX_END'
)


def make_config(**overrides):
    values = dict(
        api_id=123456,
        api_hash="a" * 32,
        session_path="/tmp/does-not-matter",
        timeout=0.3,
        quiet=0.05,
        extra_wait=0.2,
        max_messages=5,
        queue_wait=0.05,
    )
    values.update(overrides)
    return Config(**values)


class FakeMessenger:
    """Stand-in for TelethonMessenger: same five methods, no Telegram."""

    def __init__(self, replies=None, start_error=None, reply_delay=0.0):
        self.replies = list(replies or [])
        self.start_error = start_error
        self.reply_delay = reply_delay
        self.sent = []
        self.drains = 0
        self.starts = 0
        self.closes = 0

    async def start(self):
        self.starts += 1
        if self.start_error is not None:
            raise self.start_error

    async def drain(self):
        self.drains += 1

    async def send_photo(self, path, caption):
        self.sent.append((path, caption))
        return 4242

    async def next_message(self, timeout):
        if self.reply_delay:
            await asyncio.sleep(min(self.reply_delay, timeout))
            self.reply_delay = 0.0
        if not self.replies:
            await asyncio.sleep(timeout)
            return None
        return self.replies.pop(0)

    async def close(self):
        self.closes += 1


def temp_image():
    handle, path = tempfile.mkstemp(suffix=".jpg")
    os.write(handle, b"\xff\xd8\xff\xd9")
    os.close(handle)
    return path


class AskTests(unittest.TestCase):
    def setUp(self):
        self.image = temp_image()

    def tearDown(self):
        os.remove(self.image)

    def test_sends_once_and_joins_the_bot_messages(self):
        messenger = FakeMessenger([Reply(1, "أول رسالة", False), Reply(2, "تاني رسالة", False)])
        bridge = Bridge(make_config(), messenger)
        text = bridge.ask(self.image)
        self.assertEqual(text, "أول رسالة\nتاني رسالة")
        self.assertEqual(len(messenger.sent), 1)
        self.assertEqual(messenger.sent[0][0], self.image)
        self.assertIn("اقرا الروشتة", messenger.sent[0][1])
        self.assertEqual(messenger.drains, 1)
        bridge.close()

    def test_no_reply_raises_and_does_not_resend(self):
        messenger = FakeMessenger([])
        bridge = Bridge(make_config(timeout=0.05), messenger)
        with self.assertRaises(NoReply):
            bridge.ask(self.image)
        self.assertEqual(len(messenger.sent), 1, "المفروض الصورة تتبعت مرة واحدة بس")
        bridge.close()

    def test_missing_image_fails_before_sending(self):
        messenger = FakeMessenger([Reply(1, "مش المفروض", False)])
        bridge = Bridge(make_config(), messenger)
        with self.assertRaises(BadImage):
            bridge.ask("/no/such/file.jpg")
        self.assertEqual(messenger.sent, [])
        bridge.close()

    def test_media_only_reply_is_marked(self):
        messenger = FakeMessenger([Reply(1, "", True)])
        bridge = Bridge(make_config(), messenger)
        self.assertEqual(bridge.ask(self.image), "[مرفق]")
        bridge.close()

    def test_empty_reply_raises(self):
        messenger = FakeMessenger([Reply(1, "   ", False)])
        bridge = Bridge(make_config(), messenger)
        with self.assertRaises(NoReply):
            bridge.ask(self.image)
        bridge.close()

    def test_not_logged_in_propagates_without_sending(self):
        messenger = FakeMessenger([Reply(1, "x", False)], start_error=NotLoggedIn("مفيش جلسة"))
        bridge = Bridge(make_config(), messenger)
        with self.assertRaises(NotLoggedIn):
            bridge.ask(self.image)
        self.assertEqual(messenger.sent, [])
        bridge.close()

    def test_second_request_while_busy_raises_busy(self):
        messenger = FakeMessenger([Reply(1, "بطيء", False)], reply_delay=0.2)
        bridge = Bridge(make_config(timeout=0.5, queue_wait=0.02), messenger)

        async def run():
            return await asyncio.gather(
                bridge.ask_async(self.image),
                bridge.ask_async(self.image),
                return_exceptions=True,
            )

        results = asyncio.run(run())
        errors = [item for item in results if isinstance(item, Exception)]
        self.assertEqual(len(errors), 1)
        self.assertIsInstance(errors[0], Busy)
        self.assertEqual(len(messenger.sent), 1)

    def test_answer_parses_into_the_contract(self):
        messenger = FakeMessenger([Reply(1, RX_ANSWER, False)])
        bridge = Bridge(make_config(), messenger)
        parsed = parse_reply(bridge.ask(self.image))
        self.assertTrue(parsed["ok"])
        self.assertEqual(parsed["medicines"][0]["name"], "Augmentin 1g")
        self.assertEqual(parsed["unclear"], ["سطر مش مقروء"])
        self.assertEqual(parsed["notes"], "راجع الطبيب")
        bridge.close()


class CollectTests(unittest.TestCase):
    def run_collect(self, inbox, **kwargs):
        options = dict(timeout=0.2, quiet=0.05, extra_wait=0.2, max_messages=10)
        options.update(kwargs)
        return asyncio.run(collect_replies(inbox, **options))

    def test_raises_when_nothing_arrives(self):
        async def inbox(timeout):
            await asyncio.sleep(timeout)
            return None

        with self.assertRaises(NoReply):
            self.run_collect(inbox)

    def test_stops_at_max_messages(self):
        items = [(0.0, Reply(i, "رسالة %d" % i, False)) for i in range(10)]

        async def inbox(timeout):
            if not items:
                await asyncio.sleep(timeout)
                return None
            gap, reply = items.pop(0)
            await asyncio.sleep(gap)
            return reply

        replies = self.run_collect(inbox, max_messages=3)
        self.assertEqual(len(replies), 3)

    def test_stops_when_the_chat_goes_quiet(self):
        items = [(0.0, Reply(1, "أول", False)), (0.5, Reply(2, "متأخر", False))]

        async def inbox(timeout):
            if not items:
                await asyncio.sleep(timeout)
                return None
            gap, reply = items[0]
            if gap > timeout:
                await asyncio.sleep(timeout)
                items[0] = (gap - timeout, reply)
                return None
            await asyncio.sleep(gap)
            items.pop(0)
            return reply

        replies = self.run_collect(inbox, quiet=0.05)
        self.assertEqual([item.text for item in replies], ["أول"])

    def test_collects_messages_that_arrive_close_together(self):
        items = [(0.0, Reply(1, "أول", False)), (0.01, Reply(2, "تاني", False))]

        async def inbox(timeout):
            if not items:
                await asyncio.sleep(timeout)
                return None
            gap, reply = items.pop(0)
            await asyncio.sleep(gap)
            return reply

        replies = self.run_collect(inbox, quiet=0.1)
        self.assertEqual([item.text for item in replies], ["أول", "تاني"])


class FormatTests(unittest.TestCase):
    def test_strips_and_skips_blanks(self):
        text = format_reply([Reply(1, "  أهلا  ", False), Reply(2, "", False), Reply(3, "باي", False)])
        self.assertEqual(text, "أهلا\nباي")

    def test_media_only_becomes_a_marker(self):
        self.assertEqual(format_reply([Reply(1, "", True)]), "[مرفق]")

    def test_nothing_at_all_raises(self):
        with self.assertRaises(NoReply):
            format_reply([])


class ConfigTests(unittest.TestCase):
    def write_env(self, body):
        handle, path = tempfile.mkstemp(suffix=".env")
        with os.fdopen(handle, "w", encoding="utf-8") as fh:
            fh.write(body)
        self.addCleanup(os.remove, path)
        return path

    def test_reads_values_and_defaults(self):
        path = self.write_env(
            "# تعليق\nTG_API_ID=1234567\nTG_API_HASH=%s\nTG_TIMEOUT=90\nTG_AS_FILE=1\n" % ("b" * 32)
        )
        config = Config.from_env(path)
        self.assertEqual(config.api_id, 1234567)
        self.assertEqual(config.timeout, 90.0)
        self.assertTrue(config.as_file)
        self.assertEqual(config.bot, "@instinct_telegram_bot")
        self.assertEqual(config.quiet, 2.5)
        self.assertTrue(config.session_path.endswith("instinct_bridge"))

    def test_missing_credentials_say_what_is_missing(self):
        path = self.write_env("TG_API_ID=\nTG_API_HASH=\n")
        with self.assertRaises(NotConfigured) as caught:
            Config.from_env(path)
        self.assertIn("TG_API_ID", str(caught.exception))

    def test_api_id_must_be_a_number(self):
        path = self.write_env("TG_API_ID=abc\nTG_API_HASH=%s\n" % ("c" * 32))
        with self.assertRaises(NotConfigured):
            Config.from_env(path)

    def test_hash_must_look_like_a_hash(self):
        path = self.write_env("TG_API_ID=123\nTG_API_HASH=short\n")
        with self.assertRaises(NotConfigured):
            Config.from_env(path)


if __name__ == "__main__":
    unittest.main(verbosity=2)
