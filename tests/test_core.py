import pytest
from app import create_app, db
from app.models import User, Company, Job, Application


@pytest.fixture
def client():
    # In-memory SQLite keeps the starter test suite self-contained.
    app = create_app({
        "SECRET_KEY": "test-only-secret",
        "WTF_CSRF_ENABLED": False,
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "SQLALCHEMY_TRACK_MODIFICATIONS": False,
        "RATELIMIT_ENABLED": False,
    })
    with app.app_context():
        db.create_all()
        recruiter = User(email="r@example.test", name="Recruiter", role="recruiter")
        recruiter.set_password("password123")
        candidate = User(email="c@example.test", name="Candidate", role="candidate")
        candidate.set_password("password123")
        db.session.add_all([recruiter, candidate])
        db.session.flush()
        company = Company(name="Acme", owner_id=recruiter.id)
        db.session.add(company)
        db.session.flush()
        job = Job(
            title="Junior Developer", company_id=company.id, owner_id=recruiter.id,
            category="Engineering", location="Bengaluru",
            employment_type="Full-time", description="Build web applications.",
            status="published",
        )
        db.session.add(job)
        db.session.commit()
        test_client = app.test_client()
        yield test_client
        db.session.remove()
        db.drop_all()


def login(client, email):
    return client.post("/login", data={"email": email, "password": "password123"}, follow_redirects=True)


def test_health_endpoint(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.get_json() == {"status": "ok"}


def test_duplicate_application_is_prevented(client):
    login(client, "c@example.test")
    first = client.post("/jobs/1/apply", follow_redirects=True)
    second = client.post("/jobs/1/apply", follow_redirects=True)
    assert first.status_code == 200
    assert b"Application submitted" in first.data
    assert b"already applied" in second.data
    with client.application.app_context():
        assert Application.query.count() == 1


def test_candidate_cannot_access_recruiter_routes(client):
    login(client, "c@example.test")
    assert client.get("/recruiter/jobs").status_code == 403


def test_recruiter_cannot_access_another_recruiters_job(client):
    login(client, "r@example.test")
    assert client.get("/recruiter/jobs/999/edit").status_code == 404


def test_invalid_application_status_transition_is_rejected(client):
    login(client, "c@example.test")
    client.post("/jobs/1/apply")
    client.post("/logout")
    login(client, "r@example.test")
    response = client.post(
        "/recruiter/applications/1/status",
        data={"status": "Selected"},
        follow_redirects=True,
    )
    assert b"Invalid status transition" in response.data
