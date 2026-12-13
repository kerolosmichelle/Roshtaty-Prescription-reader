"""Instinct Telegram bridge.

Sends an image from the user's own Telegram account to the Instinct bot and
returns the bot's reply text.  The Roshtaty Flask site calls ``Bridge().ask(path)``.

Nothing secret is printed or logged here: the api_id, api_hash and the session
file stay in the local .env / session folder on the user's machine.
"""

from __future__ import annotations

import asyncio
import os
import re
import threading
from dataclasses import dataclass
from typing import List, NamedTuple, Optional

DEFAULT_BOT = "@instinct_telegram_bot"
DEFAULT_CAPTION = "اقرا الروشتة اللي في الصورة دي وابعتلي الرد بالشكل المتفق عليه."

HERE = os.path.dirname(os.path.abspath(__file__))


# ---------------------------------------------------------------- errors ----

class BridgeError(RuntimeError):
    """Base class for every failure the site may want to show."""


class NotConfigured(BridgeError):
    """Missing or invalid values in .env, or telethon is not installed."""


class NotLoggedIn(BridgeError):
    """The session file is missing or the login was revoked."""


class BadImage(BridgeError):
    """The image path does not point at a readable file."""


class Busy(BridgeError):
    """Another image is still waiting for its reply."""


class NoReply(BridgeError):
    """The bot did not answer in time."""


class Reply(NamedTuple):
    id: int
    text: str
    has_media: bool


# ---------------------------------------------------------------- config ----

def _read_env_file(path: str) -> dict:
    """Tiny .env reader: KEY=VALUE lines, # comments, optional quotes."""
    values = {}
    if not os.path.isfile(path):
        return values
    with open(path, "r", encoding="utf-8-sig") as handle:
        for line in handle:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            if line.lower().startswith("export "):
                line = line[7:]
            key, _, value = line.partition("=")
            key = key.strip()
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            if key:
                values[key] = value
    return values


def _number(raw: Optional[str], default: float, name: str) -> float:
    if raw is None or str(raw).strip() == "":
        return default
    try:
        return float(str(raw).strip())
    except ValueError:
        raise NotConfigured("%s لازم يكون رقم، والقيمة اللي في .env هي: %s" % (name, raw))


def _flag(raw: Optional[str], default: bool = False) -> bool:
    if raw is None or str(raw).strip() == "":
        return default
    return str(raw).strip().lower() in ("1", "true", "yes", "on", "نعم")


@dataclass
class Config:
    api_id: int
    api_hash: str
    session_path: str
    bot: str = DEFAULT_BOT
    caption: str = DEFAULT_CAPTION
    timeout: float = 180.0
    quiet: float = 2.5
    extra_wait: float = 30.0
    max_messages: int = 12
    queue_wait: float = 30.0
    as_file: bool = False

    @classmethod
    def from_env(cls, env_path: Optional[str] = None) -> "Config":
        env_path = env_path or os.path.join(HERE, ".env")
        file_values = _read_env_file(env_path)

        def get(name: str, default: Optional[str] = None) -> Optional[str]:
            value = os.environ.get(name)
            if value is None or value == "":
                value = file_values.get(name)
            if value is None or value == "":
                return default
            return value

        api_id_raw = (get("TG_API_ID") or "").strip()
        api_hash = (get("TG_API_HASH") or "").strip()
        missing = [name for name, value in (("TG_API_ID", api_id_raw), ("TG_API_HASH", api_hash)) if not value]
        if missing:
            raise NotConfigured(
                "ناقص في ملف .env: %s. املا القيم من my.telegram.org." % " و ".join(missing)
            )
        try:
            api_id = int(api_id_raw)
        except ValueError:
            raise NotConfigured("TG_API_ID لازم يكون رقم زي 1234567، والقيمة اللي في .env هي: %s" % api_id_raw)
        if not re.fullmatch(r"[0-9a-fA-F]{20,}", api_hash):
            raise NotConfigured("TG_API_HASH شكله غلط. انسخه زي ما هو من my.telegram.org من غير مسافات.")

        session = get("TG_SESSION", "session/instinct_bridge")
        if not os.path.isabs(session):
            session = os.path.join(HERE, session)

        return cls(
            api_id=api_id,
            api_hash=api_hash,
            session_path=session,
            bot=get("TG_BOT", DEFAULT_BOT),
            caption=get("TG_CAPTION", DEFAULT_CAPTION),
            timeout=_number(get("TG_TIMEOUT"), 180.0, "TG_TIMEOUT"),
            quiet=_number(get("TG_QUIET"), 2.5, "TG_QUIET"),
            extra_wait=_number(get("TG_EXTRA_WAIT"), 30.0, "TG_EXTRA_WAIT"),
            max_messages=int(_number(get("TG_MAX_MESSAGES"), 12, "TG_MAX_MESSAGES")),
            queue_wait=_number(get("TG_QUEUE_WAIT"), 30.0, "TG_QUEUE_WAIT"),
            as_file=_flag(get("TG_AS_FILE"), False),
        )


# ------------------------------------------------------------- messenger ----

class TelethonMessenger:
    """Talks to Telegram: sends one photo, then hands back the replies."""

    def __init__(self, config: Config):
        self.config = config
        self._client = None
        self._bot = None
        self._bot_id = None
        self._queue = None

    async def start(self) -> None:
        if self._client is not None:
            return
        try:
            from telethon import TelegramClient, events
        except ImportError:
            raise NotConfigured("مكتبة telethon مش متثبتة. شغل: pip install -r requirements.txt")

        folder = os.path.dirname(self.config.session_path)
        if folder:
            os.makedirs(folder, exist_ok=True)

        client = TelegramClient(
            self.config.session_path, self.config.api_id, self.config.api_hash
        )
        await client.connect()
        try:
            authorized = await client.is_user_authorized()
        except Exception:
            await client.disconnect()
            raise
        if not authorized:
            await client.disconnect()
            raise NotLoggedIn("مفيش جلسة مسجلة على الجهاز ده. شغل python login.py مرة واحدة.")

        self._client = client
        self._bot = await client.get_input_entity(self.config.bot)
        self._bot_id = getattr(self._bot, "user_id", None)
        self._queue = asyncio.Queue()

        async def on_new_message(event):
            if event.out:
                return
            if self._bot_id is not None and event.chat_id != self._bot_id:
                return
            message = event.message
            if message is None:
                return
            text = (message.text or "").strip()
            has_media = message.media is not None
            if not text and not has_media:
                return
            await self._queue.put(Reply(id=message.id, text=text, has_media=has_media))

        client.add_event_handler(on_new_message, events.NewMessage(incoming=True))

    async def drain(self) -> None:
        """Drop anything left over from an earlier, timed-out request."""
        if self._queue is None:
            return
        while not self._queue.empty():
            self._queue.get_nowait()

    async def send_photo(self, path: str, caption: str) -> int:
        sent = await self._client.send_file(
            self._bot, path, caption=caption, force_document=self.config.as_file
        )
        return sent.id

    async def next_message(self, timeout: float) -> Optional[Reply]:
        if self._queue is None:
            return None
        try:
            return await asyncio.wait_for(self._queue.get(), timeout=timeout)
        except asyncio.TimeoutError:
            return None

    async def close(self) -> None:
        if self._client is not None:
            try:
                await self._client.disconnect()
            finally:
                self._client = None
                self._queue = None


# ---------------------------------------------------------------- helpers ----

async def collect_replies(next_message, *, timeout, quiet, extra_wait, max_messages) -> List[Reply]:
    """Wait for the first reply, then keep reading until the chat goes quiet.

    One send, one wait: nothing here re-sends, so a slow bot can never turn into
    a pile of photos in the chat.
    """
    first = await next_message(timeout)
    if first is None:
        raise NoReply(
            "البوت مردش في الوقت المحدد (%d ثانية). جرب تاني، ولو الموضوع اتكرر افتح تليجرام "
            "وشوف المحادثة مع البوت." % int(timeout)
        )
    replies = [first]
    loop = asyncio.get_running_loop()
    deadline = loop.time() + max(0.0, extra_wait)
    while len(replies) < max(1, int(max_messages)):
        remaining = deadline - loop.time()
        if remaining <= 0:
            break
        nxt = await next_message(min(quiet, remaining))
        if nxt is None:
            break
        replies.append(nxt)
    return replies


def format_reply(replies: List[Reply]) -> str:
    """Join the bot's messages in order.  Media-only messages keep a marker."""
    parts = []
    for reply in replies:
        text = (reply.text or "").strip()
        if text:
            parts.append(text)
        elif reply.has_media:
            parts.append("[مرفق]")
    joined = "\n".join(parts).strip()
    if not joined:
        raise NoReply("البوت بعت رسايل فاضية من غير نص.")
    return joined


# ----------------------------------------------------------------- bridge ----

class Bridge:
    """Sync facade for Flask: one Telegram connection, one request at a time."""

    def __init__(self, config: Optional[Config] = None, messenger=None):
        self.config = config or Config.from_env()
        self._messenger = messenger or TelethonMessenger(self.config)
        self._loop = None
        self._thread = None
        self._lock = None

    def _ensure_loop(self):
        if self._loop is None:
            loop = asyncio.new_event_loop()
            thread = threading.Thread(target=loop.run_forever, name="telegram-bridge", daemon=True)
            thread.start()
            self._loop, self._thread = loop, thread
        return self._loop

    async def _get_lock(self):
        if self._lock is None:
            self._lock = asyncio.Lock()
        return self._lock

    async def ask_async(self, image_path: str, timeout: Optional[float] = None) -> str:
        if not image_path or not os.path.isfile(image_path):
            raise BadImage("الصورة مش موجودة على الجهاز: %s" % (image_path,))
        lock = await self._get_lock()
        try:
            await asyncio.wait_for(lock.acquire(), timeout=self.config.queue_wait)
        except asyncio.TimeoutError:
            raise Busy("فيه صورة تانية لسه مستنية رد. استنى شوية وجرب تاني.")
        try:
            await self._messenger.start()
            await self._messenger.drain()
            await self._messenger.send_photo(image_path, self.config.caption)
            replies = await collect_replies(
                self._messenger.next_message,
                timeout=timeout or self.config.timeout,
                quiet=self.config.quiet,
                extra_wait=self.config.extra_wait,
                max_messages=self.config.max_messages,
            )
            return format_reply(replies)
        finally:
            lock.release()

    def ask(self, image_path: str, timeout: Optional[float] = None) -> str:
        loop = self._ensure_loop()
        wait = timeout or self.config.timeout
        future = asyncio.run_coroutine_threadsafe(
            self.ask_async(image_path, timeout=timeout), loop
        )
        try:
            return future.result(timeout=wait + self.config.extra_wait + self.config.queue_wait + 30)
        except Exception as exc:
            if type(exc).__name__ in ("TimeoutError", "CancelledError"):
                raise NoReply("الرد اتأخر أكتر من المسموح. جرب تاني بعد شوية.")
            raise

    def close(self) -> None:
        if self._loop is None:
            return
        try:
            asyncio.run_coroutine_threadsafe(self._messenger.close(), self._loop).result(timeout=10)
        except Exception:
            pass
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._loop = None
        self._thread = None
