# Security notice

The source archive supplied for review contained a real `.env` file and a candidate resume. Those files are intentionally excluded from this cleaned repository. Treat any credentials from the original archive as compromised: rotate the PostgreSQL password and replace the Flask `SECRET_KEY` before using the application.

Never commit `.env`, database dumps, real resumes, private uploads, or production credentials. Use `.env.example` only as a template.
