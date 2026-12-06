import base64
import json
import logging
import os
from email.message import EmailMessage
from pathlib import Path
from urllib.parse import quote

from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build

logger = logging.getLogger(__name__)
SCOPES = ["https://www.googleapis.com/auth/gmail.send"]
LOCAL_TOKEN = Path(r"E:\justice-ai-secrets\token.json")
LOCAL_FRONTEND = "http://127.0.0.1:5500"
PRODUCTION_FRONTEND = "https://justice-ai-frontend.onrender.com"


def send_reset_email(recipient, token):
    try:
        # Render can supply the authorized-user JSON through a secret env var.
        secret = os.environ.get("GMAIL_TOKEN_JSON")
        info = json.loads(secret) if secret else json.loads(LOCAL_TOKEN.read_text(encoding="utf-8"))
        credentials = Credentials.from_authorized_user_info(info, SCOPES)
        if not credentials.valid:
            credentials.refresh(Request())
        # Never derive the reset destination from a user-supplied Host header.
        frontend = os.environ.get("PASSWORD_RESET_FRONTEND", LOCAL_FRONTEND).rstrip("/")
        if frontend not in {LOCAL_FRONTEND, PRODUCTION_FRONTEND}:
            raise ValueError("Invalid reset frontend")
        link = frontend + "/forgot-password.html#token=" + quote(token, safe="")
        message = EmailMessage()
        message["To"] = recipient
        message["Subject"] = "Justice AI - Reset your password"
        message.set_content("A password reset was requested for your Justice AI account.\n\n"
                            "Open this link within 15 minutes to choose a new password:\n" + link +
                            "\n\nIf you did not request this, ignore this email. Your password will not change.\nNever share this link.")
        raw = base64.urlsafe_b64encode(message.as_bytes()).decode("ascii")
        service = build("gmail", "v1", credentials=credentials, cache_discovery=False)
        service.users().messages().send(userId="me", body={"raw": raw}).execute(num_retries=0)
        logger.info("Password reset email accepted by Gmail API.")
    except Exception as exc:
        # Never log tokens, email addresses, credential data, or exception bodies.
        logger.warning("Password recovery email failed: %s", type(exc).__name__)
