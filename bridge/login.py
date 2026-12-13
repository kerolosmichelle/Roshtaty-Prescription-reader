"""تسجيل الدخول مرة واحدة. بعد كده الملف اللي في session/ بيكفي."""

import os

from bridge import Config, NotConfigured


def main() -> int:
    try:
        config = Config.from_env()
    except NotConfigured as exc:
        print("مشكلة في الإعدادات: " + str(exc))
        return 1

    try:
        from telethon import TelegramClient
    except ImportError:
        print("مكتبة telethon مش متثبتة. شغل: pip install -r requirements.txt")
        return 1

    folder = os.path.dirname(config.session_path)
    if folder:
        os.makedirs(folder, exist_ok=True)

    print("هيطلب منك رقم تليفونك بالكود الدولي، وبعدين الكود اللي هيوصلك في تليجرام.")
    client = TelegramClient(config.session_path, config.api_id, config.api_hash)
    phone = os.environ.get("TG_PHONE") or None
    client.start(phone=phone)
    me = client.get_me()
    print("تم تسجيل الدخول باسم: " + str(getattr(me, "first_name", "")))
    print("ملف الجلسة اتحفظ في: " + config.session_path + ".session")
    print("الملف ده بيدخل على حسابك كله. متشاركوش ومتحطوش على GitHub.")
    client.disconnect()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
