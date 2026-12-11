"""Menu-driven command-line application for SkillSprint.

Run:  python app.py
"""
from __future__ import annotations

import logging
import sqlite3
from datetime import date

import config
from db import get_connection, init_schema
from exceptions import SkillSprintError, ValidationError
from models import Course, Instructor, Student
from repository import (CourseRepository, EnrollmentRepository,
                        InstructorRepository, ReportRepository,
                        StudentRepository)

logger = logging.getLogger("app")


# --- small input helpers ------------------------------------------------
def ask(prompt: str, default: str | None = None, required: bool = True) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    while True:
        value = input(f"{prompt}{suffix}: ").strip()
        if not value and default is not None:
            return str(default)
        if value or not required:
            return value
        print("  This field is required.")


def ask_int(prompt: str, default: int | None = None) -> int:
    while True:
        raw = ask(prompt, None if default is None else str(default))
        try:
            return int(raw)
        except ValueError:
            print("  Please enter a whole number.")


def ask_float(prompt: str, default: float | None = None) -> float:
    while True:
        raw = ask(prompt, None if default is None else str(default))
        try:
            return float(raw)
        except ValueError:
            print("  Please enter a number.")


def choose(prompt: str, options: tuple, default: str | None = None) -> str:
    for i, opt in enumerate(options, start=1):
        print(f"   {i}. {opt}")
    while True:
        raw = ask(prompt, default)
        if raw in options:
            return raw
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return options[int(raw) - 1]
        print("  Pick a number from the list.")


def print_rows(rows, columns: list[str]) -> None:
    if not rows:
        print("  (no rows)")
        return
    widths = [max(len(c), *(len(str(r[c])) for r in rows)) for c in columns]
    print("  " + " | ".join(c.ljust(w) for c, w in zip(columns, widths)))
    print("  " + "-+-".join("-" * w for w in widths))
    for r in rows:
        print("  " + " | ".join(str(r[c]).ljust(w)
                                for c, w in zip(columns, widths)))


class SkillSprintApp:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn
        self.students = StudentRepository(conn)
        self.instructors = InstructorRepository(conn)
        self.courses = CourseRepository(conn)
        self.enrollments = EnrollmentRepository(conn)
        self.reports = ReportRepository(conn)

    # --- main loop -------------------------------------------------------
    def run(self) -> None:
        menu = {
            "1": ("Students", self.student_menu),
            "2": ("Instructors", self.instructor_menu),
            "3": ("Courses", self.course_menu),
            "4": ("Enrollments & assessments", self.enrollment_menu),
            "5": ("Reports", self.report_menu),
        }
        while True:
            print("\n=== SkillSprint Learner Management (Hyderabad) ===")
            for key, (label, _) in menu.items():
                print(f" {key}. {label}")
            print(" 0. Exit")
            choice = input("Choose: ").strip()
            if choice == "0":
                print("Goodbye!")
                return
            if choice in menu:
                menu[choice][1]()
            else:
                print("Invalid choice.")

    def _submenu(self, title: str, actions: dict) -> None:
        while True:
            print(f"\n--- {title} ---")
            for key, (label, _) in actions.items():
                print(f" {key}. {label}")
            print(" 0. Back")
            choice = input("Choose: ").strip()
            if choice == "0":
                return
            if choice not in actions:
                print("Invalid choice.")
                continue
            try:
                actions[choice][1]()
            except SkillSprintError as exc:
                print(f"  ! {exc}")
            except sqlite3.Error as exc:
                logger.exception("Database error")
                print(f"  ! Database error: {exc}")

    # --- students --------------------------------------------------------
    def student_menu(self) -> None:
        self._submenu("Students", {
            "1": ("Add student", self.add_student),
            "2": ("View student by id", self.view_student),
            "3": ("Search students", self.search_students),
            "4": ("List students (page)", self.list_students),
            "5": ("Update student", self.update_student),
            "6": ("Delete student", self.delete_student),
        })

    def add_student(self) -> None:
        student = Student(
            ask("First name"), ask("Last name"), ask("Email"),
            phone=ask("Phone", required=False),
            city=ask("City", "Hyderabad"),
            country_code=ask("Country code", "IN"),
            education_level=choose("Education level",
                                   Student.EDUCATION_LEVELS, "Undergraduate"),
            signup_date=date.today().isoformat())
        pid = self.students.add(student)
        print(f"  Student added with id {pid}.")

    def view_student(self) -> None:
        student = self.students.get(ask_int("Student id"))
        print(" ", student)
        rows = self.enrollments.for_student(student.person_id)
        print_rows(rows, ["enrollment_id", "course_code", "title", "status",
                          "progress_pct", "pre_score", "post_score"])

    def search_students(self) -> None:
        for s in self.students.search(ask("Name or email contains")):
            print(" ", s)

    def list_students(self) -> None:
        page = ask_int("Page number", 1)
        print(f"  Total students: {self.students.count()}")
        for s in self.students.list(limit=20, offset=(page - 1) * 20):
            print(" ", s)

    def update_student(self) -> None:
        s = self.students.get(ask_int("Student id"))
        print("  Press Enter to keep the current value.")
        s.first_name = ask("First name", s.first_name)
        s.last_name = ask("Last name", s.last_name)
        s.email = ask("Email", s.email)
        s.phone = ask("Phone", s.phone or "", required=False) or None
        s.city = ask("City", s.city or "")
        s.country_code = ask("Country code", s.country_code or "")
        s.education_level = choose("Education level",
                                   Student.EDUCATION_LEVELS,
                                   s.education_level)
        self.students.update(s)
        print("  Student updated.")

    def delete_student(self) -> None:
        sid = ask_int("Student id")
        print(" ", self.students.get(sid))
        if ask("Delete this student and their enrollments? (y/n)",
               "n").lower() == "y":
            self.students.delete(sid)
            print("  Deleted.")

    # --- instructors -----------------------------------------------------
    def instructor_menu(self) -> None:
        self._submenu("Instructors", {
            "1": ("Add instructor", self.add_instructor),
            "2": ("List instructors", self.list_instructors),
            "3": ("Update instructor", self.update_instructor),
            "4": ("Delete instructor", self.delete_instructor),
        })

    def add_instructor(self) -> None:
        inst = Instructor(ask("First name"), ask("Last name"), ask("Email"),
                          phone=ask("Phone", required=False),
                          city=ask("City", "Hyderabad"),
                          country_code=ask("Country code", "IN"),
                          expertise=ask("Expertise (category)"),
                          rating=ask_float("Rating 0-5", 4.0))
        pid = self.instructors.add(inst)
        print(f"  Instructor added with id {pid}.")

    def list_instructors(self) -> None:
        for inst in self.instructors.list():
            print(" ", inst)

    def update_instructor(self) -> None:
        inst = self.instructors.get(ask_int("Instructor id"))
        inst.email = ask("Email", inst.email)
        inst.phone = ask("Phone", inst.phone or "", required=False) or None
        inst.expertise = ask("Expertise", inst.expertise)
        rating = ask_float("Rating 0-5", inst.rating)
        if not 0 <= rating <= 5:
            raise ValidationError("Rating must be between 0 and 5.")
        inst.rating = rating
        self.instructors.update(inst)
        print("  Instructor updated.")

    def delete_instructor(self) -> None:
        iid = ask_int("Instructor id")
        print(" ", self.instructors.get(iid))
        if ask("Delete? Their courses will have no instructor (y/n)",
               "n").lower() == "y":
            self.instructors.delete(iid)
            print("  Deleted.")

    # --- courses ---------------------------------------------------------
    def course_menu(self) -> None:
        self._submenu("Courses", {
            "1": ("List courses", self.list_courses),
            "2": ("Add course", self.add_course),
            "3": ("Change price / instructor", self.update_course),
            "4": ("Delete course", self.delete_course),
        })

    def list_courses(self) -> None:
        print_rows(self.courses.list(), ["course_id", "course_code", "title",
                                         "category", "level", "price_inr",
                                         "instructor"])

    def add_course(self) -> None:
        course = Course(
            course_code=ask("Course code (e.g. CRS-121)"),
            title=ask("Title"), category=ask("Category"),
            level=choose("Level", Course.LEVELS, "Beginner"),
            price_inr=ask_float("Price (INR)", 4999),
            duration_weeks=ask_int("Duration (weeks)", 6),
            instructor_id=ask_int("Instructor id"))
        cid = self.courses.add(course)
        print(f"  Course added with id {cid}.")

    def update_course(self) -> None:
        cid = ask_int("Course id")
        price = ask_float("New price (INR)")
        raw = ask("New instructor id (blank = none)", required=False)
        self.courses.update_price_and_instructor(
            cid, price, int(raw) if raw else None)
        print("  Course updated.")

    def delete_course(self) -> None:
        cid = ask_int("Course id")
        if ask("This also deletes its enrollments. Continue? (y/n)",
               "n").lower() == "y":
            self.courses.delete(cid)
            print("  Deleted.")

    # --- enrollments -----------------------------------------------------
    def enrollment_menu(self) -> None:
        self._submenu("Enrollments & assessments", {
            "1": ("Enroll a student in a course", self.enroll),
            "2": ("Update status / progress", self.update_progress),
            "3": ("Record pre/post assessment score", self.record_score),
        })

    def enroll(self) -> None:
        eid = self.enrollments.enroll(ask_int("Student id"),
                                      ask_int("Course id"),
                                      date.today().isoformat())
        print(f"  Enrollment created with id {eid}.")

    def update_progress(self) -> None:
        self.enrollments.update_progress(
            ask_int("Enrollment id"),
            choose("Status", EnrollmentRepository.STATUSES, "active"),
            ask_int("Progress %"))
        print("  Enrollment updated.")

    def record_score(self) -> None:
        self.enrollments.record_score(
            ask_int("Enrollment id"), choose("Type", ("pre", "post"), "post"),
            ask_float("Score 0-100"), date.today().isoformat())
        print("  Score saved.")

    # --- reports ---------------------------------------------------------
    def report_menu(self) -> None:
        self._submenu("Reports", {
            "1": ("Top instructors by average improvement", self.report_top),
            "2": ("Learners by region (REST Countries)", self.report_region),
            "3": ("Dropout rate by category", self.report_dropout),
        })

    def report_top(self) -> None:
        print_rows(self.reports.top_instructors(),
                   ["improvement_rank", "instructor_name", "expertise",
                    "learners_assessed", "avg_pre_score", "avg_post_score",
                    "avg_improvement"])

    def report_region(self) -> None:
        print_rows(self.reports.learners_by_region(), ["region", "learners"])

    def report_dropout(self) -> None:
        print_rows(self.reports.dropout_by_category(),
                   ["category", "enrollments", "dropout_pct"])


def main() -> None:
    config.setup_logging("app", console=False)
    conn = get_connection()
    try:
        init_schema(conn)
        SkillSprintApp(conn).run()
    except (KeyboardInterrupt, EOFError):
        print("\nGoodbye!")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
