"""Generate SYNTHETIC raw CSV files (with deliberate quality problems).

The files imitate the separate spreadsheets SkillSprint uses today.
Problems added on purpose, so the ETL has something to clean:
  * duplicate students (same email in different case / with spaces)
  * invalid emails and unknown country codes
  * inconsistent course titles and category names (case, extra spaces)
  * duplicate course and enrollment rows
  * mixed date formats (YYYY-MM-DD and DD/MM/YYYY)
  * scores above 100, negative scores, missing scores, repeated tests
Run:  python generate_data.py
"""
from __future__ import annotations

import logging
import random
from datetime import date, timedelta

import numpy as np
import pandas as pd
from faker import Faker

import config

logger = logging.getLogger(__name__)

N_STUDENTS = 9000
TODAY = date(2026, 12, 1)

TOPICS = {
    "Programming": ["Python Programming", "Java Fundamentals",
                    "C Programming", "Data Structures and Algorithms",
                    "Object Oriented Design", "Go Programming"],
    "Data Science": ["Data Analysis with Pandas", "SQL for Analytics",
                     "Statistics for Data Science",
                     "Data Visualisation with Matplotlib",
                     "Excel for Business Analysis", "Power BI Dashboards",
                     "Big Data with Spark"],
    "Web Development": ["HTML and CSS", "JavaScript Essentials",
                        "React Front End", "Django Web Apps",
                        "Flask REST APIs", "Node.js Backends"],
    "Cloud & DevOps": ["AWS Cloud Practitioner", "Docker and Kubernetes",
                       "Linux Administration", "Git and GitHub",
                       "CI/CD Pipelines"],
    "AI & ML": ["Machine Learning Basics", "Deep Learning with Keras",
                "Natural Language Processing", "Computer Vision",
                "Generative AI Applications", "Reinforcement Learning"],
    "Design": ["UI/UX Design", "Figma Prototyping",
               "Graphic Design Principles"],
    "Business": ["Digital Marketing", "Product Management",
                 "Business Communication", "Financial Modelling"],
    "Cyber Security": ["Ethical Hacking Foundations", "Network Security",
                       "Cloud Security"],
}
LEVELS = ["Beginner", "Intermediate", "Advanced"]
EDUCATION = ["High School", "Undergraduate", "Postgraduate",
             "Working Professional"]
INDIAN_CITIES = ["Hyderabad"] * 11 + ["Secunderabad", "Warangal",
                                      "Vijayawada", "Bengaluru", "Chennai",
                                      "Pune", "Mumbai", "Delhi"]
OTHER_CITIES = {
    "US": ["New York", "Dallas", "San Jose"], "GB": ["London", "Leicester"],
    "AE": ["Dubai", "Abu Dhabi"], "SA": ["Riyadh", "Jeddah"],
    "SG": ["Singapore"], "MY": ["Kuala Lumpur"], "AU": ["Sydney", "Melbourne"],
    "CA": ["Toronto", "Vancouver"], "DE": ["Berlin", "Munich"],
    "NG": ["Lagos"], "KE": ["Nairobi"], "BD": ["Dhaka"], "LK": ["Colombo"],
    "NP": ["Kathmandu"], "ZA": ["Johannesburg"], "PH": ["Manila"],
    "ID": ["Jakarta"], "QA": ["Doha"], "OM": ["Muscat"], "KW": ["Kuwait City"],
    "NZ": ["Auckland"], "FR": ["Paris"], "JP": ["Tokyo"],
}
OTHER_COUNTRIES = list(OTHER_CITIES)
DOMAINS = ["gmail.com", "yahoo.co.in", "outlook.com", "hotmail.com",
           "rediffmail.com"]


def messy(text: str, rng: random.Random) -> str:
    """Return the text with a random formatting problem (or unchanged)."""
    return rng.choice([
        text, text, text, text.upper(), text.lower(), f"  {text} ",
        text.replace(" ", "  ", 1),
    ])


def slug(name: str) -> str:
    """Keep only letters/digits so generated emails are valid."""
    return "".join(ch for ch in name.lower() if ch.isalnum())


def mixed_date(d: date, rng: random.Random) -> str:
    """70% ISO dates, 30% Indian DD/MM/YYYY dates."""
    return d.isoformat() if rng.random() < 0.7 else d.strftime("%d/%m/%Y")


def random_date(start: date, end: date, rng: random.Random) -> date:
    return start + timedelta(days=rng.randint(0, max((end - start).days, 0)))


def make_instructors_and_courses(fake: Faker, rng: random.Random):
    instructors, courses = [], []
    code = 1
    for cat, topics in TOPICS.items():
        for topic in topics:
            ref = f"I{len(instructors) + 1:03d}"
            first, last = fake.first_name(), fake.last_name()
            email = (f"{slug(first)}.{slug(last)}{len(instructors) + 1}"
                     "@skillsprint.in")
            instructors.append({
                "instructor_ref": ref, "first_name": first,
                "last_name": last,
                "email": email.upper() if rng.random() < 0.2 else email,
                "phone": f"+91 9{rng.randint(100000000, 999999999)}",
                "city": "Hyderabad", "country_code": "IN",
                "expertise": cat,
                "hire_date": mixed_date(random_date(date(2018, 1, 1),
                                                    date(2023, 12, 31), rng),
                                        rng),
                "rating": round(rng.uniform(3.2, 5.0), 1),
            })
            for level in LEVELS:
                courses.append({
                    "course_code": f"CRS-{code:03d}",
                    "title": messy(f"{topic} - {level}", rng),
                    "category": messy(cat, rng),
                    "level": level,
                    "instructor_ref": ref,
                    "price_inr": rng.choice([1999, 2999, 3999, 4999, 6999,
                                             9999]),
                    "duration_weeks": rng.choice([4, 6, 8, 10, 12]),
                })
                code += 1
    # 5 duplicate course rows with a differently formatted title
    for c in rng.sample(courses, 5):
        dup = dict(c)
        dup["title"] = c["title"].strip().upper()
        courses.append(dup)
    return pd.DataFrame(instructors), pd.DataFrame(courses)


def make_students(fake: Faker, rng: random.Random) -> pd.DataFrame:
    rows = []
    for i in range(1, N_STUDENTS + 1):
        first, last = fake.first_name(), fake.last_name()
        india = rng.random() < 0.8
        country = "IN" if india else rng.choice(OTHER_COUNTRIES)
        rows.append({
            "student_ref": f"S{i:05d}", "first_name": first,
            "last_name": last,
            "email": f"{slug(first)}.{slug(last)}{i}@{rng.choice(DOMAINS)}",
            "phone": f"+91 {rng.randint(6000000000, 9999999999)}"
            if india else "",
            "city": rng.choice(INDIAN_CITIES if india
                               else OTHER_CITIES[country]),
            "country_code": country,
            "signup_date": random_date(date(2024, 1, 1), date(2026, 9, 30),
                                       rng),
            "education_level": rng.choice(EDUCATION),
        })
    df = pd.DataFrame(rows)

    # problems: unknown country codes and lower-case country/education
    idx = rng.sample(range(len(df)), 25)
    df.loc[idx, "country_code"] = rng.choice(["XX", "ZZ", ""])
    idx = rng.sample(range(len(df)), 200)
    df.loc[idx, "country_code"] = df.loc[idx, "country_code"].str.lower()
    idx = rng.sample(range(len(df)), 150)
    df.loc[idx, "education_level"] = df.loc[idx, "education_level"].str.lower()

    # duplicates: same person signs up again later (email in upper case)
    dups = df.sample(120, random_state=1).copy()
    dups["student_ref"] = [f"S{N_STUDENTS + k + 1:05d}"
                           for k in range(len(dups))]
    dups["email"] = "  " + dups["email"].str.upper()
    dups["signup_date"] = dups["signup_date"] + timedelta(days=30)
    # invalid emails (no @)
    bad = df.sample(30, random_state=2).copy()
    bad["student_ref"] = [f"S{N_STUDENTS + 200 + k:05d}"
                          for k in range(len(bad))]
    bad["email"] = bad["email"].str.replace("@", ".at.", regex=False)
    df = pd.concat([df, dups, bad], ignore_index=True)
    df["signup_date"] = [mixed_date(d, rng) for d in df["signup_date"]]
    return df


def make_enrollments_and_assessments(students: pd.DataFrame,
                                     courses: pd.DataFrame,
                                     rng: random.Random,
                                     np_rng: np.random.Generator):
    # only the first N_STUDENTS rows are "original" people
    originals = students.iloc[:N_STUDENTS]
    course_list = courses.drop_duplicates("course_code").to_dict("records")
    popularity = [rng.uniform(0.3, 3.0) for _ in course_list]
    # each instructor has a hidden "teaching effect" on improvement
    effect = {ref: np_rng.normal(0, 6)
              for ref in courses["instructor_ref"].unique()}

    enrollments, assessments = [], []
    for st in originals.itertuples():
        signup = pd.to_datetime(st.signup_date, dayfirst=("/" in
                                                          st.signup_date))
        signup = signup.date()
        k = rng.choices([1, 2, 3, 4], weights=[35, 35, 20, 10])[0]
        chosen = {id(c): c for c in rng.choices(course_list,
                                                weights=popularity, k=k)}
        for c in chosen.values():
            ref = f"E{len(enrollments) + 1:06d}"
            enrolled = random_date(signup, date(2026, 11, 15), rng)
            end = enrolled + timedelta(weeks=c["duration_weeks"])
            r = rng.random()
            if r < 0.2:
                status, progress = "dropped", rng.randint(5, 50)
            elif end < TODAY and r < 0.85:
                status, progress = "completed", 100
            else:
                status, progress = "active", rng.randint(10, 90)
            enrollments.append({
                "enrollment_ref": ref, "student_ref": st.student_ref,
                "course_code": c["course_code"],
                "enrolled_on": mixed_date(enrolled, rng),
                "status": messy(status, rng).replace("  ", " "),
                "progress_pct": progress,
            })
            pre = float(np.clip(np_rng.normal(45, 12), 5, 90))
            assessments.append({
                "enrollment_ref": ref, "assessment_type": "pre",
                "score": round(pre, 1),
                "taken_on": mixed_date(enrolled + timedelta(days=1), rng)})
            if status == "completed" or (status == "active"
                                         and rng.random() < 0.3):
                gain = 18 + effect[c["instructor_ref"]] \
                    + np_rng.normal(0, 8)
                post = float(np.clip(pre + gain, 0, 100))
                taken = min(end, TODAY - timedelta(days=1))
                assessments.append({
                    "enrollment_ref": ref, "assessment_type": "post",
                    "score": round(post, 1),
                    "taken_on": mixed_date(taken, rng)})

    enr = pd.DataFrame(enrollments)
    enr = pd.concat([enr, enr.sample(150, random_state=3)],
                    ignore_index=True)  # exact duplicate rows

    asm = pd.DataFrame(assessments)
    asm["assessment_type"] = [messy(t, rng) for t in asm["assessment_type"]]
    n = len(asm)
    over = rng.sample(range(n), 80)
    asm.loc[over, "score"] = [rng.choice([105, 110, 150, 250, 999])
                              for _ in over]
    neg = rng.sample(range(n), 20)
    asm.loc[neg, "score"] = -5
    missing = rng.sample(range(n), 40)
    asm.loc[missing, "score"] = np.nan
    repeat = asm.sample(60, random_state=4).copy()  # re-taken tests
    asm = pd.concat([asm, repeat], ignore_index=True)
    return enr, asm


def generate(out_dir=None, seed: int | None = None) -> dict:
    """Write the raw CSV files and return their row counts."""
    out = out_dir or config.RAW_DIR
    out.mkdir(parents=True, exist_ok=True)
    seed = config.FAKER_SEED if seed is None else seed
    fake = Faker(["en_IN"])
    Faker.seed(seed)
    rng = random.Random(seed)
    np_rng = np.random.default_rng(seed)

    instructors, courses = make_instructors_and_courses(fake, rng)
    students = make_students(fake, rng)
    enrollments, assessments = make_enrollments_and_assessments(
        students, courses, rng, np_rng)

    frames = {"instructors": instructors, "courses": courses,
              "students": students, "enrollments": enrollments,
              "assessments": assessments}
    for name, df in frames.items():
        df.to_csv(out / f"{name}_raw.csv", index=False)
        logger.info("Wrote %s_raw.csv (%d rows)", name, len(df))
    return {name: len(df) for name, df in frames.items()}


if __name__ == "__main__":
    config.setup_logging("generate")
    counts = generate()
    print("Raw files written to", config.RAW_DIR)
    for name, n in counts.items():
        print(f"  {name:<12} {n:>6} rows")
