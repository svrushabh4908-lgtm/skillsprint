import sqlite3

import pytest

from exceptions import DuplicateError, NotFoundError, ValidationError
from models import Student
from repository import EnrollmentRepository, StudentRepository


def test_add_and_get_student(conn, student):
    repo = StudentRepository(conn)
    pid = repo.add(student)
    loaded = repo.get(pid)
    assert loaded.email == "asha.reddy@example.com"
    assert loaded.education_level == "Postgraduate"


def test_update_student(conn, student):
    repo = StudentRepository(conn)
    pid = repo.add(student)
    student.city = "Secunderabad"
    student.education_level = "Working Professional"
    repo.update(student)
    loaded = repo.get(pid)
    assert loaded.city == "Secunderabad"
    assert loaded.education_level == "Working Professional"


def test_delete_student_cascades(conn, seeded):
    repo = StudentRepository(conn)
    sid = repo.search("learner0")[0].person_id
    repo.delete(sid)
    with pytest.raises(NotFoundError):
        repo.get(sid)
    left = conn.execute("SELECT COUNT(*) FROM enrollment WHERE student_id=?",
                        (sid,)).fetchone()[0]
    assert left == 0


def test_duplicate_email_raises_and_rolls_back(conn, student):
    repo = StudentRepository(conn)
    repo.add(student)
    with pytest.raises(DuplicateError):
        repo.add(Student("Other", "Person", "ASHA.REDDY@example.com"))
    assert repo.count() == 1
    assert conn.execute("SELECT COUNT(*) FROM person").fetchone()[0] == 1


def test_rollback_leaves_no_half_saved_person(conn):
    """If the student insert fails, the person insert is undone too."""
    repo = StudentRepository(conn)
    bad = Student("Half", "Saved", "half@example.com")
    bad.education_level = "Not allowed"   # breaks the CHECK constraint
    with pytest.raises(ValidationError):
        repo.add(bad)
    assert conn.execute("SELECT COUNT(*) FROM person").fetchone()[0] == 0


def test_foreign_key_is_enforced(conn):
    with pytest.raises(ValidationError):
        EnrollmentRepository(conn).enroll(999, 999, "2026-01-01")


def test_check_constraint_blocks_score_over_100(conn, seeded):
    with pytest.raises(ValidationError):
        EnrollmentRepository(conn).record_score(1, "post", 120, "2026-01-01")


def test_score_upsert_replaces_old_score(conn, seeded):
    repo = EnrollmentRepository(conn)
    repo.record_score(1, "post", 99, "2026-04-01")
    rows = conn.execute("SELECT score FROM assessment WHERE enrollment_id=1 "
                        "AND assessment_type='post'").fetchall()
    assert [r[0] for r in rows] == [99]


def test_parameterised_search_is_safe(conn, student):
    repo = StudentRepository(conn)
    repo.add(student)
    assert repo.search("' OR 1=1 --") == []
    assert isinstance(conn, sqlite3.Connection)
