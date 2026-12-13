# تليجرام بريدج — Roshtaty

الموقع بياخد صورة الروشتة، يبعتها من حسابك انت على تليجرام للبوت، يستنى رد البوت، ويرجع النص للصفحة.

الملفات دي في الريبو في فولدر `bridge`، فـ `git pull` بيجيبها على جهازك.

مفيش أي مفتاح أو باسورد في الكود. كل حاجة سرية بتتقري من ملف `.env` اللي على جهازك انت، وملف الجلسة بيتحفظ في فولدر `session`.

## اللي هتحتاجه

حساب تليجرام انت بتستخدمه عادي، ومكتبة `telethon`، وإنترنت على الجهاز اللي شغال عليه الموقع.

## هات api_id و api_hash

افتح my.telegram.org من المتصفح

سجل دخول برقمك بالكود الدولي: +201274961399

اختار API development tools

اكتب اسم أي حاجة في App title و Short name، والمنصة اختار Other

هتلاقي App api_id و App api_hash. انسخهم زي ما هما

الرقم اللي في api_id هو اللي بيتحط في TG_API_ID، والنص الطويل هو TG_API_HASH

## جهز الملفات

```
cd bridge
copy .env.example .env
notepad .env
```

املا `TG_API_ID` و `TG_API_HASH` بالقيم اللي جبتها، وسيب الباقي زي ما هو، واقفل الملف بالحفظ

## نصب المكتبات

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

لو قفلت الـ cmd وفتحته تاني، شغل `.venv\Scripts\activate` تاني قبل أي حاجة

## سجل الدخول مرة واحدة

```
python login.py
```

هيطلب منك رقمك بالكود الدولي، اكتبه بالشكل ده: +201274961399

هيوصلك كود في تليجرام، اكتبه

لو عندك التحقق بخطوتين، هيسألك على الباسورد بتاعه

بعد كده بيتحفظ ملف جلسة في `session\instinct_bridge.session`، ومش هتحتاج تسجل دخول تاني

## جرب

```
python ask.py C:\Users\Asus\Desktop\test.jpg
```

هيطبعلك رد البوت زي ما وصل، وبعده الرد بعد ما اترتب

وفي اختبارات من غير حساب، لو طلعت OK يبقى التنصيب سليم:

```
python test_bridge.py
python test_rxparse.py
```

## دمج في الموقع

أسهل طريقة: انسخ `bridge.py` و `rxparse.py` جنب `app.py` بتاع الموقع، وانسخ `.env` كمان جنبهم، وخلي فولدر `session` في نفس المكان. الفولدر اسمه `bridge` ومفيهوش `__init__.py`، فالأسهل تنسخ الملفين بدل ما تعمل import كـ package.

```python
from bridge import Bridge, BridgeError
from rxparse import parse_reply

bridge = Bridge()          # مرة واحدة على مستوى البرنامج، مش جوه الراوت

text = bridge.ask(image_path)   # بيستنى الرد، بيرجع نص
result = parse_reply(text)      # بيرتب الرد
```

`web/flask_example.py` فيه راوت كامل جاهز للنسخ: بيستقبل صورة، يحفظها مؤقتًا، يبعتلها، يرجع JSON، ويمسح الملف بعد كده

## شكل الرد

البوت بيرد بالشكل ده:

```
RX_BEGIN
{"medicines":[{"name":"","strength":"","form":"","dose":"","frequency":"","duration":""}],"unclear":[],"notes":""}
RX_END
```

`parse_reply` بياخد اللي بين العلامتين ويحوله لـ dict فيه `ok` و `medicines` و `unclear` و `notes` و `raw` و `error`

لو العلامات مش موجودة أو الـ JSON غلط، بيرجع `ok` بـ False و النص الأصلي في `raw`، ومش بيرمي exception، يعني الصفحة مش هتقع

## العرض في الصفحة

`web/rx_render.js` و `web/rx_render.css` بيرسموا الجدول (ستة أعمدة)، والحاجات المش واضحة لوحدها، والملاحظات، ولو الرد مش بالشكل بيعرضوا النص زي ما هو

```html
<link rel="stylesheet" href="/web/rx_render.css">
<div id="rx-box"></div>
<script src="/web/rx_render.js"></script>
<script>
  fetch("/rx", { method: "POST", body: formData })
    .then(function (r) { return r.json(); })
    .then(function (payload) { RxRender.render(document.getElementById("rx-box"), payload); })
    .catch(function () { document.getElementById("rx-box").textContent = "مش عارف أوصل للسيرفر، جرب تاني."; });
</script>
```

`web/demo.html` فيه خمس حالات جاهزة (رد سليم، فيه مش واضح، مفيهوش أدوية، رد مش بالشكل، JSON مكسور). افتحه في المتصفح تشوف العرض من غير ما تشغل الموقع

## الإعدادات في .env

`TG_TIMEOUT` استنى كام ثانية للرد الأول، الافتراضي 180

`TG_QUIET` بعد أول رسالة، استنى كام ثانية سكوت قبل ما تعتبر الرد خلص، الافتراضي 2.5

`TG_EXTRA_WAIT` أقصى وقت إضافي لتجميع باقي رسايل الرد، الافتراضي 30

`TG_MAX_MESSAGES` أقصى عدد رسايل بتتجمع، الافتراضي 12

`TG_QUEUE_WAIT` لو فيه صورة تانية لسه بتتقري، استنى كام ثانية قبل ما ترفض، الافتراضي 30

`TG_AS_FILE` لو خليتها 1 الصورة بتتبعت كملف من غير ضغط، مفيدة لو القراية بتبوظ من الضغط

`TG_CAPTION` الرسالة اللي بتروح مع الصورة

`TG_BOT` البوت، الافتراضي @instinct_telegram_bot

## الأخطاء ومعناها

`NotConfigured` ناقص أو غلط في `.env`، أو `telethon` مش متثبتة

`NotLoggedIn` مفيش جلسة على الجهاز، شغل `python login.py`

`BadImage` مسار الصورة مش موجود

`Busy` فيه صورة تانية لسه مستنية رد

`NoReply` البوت مردش في الوقت المحدد، أو بعت رسايل فاضية

كلهم متوارثين من `BridgeError`، فتقدر تمسكهم كلهم مرة واحدة

## تحذير أمني

ملف `session\instinct_bridge.session` بيدخل على حسابك كله. متبعتهوش لأي حد، ومتحطوش على GitHub، وخليه في `.gitignore`

لو حسيت إنه اتسرب، افتح تليجرام، Settings، Devices، واقفل الجلسة اللي اسمها غريب، وبعدها شغل `python login.py` تاني

الصور بتتبعت على سيرفرات تليجرام، زي أي صورة بتبعتها بنفسك من الموبايل، وبتظهر في نفس المحادثة اللي بينك وبين البوت

## اللي اتجرب واللي لأ

اتجرب من غير حسابك: مسار الإرسال ببديل وهمي، تجميع رسايل الرد، السكوت والتايم أوت، إن الصورة بتتبعت مرة واحدة بس ومفيش إعادة إرسال، تحليل الرد بكل حالاته، وشكل الجدول في المتصفح

لسه متجربش لأن محتاج حسابك: تسجيل الدخول الحقيقي، إرسال صورة فعلية للبوت، واستقبال رده الحقيقي. أول حاجة تعملها `python ask.py` على صورة، ولو ظهر خطأ ابعتهولي

لو ظهر خطأ غريب وأنت شغال على Python 3.14، جرب 3.12، لأن `telethon` لسه بيقول إنه مدعوم رسميًا على إصدارات أقدم
