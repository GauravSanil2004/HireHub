import re
from functools import wraps
from flask import Blueprint, render_template, request, redirect, url_for, flash, abort, current_app, send_from_directory, jsonify
from flask_login import login_user, logout_user, login_required, current_user
from sqlalchemy import or_, func
from werkzeug.utils import secure_filename
from pathlib import Path
from urllib.parse import urlparse
import uuid
from datetime import datetime
from . import db, limiter
from .models import User, Company, Job, Application, CandidateProfile, SavedJob, Notification, Interview, StatusHistory
from .services import apply_to_job, change_status
from .models import User
from flask_mail import Message

auth = Blueprint("auth", __name__)
main = Blueprint("main", __name__)

def safe_return_url(default_url):
    """Accept only same-host referrers to avoid open-redirects."""
    referrer = request.referrer
    if referrer:
        parsed = urlparse(referrer)
        if parsed.scheme in ("http", "https") and parsed.netloc == request.host:
            return referrer
    return default_url


def role_required(role):
    def deco(f):
        @wraps(f)
        @login_required
        def w(*a, **k):
            if current_user.role != role:
                abort(403)
            return f(*a, **k)
        return w
    return deco

# ---------- auth ----------
@auth.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        f = request.form
        name, email, pw = f.get("name", "").strip(), f.get("email", "").strip().lower(), f.get("password", "")
        role = f.get("role")
        err = None
        if not name or not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email): err = "Valid name and email required."
        elif role not in ("candidate", "recruiter"): err = "Invalid account type."
        elif len(pw) < 8 or not re.search(r"\d", pw) or not re.search(r"[A-Za-z]", pw): err = "Password needs 8+ chars with letters and digits."
        elif pw != f.get("confirm"): err = "Passwords do not match."
        elif User.query.filter_by(email=email).first(): err = "Unable to create account. Please try again."
        if err:
            flash(err, "error")
        else:
            u = User(email=email, name=name, role=role)
            u.set_password(pw)
            db.session.add(u)
            db.session.flush()
            if role == "recruiter":
                db.session.add(Company(name=f"{name}'s Company", owner_id=u.id))
            db.session.commit()
            flash("Account created. Please log in.", "ok")
            return redirect(url_for("auth.login"))
    return render_template("register.html")

@auth.route("/login", methods=["GET", "POST"])
@limiter.limit("10/minute", methods=["POST"])
def login():
    if request.method == "POST":
        u = User.query.filter_by(email=request.form.get("email", "").strip().lower()).first()
        if u and u.active and u.check_password(request.form.get("password", "")):
            login_user(u)
            return redirect(url_for("main.dashboard"))
        flash("Invalid email or password.", "error")
    return render_template("login.html")

@auth.post("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("main.index"))

@auth.route("/forgot-password", methods=["GET", "POST"])
@limiter.limit("5/minute", methods=["POST"])
def forgot_password():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        user = User.query.filter_by(email=email).first()
        if user and user.active:
            token = user.generate_reset_token()
            try:
                msg = Message("Reset your HireHub password",
                              recipients=[email],
                              body=f"Use this token to reset your password: {token}\n\nThis token expires in 1 hour.")
                mail.send(msg)
            except Exception:
                current_app.logger.warning(f"Mail send failed for {email}; reset token: {token}")
            flash("If an active account exists for that email, a reset link has been sent.", "ok")
        else:
            flash("If an active account exists for that email, a reset link has been sent.", "ok")
        return redirect(url_for("auth.login"))
    return render_template("forgot_password.html")

@auth.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token):
    user = User.verify_reset_token(token)
    if not user:
        flash("Invalid or expired reset token.", "error")
        return redirect(url_for("auth.forgot_password"))
    if request.method == "POST":
        pw = request.form.get("password", "")
        confirm = request.form.get("confirm", "")
        if len(pw) < 8 or not re.search(r"\d", pw) or not re.search(r"[A-Za-z]", pw):
            flash("Password needs 8+ chars with letters and digits.", "error")
        elif pw != confirm:
            flash("Passwords do not match.", "error")
        else:
            user.set_password(pw)
            user.reset_token = None
            user.reset_token_expires = None
            db.session.commit()
            flash("Your password has been reset. Please log in.", "ok")
            return redirect(url_for("auth.login"))
    return render_template("reset_password.html", token=token)

# ---------- public ----------
@main.get("/")
def index():
    jobs = Job.query.filter_by(status="published").order_by(Job.created_at.desc()).limit(6).all()
    total_jobs = Job.query.filter_by(status="published").count()
    total_companies = Company.query.count()
    return render_template("index.html", jobs=jobs, total_jobs=total_jobs, total_companies=total_companies)

@main.get("/jobs")
def jobs():
    q = Job.query.filter_by(status="published").join(Company)
    kw, loc = request.args.get("q", "").strip(), request.args.get("location", "").strip()
    if kw:
        like = f"%{kw}%"
        q = q.filter(or_(Job.title.ilike(like), Company.name.ilike(like), Job.description.ilike(like)))
    if loc: q = q.filter(Job.location.ilike(f"%{loc}%"))
    if request.args.get("type"): q = q.filter(Job.employment_type == request.args["type"])
    if request.args.get("category"): q = q.filter(Job.category == request.args["category"])
    sort = request.args.get("sort", "newest")
    q = q.order_by(Job.created_at.asc()) if sort == "oldest" else q.order_by(Job.created_at.desc())
    page = max(1, request.args.get("page", 1, type=int))
    p = q.paginate(page=page, per_page=10, error_out=False)
    return render_template("jobs.html", p=p)

@main.get("/jobs/<int:job_id>")
def job_detail(job_id):
    job = db.get_or_404(Job, job_id)
    mine = current_user.is_authenticated and current_user.id == job.owner_id
    if job.status == "draft" and not mine: abort(404)
    existing = None
    if current_user.is_authenticated and current_user.role == "candidate":
        existing = Application.query.filter_by(candidate_id=current_user.id, job_id=job.id).first()
    return render_template("job.html", job=job, existing=existing)

@main.get("/dashboard")
@login_required
def dashboard():
    if current_user.role == "recruiter": return redirect(url_for("main.recruiter_dashboard"))
    if current_user.role == "candidate": return redirect(url_for("main.candidate_dashboard"))
    return render_template("admin.html", users=User.query.order_by(User.id).all(),
                           jobs=Job.query.count(), apps=Application.query.count(), all_jobs=Job.query.order_by(Job.created_at.desc()).all())

# ---------- candidate ----------
@main.post("/jobs/<int:job_id>/apply")
@role_required("candidate")
def apply(job_id):
    job = db.get_or_404(Job, job_id)
    app, err = apply_to_job(current_user, job, request.form.get("cover_letter", ""))
    flash(err or "Application submitted.", "error" if err else "ok")
    return redirect(url_for("main.job_detail", job_id=job_id))

@main.get("/candidate/applications")
@role_required("candidate")
def cand_apps():
    apps = Application.query.filter_by(candidate_id=current_user.id).order_by(Application.created_at.desc()).all()
    return render_template("cand_apps.html", apps=apps)

@main.post("/applications/<int:aid>/withdraw")
@role_required("candidate")
def withdraw(aid):
    a = db.get_or_404(Application, aid)
    if a.candidate_id != current_user.id: abort(403)
    err = change_status(a, "Withdrawn", current_user, by_recruiter=False)
    flash(err or "Application withdrawn.", "error" if err else "ok")
    return redirect(url_for("main.cand_apps"))

# ---------- recruiter ----------
@main.get("/recruiter/dashboard")
@role_required("recruiter")
def recruiter_dashboard():
    my_jobs = Job.query.filter_by(owner_id=current_user.id).all()
    my_job_ids = [j.id for j in my_jobs]
    counts = {
        "total":      len(my_jobs),
        "published":  sum(1 for j in my_jobs if j.status == "published"),
        "draft":      sum(1 for j in my_jobs if j.status == "draft"),
        "closed":     sum(1 for j in my_jobs if j.status == "closed"),
    }
    if my_job_ids:
        app_rows = (db.session.query(Application.job_id, func.count(Application.id), Application.status)
                    .filter(Application.job_id.in_(my_job_ids))
                    .group_by(Application.job_id, Application.status).all())
        status_counts = {}
        for job_id, cnt, status in app_rows:
            status_counts.setdefault(job_id, {})[status] = cnt
        counts["applicants"] = sum(sum(d.values()) for d in status_counts.values())
        counts["pending"] = sum(d.get("Applied", 0) for d in status_counts.values())
        counts["shortlisted"] = sum(d.get("Shortlisted", 0) for d in status_counts.values())
        recent_apps = (Application.query
                       .filter(Application.job_id.in_(my_job_ids))
                       .order_by(Application.created_at.desc())
                       .limit(6).all())
    else:
        counts["applicants"] = 0
        counts["pending"] = 0
        counts["shortlisted"] = 0
        recent_apps = []
    company = Company.query.filter_by(owner_id=current_user.id).first()
    unread = Notification.query.filter_by(user_id=current_user.id, read=False).count()
    return render_template("recruiter_dashboard.html", counts=counts, recent_apps=recent_apps, company=company, unread=unread)


@main.get("/recruiter/jobs")
@role_required("recruiter")
def rec_jobs():
    jobs = Job.query.filter_by(owner_id=current_user.id).order_by(Job.created_at.desc()).all()
    # Build applicant counts per job in a single query to avoid N+1
    if jobs:
        job_ids = [j.id for j in jobs]
        rows = (db.session.query(Application.job_id, func.count(Application.id))
                .filter(Application.job_id.in_(job_ids))
                .group_by(Application.job_id).all())
        app_counts = {row[0]: row[1] for row in rows}
    else:
        app_counts = {}
    return render_template("rec_jobs.html", jobs=jobs, app_counts=app_counts)

@main.route("/recruiter/jobs/create", methods=["GET", "POST"])
@role_required("recruiter")
def create_job():
    if request.method == "POST":
        f = request.form
        try:
            smin = int(f["salary_min"]) if f.get("salary_min") else None
            smax = int(f["salary_max"]) if f.get("salary_max") else None
        except ValueError:
            smin = smax = -1
        if not all(f.get(k, "").strip() for k in ("title", "category", "location", "employment_type", "description")):
            flash("All required fields must be filled.", "error")
        elif smin == -1 or smax == -1 or (smin is not None and smax is not None and smin > smax):
            flash("Invalid salary range.", "error")
        else:
            c = Company.query.filter_by(owner_id=current_user.id).first()
            db.session.add(Job(title=f["title"].strip(), category=f["category"].strip(), location=f["location"].strip(),
                               employment_type=f["employment_type"], description=f["description"].strip(),
                               salary_min=smin, salary_max=smax, company_id=c.id, owner_id=current_user.id,
                               status="published" if f.get("publish") else "draft"))
            db.session.commit()
            return redirect(url_for("main.rec_jobs"))
    return render_template("job_form.html")

@main.post("/recruiter/jobs/<int:job_id>/status")
@role_required("recruiter")
def job_status(job_id):
    job = db.get_or_404(Job, job_id)
    if job.owner_id != current_user.id: abort(403)
    new = request.form.get("status")
    if new in ("published", "closed"):
        job.status = new
        db.session.commit()
    return redirect(url_for("main.rec_jobs"))

@main.get("/recruiter/jobs/<int:job_id>/applicants")
@role_required("recruiter")
def applicants(job_id):
    job = db.get_or_404(Job, job_id)
    if job.owner_id != current_user.id: abort(403)
    q = Application.query.filter_by(job_id=job.id)
    if request.args.get("status"): q = q.filter_by(status=request.args["status"])
    return render_template("applicants.html", job=job, apps=q.order_by(Application.created_at.desc()).all())

@main.post("/recruiter/applications/<int:aid>/status")
@role_required("recruiter")
def rec_status(aid):
    a = db.get_or_404(Application, aid)
    if a.job.owner_id != current_user.id: abort(403)
    err = change_status(a, request.form.get("status", ""), current_user, by_recruiter=True)
    flash(err or "Status updated.", "error" if err else "ok")
    return redirect(url_for("main.applicants", job_id=a.job_id))


# ---------- candidate profile, resume and saved jobs ----------
@main.get("/candidate/profile")
@role_required("candidate")
def candidate_profile():
    profile = CandidateProfile.query.filter_by(user_id=current_user.id).first()
    if not profile:
        profile = CandidateProfile(user_id=current_user.id)
        db.session.add(profile); db.session.commit()
    fields = [profile.phone, profile.location, profile.headline, profile.summary, profile.skills, profile.education, profile.experience]
    completeness = round(sum(bool(x and str(x).strip()) for x in fields) / len(fields) * 100)
    return render_template("candidate_profile.html", profile=profile, completeness=completeness)

@main.post("/candidate/profile")
@role_required("candidate")
def save_candidate_profile():
    profile = CandidateProfile.query.filter_by(user_id=current_user.id).first()
    if not profile:
        profile = CandidateProfile(user_id=current_user.id); db.session.add(profile)
    for key, maxlen in (("phone",40),("location",120),("headline",180),("linkedin_url",300),("portfolio_url",300)):
        value = request.form.get(key, "").strip()
        if len(value) > maxlen:
            flash(f"{key.replace('_',' ').title()} is too long.", "error"); return redirect(url_for("main.candidate_profile"))
        if key.endswith("_url") and value and not re.match(r"^https?://", value, re.I):
            flash("Profile links must start with http:// or https://.", "error"); return redirect(url_for("main.candidate_profile"))
        setattr(profile, key, value or None)
    for key, maxlen in (("summary",5000),("skills",1000),("education",5000),("experience",5000)):
        value = request.form.get(key, "").strip()
        if len(value) > maxlen:
            flash(f"{key.title()} is too long.", "error"); return redirect(url_for("main.candidate_profile"))
        setattr(profile, key, value or None)
    db.session.commit(); flash("Profile saved successfully.", "ok")
    return redirect(url_for("main.candidate_profile"))

@main.post("/candidate/resume")
@role_required("candidate")
def upload_resume():
    from werkzeug.exceptions import RequestEntityTooLarge
    file = request.files.get("resume")
    if not file or not file.filename:
        flash("Choose a PDF resume first.", "error"); return redirect(url_for("main.candidate_profile"))
    original = secure_filename(file.filename)
    if not original.lower().endswith(".pdf"):
        flash("Only PDF resumes are accepted.", "error"); return redirect(url_for("main.candidate_profile"))
    data = file.stream.read(5 * 1024 * 1024 + 1)
    if len(data) > 5 * 1024 * 1024:
        flash("Resume must be 5 MB or smaller.", "error"); return redirect(url_for("main.candidate_profile"))
    if not data.startswith(b"%PDF-"):
        flash("The uploaded file does not appear to be a valid PDF.", "error"); return redirect(url_for("main.candidate_profile"))
    folder = Path(current_app.instance_path) / "private_uploads" / "resumes"
    folder.mkdir(parents=True, exist_ok=True)
    profile = CandidateProfile.query.filter_by(user_id=current_user.id).first()
    if not profile:
        profile = CandidateProfile(user_id=current_user.id); db.session.add(profile); db.session.flush()
    if profile.resume_filename:
        old = folder / profile.resume_filename
        if old.exists(): old.unlink()
    filename = f"candidate-{current_user.id}-{uuid.uuid4().hex}.pdf"
    (folder / filename).write_bytes(data)
    profile.resume_filename = filename
    db.session.commit(); flash("Resume uploaded securely.", "ok")
    return redirect(url_for("main.candidate_profile"))

@main.post("/candidate/resume/delete")
@role_required("candidate")
def delete_resume():
    profile = CandidateProfile.query.filter_by(user_id=current_user.id).first()
    if profile and profile.resume_filename:
        path = Path(current_app.instance_path) / "private_uploads" / "resumes" / profile.resume_filename
        if path.exists(): path.unlink()
        profile.resume_filename = None; db.session.commit()
    flash("Resume removed.", "ok"); return redirect(url_for("main.candidate_profile"))

@main.get("/candidate/resume/<int:candidate_id>")
@login_required
def download_resume(candidate_id):
    profile = CandidateProfile.query.filter_by(user_id=candidate_id).first_or_404()
    allowed = current_user.role == "admin" or current_user.id == candidate_id
    if current_user.role == "recruiter":
        allowed = Application.query.join(Job).filter(Application.candidate_id == candidate_id, Job.owner_id == current_user.id).first() is not None
    if not allowed or not profile.resume_filename: abort(404)
    folder = Path(current_app.instance_path) / "private_uploads" / "resumes"
    if not (folder / profile.resume_filename).is_file(): abort(404)
    return send_from_directory(folder, profile.resume_filename, as_attachment=True, download_name=f"candidate-{candidate_id}-resume.pdf", mimetype="application/pdf")

@main.get("/candidate/saved-jobs")
@role_required("candidate")
def saved_jobs():
    saved = SavedJob.query.filter_by(candidate_id=current_user.id).order_by(SavedJob.created_at.desc()).all()
    return render_template("saved_jobs.html", saved=saved)

@main.post("/jobs/<int:job_id>/save")
@role_required("candidate")
def save_job(job_id):
    job = db.get_or_404(Job, job_id)
    if job.status != "published":
        flash("Only active jobs can be saved.", "error")
    elif not SavedJob.query.filter_by(candidate_id=current_user.id, job_id=job.id).first():
        db.session.add(SavedJob(candidate_id=current_user.id, job_id=job.id)); db.session.commit(); flash("Job saved.", "ok")
    else: flash("This job is already saved.", "ok")
    return redirect(safe_return_url(url_for("main.job_detail", job_id=job_id)))

@main.post("/jobs/<int:job_id>/unsave")
@role_required("candidate")
def unsave_job(job_id):
    saved = SavedJob.query.filter_by(candidate_id=current_user.id, job_id=job_id).first()
    if saved: db.session.delete(saved); db.session.commit()
    flash("Saved job removed.", "ok"); return redirect(safe_return_url(url_for("main.saved_jobs")))

@main.get("/candidate/dashboard")
@role_required("candidate")
def candidate_dashboard():
    base_q = Application.query.filter_by(candidate_id=current_user.id)
    counts = {
        "total":       base_q.count(),
        "review":      base_q.filter_by(status="Under Review").count(),
        "shortlisted": base_q.filter_by(status="Shortlisted").count(),
        "interviews":  base_q.filter_by(status="Interview Scheduled").count(),
        "selected":    base_q.filter_by(status="Selected").count(),
        "rejected":    base_q.filter_by(status="Rejected").count(),
        "withdrawn":   base_q.filter_by(status="Withdrawn").count(),
    }
    recent = Application.query.filter_by(candidate_id=current_user.id).order_by(Application.created_at.desc()).limit(5).all()
    profile = CandidateProfile.query.filter_by(user_id=current_user.id).first()
    fields = [getattr(profile, k, None) for k in ("phone","location","headline","summary","skills","education","experience")] if profile else []
    completeness = round(sum(bool(x and str(x).strip()) for x in fields) / 7 * 100) if fields else 0
    jobs = Job.query.filter_by(status="published").order_by(Job.created_at.desc()).limit(4).all()
    unread = Notification.query.filter_by(user_id=current_user.id, read=False).count()
    return render_template("candidate_dashboard.html", counts=counts, recent=recent, completeness=completeness, jobs=jobs, unread=unread)

@main.get("/notifications")
@login_required
def notifications():
    items = Notification.query.filter_by(user_id=current_user.id).order_by(Notification.created_at.desc()).limit(100).all()
    return render_template("notifications.html", items=items)

@main.post("/notifications/<int:nid>/read")
@login_required
def notification_read(nid):
    item = Notification.query.filter_by(id=nid, user_id=current_user.id).first_or_404()
    item.read = True; db.session.commit(); return redirect(url_for("main.notifications"))

@main.post("/notifications/read-all")
@login_required
def notifications_read_all():
    Notification.query.filter_by(user_id=current_user.id, read=False).update({"read": True})
    db.session.commit(); flash("Notifications marked as read.", "ok"); return redirect(url_for("main.notifications"))

# ---------- company and job editing ----------
@main.route("/recruiter/company", methods=["GET", "POST"])
@role_required("recruiter")
def company_profile():
    company = Company.query.filter_by(owner_id=current_user.id).first()
    if not company:
        company = Company(name=f"{current_user.name}'s Company", owner_id=current_user.id); db.session.add(company); db.session.commit()
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        if not name or len(name) > 160:
            flash("Company name is required and must be under 160 characters.", "error")
        else:
            company.name = name
            for field, limit in (("website",300),("industry",100),("size",60),("location",120),("description",3000)):
                value = request.form.get(field, "").strip()
                if len(value) > limit: flash(f"{field.title()} is too long.", "error"); return redirect(url_for("main.company_profile"))
                if field == "website" and value and not re.match(r"^https?://", value, re.I):
                    flash("Website must start with http:// or https://.", "error"); return redirect(url_for("main.company_profile"))
                setattr(company, field, value or None)
            db.session.commit(); flash("Company profile updated.", "ok")
        return redirect(url_for("main.company_profile"))
    return render_template("company_profile.html", company=company)

@main.route("/recruiter/jobs/<int:job_id>/edit", methods=["GET", "POST"])
@role_required("recruiter")
def edit_job(job_id):
    job = db.get_or_404(Job, job_id)
    if job.owner_id != current_user.id: abort(403)
    if request.method == "POST":
        f = request.form
        required = ("title", "category", "location", "employment_type", "description")
        if not all(f.get(k, "").strip() for k in required): flash("Complete all required fields.", "error")
        else:
            try:
                smin = int(f["salary_min"]) if f.get("salary_min") else None
                smax = int(f["salary_max"]) if f.get("salary_max") else None
            except ValueError: smin, smax = -1, -1
            if (smin is not None and smin < 0) or (smax is not None and smax < 0) or (smin is not None and smax is not None and smin > smax):
                flash("Enter a valid salary range.", "error")
            else:
                for k in required: setattr(job, k, f[k].strip())
                job.salary_min, job.salary_max = smin, smax
                job.status = "published" if f.get("publish") else "draft"
                db.session.commit(); flash("Job updated.", "ok"); return redirect(url_for("main.rec_jobs"))
    return render_template("job_form.html", job=job, editing=True)

# ---------- interview scheduling ----------
@main.route("/recruiter/applications/<int:aid>/interview", methods=["GET", "POST"])
@role_required("recruiter")
def schedule_interview(aid):
    application = db.get_or_404(Application, aid)
    if application.job.owner_id != current_user.id: abort(403)
    if request.method == "POST":
        if application.status not in ("Applied", "Under Review", "Shortlisted", "Interview Scheduled"):
            flash("Interviews can only be scheduled for active applications.", "error")
            return redirect(url_for("main.applicants", job_id=application.job_id))
        try:
            scheduled = datetime.fromisoformat(request.form.get("scheduled_at", ""))
            duration = int(request.form.get("duration_minutes", "30"))
        except (ValueError, TypeError):
            flash("Enter a valid date and time.", "error"); return redirect(url_for("main.schedule_interview", aid=aid))
        kind = request.form.get("interview_type", "Video")
        if scheduled.replace(tzinfo=None) <= datetime.now() or duration < 15 or duration > 480 or kind not in ("Phone", "Video", "In person"):
            flash("Choose a future time, a duration from 15 to 480 minutes, and a valid interview type.", "error")
        else:
            interview = Interview(application_id=application.id, scheduled_at=scheduled, duration_minutes=duration, interview_type=kind,
                                  location_or_link=request.form.get("location_or_link", "").strip()[:500], message=request.form.get("message", "").strip()[:2000], created_by=current_user.id)
            old_status = application.status
            application.status = "Interview Scheduled"
            db.session.add(interview)
            db.session.add(StatusHistory(application_id=application.id, old_status=old_status, new_status="Interview Scheduled", changed_by=current_user.id))
            db.session.add(Notification(user_id=application.candidate_id, message=f"Interview scheduled for {application.job.title}"))
            db.session.commit()
            try:
                from flask import current_app
                from flask_socketio import emit
                socketio = current_app.extensions.get("socketio")
                if socketio:
                    socketio.emit("new_notification", {
                        "user_id": application.candidate_id,
                        "message": f"Interview scheduled for {application.job.title}",
                    }, room=f"user_{application.candidate_id}")
            except Exception:
                pass
            flash("Interview scheduled and candidate notified.", "ok"); return redirect(url_for("main.applicants", job_id=application.job_id))
    return render_template("interview_form.html", application=application)

@main.post("/recruiter/interviews/<int:iid>/status")
@role_required("recruiter")
def interview_status(iid):
    interview = db.get_or_404(Interview, iid)
    if interview.application.job.owner_id != current_user.id: abort(403)
    status = request.form.get("status")
    if status not in ("Completed", "Cancelled", "Rescheduled"):
        abort(400)
    interview.status = status
    db.session.add(Notification(user_id=interview.application.candidate_id, message=f"Interview for {interview.application.job.title}: {status.lower()}"))
    db.session.commit()
    try:
        from flask import current_app
        from flask_socketio import emit
        socketio = current_app.extensions.get("socketio")
        if socketio:
            socketio.emit("new_notification", {
                "user_id": interview.application.candidate_id,
                "message": f"Interview for {interview.application.job.title}: {status.lower()}",
            }, room=f"user_{interview.application.candidate_id}")
    except Exception:
        pass
    flash("Interview updated.", "ok")
    return redirect(url_for("main.applicants", job_id=interview.application.job_id))

# ---------- simple JSON REST API ----------
@main.get("/api/jobs")
def api_jobs():
    q = Job.query.filter_by(status="published").join(Company).order_by(Job.created_at.desc())
    kw = request.args.get("q", "").strip()
    if kw:
        like = f"%{kw}%"; q = q.filter(or_(Job.title.ilike(like), Company.name.ilike(like), Job.description.ilike(like)))
    page = max(1, request.args.get("page", 1, type=int))
    p = q.paginate(page=page, per_page=10, error_out=False)
    return jsonify(success=True, data=[{"id": j.id, "title": j.title, "company": j.company.name, "location": j.location, "category": j.category, "employment_type": j.employment_type, "salary_min": j.salary_min, "salary_max": j.salary_max, "url": url_for("main.job_detail", job_id=j.id)} for j in p.items], pagination={"page": p.page, "pages": p.pages, "total": p.total})

@main.get("/api/notifications")
@login_required
def api_notifications():
    items = Notification.query.filter_by(user_id=current_user.id).order_by(Notification.created_at.desc()).limit(100).all()
    return jsonify(success=True, data=[{"id": n.id, "message": n.message, "read": n.read, "created_at": n.created_at.isoformat()} for n in items])


@main.post("/admin/jobs/<int:job_id>/moderate")
@role_required("admin")
def moderate_job(job_id):
    job = db.get_or_404(Job, job_id)
    status = request.form.get("status")
    if status not in ("published", "closed"):
        abort(400)
    job.status = status; db.session.commit()
    flash("Job moderation updated.", "ok")
    return redirect(url_for("main.dashboard"))

# ---------- admin ----------
@main.post("/admin/users/<int:uid>/toggle")
@role_required("admin")
def toggle_user(uid):
    u = db.get_or_404(User, uid)
    if u.id != current_user.id:
        u.active = not u.active
        db.session.commit()
    return redirect(url_for("main.dashboard"))
