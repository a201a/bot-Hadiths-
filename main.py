import html
import logging
import os
import re
from urllib.parse import quote

import requests
import telebot

from delete_functions import delete_message_by_text, delete_messages

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
bot = telebot.TeleBot(BOT_TOKEN, threaded=False)

API_BASE = os.getenv(
    "DORAR_API_BASE",
    "https://dorar-hadith-k53wi7tlt-a201as-projects.vercel.app/v1",
).rstrip("/")
REQUEST_TIMEOUT = 25
TELEGRAM_MESSAGE_LIMIT = 3900
PAGE_SIZE_SITE = 30
PAGE_SIZE_API = 15

DATA_ENDPOINTS = {
    "book": ("الكتب", "/data/book"),
    "degree": ("درجات الحديث", "/data/degree"),
    "methodSearch": ("طرق البحث", "/data/methodSearch"),
    "mohdith": ("المحدّثون", "/data/mohdith"),
    "rawi": ("الرواة", "/data/rawi"),
    "zoneSearch": ("نطاقات البحث", "/data/zoneSearch"),
}

PROMPT_PREFIXES = (
    "🔎 البحث الموسع",
    "🔍 البحث الأساسي",
    "📖 البحث في الشروح",
    "📝 شرح بالنص",
    "📝 شرح بالمعرّف",
    "📖 تفاصيل حديث",
    "🔗 الأحاديث المشابهة",
    "✨ البديل الصحيح",
    "🧬 أصول الحديث",
    "📘 معلومات كتاب",
    "👤 معلومات محدث",
    "📂 بيانات:",
)


class DorarAPIError(Exception):
    pass


def clean_text(value, default="غير متوفر"):
    if value is None or value == "":
        return default
    if isinstance(value, (dict, list)):
        return str(value)
    text = html.unescape(str(value))
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"[ \t]+\n", "\n", text)
    return text.strip() or default


def field(value, key, default="غير متوفر"):
    return clean_text(value.get(key), default) if isinstance(value, dict) else default


def api_get(path, *, params=None):
    url = f"{API_BASE}/{path.lstrip('/')}"
    try:
        response = requests.get(url, params=params, timeout=REQUEST_TIMEOUT)
        try:
            payload = response.json()
        except ValueError as exc:
            raise DorarAPIError("أعادت خدمة الدرر استجابة غير مفهومة.") from exc

        if response.status_code >= 400:
            message = payload.get("message") if isinstance(payload, dict) else None
            logger.warning("Dorar API returned HTTP %s for %s: %s", response.status_code, path, message)
            raise DorarAPIError(clean_text(message, "تعذّر تنفيذ الطلب لدى خدمة الدرر."))

        if not isinstance(payload, dict) or payload.get("status") == "error":
            message = payload.get("message") if isinstance(payload, dict) else None
            raise DorarAPIError(clean_text(message, "استجابة غير صالحة من خدمة الدرر."))

        return payload
    except requests.Timeout as exc:
        raise DorarAPIError("انتهت مهلة الاتصال بخدمة الدرر. حاول مرة أخرى.") from exc
    except requests.RequestException as exc:
        logger.exception("Dorar API request failed: %s", path)
        raise DorarAPIError("تعذّر الاتصال بخدمة الدرر حاليًا.") from exc


def send_long_message(chat_id, text, reply_markup=None):
    text = str(text or "لم تُعثر على نتائج.")
    while text:
        chunk = text[:TELEGRAM_MESSAGE_LIMIT]
        if len(text) > TELEGRAM_MESSAGE_LIMIT:
            split_at = chunk.rfind("\n")
            if split_at > 500:
                chunk = chunk[:split_at]
        is_last_chunk = len(text) <= len(chunk)
        bot.send_message(
            chat_id,
            chunk,
            reply_markup=reply_markup if is_last_chunk else None,
            disable_web_page_preview=True,
        )
        text = text[len(chunk):].lstrip("\n")


def send_prompt(chat_id, title, instructions):
    bot.send_message(
        chat_id,
        f"{title}\n\n{instructions}",
        reply_markup=telebot.types.ForceReply(selective=True),
    )


def main_menu_text():
    return (
        "📚 موسوعة الحديث الشريف\n"
        "مرحبًا بك. اختر إحدى خدمات البحث والتخريج والشروح من القائمة.\n\n"
        "تعتمد النتائج على واجهة الدرر السنية، وتُعرض درجة الحديث وتخريجه كما ترد من المصدر."
    )


def main_menu_keyboard():
    keyboard = telebot.types.InlineKeyboardMarkup(row_width=2)
    keyboard.row(
        telebot.types.InlineKeyboardButton("🔎 بحث موسع", callback_data="menu:advanced"),
        telebot.types.InlineKeyboardButton("🔍 بحث أساسي", callback_data="menu:basic"),
    )
    keyboard.row(
        telebot.types.InlineKeyboardButton("📖 البحث في الشروح", callback_data="menu:sharh_search"),
        telebot.types.InlineKeyboardButton("📝 شرح بالنص", callback_data="menu:sharh_text"),
    )
    keyboard.row(
        telebot.types.InlineKeyboardButton("📖 شرح بالمعرّف", callback_data="menu:sharh_id"),
        telebot.types.InlineKeyboardButton("📖 تفاصيل حديث", callback_data="menu:hadith_id"),
    )
    keyboard.row(
        telebot.types.InlineKeyboardButton("🔗 أحاديث مشابهة", callback_data="menu:similar"),
        telebot.types.InlineKeyboardButton("✨ البديل الصحيح", callback_data="menu:alternate"),
    )
    keyboard.row(
        telebot.types.InlineKeyboardButton("🧬 أصول الحديث", callback_data="menu:usul"),
        telebot.types.InlineKeyboardButton("📘 معلومات كتاب", callback_data="menu:book"),
    )
    keyboard.row(
        telebot.types.InlineKeyboardButton("👤 معلومات محدّث", callback_data="menu:mohdith"),
        telebot.types.InlineKeyboardButton("📂 قوائم البيانات", callback_data="menu:data"),
    )
    keyboard.row(
        telebot.types.InlineKeyboardButton("🏠 القائمة الرئيسية", callback_data="menu:home"),
        telebot.types.InlineKeyboardButton("ℹ️ المساعدة", callback_data="menu:help"),
    )
    return keyboard


def data_menu_keyboard():
    keyboard = telebot.types.InlineKeyboardMarkup(row_width=2)
    for key, (label, _) in DATA_ENDPOINTS.items():
        keyboard.add(telebot.types.InlineKeyboardButton(label, callback_data=f"data:{key}"))
    keyboard.add(telebot.types.InlineKeyboardButton("⬅️ القائمة الرئيسية", callback_data="menu:home"))
    return keyboard


def help_text():
    return (
        "📖 خدمات البوت\n\n"
        "• البحث الموسع: يدعم التخصص، الصفحة، طريقة البحث، نطاقه، واستبعاد الكلمات، "
        "وفلاتر الدرجة والمحدّث والكتاب والراوي.\n"
        "• البحث الأساسي: بحث واجهة API المباشر.\n"
        "• البحث في الشروح وشرح الحديث بالنص أو المعرّف.\n"
        "• الأحاديث المشابهة والبديل الصحيح وأصول الحديث.\n"
        "• تفاصيل الكتب والمحدّثين.\n"
        "• قوائم الكتب والدرجات وطرق البحث والمحدّثين والرواة ونطاقات البحث.\n\n"
        "أوامر مختصرة:\n"
        "/حديث نص البحث\n/درجة\n/الكتاب معرّف_الكتاب\n/شرح معرّف_الشرح\n/start"
    )


def parse_search_input(raw):
    parts = [part.strip() for part in (raw or "").split("|")]
    query = parts[0] if parts else ""
    options = {}
    allowed = {"page", "specialist", "st", "t", "xclude", "d", "m", "s", "rawi"}
    for part in parts[1:]:
        if "=" not in part:
            continue
        key, value = part.split("=", 1)
        key, value = key.strip().lower(), value.strip()
        if key in allowed and value:
            options[key] = value
    try:
        options["page"] = max(1, int(options.get("page", "1")))
    except (TypeError, ValueError):
        options["page"] = 1
    if options.get("st") not in (None, "w", "a", "p"):
        options.pop("st", None)
    if options.get("t") not in (None, "*", "0", "1", "2", "3"):
        options.pop("t", None)
    if options.get("specialist") not in (None, "true", "false"):
        options.pop("specialist", None)
    return query, options


def build_search_params(query, page, options, kind):
    params = [
        ("value", query),
        ("page", str(page)),
        ("removehtml", "true"),
    ]
    if kind in ("site", "sharh"):
        params.append(("specialist", options.get("specialist", "false")))
    for key in ("st", "t", "xclude"):
        if options.get(key):
            params.append((key, options[key]))
    for option_key, api_key in (("d", "d[]"), ("m", "m[]"), ("s", "s[]"), ("rawi", "rawi[]")):
        for value in options.get(option_key, "").split(","):
            value = value.strip()
            if value:
                params.append((api_key, value))
    return params


def options_to_text(options):
    keys = ("specialist", "st", "t", "xclude", "d", "m", "s", "rawi")
    values = [f"{key}={options[key]}" for key in keys if options.get(key)]
    return "; ".join(values) if values else "الافتراضي"


def parse_search_context(message_text):
    lines = (message_text or "").splitlines()
    query = ""
    options = {}
    kind = "site"
    for line in lines:
        if line.startswith("🔎 عبارة البحث: "):
            query = line[len("🔎 عبارة البحث: "):].strip()
        elif line.startswith("⚙️ المعايير: "):
            raw = line[len("⚙️ المعايير: "):]
            if raw != "الافتراضي":
                for item in raw.split(";"):
                    if "=" in item:
                        key, value = item.split("=", 1)
                        options[key.strip()] = value.strip()
        elif line.startswith("🔧 نوع البحث: "):
            kind = line[len("🔧 نوع البحث: "):].strip()
    return query, options, kind


def hadith_keyboard(item):
    keyboard = telebot.types.InlineKeyboardMarkup(row_width=2)
    hadith_id = item.get("hadithId") or item.get("id")
    sharh_meta = item.get("sharhMetadata") if isinstance(item.get("sharhMetadata"), dict) else {}
    sharh_id = sharh_meta.get("id")
    book_id = item.get("bookId")
    mohdith_id = item.get("mohdithId")

    row = []
    if hadith_id:
        row.append(telebot.types.InlineKeyboardButton("📖 التفاصيل", callback_data=f"detail:{hadith_id}"))
        row.append(telebot.types.InlineKeyboardButton("🔗 المشابه", callback_data=f"similar:{hadith_id}"))
        keyboard.row(*row)
        row = []
        row.append(telebot.types.InlineKeyboardButton("✨ البديل الصحيح", callback_data=f"alternate:{hadith_id}"))
        row.append(telebot.types.InlineKeyboardButton("🧬 الأصول", callback_data=f"usul:{hadith_id}"))
        keyboard.row(*row)
    if sharh_id:
        keyboard.add(telebot.types.InlineKeyboardButton("📝 شرح الحديث", callback_data=f"sharh:{sharh_id}"))
    if book_id:
        keyboard.add(telebot.types.InlineKeyboardButton("📘 معلومات الكتاب", callback_data=f"book:{book_id}"))
    if mohdith_id:
        keyboard.add(telebot.types.InlineKeyboardButton("👤 معلومات المحدّث", callback_data=f"mohdith:{mohdith_id}"))
    keyboard.add(telebot.types.InlineKeyboardButton("🏠 القائمة الرئيسية", callback_data="menu:home"))
    return keyboard


def format_hadith(item, index=None):
    if not isinstance(item, dict):
        return clean_text(item)
    title = f"الحديث {index}\n" if index is not None else ""
    lines = [
        title + f"نص الحديث: {field(item, 'hadith')}",
        f"الراوي: {field(item, 'rawi')}",
        f"المحدّث: {field(item, 'mohdith')}",
        f"الكتاب: {field(item, 'book')}",
        f"الصفحة/الرقم: {field(item, 'numberOrPage')}",
        f"الدرجة: {field(item, 'grade')}",
    ]
    if item.get("explainGrade"):
        lines.append(f"بيان الدرجة: {field(item, 'explainGrade')}")
    if item.get("takhrij"):
        lines.append(f"التخريج: {field(item, 'takhrij')}")
    categories = item.get("categories")
    if isinstance(categories, list) and categories:
        names = [field(category, "name") for category in categories if isinstance(category, dict)]
        if names:
            lines.append("التصنيفات: " + "، ".join(names))
    return "\n".join(lines)


def send_search_results(chat_id, payload, query, options, page, kind):
    data = payload.get("data") or []
    metadata = payload.get("metadata") or {}
    if not isinstance(data, list) or not data:
        send_long_message(
            chat_id,
            "لم تُعثر على نتائج مطابقة.\n"
            f"عبارة البحث: {query}\n"
            "يمكنك تعديل العبارة أو تغيير الفلاتر والمحاولة مجددًا.",
            reply_markup=main_menu_keyboard(),
        )
        return

    try:
        total = int(metadata.get("length", 0))
    except (TypeError, ValueError):
        total = 0
    page_size = PAGE_SIZE_API if kind == "basic" else PAGE_SIZE_SITE
    has_next = len(data) >= page_size or (total and page * page_size < total)
    heading = (
        f"🔎 نتائج البحث\n"
        f"🔎 عبارة البحث: {query.replace(chr(10), ' ')[:300]}\n"
        f"⚙️ المعايير: {options_to_text(options)}\n"
        f"🔧 نوع البحث: {kind}\n"
        f"الصفحة: {metadata.get('page', page)} | عدد النتائج: {metadata.get('length', 'غير محدد')}\n"
        f"متخصص: {'نعم' if metadata.get('specialist') else 'لا/غير محدد'} | مخزّن مؤقتًا: {'نعم' if metadata.get('isCached') else 'لا/غير محدد'}\n"
        f"أحاديث غير المتخصصين: {metadata.get('numberOfNonSpecialist', '—')} | أحاديث المتخصصين: {metadata.get('numberOfSpecialist', '—')}\n\n"
    )

    # Send every result returned by the API, split into Telegram-safe messages.
    chunks = []
    current_text = heading
    current_items = []
    max_chunk_length = TELEGRAM_MESSAGE_LIMIT - 250

    for index, item in enumerate(data, start=1):
        block = format_hadith(item, index=index)
        addition = block if not current_items else "\n\n──────────────\n\n" + block
        if current_items and len(current_text) + len(addition) > max_chunk_length:
            chunks.append((current_text, current_items))
            current_text = heading
            current_items = []
            addition = block
        current_text += addition
        current_items.append(item)

    if current_items:
        chunks.append((current_text, current_items))

    for chunk_index, (chunk_text, chunk_items) in enumerate(chunks):
        keyboard = telebot.types.InlineKeyboardMarkup(row_width=2)
        first_index = sum(len(items) for _, items in chunks[:chunk_index])
        for offset, item in enumerate(chunk_items, start=1):
            if not isinstance(item, dict):
                continue
            hadith_id = item.get("hadithId") or item.get("id")
            sharh_meta = item.get("sharhMetadata") if isinstance(item.get("sharhMetadata"), dict) else {}
            sharh_id = sharh_meta.get("id")
            target_id = hadith_id or sharh_id
            if target_id:
                callback = f"detail:{target_id}" if hadith_id else f"sharh:{sharh_id}"
                keyboard.add(telebot.types.InlineKeyboardButton(
                    f"فتح النتيجة {first_index + offset}",
                    callback_data=callback,
                ))

        if chunk_index == len(chunks) - 1:
            nav = []
            if page > 1:
                nav.append(telebot.types.InlineKeyboardButton("⬅️ الصفحة السابقة", callback_data=f"page:{page - 1}"))
            if has_next:
                nav.append(telebot.types.InlineKeyboardButton("الصفحة التالية ➡️", callback_data=f"page:{page + 1}"))
            if nav:
                keyboard.row(*nav)
        keyboard.add(telebot.types.InlineKeyboardButton("🏠 القائمة الرئيسية", callback_data="menu:home"))
        send_long_message(chat_id, chunk_text, reply_markup=keyboard)

def run_search(chat_id, query, options, kind="site", page=None):
    if not query:
        send_long_message(chat_id, "اكتب عبارة البحث أولًا.", reply_markup=main_menu_keyboard())
        return
    page = page or options.get("page", 1)
    options = dict(options)
    options["page"] = page
    endpoint = {
        "site": "/site/hadith/search",
        "basic": "/api/hadith/search",
        "sharh": "/site/sharh/search",
    }.get(kind, "/site/hadith/search")
    payload = api_get(endpoint, params=build_search_params(query, page, options, kind))
    send_search_results(chat_id, payload, query, options, page, kind)


def format_single_detail(data, title):
    if not isinstance(data, dict):
        return f"{title}\nلم تُعثر على بيانات."
    lines = [f"📚 {title}"]
    if "hadith" in data:
        lines.append(format_hadith(data))
    if "name" in data:
        lines.append(f"الاسم: {field(data, 'name')}")
    for key, label in (
        ("author", "المؤلف"),
        ("reviewer", "المحقق"),
        ("publisher", "الناشر"),
        ("edition", "الطبعة"),
        ("editionYear", "سنة الطبعة"),
        ("info", "نبذة"),
        ("takhrij", "التخريج"),
    ):
        if data.get(key):
            lines.append(f"{label}: {field(data, key)}")
    sharh_meta = data.get("sharhMetadata")
    if isinstance(sharh_meta, dict) and sharh_meta.get("sharh"):
        lines.append("\nشرح الحديث:\n" + field(sharh_meta, "sharh"))
    usul = data.get("usulHadith")
    if isinstance(usul, dict):
        lines.append(f"\nعدد المصادر: {field(usul, 'count')}")
        for index, source in enumerate(usul.get("sources", []), start=1):
            lines.append(
                f"\nالمصدر {index}: {field(source, 'source')}\n"
                f"السند: {field(source, 'chain')}\n"
                f"المتن: {field(source, 'hadithText')}"
            )
    return "\n".join(lines)


def send_hadith_list(chat_id, payload, title):
    data = payload.get("data") or []
    if not isinstance(data, list) or not data:
        send_long_message(chat_id, f"{title}\nلم تُعثر على نتائج.", reply_markup=main_menu_keyboard())
        return
    for index, item in enumerate(data[:10], start=1):
        send_long_message(chat_id, format_hadith(item, index), reply_markup=hadith_keyboard(item))
    if len(data) > 10:
        bot.send_message(chat_id, f"عُرضت أول 10 نتائج من أصل {len(data)}.")


def get_data_list(key):
    if key not in DATA_ENDPOINTS:
        raise DorarAPIError("قائمة البيانات المطلوبة غير معروفة.")
    _, endpoint = DATA_ENDPOINTS[key]
    payload = api_get(endpoint)
    data = payload.get("data")
    if not isinstance(data, list):
        raise DorarAPIError("لم تُرجع الخدمة قائمة بيانات صالحة.")
    return data


def show_data_matches(chat_id, key, term):
    label, _ = DATA_ENDPOINTS[key]
    entries = get_data_list(key)
    needle = (term or "").strip().casefold()
    matches = entries if needle == "*" else [
        item for item in entries
        if needle in str(item.get("value", "")).casefold()
        or needle == str(item.get("key", "")).casefold()
    ]
    if not matches:
        send_long_message(chat_id, f"لم أجد نتيجة في قائمة {label} تطابق: {term}", reply_markup=data_menu_keyboard())
        return
    lines = [f"📂 {label} — عدد المطابقات: {len(matches)}"]
    for item in matches[:35]:
        lines.append(f"{clean_text(item.get('key'))} — {clean_text(item.get('value'))}")
    if len(matches) > 35:
        lines.append(f"\nتوجد {len(matches) - 35} نتيجة أخرى. ضيّق عبارة البحث.")
    send_long_message(chat_id, "\n".join(lines), reply_markup=data_menu_keyboard())


def handle_reply(message):
    prompt = message.reply_to_message.text or ""
    user_input = (message.text or "").strip()
    chat_id = message.chat.id
    if not user_input:
        bot.reply_to(message, "أرسل نصًا أو معرّفًا صحيحًا.")
        return

    try:
        if prompt.startswith(("🔎 البحث الموسع", "🔍 البحث الأساسي", "📖 البحث في الشروح")):
            query, options = parse_search_input(user_input)
            kind = "site" if prompt.startswith("🔎") else "basic" if prompt.startswith("🔍") else "sharh"
            run_search(chat_id, query, options, kind)
            return

        if prompt.startswith("📝 شرح بالنص"):
            payload = api_get(f"/site/sharh/text/{quote(user_input, safe='')}")
            data = payload.get("data")
            send_long_message(chat_id, format_single_detail(data, "شرح الحديث"), reply_markup=main_menu_keyboard())
            return

        if prompt.startswith("📝 شرح بالمعرّف"):
            payload = api_get(f"/site/sharh/{quote(user_input, safe='')}")
            send_long_message(chat_id, format_single_detail(payload.get("data"), "شرح الحديث"), reply_markup=main_menu_keyboard())
            return

        if prompt.startswith("📖 تفاصيل حديث"):
            payload = api_get(f"/site/hadith/{quote(user_input, safe='')}")
            send_long_message(chat_id, format_single_detail(payload.get("data"), "تفاصيل الحديث"), reply_markup=main_menu_keyboard())
            return

        if prompt.startswith("🔗 الأحاديث المشابهة"):
            payload = api_get(f"/site/hadith/similar/{quote(user_input, safe='')}")
            send_hadith_list(chat_id, payload, "الأحاديث المشابهة")
            return

        if prompt.startswith("✨ البديل الصحيح"):
            payload = api_get(f"/site/hadith/alternate/{quote(user_input, safe='')}")
            send_long_message(chat_id, format_single_detail(payload.get("data"), "الحديث البديل الصحيح"), reply_markup=main_menu_keyboard())
            return

        if prompt.startswith("🧬 أصول الحديث"):
            payload = api_get(f"/site/hadith/usul/{quote(user_input, safe='')}")
            send_long_message(chat_id, format_single_detail(payload.get("data"), "أصول الحديث"), reply_markup=main_menu_keyboard())
            return

        if prompt.startswith("📘 معلومات كتاب"):
            payload = api_get(f"/site/book/{quote(user_input, safe='')}")
            send_long_message(chat_id, format_single_detail(payload.get("data"), "معلومات الكتاب"), reply_markup=main_menu_keyboard())
            return

        if prompt.startswith("👤 معلومات محدث"):
            payload = api_get(f"/site/mohdith/{quote(user_input, safe='')}")
            send_long_message(chat_id, format_single_detail(payload.get("data"), "معلومات المحدّث"), reply_markup=main_menu_keyboard())
            return

        if prompt.startswith("📂 بيانات:"):
            key = prompt.split(":", 1)[1].strip()
            show_data_matches(chat_id, key, user_input)
            return

    except DorarAPIError as exc:
        logger.warning("Dorar API operation failed: %s", exc)
        send_long_message(chat_id, f"⚠️ {exc}", reply_markup=main_menu_keyboard())
    except Exception:
        logger.exception("Menu reply processing failed")
        send_long_message(chat_id, "حدث خطأ أثناء تنفيذ الطلب. حاول مرة أخرى.", reply_markup=main_menu_keyboard())


@bot.message_handler(func=lambda message: bool(
    message.reply_to_message
    and (message.reply_to_message.text or "").startswith(PROMPT_PREFIXES)
))
def handle_menu_reply(message):
    handle_reply(message)


@bot.callback_query_handler(func=lambda call: (call.data or "").startswith(("menu:", "data:", "page:", "detail:", "similar:", "alternate:", "usul:", "sharh:", "book:", "mohdith:")))
def handle_callback(call):
    chat_id = call.message.chat.id if call.message else call.from_user.id
    action, _, value = (call.data or "").partition(":")
    try:
        bot.answer_callback_query(call.id)

        if action == "menu":
            if value == "home":
                if call.message:
                    bot.edit_message_text(main_menu_text(), chat_id, call.message.message_id, reply_markup=main_menu_keyboard())
                else:
                    bot.send_message(chat_id, main_menu_text(), reply_markup=main_menu_keyboard())
                return
            if value == "help":
                bot.send_message(chat_id, help_text(), reply_markup=main_menu_keyboard())
                return
            if value == "data":
                bot.send_message(chat_id, "اختر قائمة البيانات التي تريد تصفحها:", reply_markup=data_menu_keyboard())
                return
            prompts = {
                "advanced": ("🔎 البحث الموسع", "اكتب عبارة البحث، ويمكنك إضافة الفلاتر بعد الرمز |.\n\n"
                    "مثال:\nإنما الأعمال بالنيات | page=1 | specialist=true | st=p | t=0 | d=1,2 | m=256 | s=6216 | rawi=8918\n\n"
                    "الفلاتر: page, specialist=true/false, st=w/a/p, t=*/0/1/2/3, xclude=كلمة, "
                    "d=معرّفات الدرجات, m=معرّفات المحدّثين, s=معرّفات الكتب, rawi=معرّفات الرواة.\n"
                    "افصل المعرّفات المتعددة بفاصلة."),
                "basic": ("🔍 البحث الأساسي", "اكتب عبارة البحث. يمكنك إضافة فلاتر API بعد | مثل: النص | page=1 | st=p | d=1,2."),
                "sharh_search": ("📖 البحث في الشروح", "اكتب عبارة البحث عن شرح. يمكنك تحديد الصفحة والتخصص مثل: الصلاة | page=1 | specialist=true."),
                "sharh_text": ("📝 شرح بالنص", "أرسل نص الحديث الذي تريد البحث عن شرحه."),
                "sharh_id": ("📝 شرح بالمعرّف", "أرسل معرّف الشرح."),
                "hadith_id": ("📖 تفاصيل حديث", "أرسل معرّف الحديث."),
                "similar": ("🔗 الأحاديث المشابهة", "أرسل معرّف الحديث."),
                "alternate": ("✨ البديل الصحيح", "أرسل معرّف الحديث."),
                "usul": ("🧬 أصول الحديث", "أرسل معرّف الحديث."),
                "book": ("📘 معلومات كتاب", "أرسل معرّف الكتاب. يمكنك معرفة المعرّف من قائمة الكتب."),
                "mohdith": ("👤 معلومات محدث", "أرسل معرّف المحدّث. يمكنك معرفة المعرّف من قائمة المحدّثين."),
            }
            if value in prompts:
                title, instructions = prompts[value]
                send_prompt(chat_id, title, instructions)
                return

        if action == "data":
            if value not in DATA_ENDPOINTS:
                raise DorarAPIError("قائمة البيانات غير معروفة.")
            label, _ = DATA_ENDPOINTS[value]
            send_prompt(chat_id, f"📂 بيانات: {value}", f"أدخل كلمة للبحث في قائمة {label} أو أرسل * لعرض أول العناصر.")
            return

        if action == "page":
            if not call.message:
                return
            query, options, kind = parse_search_context(call.message.text or "")
            page = max(1, int(value))
            if not query:
                send_prompt(chat_id, "🔎 البحث الموسع", "أعد إرسال عبارة البحث؛ تعذّر استعادة نص البحث السابق.")
                return
            run_search(chat_id, query, options, kind, page)
            return

        if action == "detail":
            payload = api_get(f"/site/hadith/{quote(value, safe='')}")
            data = payload.get("data")
            send_long_message(chat_id, format_single_detail(data, "تفاصيل الحديث"), reply_markup=hadith_keyboard(data or {}))
            return

        if action == "similar":
            payload = api_get(f"/site/hadith/similar/{quote(value, safe='')}")
            send_hadith_list(chat_id, payload, "الأحاديث المشابهة")
            return

        if action == "alternate":
            payload = api_get(f"/site/hadith/alternate/{quote(value, safe='')}")
            data = payload.get("data")
            send_long_message(chat_id, format_single_detail(data, "الحديث البديل الصحيح"), reply_markup=hadith_keyboard(data or {}))
            return

        if action == "usul":
            payload = api_get(f"/site/hadith/usul/{quote(value, safe='')}")
            send_long_message(chat_id, format_single_detail(payload.get("data"), "أصول الحديث"), reply_markup=main_menu_keyboard())
            return

        if action == "sharh":
            payload = api_get(f"/site/sharh/{quote(value, safe='')}")
            send_long_message(chat_id, format_single_detail(payload.get("data"), "شرح الحديث"), reply_markup=main_menu_keyboard())
            return

        if action == "book":
            payload = api_get(f"/site/book/{quote(value, safe='')}")
            send_long_message(chat_id, format_single_detail(payload.get("data"), "معلومات الكتاب"), reply_markup=main_menu_keyboard())
            return

        if action == "mohdith":
            payload = api_get(f"/site/mohdith/{quote(value, safe='')}")
            send_long_message(chat_id, format_single_detail(payload.get("data"), "معلومات المحدّث"), reply_markup=main_menu_keyboard())
            return

    except DorarAPIError as exc:
        logger.warning("Dorar API callback failed: %s", exc)
        send_long_message(chat_id, f"⚠️ {exc}", reply_markup=main_menu_keyboard())
    except Exception:
        logger.exception("Inline menu action failed: %s:%s", action, value)
        send_long_message(chat_id, "تعذّر تنفيذ هذا الخيار الآن. حاول مرة أخرى.", reply_markup=main_menu_keyboard())


@bot.message_handler(commands=["start"])
def start(message):
    bot.send_message(message.chat.id, main_menu_text(), reply_markup=main_menu_keyboard())


@bot.message_handler(commands=["حديث"])
def search_hadith(message):
    parts = (message.text or "").split(maxsplit=1)
    query = parts[1].strip() if len(parts) > 1 else ""
    if not query:
        send_prompt(message.chat.id, "🔍 البحث الأساسي", "أرسل عبارة البحث عن الحديث.")
        return
    try:
        run_search(message.chat.id, query, {"page": 1}, "basic")
    except DorarAPIError as exc:
        bot.send_message(message.chat.id, f"⚠️ {exc}", reply_markup=main_menu_keyboard())


@bot.message_handler(commands=["درجة"])
def get_hadith_degrees(message):
    try:
        data = get_data_list("degree")
        lines = ["📊 درجات الأحاديث"]
        lines.extend(f"{item.get('key')} — {item.get('value')}" for item in data)
        send_long_message(message.chat.id, "\n".join(lines), reply_markup=data_menu_keyboard())
    except DorarAPIError as exc:
        bot.send_message(message.chat.id, f"⚠️ {exc}", reply_markup=main_menu_keyboard())


@bot.message_handler(commands=["الكتاب"])
def get_book_info(message):
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) < 2:
        send_prompt(message.chat.id, "📘 معلومات كتاب", "أرسل معرّف الكتاب.")
        return
    try:
        payload = api_get(f"/site/book/{quote(parts[1].strip(), safe='')}")
        send_long_message(message.chat.id, format_single_detail(payload.get("data"), "معلومات الكتاب"), reply_markup=main_menu_keyboard())
    except DorarAPIError as exc:
        bot.send_message(message.chat.id, f"⚠️ {exc}", reply_markup=main_menu_keyboard())


@bot.message_handler(commands=["شرح"])
def get_hadith_sharh(message):
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) < 2:
        send_prompt(message.chat.id, "📝 شرح بالمعرّف", "أرسل معرّف الشرح.")
        return
    try:
        payload = api_get(f"/site/sharh/{quote(parts[1].strip(), safe='')}")
        send_long_message(message.chat.id, format_single_detail(payload.get("data"), "شرح الحديث"), reply_markup=main_menu_keyboard())
    except DorarAPIError as exc:
        bot.send_message(message.chat.id, f"⚠️ {exc}", reply_markup=main_menu_keyboard())


@bot.message_handler(func=lambda message: (message.text or "").strip() == "مسح")
def handle_delete_message(message):
    chat_id = message.chat.id
    previous_message_id = message.message_id - 1
    delete_messages(bot, chat_id, [previous_message_id])
    delete_message_by_text(bot, chat_id, "تم تنفيذ طلب المسح.")
