"""Shared pytest fixtures. Every test gets a fresh in-memory database."""
import sqlite3

import pytest

from db import init_schema
from models import Course, Instructor, Student
from repository import (CourseRepository, EnrollmentRepository,
                        InstructorRepository, StudentRepository)


@pytest.fixture
def conn():
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    init_schema(connection)
    connection.execute("INSERT INTO country VALUES "
                       "('IN', 'India', 'Asia', 'Southern Asia')")
    connection.commit()
    yield connection
    connection.close()


@pytest.fixture
def student():
    return Student("asha", "reddy", "  Asha.Reddy@Example.com ",
                   phone="+91 9000000001", education_level="Postgraduate")


@pytest.fixture
def seeded(conn):
    """Two instructors, two courses, three students with pre/post scores.

    Instructor A: improvements 20 and 30 -> average 25
    Instructor B: improvement 10           -> average 10
    """
    inst_repo = InstructorRepository(conn)
    a = inst_repo.add(Instructor("Ravi", "Kumar", "ravi@skillsprint.in",
                                 expertise="Programming", rating=4.5))
    b = inst_repo.add(Instructor("Meena", "Rao", "meena@skillsprint.in",
                                 expertise="Design", rating=4.0))
    courses = CourseRepository(conn)
    c1 = courses.add(Course("CRS-001", "Python Programming - Beginner",
                            "Programming", "Beginner", 2999, 6,
                            instructor_id=a))
    c2 = courses.add(Course("CRS-002", "UI/UX Design - Beginner", "Design",
                            "Beginner", 3999, 4, instructor_id=b))
    students = StudentRepository(conn)
    enr = EnrollmentRepository(conn)
    data = [(c1, 40, 60), (c1, 50, 80), (c2, 30, 40)]
    for i, (course_id, pre, post) in enumerate(data):
        sid = students.add(Student(f"Learner{i}", "Test",
                                   f"learner{i}@example.com"))
        eid = enr.enroll(sid, course_id, "2026-01-10")
        enr.record_score(eid, "pre", pre, "2026-01-11")
        enr.record_score(eid, "post", post, "2026-03-01")
    return {"instructor_a": a, "instructor_b": b}
