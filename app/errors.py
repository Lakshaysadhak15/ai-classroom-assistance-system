"""Application-specific exceptions. The GUI catches AppError and shows the message."""


class AppError(Exception):
    """Base class for errors whose message is safe and useful to show to the user."""


class ValidationError(AppError, ValueError):
    pass


class DuplicateStudentError(ValidationError):
    pass


class StudentNotFoundError(AppError):
    pass


class SessionError(AppError):
    pass


class DatabaseError(AppError):
    pass


class CameraError(AppError):
    pass


class ModelError(AppError):
    pass


class ExportError(AppError):
    pass
