import pandas as pd
import pytest

import etl


@pytest.fixture
def raw_dir(tmp_path):
    """Tiny raw CSV files with the same problems as the real data."""
    pd.DataFrame([
        {"instructor_ref": "I001", "first_name": "ravi", "last_name": "kumar",
         "email": "RAVI@SKILLSPRINT.IN", "phone": "", "city": "hyderabad",
         "country_code": "in", "expertise": "programming",
         "hire_date": "15/06/2020", "rating": "4.5"},
    ]).to_csv(tmp_path / "instructors_raw.csv", index=False)
    pd.DataFrame([
        {"course_code": "CRS-001", "title": "  PYTHON PROGRAMMING - BEGINNER",
         "category": "programming ", "level": "Beginner",
         "instructor_ref": "I001", "price_inr": "2999",
         "duration_weeks": "6"},
        {"course_code": "crs-001", "title": "python programming - beginner",
         "category": "Programming", "level": "Beginner",
         "instructor_ref": "I001", "price_inr": "2999",
         "duration_weeks": "6"},
    ]).to_csv(tmp_path / "courses_raw.csv", index=False)
    pd.DataFrame([
        {"student_ref": "S1", "first_name": "asha", "last_name": "reddy",
         "email": "asha@example.com", "phone": "", "city": "Hyderabad",
         "country_code": "IN", "signup_date": "2025-01-05",
         "education_level": "undergraduate"},
        {"student_ref": "S2", "first_name": "asha", "last_name": "reddy",
         "email": "  ASHA@EXAMPLE.COM", "phone": "", "city": "Hyderabad",
         "country_code": "XX", "signup_date": "05/02/2025",
         "education_level": "Undergraduate"},
        {"student_ref": "S3", "first_name": "bad", "last_name": "email",
         "email": "bad.at.example.com", "phone": "", "city": "Hyderabad",
         "country_code": "IN", "signup_date": "2025-01-05",
         "education_level": "Undergraduate"},
    ]).to_csv(tmp_path / "students_raw.csv", index=False)
    pd.DataFrame([
        {"enrollment_ref": "E1", "student_ref": "S2", "course_code": "CRS-001",
         "enrolled_on": "10/02/2025", "status": " Completed ",
         "progress_pct": "100"},
    ]).to_csv(tmp_path / "enrollments_raw.csv", index=False)
    pd.DataFrame([
        {"enrollment_ref": "E1", "assessment_type": "PRE", "score": "40",
         "taken_on": "2025-02-11"},
        {"enrollment_ref": "E1", "assessment_type": "post", "score": "150",
         "taken_on": "2025-04-01"},
        {"enrollment_ref": "E1", "assessment_type": "post", "score": "70",
         "taken_on": "2025-04-02"},
    ]).to_csv(tmp_path / "assessments_raw.csv", index=False)
    return tmp_path


def test_smart_title_fixes_inconsistent_titles():
    assert etl.smart_title("  PYTHON   for data SCIENCE ") == \
        "Python for Data Science"
    assert etl.smart_title("flask rest apis") == "Flask REST APIs"


def test_parse_mixed_dates():
    out = etl.parse_mixed_dates(pd.Series(["2025-03-04", "04/03/2025", "x"]))
    assert out[0] == out[1] == pd.Timestamp("2025-03-04")
    assert pd.isna(out[2])


def test_transform_cleans_problems(raw_dir):
    countries = etl.transform_countries(
        [{"cca2": "IN", "name": {"common": "India"}, "region": "Asia",
          "subregion": "Southern Asia"}])
    clean, report = etl.transform(etl.extract_raw(raw_dir), countries)
    students = clean["students"]
    assert len(students) == 1                       # duplicate + bad email
    assert report["duplicate_students_dropped"] == 1
    assert report["invalid_emails_dropped"] == 1
    assert len(clean["courses"]) == 1               # duplicate course code
    assert clean["courses"]["title"][0] == "Python Programming - Beginner"
    asm = clean["assessments"]
    assert asm["score"].max() <= 100                # 150 dropped
    assert report["scores_above_100_dropped"] == 1
    # enrollment of the duplicate S2 was re-pointed to the kept S1
    assert clean["enrollments"]["student_ref"].tolist() == ["S1"]


def test_load_twice_creates_no_duplicates(conn, raw_dir):
    first = etl.run_etl(conn, raw_dir=raw_dir, use_api=False,
                        save_clean=False)["counts"]
    second = etl.run_etl(conn, raw_dir=raw_dir, use_api=False,
                         save_clean=False)["counts"]
    assert first == second
    assert first["student"] == 1 and first["assessment"] == 2


def test_bad_api_response_uses_fallback(monkeypatch):
    """An error JSON from the API must not crash the pipeline."""
    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {"status": 400, "message": "Bad Request"}

    monkeypatch.setattr(etl.requests, "get", lambda *a, **k: FakeResponse())
    data = etl.extract_countries(use_api=True)
    assert isinstance(data, list) and data[0]["cca2"] == "IN"
