import pytest

from exceptions import ValidationError
from models import Course, Instructor, Person, Student


def test_student_inherits_from_person(student):
    assert isinstance(student, Person)
    assert student.role() == "Student"


def test_instructor_inherits_from_person():
    inst = Instructor("ravi", "kumar", "ravi@skillsprint.in")
    assert isinstance(inst, Person)
    assert inst.role() == "Instructor"


def test_person_cannot_be_created_directly():
    with pytest.raises(TypeError):
        Person("a", "b", "a@b.com")


def test_email_and_names_are_cleaned(student):
    assert student.email == "asha.reddy@example.com"
    assert student.full_name == "Asha Reddy"


@pytest.mark.parametrize("email", ["no-at-sign.com", "a@b", "", "a b@c.com"])
def test_invalid_email_rejected(email):
    with pytest.raises(ValidationError):
        Student("A", "B", email)


def test_invalid_education_level_rejected():
    with pytest.raises(ValidationError):
        Student("A", "B", "a@b.com", education_level="PhD")


def test_instructor_rating_must_be_0_to_5():
    with pytest.raises(ValidationError):
        Instructor("A", "B", "a@b.com", rating=7)


def test_course_rejects_negative_price():
    with pytest.raises(ValidationError):
        Course("CRS-9", "Test", "Programming", "Beginner", -1, 4)
