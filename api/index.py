import hashlib
import hmac
import logging
import os
import time

import telebot
from flask import Flask, jsonify, request

from main import bot

app = Flask(__name__)
logger = logging.getLogger(__name__)

ALLOWED_UPDATES = ["message", "callback_query"]


def authorized_setup_request():
    setup_secret = os.getenv("WEBHOOK_SETUP_SECRET", "").strip()
    if not setup_secret:
        return False

    supplied_secret = request.headers.get("X-Setup-Secret", "")
    if supplied_secret and hmac.compare_digest(supplied_secret, setup_secret):
        return True

    # Short-lived signed URL fallback for environments that cannot send custom headers.
    timestamp = request.args.get("ts", "")
    signature = request.args.get("sig", "")
    if not timestamp.isdigit() or not signature:
        return False
    if abs(int(time.time()) - int(timestamp)) > 180:
        return False

    expected = hmac.new(
        setup_secret.encode("utf-8"),
        timestamp.encode("ascii"),
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(signature, expected)


@app.route("/", methods=["GET", "POST"])
@app.route("/api", methods=["GET", "POST"])
@app.route("/api/", methods=["GET", "POST"])
def telegram_webhook():
    webhook_secret = os.getenv("TELEGRAM_WEBHOOK_SECRET", "").strip()
    if not webhook_secret:
        return jsonify({"ok": False, "error": "TELEGRAM_WEBHOOK_SECRET is not configured"}), 503

    if request.method == "GET":
        if not authorized_setup_request():
            return jsonify({"ok": False, "error": "Not found"}), 404

        public_url = os.getenv("WEBHOOK_URL", "").strip().rstrip("/")
        if not public_url.startswith("https://") or not public_url.endswith("/api"):
            return jsonify({
                "ok": False,
                "error": "WEBHOOK_URL must be the stable HTTPS production URL ending in /api"
            }), 503

        try:
            result = bot.set_webhook(
                url=public_url,
                secret_token=webhook_secret,
                allowed_updates=ALLOWED_UPDATES,
                max_connections=10,
            )
            if not result:
                return jsonify({"ok": False, "error": "Telegram rejected webhook registration"}), 502

            info = bot.get_webhook_info()
            actual_url = getattr(info, "url", None)
            if isinstance(info, dict):
                actual_url = info.get("url")

            if actual_url != public_url:
                logger.error("Telegram webhook URL verification failed")
                return jsonify({"ok": False, "error": "Webhook URL verification failed"}), 502

            return jsonify({
                "ok": True,
                "webhook_url": public_url,
                "allowed_updates": ALLOWED_UPDATES,
                "verified": True,
            }), 200
        except Exception:
            logger.exception("Failed to register or verify Telegram webhook")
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


@app.route("/health", methods=["GET"])
@app.route("/api/health", methods=["GET"])
def health():
    try:
        bot_info = bot.get_me()
        return jsonify({
            "ok": True,
            "service": "bot-hadiths",
            "telegram_connected": bool(bot_info),
        }), 200
    except Exception:
        logger.exception("Telegram bot token health check failed")
        return jsonify({
            "ok": False,
            "service": "bot-hadiths",
            "telegram_connected": False,
        }), 503
