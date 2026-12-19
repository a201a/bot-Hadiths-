# تشغيل بوت الحديث على Vercel

## بنية التشغيل المعتمدة

جرى تكييف أسلوب التشغيل المستخدم في بوت بلود مع Python وFlask، مع الإبقاء على أوامر بوت الأحاديث ومكتبة `pyTelegramBotAPI`.

- استقبال تحديثات Telegram عبر Webhook على المسار `/api`.
- تعطيل المعالجة متعددة الخيوط في `TeleBot` باستخدام `threaded=False` حتى تكتمل معالجات الأوامر وعمليات الإرسال قبل إعادة HTTP 200 إلى Telegram.
- التحقق من ترويسة Telegram السرية قبل معالجة أي تحديث.
- فصل نقطة فحص الصحة على المسار `/api/health` دون الحاجة إلى تحميل البوت.
- حماية تسجيل Webhook بسر إداري مستقل، ثم التحقق من عنوان Webhook لدى Telegram بعد التسجيل.
- عدم تشغيل `polling` على Vercel.

## متغيرات البيئة

أضف المتغيرات في Vercel → Project Settings → Environment Variables:

| المتغير | النوع | القيمة |
|---|---|---|
| `BOT_TOKEN` | Secret | رمز البوت الجديد من BotFather |
| `TELEGRAM_WEBHOOK_SECRET` | Secret | السر المخصص للتحقق من تحديثات Telegram |
| `WEBHOOK_SETUP_SECRET` | Secret | السر الإداري لتسجيل Webhook |
| `WEBHOOK_URL` | Config | رابط الإنتاج الثابت كاملاً وينتهي بـ `/api` |

مثال لشكل `WEBHOOK_URL`:

```text
https://your-production-domain.vercel.app/api
```

لا تستخدم رابط Preview أو رابط نشر مؤقتاً؛ Telegram يحتفظ بعنوان Webhook حتى تغيّره يدوياً.

**تنبيه:** رمز البوت الواحد لا يمكن أن يستقبل Webhook من الإنتاج والمعاينة في الوقت نفسه. لا تضع رمز الإنتاج في بيئة Preview. استخدم بوت اختبار منفصلاً إذا أردت اختبار المعاينة.

## إعدادات Vercel

- اجعل Root Directory هو جذر المستودع.
- اترك نقطة الدخول في `api/index.py` كما هي.
- لا تشغّل `bot.polling()` أو `infinity_polling()`.
- يجب أن يكون مسار Webhook متاحاً للعامة عبر HTTPS؛ إذا كانت Deployment Protection / SSO تمنع الطلبات غير المسجلة، فاستثنِ مسار البوت عبر نطاق عام مناسب أو إعداد حماية يسمح بوصول Telegram. لا تضع رمز البوت أو الأسرار في المستودع.

## النشر وتسجيل Webhook

1. انشر فرع `vercel-webhook-fix` كمعاينة للتحقق من نجاح البناء.
2. بعد اعتماد التعديلات ودمجها في فرع الإنتاج، تأكد من أن نشر Production أصبح `Ready`.
3. أضف `WEBHOOK_URL` إلى بيئة Production فقط، ثم أعد النشر.
4. سجّل Webhook مرة واحدة عبر الطلب التالي، مع استخدام السر الإداري من إعدادات Vercel:

```bash
curl -X GET "https://your-production-domain.vercel.app/api" \
  -H "X-Setup-Secret: YOUR_WEBHOOK_SETUP_SECRET"
```

يجب أن تتضمن الاستجابة `"ok": true` و`"verified": true`.

## الفحص والاختبار

فحص توفر نقطة الخدمة:

```text
GET https://your-production-domain.vercel.app/api/health
```

ثم اختبر البوت من Telegram بإرسال `/start`، وبعدها جرّب `/حديث` بعبارة قصيرة.

إذا لم يستجب:
- افحص Runtime Logs في Vercel.
- تحقق من أن Telegram يشير إلى عنوان الإنتاج الصحيح عبر `getWebhookInfo`.
- تحقق من أن Deployment Protection لا تمنع Telegram من الوصول.
- لا تعتبر نجاح بناء Vercel وحده دليلاً على نجاح البوت؛ يلزم اختبار رسالة فعلية.

## الأمان

كان رمز قديم للبوت موجوداً في تاريخ Git. يجب إبطاله من BotFather واستخدام رمز جديد. حذف الرمز من الملف لا يمحو ظهوره من تاريخ Git السابق.
