"""CRUD classes. Every query uses ? placeholders (parameterised)."""
from __future__ import annotations

import logging
import sqlite3

from db import transaction
from exceptions import NotFoundError, ValidationError
from models import Course, Instructor, Person, Student

logger = logging.getLogger(__name__)

PERSON_COLUMNS = "first_name, last_name, email, phone, city, country_code"


class PersonRepository:
    """Shared code for the person table. Subclasses add their own table."""

    role_table = ""  # 'student' or 'instructor', set by subclasses

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    # helpers used inside a transaction --------------------------------
    def _insert_person(self, person: Person) -> int:
        cur = self.conn.execute(
            f"INSERT INTO person ({PERSON_COLUMNS}) VALUES (?, ?, ?, ?, ?, ?)",
            person.person_values())
        return cur.lastrowid

    def _update_person(self, person: Person) -> None:
        cur = self.conn.execute(
            """UPDATE person SET first_name = ?, last_name = ?, email = ?,
                   phone = ?, city = ?, country_code = ?
               WHERE person_id = ?""",
            (*person.person_values(), person.person_id))
        if cur.rowcount == 0:
            raise NotFoundError(f"No person with id {person.person_id}")

    # public API ----------------------------------------------------------
    def delete(self, person_id: int) -> None:
        """Deleting the person row cascades to the sub-type table."""
        self.get(person_id)  # raises NotFoundError if missing
        with transaction(self.conn):
            self.conn.execute("DELETE FROM person WHERE person_id = ?",
                              (person_id,))
        logger.info("Deleted %s %s", self.role_table, person_id)

    def count(self) -> int:
        return self.conn.execute(
            f"SELECT COUNT(*) FROM {self.role_table}").fetchone()[0]

    def get(self, person_id: int) -> Person:
        raise NotImplementedError


class StudentRepository(PersonRepository):
    role_table = "student"
    _select = f"""SELECT p.person_id, {PERSON_COLUMNS},
                         s.signup_date, s.education_level
                  FROM person p JOIN student s ON s.person_id = p.person_id"""

    @staticmethod
    def _to_student(row) -> Student:
        return Student(row["first_name"], row["last_name"], row["email"],
                       phone=row["phone"], city=row["city"],
                       country_code=row["country_code"],
                       person_id=row["person_id"],
                       signup_date=row["signup_date"],
                       education_level=row["education_level"])

    def add(self, student: Student) -> int:
        """Two inserts in ONE transaction: both succeed or neither does."""
        with transaction(self.conn):
            pid = self._insert_person(student)
            self.conn.execute(
                "INSERT INTO student (person_id, signup_date, education_level)"
                " VALUES (?, ?, ?)",
                (pid, student.signup_date, student.education_level))
        student.person_id = pid
        logger.info("Added student %s (%s)", pid, student.email)
        return pid

    def get(self, person_id: int) -> Student:
        row = self.conn.execute(self._select + " WHERE p.person_id = ?",
                                (person_id,)).fetchone()
        if row is None:
            raise NotFoundError(f"No student with id {person_id}")
        return self._to_student(row)

    def search(self, text: str, limit: int = 20) -> list[Student]:
        like = f"%{text.strip()}%"
        rows = self.conn.execute(
            self._select + """ WHERE p.email LIKE ? OR p.first_name LIKE ?
                               OR p.last_name LIKE ?
                               ORDER BY p.person_id LIMIT ?""",
            (like, like, like, limit)).fetchall()
        return [self._to_student(r) for r in rows]

    def list(self, limit: int = 20, offset: int = 0) -> list[Student]:
        rows = self.conn.execute(
            self._select + " ORDER BY p.person_id LIMIT ? OFFSET ?",
            (limit, offset)).fetchall()
        return [self._to_student(r) for r in rows]

    def update(self, student: Student) -> None:
        with transaction(self.conn):
            self._update_person(student)
            self.conn.execute(
                "UPDATE student SET education_level = ? WHERE person_id = ?",
                (student.education_level, student.person_id))
        logger.info("Updated student %s", student.person_id)


class InstructorRepository(PersonRepository):
    role_table = "instructor"
    _select = f"""SELECT p.person_id, {PERSON_COLUMNS},
                         i.expertise, i.hire_date, i.rating
                  FROM person p
                  JOIN instructor i ON i.person_id = p.person_id"""

    @staticmethod
    def _to_instructor(row) -> Instructor:
        return Instructor(row["first_name"], row["last_name"], row["email"],
                          phone=row["phone"], city=row["city"],
                          country_code=row["country_code"],
                          person_id=row["person_id"],
                          expertise=row["expertise"],
                          hire_date=row["hire_date"], rating=row["rating"])

    def add(self, instructor: Instructor) -> int:
        with transaction(self.conn):
            pid = self._insert_person(instructor)
            self.conn.execute(
                "INSERT INTO instructor (person_id, expertise, hire_date, "
                "rating) VALUES (?, ?, ?, ?)",
                (pid, instructor.expertise, instructor.hire_date,
                 instructor.rating))
        instructor.person_id = pid
        logger.info("Added instructor %s (%s)", pid, instructor.email)
        return pid

    def get(self, person_id: int) -> Instructor:
        row = self.conn.execute(self._select + " WHERE p.person_id = ?",
                                (person_id,)).fetchone()
        if row is None:
            raise NotFoundError(f"No instructor with id {person_id}")
        return self._to_instructor(row)

    def list(self) -> list[Instructor]:
        rows = self.conn.execute(
            self._select + " ORDER BY p.person_id").fetchall()
        return [self._to_instructor(r) for r in rows]

    def update(self, instructor: Instructor) -> None:
        with transaction(self.conn):
            self._update_person(instructor)
            self.conn.execute(
                "UPDATE instructor SET expertise = ?, rating = ? "
                "WHERE person_id = ?",
                (instructor.expertise, instructor.rating,
                 instructor.person_id))
        logger.info("Updated instructor %s", instructor.person_id)


class CourseRepository:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def _category_id(self, name: str) -> int:
        self.conn.execute("INSERT OR IGNORE INTO category (name) VALUES (?)",
                          (name.strip(),))
        return self.conn.execute(
            "SELECT category_id FROM category WHERE name = ?",
            (name.strip(),)).fetchone()[0]

    def add(self, course: Course) -> int:
        with transaction(self.conn):
            cat_id = self._category_id(course.category)
            cur = self.conn.execute(
                """INSERT INTO course (course_code, title, category_id,
                       instructor_id, level, price_inr, duration_weeks)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (course.course_code.strip().upper(), course.title.strip(),
                 cat_id, course.instructor_id, course.level,
                 course.price_inr, course.duration_weeks))
        course.course_id = cur.lastrowid
        logger.info("Added course %s", course.course_code)
        return course.course_id

    def list(self, limit: int = 200) -> list[sqlite3.Row]:
        return self.conn.execute(
            """SELECT c.course_id, c.course_code, c.title,
                      cat.name AS category,
                      c.level, c.price_inr,
                      COALESCE(p.first_name || ' ' || p.last_name, '-')
                          AS instructor
               FROM course c
               JOIN category cat ON cat.category_id = c.category_id
               LEFT JOIN person p ON p.person_id = c.instructor_id
               ORDER BY c.course_id LIMIT ?""", (limit,)).fetchall()

    def update_price_and_instructor(self, course_id: int, price_inr: float,
                                    instructor_id: int | None) -> None:
        if price_inr < 0:
            raise ValidationError("Price cannot be negative.")
        with transaction(self.conn):
            cur = self.conn.execute(
                "UPDATE course SET price_inr = ?, instructor_id = ? "
                "WHERE course_id = ?", (price_inr, instructor_id, course_id))
            if cur.rowcount == 0:
                raise NotFoundError(f"No course with id {course_id}")

    def delete(self, course_id: int) -> None:
        with transaction(self.conn):
            cur = self.conn.execute("DELETE FROM course WHERE course_id = ?",
                                    (course_id,))
            if cur.rowcount == 0:
                raise NotFoundError(f"No course with id {course_id}")


class EnrollmentRepository:
    STATUSES = ("active", "completed", "dropped")

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def enroll(self, student_id: int, course_id: int,
               enrolled_on: str) -> int:
        with transaction(self.conn):
            cur = self.conn.execute(
                "INSERT INTO enrollment (student_id, course_id, enrolled_on, "
                "status, progress_pct) VALUES (?, ?, ?, 'active', 0)",
                (student_id, course_id, enrolled_on))
        return cur.lastrowid

    def update_progress(self, enrollment_id: int, status: str,
                        progress_pct: int) -> None:
        if status not in self.STATUSES:
            raise ValidationError(f"Status must be one of {self.STATUSES}")
        with transaction(self.conn):
            cur = self.conn.execute(
                "UPDATE enrollment SET status = ?, progress_pct = ? "
                "WHERE enrollment_id = ?",
                (status, progress_pct, enrollment_id))
            if cur.rowcount == 0:
                raise NotFoundError(f"No enrollment with id {enrollment_id}")

    def record_score(self, enrollment_id: int, assessment_type: str,
                     score: float, taken_on: str) -> None:
        """UPSERT: a second pre/post score replaces the first one."""
        with transaction(self.conn):
            self.conn.execute(
                """INSERT INTO assessment
                       (enrollment_id, assessment_type, score, taken_on)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT (enrollment_id, assessment_type)
                   DO UPDATE SET score = excluded.score,
                                 taken_on = excluded.taken_on""",
                (enrollment_id, assessment_type, score, taken_on))

    def for_student(self, student_id: int) -> list[sqlite3.Row]:
        return self.conn.execute(
            """SELECT e.enrollment_id, c.course_code, c.title, e.enrolled_on,
                      e.status, e.progress_pct,
                      MAX(CASE WHEN a.assessment_type = 'pre'
                               THEN a.score END) AS pre_score,
                      MAX(CASE WHEN a.assessment_type = 'post'
                               THEN a.score END) AS post_score
               FROM enrollment e
               JOIN course c ON c.course_id = e.course_id
               LEFT JOIN assessment a ON a.enrollment_id = e.enrollment_id
               WHERE e.student_id = ?
               GROUP BY e.enrollment_id
               ORDER BY e.enrolled_on""", (student_id,)).fetchall()


class ReportRepository:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def top_instructors(self, limit: int = 10,
                        min_learners: int = 20) -> list[sqlite3.Row]:
        return self.conn.execute(
            """SELECT improvement_rank, instructor_name, expertise,
                      learners_assessed, avg_pre_score, avg_post_score,
                      avg_improvement
               FROM v_instructor_improvement
               WHERE learners_assessed >= ?
               ORDER BY improvement_rank LIMIT ?""",
            (min_learners, limit)).fetchall()

    def learners_by_region(self) -> list[sqlite3.Row]:
        return self.conn.execute(
            """SELECT COALESCE(co.region, 'Unknown') AS region,
                      COUNT(*) AS learners
               FROM student s
               JOIN person p ON p.person_id = s.person_id
               LEFT JOIN country co ON co.country_code = p.country_code
               GROUP BY region ORDER BY learners DESC""").fetchall()

    def dropout_by_category(self) -> list[sqlite3.Row]:
        return self.conn.execute(
            """SELECT cat.name AS category, COUNT(*) AS enrollments,
                      ROUND(100.0 * SUM(e.status = 'dropped') / COUNT(*), 1)
                          AS dropout_pct
               FROM enrollment e
               JOIN course c ON c.course_id = e.course_id
               JOIN category cat ON cat.category_id = c.category_id
               GROUP BY cat.name ORDER BY dropout_pct DESC""").fetchall()
