"""Custom exceptions so the CLI can show friendly messages."""


class SkillSprintError(Exception):
    """Base class for all application errors."""


class ValidationError(SkillSprintError):
    """Input data breaks a business rule or a database constraint."""


class DuplicateError(SkillSprintError):
    """A record with the same unique value already exists."""


class NotFoundError(SkillSprintError):
    """The requested record does not exist."""
