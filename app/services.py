from . import db
from .models import Application, StatusHistory, Notification, Job

TRANSITIONS = {
    "Applied": {"Under Review", "Rejected", "Withdrawn"},
    "Under Review": {"Shortlisted", "Rejected", "Withdrawn"},
    "Shortlisted": {"Interview Scheduled", "Rejected", "Withdrawn"},
    "Interview Scheduled": {"Selected", "Rejected", "Withdrawn"},
    "Selected": set(), "Rejected": set(), "Withdrawn": set(),
}
RECRUITER_ALLOWED = {"Under Review", "Shortlisted", "Interview Scheduled", "Selected", "Rejected"}


def _emit_notification(user_id, message):
    """Emit a real-time notification to a user's Socket.IO room."""
    try:
        from flask import current_app
        from flask_socketio import emit
        socketio = current_app.extensions.get("socketio")
        if socketio:
            socketio.emit("new_notification", {
                "user_id": user_id,
                "message": message,
            }, room=f"user_{user_id}")
    except Exception:
        pass


def apply_to_job(user, job, cover_letter):
    if job.status != "published":
        return None, "This job is not accepting applications."
    if Application.query.filter_by(candidate_id=user.id, job_id=job.id).first():
        return None, "You have already applied for this job."
    app = Application(candidate_id=user.id, job_id=job.id, cover_letter=cover_letter[:5000])
    db.session.add(app)
    db.session.flush()
    db.session.add(StatusHistory(application_id=app.id, old_status=None, new_status="Applied", changed_by=user.id))
    db.session.add(Notification(user_id=job.owner_id, message=f"New application for {job.title}"))
    db.session.commit()
    _emit_notification(job.owner_id, f"New application for {job.title}")
    return app, None


def change_status(app, new, actor, by_recruiter):
    if new not in TRANSITIONS.get(app.status, set()):
        return "Invalid status transition."
    if by_recruiter and new not in RECRUITER_ALLOWED:
        return "Not permitted."
    if not by_recruiter and new != "Withdrawn":
        return "Not permitted."
    old = app.status
    app.status = new
    db.session.add(StatusHistory(application_id=app.id, old_status=old, new_status=new, changed_by=actor.id))
    target = app.candidate_id if by_recruiter else app.job.owner_id
    db.session.add(Notification(user_id=target, message=f"{app.job.title}: {old} → {new}"))
    db.session.commit()
    _emit_notification(target, f"{app.job.title}: {old} → {new}")
    return None
