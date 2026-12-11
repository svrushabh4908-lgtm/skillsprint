"""Re-runnable ETL pipeline: Extract -> Transform (Pandas) -> Load (SQLite).

Extract : raw CSV files in data/raw + REST Countries API
          (falls back to data/countries_fallback.json if offline)
Transform: clean and validate with Pandas (decisions listed in CLEANING_RULES)
Load    : UPSERT / INSERT OR IGNORE so a second run adds no duplicates
Run:  python etl.py
"""
from __future__ import annotations

import json
import logging
import re
import sqlite3

import pandas as pd
import requests

import config
from db import get_connection, init_schema, transaction

logger = logging.getLogger("etl")

# Every cleaning decision, in plain words (also printed in the README/report)
CLEANING_RULES = {
    "S1": "Emails trimmed and lower-cased before any comparison.",
    "S2": "Rows whose email has no valid user@domain.tld form are dropped.",
    "S3": "Duplicate emails: keep the earliest sign-up, drop the rest and "
          "point their enrollments to the kept student.",
    "S4": "Names title-cased; country codes upper-cased; codes not found in "
          "REST Countries set to NULL (learner kept, country unknown).",
    "S5": "Education level standardised to the four allowed values.",
    "C1": "Course titles/categories: spaces trimmed and collapsed, smart "
          "title case (SQL, AWS, AI... kept upper-case).",
    "C2": "Duplicate course codes: first row kept.",
    "D1": "Dates in YYYY-MM-DD or DD/MM/YYYY are parsed to ISO dates; "
          "unparseable dates drop the row.",
    "E1": "Enrollment status trimmed and lower-cased; exact duplicate "
          "(student, course) rows dropped; progress clipped to 0-100.",
    "A1": "Assessment type trimmed and lower-cased (pre/post).",
    "A2": "Scores above 100, below 0 or missing are DROPPED, not capped: "
          "capping would invent a value and bias the improvement figure.",
    "A3": "Repeated test for the same enrollment and type: keep the latest.",
}

ACRONYMS = {"SQL", "AWS", "AI", "ML", "UI/UX", "BI", "HTML", "CSS", "REST",
            "CI/CD", "C"}
SPECIAL = {"javascript": "JavaScript", "github": "GitHub",
           "devops": "DevOps", "apis": "APIs", "node.js": "Node.js"}
SMALL = {"and", "with", "for", "of", "in", "to", "the"}
EMAIL_RE = r"^[\w.+-]+@[\w-]+(\.[\w-]+)+$"


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def smart_title(text: str) -> str:
    """'  python FOR  data science ' -> 'Python for Data Science'."""
    words = re.sub(r"\s+", " ", str(text).strip()).split(" ")
    out = []
    for i, w in enumerate(words):
        if w.upper() in ACRONYMS:
            out.append(w.upper())
        elif w.lower() in SPECIAL:
            out.append(SPECIAL[w.lower()])
        elif w.lower() in SMALL and i > 0:
            out.append(w.lower())
        else:
            out.append(w.capitalize())
    return " ".join(out)


def parse_mixed_dates(series: pd.Series) -> pd.Series:
    """Parse ISO dates first, then Indian DD/MM/YYYY dates."""
    s = series.astype(str).str.strip()
    iso = pd.to_datetime(s, format="%Y-%m-%d", errors="coerce")
    indian = pd.to_datetime(s, format="%d/%m/%Y", errors="coerce")
    return iso.fillna(indian)


# --------------------------------------------------------------------------
# EXTRACT
# --------------------------------------------------------------------------
def extract_countries(use_api: bool = True) -> list[dict]:
    if use_api:
        try:
            resp = requests.get(config.COUNTRIES_API_URL,
                                timeout=config.API_TIMEOUT)
            resp.raise_for_status()
            data = resp.json()
            # The API must return a list of country objects. Anything else
            # (e.g. an error message like {"message": ...}) is rejected.
            if not isinstance(data, list) or not all(
                    isinstance(c, dict) and c.get("cca2") for c in data):
                raise ValueError(f"unexpected API response: {str(data)[:120]}")
            logger.info("Extracted %d countries from REST Countries API",
                        len(data))
            return data
        except (requests.RequestException, ValueError) as exc:
            logger.warning("API failed (%s) - using fallback file", exc)
    data = json.loads(config.COUNTRIES_FALLBACK.read_text())
    logger.info("Extracted %d countries from fallback JSON", len(data))
    return data


def extract_raw(raw_dir=None) -> dict[str, pd.DataFrame]:
    raw = raw_dir or config.RAW_DIR
    frames = {}
    for name in ("instructors", "courses", "students", "enrollments",
                 "assessments"):
        path = raw / f"{name}_raw.csv"
        if not path.exists():
            raise FileNotFoundError(
                f"{path} missing - run 'python generate_data.py' first")
        frames[name] = pd.read_csv(path, dtype=str, keep_default_na=False,
                                   na_values=[""])
        logger.info("Extracted %-12s %6d rows", name, len(frames[name]))
    return frames


# --------------------------------------------------------------------------
# TRANSFORM
# --------------------------------------------------------------------------
def transform_countries(data: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame({
        "country_code": [c.get("cca2") for c in data],
        "country_name": [c.get("name", {}).get("common") for c in data],
        "region": [c.get("region") or "Unknown" for c in data],
        "subregion": [c.get("subregion") or None for c in data],
    })
    df = df.dropna(subset=["country_code", "country_name"])
    df = df[df["country_code"].str.len() == 2]
    return df.drop_duplicates("country_code").reset_index(drop=True)


def clean_people(df: pd.DataFrame, valid_codes: set,
                 report: dict) -> pd.DataFrame:
    """Rules S1, S2, S4 - shared by students and instructors."""
    df = df.copy()
    df["email"] = df["email"].astype(str).str.strip().str.lower()   # S1
    ok = df["email"].str.match(EMAIL_RE)
    report["invalid_emails_dropped"] = (
        report.get("invalid_emails_dropped", 0) + int((~ok).sum()))
    df = df[ok]                                                       # S2
    for col in ("first_name", "last_name", "city"):
        df[col] = df[col].fillna("").str.strip().str.title()
    codes = df["country_code"].fillna("").str.strip().str.upper()
    unknown = ~codes.isin(valid_codes)
    report["unknown_country_set_null"] = (
        report.get("unknown_country_set_null", 0) + int(unknown.sum()))
    df["country_code"] = codes.where(~unknown, None)                  # S4
    df["phone"] = df["phone"].fillna("").str.strip()
    return df


def transform_students(df: pd.DataFrame, valid_codes: set,
                       report: dict) -> tuple[pd.DataFrame, dict]:
    df = clean_people(df, valid_codes, report)
    df["signup_date"] = parse_mixed_dates(df["signup_date"])          # D1
    df = df.dropna(subset=["signup_date"])
    levels = {lvl.lower(): lvl for lvl in ("High School", "Undergraduate",
                                           "Postgraduate",
                                           "Working Professional")}
    df["education_level"] = (df["education_level"].str.strip().str.lower()
                             .map(levels).fillna("Undergraduate"))    # S5

    # S3: keep earliest sign-up per email, remember which refs were merged
    df = df.sort_values(["email", "signup_date"])
    keeper = df.groupby("email")["student_ref"].transform("first")
    ref_map = dict(zip(df["student_ref"], keeper))
    before = len(df)
    df = df.drop_duplicates("email", keep="first")
    report["duplicate_students_dropped"] = before - len(df)

    # engineered columns (used in analysis, not stored in the 3NF tables)
    df["full_name"] = df["first_name"] + " " + df["last_name"]
    df["email_domain"] = df["email"].str.split("@").str[1]
    df["signup_month"] = df["signup_date"].dt.to_period("M").astype(str)
    df["signup_date"] = df["signup_date"].dt.strftime("%Y-%m-%d")
    return df.reset_index(drop=True), ref_map


def transform_instructors(df: pd.DataFrame, valid_codes: set,
                          report: dict) -> pd.DataFrame:
    df = clean_people(df, valid_codes, report)
    df["hire_date"] = parse_mixed_dates(df["hire_date"])
    df = df.dropna(subset=["hire_date"])
    df["years_teaching"] = ((pd.Timestamp("2026-12-01") - df["hire_date"])
                            .dt.days // 365)
    df["hire_date"] = df["hire_date"].dt.strftime("%Y-%m-%d")
    df["expertise"] = df["expertise"].map(smart_title)
    df["rating"] = pd.to_numeric(df["rating"], errors="coerce").clip(0, 5)
    return df.drop_duplicates("email").reset_index(drop=True)


def transform_courses(df: pd.DataFrame, report: dict) -> pd.DataFrame:
    df = df.copy()
    raw_titles = df["title"].copy()
    df["title"] = df["title"].map(smart_title)                        # C1
    df["category"] = df["category"].map(smart_title)
    report["course_titles_fixed"] = int((raw_titles != df["title"]).sum())
    df["course_code"] = df["course_code"].str.strip().str.upper()
    before = len(df)
    df = df.drop_duplicates("course_code", keep="first")              # C2
    report["duplicate_courses_dropped"] = before - len(df)
    df["price_inr"] = pd.to_numeric(df["price_inr"], errors="coerce")
    df["duration_weeks"] = pd.to_numeric(df["duration_weeks"],
                                         errors="coerce").astype("Int64")
    df["price_band"] = pd.cut(df["price_inr"], bins=[0, 2999, 5999, 99999],
                              labels=["Budget", "Standard", "Premium"])
    return df.reset_index(drop=True)


def transform_enrollments(df: pd.DataFrame, ref_map: dict,
                          report: dict) -> pd.DataFrame:
    df = df.copy()
    df["student_ref"] = df["student_ref"].map(ref_map)    # S3 re-pointing
    df = df.dropna(subset=["student_ref"])
    df["course_code"] = df["course_code"].str.strip().str.upper()
    df["status"] = df["status"].str.strip().str.lower()               # E1
    df = df[df["status"].isin(["active", "completed", "dropped"])]
    df["progress_pct"] = (pd.to_numeric(df["progress_pct"], errors="coerce")
                          .fillna(0).clip(0, 100).astype(int))
    df["enrolled_on"] = parse_mixed_dates(df["enrolled_on"])          # D1
    df = df.dropna(subset=["enrolled_on"])
    before = len(df)
    df = df.drop_duplicates(["student_ref", "course_code"], keep="first")
    report["duplicate_enrollments_dropped"] = before - len(df)
    df["enroll_month"] = df["enrolled_on"].dt.to_period("M").astype(str)
    df["enroll_weekday"] = df["enrolled_on"].dt.day_name()
    df["enrolled_on"] = df["enrolled_on"].dt.strftime("%Y-%m-%d")
    return df.reset_index(drop=True)


def transform_assessments(df: pd.DataFrame, report: dict) -> pd.DataFrame:
    df = df.copy()
    df["assessment_type"] = df["assessment_type"].str.strip().str.lower()
    df = df[df["assessment_type"].isin(["pre", "post"])]              # A1
    df["score"] = pd.to_numeric(df["score"], errors="coerce")
    report["scores_above_100_dropped"] = int((df["score"] > 100).sum())
    report["scores_below_0_dropped"] = int((df["score"] < 0).sum())
    report["scores_missing_dropped"] = int(df["score"].isna().sum())
    df = df[df["score"].between(0, 100)]                              # A2
    df["taken_on"] = parse_mixed_dates(df["taken_on"])
    df = df.dropna(subset=["taken_on"])
    before = len(df)
    df = (df.sort_values("taken_on")
            .drop_duplicates(["enrollment_ref", "assessment_type"],
                             keep="last"))                            # A3
    report["repeated_tests_dropped"] = before - len(df)
    df["score_band"] = pd.cut(df["score"], bins=[-0.1, 40, 60, 75, 100],
                              labels=["Fail", "Pass", "Merit",
                                      "Distinction"])
    df["taken_on"] = df["taken_on"].dt.strftime("%Y-%m-%d")
    return df.reset_index(drop=True)


def transform(raw: dict, countries: pd.DataFrame) -> tuple[dict, dict]:
    report: dict = {}
    codes = set(countries["country_code"])
    students, ref_map = transform_students(raw["students"], codes, report)
    clean = {
        "countries": countries,
        "instructors": transform_instructors(raw["instructors"], codes,
                                             report),
        "courses": transform_courses(raw["courses"], report),
        "students": students,
        "enrollments": transform_enrollments(raw["enrollments"], ref_map,
                                             report),
        "assessments": transform_assessments(raw["assessments"], report),
    }
    for key, value in report.items():
        logger.info("Cleaning: %-30s %d", key, value)
    return clean, report


# --------------------------------------------------------------------------
# LOAD
# --------------------------------------------------------------------------
def _rows(df: pd.DataFrame, cols: list[str]) -> list[tuple]:
    """DataFrame -> list of tuples with NaN turned into None for SQLite."""
    out = df[cols].astype(object).where(df[cols].notna(), None)
    return [tuple(r) for r in out.itertuples(index=False)]


def _upsert_people(conn, df: pd.DataFrame) -> pd.DataFrame:
    conn.executemany(
        """INSERT INTO person (first_name, last_name, email, phone, city,
                               country_code)
           VALUES (?, ?, ?, ?, ?, ?)
           ON CONFLICT (email) DO UPDATE SET
               first_name = excluded.first_name,
               last_name = excluded.last_name, phone = excluded.phone,
               city = excluded.city, country_code = excluded.country_code""",
        _rows(df, ["first_name", "last_name", "email", "phone", "city",
                   "country_code"]))
    ids = pd.read_sql("SELECT person_id, email FROM person", conn)
    return df.merge(ids, on="email", how="left")   # pandas merge -> ids


def load(conn: sqlite3.Connection, clean: dict) -> None:
    with transaction(conn):
        conn.executemany(
            """INSERT INTO country (country_code, country_name, region,
                                    subregion)
               VALUES (?, ?, ?, ?)
               ON CONFLICT (country_code) DO UPDATE SET
                   country_name = excluded.country_name,
                   region = excluded.region,
                   subregion = excluded.subregion""",
            _rows(clean["countries"], ["country_code", "country_name",
                                       "region", "subregion"]))

        inst = _upsert_people(conn, clean["instructors"])
        conn.executemany(
            """INSERT INTO instructor (person_id, expertise, hire_date, rating)
               VALUES (?, ?, ?, ?)
               ON CONFLICT (person_id) DO UPDATE SET
                   expertise = excluded.expertise, rating = excluded.rating""",
            _rows(inst, ["person_id", "expertise", "hire_date", "rating"]))

        courses = clean["courses"]
        conn.executemany("INSERT OR IGNORE INTO category (name) VALUES (?)",
                         [(c,) for c in courses["category"].unique()])
        cats = pd.read_sql(
            "SELECT category_id, name AS category FROM category", conn)
        courses = (courses.merge(cats, on="category")
                   .merge(inst[["instructor_ref", "person_id"]],
                          on="instructor_ref", how="left")
                   .rename(columns={"person_id": "instructor_id"}))
        conn.executemany(
            """INSERT INTO course (course_code, title, category_id,
                   instructor_id, level, price_inr, duration_weeks)
               VALUES (?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT (course_code) DO UPDATE SET
                   title = excluded.title,
                   category_id = excluded.category_id,
                   instructor_id = excluded.instructor_id,
                   price_inr = excluded.price_inr""",
            _rows(courses, ["course_code", "title", "category_id",
                            "instructor_id", "level", "price_inr",
                            "duration_weeks"]))

        stu = _upsert_people(conn, clean["students"])
        conn.executemany(
            """INSERT INTO student (person_id, signup_date, education_level)
               VALUES (?, ?, ?)
               ON CONFLICT (person_id) DO UPDATE SET
                   education_level = excluded.education_level""",
            _rows(stu, ["person_id", "signup_date", "education_level"]))

        course_ids = pd.read_sql("SELECT course_id, course_code FROM course",
                                 conn)
        enr = (clean["enrollments"]
               .merge(stu[["student_ref", "person_id"]], on="student_ref")
               .merge(course_ids, on="course_code"))
        conn.executemany(
            """INSERT INTO enrollment (student_id, course_id, enrolled_on,
                                       status, progress_pct)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT (student_id, course_id) DO UPDATE SET
                   status = excluded.status,
                   progress_pct = excluded.progress_pct""",
            _rows(enr, ["person_id", "course_id", "enrolled_on", "status",
                        "progress_pct"]))

        enr_ids = pd.read_sql(
            "SELECT enrollment_id, student_id AS person_id, course_id "
            "FROM enrollment", conn)
        enr = enr.merge(enr_ids, on=["person_id", "course_id"])
        asm = clean["assessments"].merge(
            enr[["enrollment_ref", "enrollment_id"]], on="enrollment_ref")
        conn.executemany(
            """INSERT INTO assessment (enrollment_id, assessment_type, score,
                                       taken_on)
               VALUES (?, ?, ?, ?)
               ON CONFLICT (enrollment_id, assessment_type) DO UPDATE SET
                   score = excluded.score, taken_on = excluded.taken_on""",
            _rows(asm, ["enrollment_id", "assessment_type", "score",
                        "taken_on"]))
    logger.info("Load committed")


def table_counts(conn: sqlite3.Connection) -> dict[str, int]:
    tables = ["country", "person", "student", "instructor", "category",
              "course", "enrollment", "assessment"]
    return {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            for t in tables}


def run_etl(conn: sqlite3.Connection, raw_dir=None, use_api: bool = True,
            save_clean: bool = True) -> dict:
    logger.info("ETL started")
    countries = transform_countries(extract_countries(use_api))
    clean, report = transform(extract_raw(raw_dir), countries)
    if save_clean:
        config.CLEAN_DIR.mkdir(parents=True, exist_ok=True)
        for name, df in clean.items():
            df.to_csv(config.CLEAN_DIR / f"{name}_clean.csv", index=False)
    load(conn, clean)
    counts = table_counts(conn)
    for table, n in counts.items():
        logger.info("Table %-11s %6d rows", table, n)
    logger.info("ETL finished")
    return {"counts": counts, "cleaning": report}


def main() -> None:
    log_file = config.setup_logging("etl")
    conn = get_connection()
    try:
        init_schema(conn)
        result = run_etl(conn)
    finally:
        conn.close()
    print("\nRows per table:", result["counts"])
    print("Log written to", log_file)


if __name__ == "__main__":
    main()
