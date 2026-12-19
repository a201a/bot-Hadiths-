import hmac
import logging
import os

from flask import Flask, jsonify, request
import telebot

from main import bot

app = Flask(__name__)
logger = logging.getLogger(__name__)


@app.route("/", methods=["GET", "POST"])
def telegram_webhook():
    webhook_secret = os.getenv("TELEGRAM_WEBHOOK_SECRET", "").strip()
    if not webhook_secret:
        return jsonify({"ok": False, "error": "TELEGRAM_WEBHOOK_SECRET is not configured"}), 503

    if request.method == "GET":
        # Configure the webhook once after deployment by sending the setup header.
        setup_secret = os.getenv("WEBHOOK_SETUP_SECRET", "").strip()
        supplied_secret = request.headers.get("X-Setup-Secret", "")
        if not setup_secret or not hmac.compare_digest(supplied_secret, setup_secret):
            return jsonify({"ok": False, "error": "Not found"}), 404

        bot_token = os.getenv("BOT_TOKEN", "").strip()
        if not bot_token:
            return jsonify({"ok": False, "error": "BOT_TOKEN is not configured"}), 503

        public_url = os.getenv("WEBHOOK_URL", "").strip()
        if not public_url:
            vercel_url = os.getenv("VERCEL_URL", "").strip()
            if not vercel_url:
                return jsonify({"ok": False, "error": "Set WEBHOOK_URL or VERCEL_URL"}), 503
            public_url = f"https://{vercel_url}/api"

        try:
            result = bot.set_webhook(url=public_url, secret_token=webhook_secret)
            return jsonify({"ok": bool(result), "webhook_url": public_url}), (200 if result else 502)
        except Exception:
            logger.exception("Failed to register Telegram webhook")
            return jsonify({"ok": False, "error": "Could not register webhook"}), 502

    supplied_secret = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
    if not hmac.compare_digest(supplied_secret, webhook_secret):
        return jsonify({"ok": False, "error": "Unauthorized"}), 401

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"ok": False, "error": "Invalid update payload"}), 400

    try:
        update = telebot.types.Update.de_json(payload)
        bot.process_new_updates([update])
        return jsonify({"ok": True})
    except Exception:
        logger.exception("Failed to process Telegram update")
        return jsonify({"ok": False, "error": "Update processing failed"}), 500
