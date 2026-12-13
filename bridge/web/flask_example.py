"""مثال دمج في موقع Flask بتاع Roshtaty.

لو نسخته جنب app.py بتاع الموقع، امسح السطرين اللي تحت sys.path وبعدها خلي
الـ imports زي ما هي. لو شغلته من مكانه ده، السطرين بيخلوا بايثون يلاقي
bridge.py و rxparse.py اللي في الفولدر اللي فوق.
"""

import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from flask import Flask, jsonify, request, send_from_directory  # noqa: E402

from bridge import Bridge, BridgeError  # noqa: E402
from rxparse import parse_reply  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__)

# اتصال واحد لتليجرام للبرنامج كله. بيتفتح أول مرة بس.
bridge = Bridge()


@app.post("/rx")
def read_prescription():
    upload = request.files.get("image")
    if upload is None or not upload.filename:
        return jsonify({"ok": False, "error": "مفيش صورة مرفوعة", "raw": "",
                        "medicines": [], "unclear": [], "notes": ""}), 400

    suffix = os.path.splitext(upload.filename)[1] or ".jpg"
    handle, path = tempfile.mkstemp(suffix=suffix)
    os.close(handle)
    upload.save(path)
    try:
        text = bridge.ask(path)
    except BridgeError as exc:
        return jsonify({"ok": False, "error": str(exc), "raw": "",
                        "medicines": [], "unclear": [], "notes": ""}), 503
    finally:
        try:
            os.remove(path)
        except OSError:
            pass
    return jsonify(parse_reply(text))


@app.get("/web/<path:name>")
def web_files(name):
    return send_from_directory(HERE, name)


if __name__ == "__main__":
    app.run(debug=True, port=5000)
