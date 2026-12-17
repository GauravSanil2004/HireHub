from flask import Flask, jsonify
from flask_login import current_user, login_required
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from flask_login import LoginManager
from flask_wtf import CSRFProtect
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_mail import Mail
from flask_socketio import SocketIO, emit, disconnect

db, migrate, login_manager, csrf, mail = SQLAlchemy(), Migrate(), LoginManager(), CSRFProtect(), Mail()
socketio = SocketIO(cors_allowed_origins="*", async_mode="eventlet")
limiter = Limiter(key_func=get_remote_address, default_limits=["200 per day", "50 per hour"])
login_manager.login_view = "auth.login"


def create_app(config=None):
    app = Flask(__name__)
    if config:
        app.config.update(config)
    else:
        from config import Config
        app.config.from_object(Config)
    for ext in (db, csrf, limiter, login_manager, mail):
        ext.init_app(app)
    socketio.init_app(app)
    migrate.init_app(app, db)
    from . import models  # noqa
    from .views import auth, main
    app.register_blueprint(auth)
    app.register_blueprint(main)
    with app.app_context():
        db.create_all()
    @app.get("/health")
    def health():
        return jsonify(status="ok")

    @app.get("/api/unread-count")
    @login_required
    def unread_count():
        from .models import Notification
        count = Notification.query.filter_by(user_id=current_user.id, read=False).count()
        return jsonify(count=count)

    @app.errorhandler(403)
    @app.errorhandler(404)
    def err(e):
        return f"<h1>{e.code}</h1><p>{e.name}</p><a href='/'>Home</a>", e.code
    @app.errorhandler(500)
    def err500(e):
        return "<h1>500</h1><p>Something went wrong.</p>", 500

    @app.after_request
    def security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        if app.config.get("SESSION_COOKIE_SECURE"):
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://cdn.tailwindcss.com; "
            "font-src 'self' https://fonts.gstatic.com; "
            "img-src 'self' data:; "
            "script-src 'self' 'unsafe-inline' https://cdn.tailwindcss.com https://cdn.socket.io https://unpkg.com; "
            "connect-src 'self' https://cdn.socket.io ws: wss:; "
            "frame-ancestors 'none'"
        )
        return response

    @socketio.on("connect")
    def handle_connect():
        from flask_login import current_user
        if not current_user.is_authenticated:
            disconnect()
            return False
        emit("connected", {"user_id": current_user.id, "room": f"user_{current_user.id}"})

    @socketio.on("join_user_room")
    def handle_join_user_room():
        from flask_login import current_user
        from flask_socketio import join_room
        join_room(f"user_{current_user.id}")

    return app
