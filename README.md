# HireHub — Job Portal & Applicant Tracking System

HireHub is a Flask + PostgreSQL job portal for candidates, recruiters, and administrators. This repository contains the application source and a starter automated test suite, plus candidate profile/resume management, saved jobs, notification pages, company settings, job editing, interview scheduling, and initial JSON endpoints. It is a portfolio project and should be reviewed and tested in your own environment before production use.

## Features in this version

- Candidate and recruiter registration, login, logout, password hashing, role checks, and CSRF-protected forms.
- Public job listings, keyword/location search, category/employment filters, pagination, job details, and recruiter-owned job creation/editing/publishing/closure.
- Candidate applications, duplicate prevention, withdrawal, validated status transitions, status history, and notifications.
- Candidate profile editing and completeness, PDF resume upload/replace/delete, private resume storage and authorized downloads.
- Saved jobs and a candidate dashboard with database-derived counts.
- Recruiter company profile, applicant list/status filters, interview scheduling and updates.
- User notifications, initial JSON job/notification endpoints, admin user activation and job moderation.
- PostgreSQL models and constraints; pytest starter tests.

## Requirements

- Python 3.10+
- PostgreSQL
- Git (optional)
- Node.js is not required for the current CDN-based Tailwind setup. For production, compile Tailwind locally and pin the asset version.

## Windows / PowerShell setup

From the `hirehub` directory:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` and set a long random `SECRET_KEY` and a PostgreSQL connection string. Example format:

```env
SECRET_KEY=replace-with-a-long-random-secret
DATABASE_URL=postgresql+psycopg://postgres:YOUR_PASSWORD@localhost:5432/hirehub
TEST_DATABASE_URL=postgresql+psycopg://postgres:YOUR_PASSWORD@localhost:5432/hirehub_test
FLASK_APP=run.py
```

Create the `hirehub` database in PostgreSQL before running migrations. Create a separate `hirehub_test` database only if you plan to run tests. Never use a production database for tests.

This archive already includes Alembic migrations. For a new database, run:

```powershell
flask db upgrade
```

Do not run `flask db init` when the existing `migrations` directory is present. After changing models, generate and review a migration, then apply it:

```powershell
flask db migrate -m "Describe schema change"
flask db upgrade
```

Back up databases before applying migrations. Review every generated migration before running it against data you need to keep.

Create an administrator interactively:

```powershell
python -m scripts.create_admin admin@example.com
```

Start the development server:

```powershell
flask run
```

Open `http://127.0.0.1:5000`.

## Main routes

- `/` — public landing page
- `/jobs` — job search and filters
- `/register`, `/login` — authentication
- `/candidate/dashboard` — candidate overview
- `/candidate/profile` — profile and resume management
- `/candidate/saved-jobs` — saved jobs
- `/candidate/applications` — application tracking
- `/recruiter/jobs` — recruiter job management
- `/recruiter/company` — company profile
- `/recruiter/jobs/<id>/applicants` — applicant tracking
- `/notifications` — signed-in user's notifications
- `/dashboard` — role-aware dashboard redirect
- `/health` — basic process health check
- `/api/jobs` — public JSON job listing
- `/api/notifications` — authenticated user's JSON notifications

## Tests

The starter tests use an isolated in-memory SQLite database, so they do not require a PostgreSQL test database. Run:

```powershell
python -m pytest -q
```

The tests cover health response, duplicate application prevention, role-based access, recruiter ownership checks, and invalid application status transitions. They are a starter suite, not a complete security or integration test suite. Run the application against PostgreSQL separately before deployment.

## Security notes and known limitations

- Resume files are stored under `instance/private_uploads/resumes`, not in the static directory. The route checks candidate/recruiter/admin authorization before sending a file. Production deployments should use durable private object storage or persistent disk, backups, malware scanning, and strict retention policies.
- Upload validation checks PDF extension, size, and PDF signature, but production deployments should add deeper content validation and malware scanning.
- Session-based web forms use Flask-WTF CSRF protection. API write endpoints should be designed with an explicit authentication and CSRF strategy before being added.
- Tailwind is loaded from a CDN in this version; a production build should compile and pin CSS assets.
- The project has not been deployed and the tests have not been run in a configured PostgreSQL environment. Do not describe it as production-verified until those steps are completed.

## 🚀 Deployment to Render

### Prerequisites
- GitHub account
- Render account (render.com)
- PostgreSQL database (Render provides a free tier)

### 1. Push to GitHub

```powershell
# From the HireHub project directory
git init
git add .
git commit -m "Initial commit: HireHub with live UI, password reset, security hardening"

# Create a repo on GitHub, then add it as remote
git remote add origin https://github.com/YOUR_USERNAME/hirehub.git
git branch -M main
git push -u origin main
```

> **Important:** The `.env` file and `.venv/` are already in `.gitignore` and will NOT be uploaded. Never commit secrets.

### 2. Create PostgreSQL on Render

1. Log in to Render Dashboard
2. Click **"New"** → **"PostgreSQL"**
3. Name: `hirehub-db`
4. Plan: Free
5. Region: Oregon (or closest to you)
6. Click **"Create Database"**
7. Copy the **Internal Database URL** (you'll need it)

### 3. Deploy Web Service

**Option A: Using render.yaml (blueprint)**
1. In Render Dashboard, click **"New"** → **"Blueprint"**
2. Connect your GitHub repo
3. Render will read `render.yaml` and auto-create the web service + database

**Option B: Manual setup**
1. Click **"New"** → **"Web Service"**
2. Connect your GitHub repo
3. Configure:
   - **Runtime:** Python 3
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `gunicorn -k eventlet -w 1 run:app`
   - **Plan:** Free

4. Add Environment Variables in Render Dashboard:
   - `SECRET_KEY` — long random string (generate one: `python -c "import secrets; print(secrets.token_hex(32))"`)
   - `DATABASE_URL` — from your Render PostgreSQL (Internal Database URL)
   - `FLASK_ENV` = `production`
   - `SESSION_COOKIE_SECURE` = `True`
   - `SESSION_COOKIE_SAMESITE` = `Lax`
   - `SESSION_COOKIE_HTTPONLY` = `True`
   - `MAIL_SERVER` = `smtp.sendgrid.net` (or your SMTP)
   - `MAIL_PORT` = `587`
   - `MAIL_USE_TLS` = `true`
   - `MAIL_USERNAME` = `apikey`
   - `MAIL_PASSWORD` = your SendGrid API key (leave empty if not using email)
   - `MAIL_DEFAULT_SENDER` = `noreply@yourdomain.com`

5. Click **"Create Web Service"**

### 4. Initialize the Database

After your first deploy, open the Render shell (or connect via psql) and run:

```powershell
flask db upgrade
python -m scripts.create_admin admin@example.com
```

### 5. Access Your App

Your app will be live at `https://hirehub.onrender.com` (or your chosen name).

### Environment Variables Summary

| Variable | Required | Description |
|----------|----------|-------------|
| `SECRET_KEY` | Yes | Flask signing key (generate randomly) |
| `DATABASE_URL` | Yes | PostgreSQL connection string |
| `FLASK_ENV` | Yes | Set to `production` |
| `SESSION_COOKIE_SECURE` | Yes | `True` for HTTPS |
| `MAIL_*` | No | Only needed for password reset emails |

