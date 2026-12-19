from flask import Flask, jsonify

app = Flask(__name__)


@app.route("/", methods=["GET"])
def health():
    return jsonify({
        "status": "ok",
        "service": "hadith-telegram-webhook",
        "message": "Webhook service is available."
    }), 200
