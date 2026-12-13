"""تجربة سريعة من الكوماند لاين: python ask.py C:\\path\\image.jpg"""

import json
import sys

from bridge import Bridge, BridgeError
from rxparse import parse_reply


def main() -> int:
    if len(sys.argv) < 2:
        print("استخدم: python ask.py C:\\path\\to\\image.jpg")
        return 2
    path = sys.argv[1]
    bridge = Bridge()
    try:
        text = bridge.ask(path)
    except BridgeError as exc:
        print("فشل: " + str(exc))
        return 1
    finally:
        try:
            bridge.close()
        except Exception:
            pass
    print("--- رد البوت ---")
    print(text)
    print("--- بعد التحليل ---")
    print(json.dumps(parse_reply(text), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
