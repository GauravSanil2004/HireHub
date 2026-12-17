import os
from dotenv import load_dotenv
load_dotenv()

def _req(name):
    v = os.environ.get(name)
    if not v:
        raise RuntimeError(f"Missing required env var {name}. Copy .env.example to .env and fill it in.")
    return v

class Config:
    SECRET_KEY = _req("SECRET_KEY")
    SQLALCHEMY_DATABASE_URI = _req("DATABASE_URL")
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("FLASK_ENV") == "production"
MAIL_SERVER = os.environ.get("MAIL_SERVER", "smtp.sendgrid.net")
MAIL_PORT = int(os.environ.get("MAIL_PORT", 587))
MAIL_USE_TLS = os.environ.get("MAIL_USE_TLS", "true").lower() == "true"
MAIL_USERNAME = os.environ.get("MAIL_USERNAME", "apikey")
MAIL_PASSWORD = os.environ.get("MAIL_PASSWORD", "")
MAIL_DEFAULT_SENDER = os.environ.get("MAIL_DEFAULT_SENDER", "noreply@hirehub.local")
SQLALCHEMY_ENGINE_OPTIONS = {
    "connect_args": {"options": "-csearch_path=hirehub"}
}