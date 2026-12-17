from datetime import datetime, timezone, timedelta
from flask import current_app
from flask_login import UserMixin, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from itsdangerous import URLSafeTimedSerializer
from . import db, login_manager

now = lambda: datetime.now(timezone.utc)

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    name = db.Column(db.String(120), nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False)  # candidate|recruiter|admin
    active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime(timezone=True), default=now)
    reset_token = db.Column(db.String(255), nullable=True, index=True)
    reset_token_expires = db.Column(db.DateTime(timezone=True), nullable=True)
    __table_args__ = (db.CheckConstraint("role in ('candidate','recruiter','admin')"),)
    @property
    def is_active(self): return self.active
    def set_password(self, p): self.password_hash = generate_password_hash(p)
    def check_password(self, p): return check_password_hash(self.password_hash, p)
    def generate_reset_token(self):
        serializer = URLSafeTimedSerializer(current_app.config["SECRET_KEY"])
        token = serializer.dumps(self.email, salt="password-reset")
        self.reset_token = token
        self.reset_token_expires = now() + timedelta(hours=1)
        db.session.commit()
        return token
    @staticmethod
    def verify_reset_token(token):
        serializer = URLSafeTimedSerializer(current_app.config["SECRET_KEY"])
        try:
            email = serializer.loads(token, salt="password-reset", max_age=3600)
        except Exception:
            return None
        user = User.query.filter_by(email=email).first()
        if not user or not user.reset_token or user.reset_token != token:
            return None
        if not user.reset_token_expires or user.reset_token_expires < now():
            return None
        return user

@login_manager.user_loader
def load_user(uid): return db.session.get(User, int(uid))

class Company(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(160), nullable=False)
    owner_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    website = db.Column(db.String(300))
    industry = db.Column(db.String(100))
    size = db.Column(db.String(60))
    location = db.Column(db.String(120))
    description = db.Column(db.Text)

class Job(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(160), nullable=False)
    company_id = db.Column(db.Integer, db.ForeignKey("company.id"), nullable=False)
    owner_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    category = db.Column(db.String(60), nullable=False, index=True)
    location = db.Column(db.String(120), nullable=False, index=True)
    employment_type = db.Column(db.String(30), nullable=False)
    description = db.Column(db.Text, nullable=False)
    salary_min = db.Column(db.Integer)
    salary_max = db.Column(db.Integer)
    status = db.Column(db.String(20), nullable=False, default="draft", index=True)
    created_at = db.Column(db.DateTime(timezone=True), default=now)
    company = db.relationship("Company")
    applications = db.relationship("Application", back_populates="job", foreign_keys="Application.job_id", lazy="select")
    __table_args__ = (
        db.CheckConstraint("status in ('draft','published','closed')"),
        db.CheckConstraint("salary_min is null or salary_max is null or salary_min <= salary_max"),
    )

class Application(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    candidate_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    job_id = db.Column(db.Integer, db.ForeignKey("job.id"), nullable=False)
    status = db.Column(db.String(30), nullable=False, default="Applied")
    cover_letter = db.Column(db.Text)
    recruiter_notes = db.Column(db.Text)  # never rendered in candidate templates
    created_at = db.Column(db.DateTime(timezone=True), default=now)
    candidate = db.relationship("User")
    job = db.relationship("Job", back_populates="applications", foreign_keys=[job_id])
    history = db.relationship("StatusHistory", order_by="StatusHistory.id")
    __table_args__ = (db.UniqueConstraint("candidate_id", "job_id"),)

class StatusHistory(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    application_id = db.Column(db.Integer, db.ForeignKey("application.id"), nullable=False, index=True)
    old_status = db.Column(db.String(30))
    new_status = db.Column(db.String(30), nullable=False)
    changed_by = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=now)

class Notification(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    message = db.Column(db.String(255), nullable=False)
    read = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime(timezone=True), default=now)

class CandidateProfile(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), unique=True, nullable=False)
    phone = db.Column(db.String(40))
    location = db.Column(db.String(120))
    headline = db.Column(db.String(180))
    summary = db.Column(db.Text)
    skills = db.Column(db.String(1000))
    education = db.Column(db.Text)
    experience = db.Column(db.Text)
    linkedin_url = db.Column(db.String(300))
    portfolio_url = db.Column(db.String(300))
    resume_filename = db.Column(db.String(255))
    updated_at = db.Column(db.DateTime(timezone=True), default=now, onupdate=now)
    user = db.relationship('User', backref=db.backref('candidate_profile', uselist=False))

class SavedJob(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    candidate_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    job_id = db.Column(db.Integer, db.ForeignKey('job.id'), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=now)
    job = db.relationship('Job')
    __table_args__ = (db.UniqueConstraint('candidate_id', 'job_id'),)

class Interview(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    application_id = db.Column(db.Integer, db.ForeignKey('application.id'), nullable=False, index=True)
    scheduled_at = db.Column(db.DateTime(timezone=True), nullable=False)
    duration_minutes = db.Column(db.Integer, nullable=False, default=30)
    interview_type = db.Column(db.String(20), nullable=False, default='Video')
    location_or_link = db.Column(db.String(500))
    message = db.Column(db.String(2000))
    status = db.Column(db.String(20), nullable=False, default='Scheduled')
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=now)
    application = db.relationship('Application', backref=db.backref('interviews', order_by='Interview.scheduled_at'))
    __table_args__ = (db.CheckConstraint('duration_minutes > 0'), db.CheckConstraint("interview_type in ('Phone','Video','In person')"), db.CheckConstraint("status in ('Scheduled','Completed','Cancelled','Rescheduled')"))
