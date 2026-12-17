"""Usage: python -m scripts.create_admin you@example.com  (prompts for password)"""
import sys, getpass
from app import create_app, db
from app.models import User
app = create_app()
with app.app_context():
    email = sys.argv[1].lower()
    if User.query.filter_by(email=email).first():
        sys.exit("User exists.")
    u = User(email=email, name="Administrator", role="admin")
    u.set_password(getpass.getpass("Password: "))
    db.session.add(u); db.session.commit(); print("Admin created.")
