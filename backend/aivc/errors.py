"""Lỗi có thông điệp tiếng Việt để hiển thị thẳng cho người dùng."""


class AppError(Exception):
    code = "app_error"
    status = 400

    def __init__(self, message: str, *, code: str | None = None, hint: str = "", status: int | None = None):
        super().__init__(message)
        self.message = message
        self.hint = hint
        if code:
            self.code = code
        if status:
            self.status = status


class NotFound(AppError):
    code = "not_found"
    status = 404


class Conflict(AppError):
    code = "conflict"
    status = 409


class Cancelled(Exception):
    """Người dùng hủy tác vụ."""


class OutOfMemory(AppError):
    code = "out_of_memory"


class MissingModel(AppError):
    code = "missing_model"
    status = 409
