"""Domain classes. Student and Instructor inherit from Person."""
from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date

from exceptions import ValidationError

EMAIL_RE = re.compile(r"^[\w.+-]+@[\w-]+(\.[\w-]+)+$")


class Person(ABC):
    """Common data and behaviour for everybody on the platform."""

    def __init__(self, first_name: str, last_name: str, email: str,
                 phone: str | None = None, city: str = "Hyderabad",
                 country_code: str | None = "IN",
                 person_id: int | None = None):
        self.person_id = person_id
        self.first_name = first_name
        self.last_name = last_name
        self.email = email
        self.phone = phone
        self.city = city
        self.country_code = country_code

    # --- validated attributes -------------------------------------------
    @property
    def first_name(self) -> str:
        return self._first_name

    @first_name.setter
    def first_name(self, value: str) -> None:
        if not value or not str(value).strip():
            raise ValidationError("First name is required.")
        self._first_name = str(value).strip().title()

    @property
    def last_name(self) -> str:
        return self._last_name

    @last_name.setter
    def last_name(self, value: str) -> None:
        self._last_name = str(value or "").strip().title()

    @property
    def email(self) -> str:
        return self._email

    @email.setter
    def email(self, value: str) -> None:
        cleaned = str(value or "").strip().lower()
        if not EMAIL_RE.match(cleaned):
            raise ValidationError(f"Invalid email: {value!r}")
        self._email = cleaned

    @property
    def country_code(self) -> str | None:
        return self._country_code

    @country_code.setter
    def country_code(self, value: str | None) -> None:
        if value in (None, ""):
            self._country_code = None
            return
        code = str(value).strip().upper()
        if len(code) != 2 or not code.isalpha():
            raise ValidationError("Country code must be 2 letters, e.g. IN.")
        self._country_code = code

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()

    def person_values(self) -> tuple:
        """Values for the shared person table, in column order."""
        return (self.first_name, self.last_name, self.email, self.phone,
                self.city, self.country_code)

    @abstractmethod
    def role(self) -> str:
        """Each subclass says what kind of person it is."""

    def __str__(self) -> str:
        return (f"[{self.role()}] #{self.person_id} {self.full_name} "
                f"<{self.email}> {self.city or ''} {self.country_code or ''}")


class Student(Person):
    EDUCATION_LEVELS = ("High School", "Undergraduate", "Postgraduate",
                        "Working Professional")

    def __init__(self, *args, signup_date: str | None = None,
                 education_level: str = "Undergraduate", **kwargs):
        super().__init__(*args, **kwargs)
        self.signup_date = signup_date or date.today().isoformat()
        if education_level not in self.EDUCATION_LEVELS:
            raise ValidationError(
                f"Education level must be one of {self.EDUCATION_LEVELS}")
        self.education_level = education_level

    def role(self) -> str:
        return "Student"

    def __str__(self) -> str:
        return f"{super().__str__()} | {self.education_level}, " \
               f"joined {self.signup_date}"


class Instructor(Person):
    def __init__(self, *args, expertise: str = "General",
                 hire_date: str | None = None, rating: float | None = None,
                 **kwargs):
        super().__init__(*args, **kwargs)
        self.expertise = expertise
        self.hire_date = hire_date or date.today().isoformat()
        if rating is not None and not 0 <= float(rating) <= 5:
            raise ValidationError("Rating must be between 0 and 5.")
        self.rating = rating

    def role(self) -> str:
        return "Instructor"

    def __str__(self) -> str:
        return f"{super().__str__()} | {self.expertise}, rating {self.rating}"


@dataclass
class Course:
    course_code: str
    title: str
    category: str
    level: str
    price_inr: float
    duration_weeks: int
    instructor_id: int | None = None
    course_id: int | None = None

    LEVELS = ("Beginner", "Intermediate", "Advanced")

    def __post_init__(self):
        if self.level not in self.LEVELS:
            raise ValidationError(f"Level must be one of {self.LEVELS}")
        if self.price_inr < 0:
            raise ValidationError("Price cannot be negative.")
        if not 1 <= self.duration_weeks <= 52:
            raise ValidationError("Duration must be 1-52 weeks.")
