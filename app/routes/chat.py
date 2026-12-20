"""AI Study & Career Assistant API endpoint for registered students."""

from flask import Blueprint, jsonify, request
from flask_login import current_user

from app.constants import ROLE_STUDENT
from app.services import ai_chat
from app.services.profile import get_or_create_profile
from app.utils.decorators import role_required

chat_bp = Blueprint("chat", __name__, url_prefix="/api/chat")


@chat_bp.post("")
@role_required(ROLE_STUDENT)
def ask():
    data = request.get_json(silent=True) or {}
    message = str(data.get("message") or "").strip()
    if not message:
        return jsonify({"error": "Please enter a question."}), 400
    if len(message) > 1000:
        return jsonify({"error": "Question must be 1000 characters or fewer."}), 400

    history = data.get("history") if isinstance(data.get("history"), list) else []
    profile = get_or_create_profile(current_user)
    result = ai_chat.ask_assistant(profile, message, history=history)
    return jsonify(result), 200
