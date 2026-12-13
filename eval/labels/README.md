# ملفات الإجابة المرجعية

كل صورة في `eval/images/` ليها ملف هنا بنفس الاسم، وفيه الإجابة الصح.

```json
{
  "image": "rx-001.jpg",
  "group": "printed",
  "label": {
    "medicines": [
      {"name": "Augmentin", "strength": "1 gm", "form": "Tab",
       "dose": "1 tablet", "frequency": "1-0-1", "duration": "7 days"}
    ],
    "unclear": ["Dr. name"],
    "notes": "after food"
  }
}
```

- `group` واحدة من `printed` أو `hand_easy` أو `hand_hard`. الأرقام بتتحسب لكل مجموعة لوحدها.
- `unclear` فيها السطور اللي فعلاً مش مقروءة. منها بيتحسب استرجاع unclear والزيادة.
- الصور والملفات هنا مش بتترفع على git (شوف `.gitignore`)، لأنها صور روشتات.

## التشغيل

```bash
# 1) شغّل السيرفر
uvicorn app.main:app --port 8000

# 2) خزّن نتيجة كل صورة في eval/results/<name>.json بنفس اسم ملف الإجابة
#    (رد /api/v1/read زي ما هو)

# 3) احسب
python eval/score.py --labels eval/labels --results eval/results
```

المجموعة مقفولة: ممنوع تدخل في مكتبة الأمثلة، وممنوع تتعدل بعد أول قياس.
أي إضافة تبقى مجموعة تانية باسم version.
