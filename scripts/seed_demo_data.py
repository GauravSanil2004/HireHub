import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import create_app, db
from app.models import User, Company, Job, Application

import random

app = create_app()

# Demo data targets
TARGET_USERS = 100
TARGET_COMPANIES = 50
TARGET_JOBS = 60
TARGET_APPLICATIONS = 100

random.seed(42)

first_names = [
    "Aarav", "Vivaan", "Aditya", "Arjun", "Rahul",
    "Rohan", "Kiran", "Ananya", "Diya", "Priya",
    "Sneha", "Meera", "Ishita", "Neha", "Kavya",
    "Akash", "Vikram", "Nikhil", "Varun", "Sanjay"
]

last_names = [
    "Sharma", "Kumar", "Patel", "Reddy", "Rao",
    "Shetty", "Shah", "Verma", "Nair", "Gupta",
    "Joshi", "Das", "Mishra", "Singh", "Iyer"
]

company_names = [
    "TechNova", "CloudBridge", "CodeCraft", "NextGen",
    "BrightPath", "PixelWorks", "DataSphere", "InnovateLabs",
    "WebNest", "FutureStack", "DigitalEdge", "SmartByte",
    "BlueOrbit", "DevPoint", "CoreLogic", "NexWave",
    "AppForge", "Skyline Digital", "ByteWorks", "TechOrbit"
]

job_titles = [
    "Python Developer",
    "Full Stack Developer",
    "Frontend Developer",
    "Backend Developer",
    "Software Engineer",
    "React Developer",
    "Flask Developer",
    "Java Developer",
    "Web Developer",
    "Software Development Intern",
    "Data Analyst",
    "QA Engineer",
    "DevOps Engineer",
    "UI Developer",
    "Junior Software Engineer"
]

locations = [
    "Bengaluru",
    "Mangaluru",
    "Mysuru",
    "Hyderabad",
    "Chennai",
    "Pune",
    "Mumbai",
    "Delhi",
    "Remote"
]

employment_types = [
    "Full-time",
    "Part-time",
    "Internship",
    "Contract"
]


def unique_email(prefix, number):
    return f"{prefix}{number}@hirehub.demo"


def create_users():
    """Create users until the total reaches the target."""

    current_count = User.query.count()
    users_needed = TARGET_USERS - current_count

    if users_needed <= 0:
        print(f"Users: already at target ({current_count})")
        return

    recruiter_count = User.query.filter_by(role="recruiter").count()

    # Ensure enough recruiters exist to own the demo companies.
    recruiters_needed = max(0, TARGET_COMPANIES - Company.query.count()
                           - recruiter_count)

    # Reserve enough new accounts for recruiters, then use candidates
    # for the remaining accounts.
    recruiters_to_create = min(users_needed, recruiters_needed)

    # Keep at least two new candidate accounts if space permits.
    if users_needed - recruiters_to_create >= 2:
        recruiters_to_create = min(recruiters_to_create, users_needed - 2)

    candidates_to_create = users_needed - recruiters_to_create

    for i in range(1, recruiters_to_create + 1):
        email = unique_email("recruiter", i)

        if User.query.filter_by(email=email).first():
            continue

        user = User(
            name=f"{random.choice(first_names)} {random.choice(last_names)}",
            email=email,
            role="recruiter"
        )
        user.set_password("DemoHire123")
        db.session.add(user)

    for i in range(1, candidates_to_create + 1):
        email = unique_email("candidate", i)

        if User.query.filter_by(email=email).first():
            continue

        user = User(
            name=f"{random.choice(first_names)} {random.choice(last_names)}",
            email=email,
            role="candidate"
        )
        user.set_password("DemoHire123")
        db.session.add(user)

    db.session.commit()

    print(f"Users created. Total: {User.query.count()}")


def create_companies():
    """Create companies until the total reaches the target."""

    recruiters = User.query.filter_by(role="recruiter").all()

    if not recruiters:
        print("Cannot create companies: no recruiter accounts exist.")
        return

    while Company.query.count() < TARGET_COMPANIES:
        number = Company.query.count() + 1

        company = Company(
            name=f"{random.choice(company_names)} {number}",
            owner_id=recruiters[(number - 1) % len(recruiters)].id,
            website=f"https://company{number}.example.com",
            industry=random.choice([
                "Information Technology",
                "Software Development",
                "Healthcare Technology",
                "E-commerce",
                "FinTech"
            ]),
            size=random.choice([
                "1-10",
                "11-50",
                "51-200",
                "201-500"
            ]),
            location=random.choice(locations),
            description=(
                "A fictional demo company using HireHub "
                "to manage its recruitment process."
            )
        )

        db.session.add(company)
        db.session.flush()

    db.session.commit()

    print(f"Companies created. Total: {Company.query.count()}")


def create_jobs():
    """Create published jobs until the total reaches the target."""

    companies = Company.query.all()
    recruiters = User.query.filter_by(role="recruiter").all()

    if not companies or not recruiters:
        print("Cannot create jobs: companies or recruiters are missing.")
        return

    while Job.query.count() < TARGET_JOBS:
        number = Job.query.count() + 1

        company = companies[(number - 1) % len(companies)]
        recruiter = next(
            (u for u in recruiters if u.id == company.owner_id),
            recruiters[0]
        )

        salary_min = random.randrange(300000, 900000, 50000)

        job = Job(
            title=f"{random.choice(job_titles)} - Demo {number}",
            company_id=company.id,
            owner_id=recruiter.id,
            category=random.choice([
                "Software Development",
                "Web Development",
                "Data",
                "Quality Assurance",
                "DevOps"
            ]),
            location=random.choice(locations),
            employment_type=random.choice(employment_types),
            description=(
                "This is a fictional job posting created for testing "
                "the HireHub recruitment platform.\n\n"
                "Responsibilities:\n"
                "- Develop and maintain software applications.\n"
                "- Collaborate with team members.\n"
                "- Test, debug, and improve code.\n\n"
                "Requirements:\n"
                "- Basic programming knowledge.\n"
                "- Problem-solving skills.\n"
                "- Willingness to learn and work in a team."
            ),
            salary_min=salary_min,
            salary_max=salary_min + random.randrange(100000, 400000, 50000),
            status="published"
        )

        db.session.add(job)
        db.session.flush()

    db.session.commit()

    print(f"Jobs created. Total: {Job.query.count()}")


def create_applications():
    """Create unique candidate-job applications."""

    candidates = User.query.filter_by(role="candidate").all()
    jobs = Job.query.filter_by(status="published").all()

    if not candidates or not jobs:
        print("Cannot create applications: candidates or jobs are missing.")
        return

    existing_pairs = {
        (application.candidate_id, application.job_id)
        for application in Application.query.all()
    }

    total_needed = TARGET_APPLICATIONS - Application.query.count()

    if total_needed <= 0:
        print(
            f"Applications: already at target "
            f"({Application.query.count()})"
        )
        return

    possible_pairs = [
        (candidate, job)
        for candidate in candidates
        for job in jobs
        if (candidate.id, job.id) not in existing_pairs
    ]

    if len(possible_pairs) < total_needed:
        print(
            f"Not enough unique candidate-job combinations. "
            f"Available: {len(possible_pairs)}, needed: {total_needed}"
        )
        return

    random.shuffle(possible_pairs)

    for candidate, job in possible_pairs[:total_needed]:
        application = Application(
            candidate_id=candidate.id,
            job_id=job.id,
            status="Applied",
            cover_letter=(
                f"I am interested in the {job.title} position at "
                f"{job.company.name}. I would appreciate the opportunity "
                "to discuss how my skills fit this role."
            )
        )
        db.session.add(application)

    db.session.commit()

    print(
        f"Applications created. Total: {Application.query.count()}"
    )


def main():
    with app.app_context():
        print("\nStarting HireHub demo-data generation...\n")

        create_users()
        create_companies()
        create_jobs()
        create_applications()

        print("\nFinal record counts")
        print("-------------------")
        print(f"Users:        {User.query.count()}/{TARGET_USERS}")
        print(f"Companies:    {Company.query.count()}/{TARGET_COMPANIES}")
        print(f"Jobs:         {Job.query.count()}/{TARGET_JOBS}")
        print(
            f"Applications: "
            f"{Application.query.count()}/{TARGET_APPLICATIONS}"
        )

        print("\nDemo-data generation finished.")


if __name__ == "__main__":
    main()