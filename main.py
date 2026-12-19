import os
import logging
from urllib.parse import quote

import requests
import telebot

from delete_functions import delete_message_by_text, delete_messages

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
bot = telebot.TeleBot(BOT_TOKEN, threaded=False)

API_BASE = "https://dorar-hadith-api-laq9.onrender.com/v1"
API_HADITH = f"{API_BASE}/api/hadith/search"
API_DEGREE = f"{API_BASE}/data/degree"
API_BOOK = f"{API_BASE}/site/book"
API_SHARH = f"{API_BASE}/site/sharh/text"

REQUEST_TIMEOUT = 20
TELEGRAM_MESSAGE_LIMIT = 3900


def get_text_argument(message):
    parts = (message.text or "").split(maxsplit=1)
    return parts[1].strip() if len(parts) > 1 else ""


def send_long_message(chat_id, text):
    text = str(text or "لم تُعثر على نتائج.")
    while text:
        chunk = text[:TELEGRAM_MESSAGE_LIMIT]
        if len(text) > TELEGRAM_MESSAGE_LIMIT:
            split_at = chunk.rfind("\n")
            if split_at > 500:
                chunk = chunk[:split_at]
        bot.send_message(chat_id, chunk)
        text = text[len(chunk):].lstrip("\n")


def api_get(url, *, params=None):
    response = requests.get(url, params=params, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict):
        raise ValueError("استجابة غير متوقعة من واجهة الأحاديث")
    return payload.get("data")


def field(value, key, default="غير متوفر"):
    return value.get(key, default) if isinstance(value, dict) else default


def get_formatted_hadiths(hadiths):
    if not isinstance(hadiths, list) or not hadiths:
        return "لم يُعثر على أحاديث مطابقة."
    formatted = []
    for hadith in hadiths:
        formatted.append(
            f"{field(hadith, 'hadith')}\n"
            f"الراوي: {field(hadith, 'rawi')}\n"
            f"المحدث: {field(hadith, 'mohdith')}\n"
            f"الكتاب: {field(hadith, 'book')}\n"
            f"الصفحة/الرقم: {field(hadith, 'numberOrPage')}\n"
            f"التصنيف: {field(hadith, 'grade')}"
        )
    return "\n\n──────────────\n\n".join(formatted)


@bot.message_handler(commands=["start"])
def start(message):
    start_message = (
        "مرحبًا بك في بوت الحديث الشريف!\n\n"
        "يمكنك استخدام الأوامر التالية:\n"
        "/حديث [نص البحث عن حديث]\n"
        "/درجة [عرض درجات الأحاديث]\n"
        "/الكتاب [معرّف الكتاب]\n"
        "/شرح [معرّف الحديث]\n\n"
        "أرسل الأمر متبوعًا بعبارة البحث أو المعرّف."
    )
    bot.send_message(message.chat.id, start_message)


@bot.message_handler(func=lambda message: (message.text or "").strip() == "مسح")
def handle_delete_message(message):
    chat_id = message.chat.id
    previous_message_id = message.message_id - 1
    delete_messages(bot, chat_id, [previous_message_id])
    delete_message_by_text(bot, chat_id, "تم تنفيذ طلب المسح.")


@bot.message_handler(commands=["حديث"])
def search_hadith(message):
    search_term = get_text_argument(message)
    if not search_term:
        bot.reply_to(message, "طريقة الاستخدام: /حديث ثم اكتب جزءًا من الحديث.")
        return
    try:
        hadiths = api_get(API_HADITH, params={"value": search_term})
        send_long_message(message.chat.id, get_formatted_hadiths(hadiths))
    except requests.RequestException:
        logger.exception("Hadith search request failed")
        bot.send_message(message.chat.id, "تعذّر الاتصال بخدمة البحث عن الأحاديث. حاول لاحقًا.")
    except (ValueError, TypeError, KeyError):
        logger.exception("Invalid hadith search response")
        bot.send_message(message.chat.id, "وصلت استجابة غير مفهومة من خدمة الأحاديث.")
    except Exception:
        logger.exception("Unexpected error in /حديث")
        bot.send_message(message.chat.id, "حدث خطأ غير متوقع أثناء البحث.")


@bot.message_handler(commands=["درجة"])
def get_hadith_degrees(message):
    try:
        degrees = api_get(API_DEGREE)
        if not isinstance(degrees, list) or not degrees:
            bot.send_message(message.chat.id, "لا تتوفر بيانات درجات الأحاديث حاليًا.")
            return
        formatted = "\n".join(
            f"{field(degree, 'key')}: {field(degree, 'value')}"
            for degree in degrees
        )
        send_long_message(message.chat.id, formatted)
    except Exception:
        logger.exception("Failed to fetch hadith degrees")
        bot.send_message(message.chat.id, "حدث خطأ أثناء جلب درجات الأحاديث.")


@bot.message_handler(commands=["الكتاب"])
def get_book_info(message):
    book_id = get_text_argument(message)
    if not book_id:
        bot.reply_to(message, "طريقة الاستخدام: /الكتاب ثم اكتب معرّف الكتاب.")
        return
    try:
        book = api_get(f"{API_BOOK}/{quote(book_id, safe='')}")
        if not isinstance(book, dict):
            bot.send_message(message.chat.id, "لم يُعثر على معلومات هذا الكتاب.")
            return
        formatted = (
            f"اسم الكتاب: {field(book, 'name')}\n"
            f"المؤلف: {field(book, 'author')}\n"
            f"المحقق: {field(book, 'reviewer')}\n"
            f"الناشر: {field(book, 'publisher')}\n"
            f"الطبعة: {field(book, 'edition')}\n"
            f"سنة الطبعة: {field(book, 'editionYear')}"
        )
        send_long_message(message.chat.id, formatted)
    except Exception:
        logger.exception("Failed to fetch book information")
        bot.send_message(message.chat.id, "حدث خطأ أثناء جلب معلومات الكتاب.")


@bot.message_handler(commands=["شرح"])
def get_hadith_sharh(message):
    hadith_id = get_text_argument(message)
    if not hadith_id:
        bot.reply_to(message, "طريقة الاستخدام: /شرح ثم اكتب معرّف الحديث.")
        return
    try:
        hadith = api_get(f"{API_SHARH}/{quote(hadith_id, safe='')}")
        if not isinstance(hadith, dict):
            bot.send_message(message.chat.id, "لم يُعثر على شرح لهذا الحديث.")
            return
        sharh_metadata = field(hadith, "sharhMetadata", {})
        sharh_text = field(sharh_metadata, "sharh")
        formatted = (
            f"الحديث: {field(hadith, 'hadith')}\n"
            f"الراوي: {field(hadith, 'rawi')}\n"
            f"المحدث: {field(hadith, 'mohdith')}\n"
            f"الكتاب: {field(hadith, 'book')}\n"
            f"الصفحة/الرقم: {field(hadith, 'numberOrPage')}\n"
            f"التصنيف: {field(hadith, 'grade')}\n\n"
            f"شرح الحديث: {sharh_text}"
        )
        send_long_message(message.chat.id, formatted)
    except Exception:
        logger.exception("Failed to fetch hadith explanation")
        bot.send_message(message.chat.id, "حدث خطأ أثناء جلب شرح الحديث.")
