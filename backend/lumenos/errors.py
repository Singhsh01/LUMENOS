class LumenosError(Exception):
    """Base for errors that are safe to show to a user."""

    status = 400
    code = "bad_request"

    def __init__(self, message: str, **details):
        super().__init__(message)
        self.message = message
        self.details = details


class NotFound(LumenosError):
    status, code = 404, "not_found"


class Unauthorized(LumenosError):
    status, code = 401, "unauthorized"


class Forbidden(LumenosError):
    status, code = 403, "forbidden"


class Conflict(LumenosError):
    status, code = 409, "conflict"


class ApprovalRequired(LumenosError):
    """The request is valid, but it would spend money the user has not agreed to."""

    status, code = 409, "approval_required"


class BudgetExceeded(LumenosError):
    status, code = 402, "budget_exceeded"


class Unsupported(LumenosError):
    status, code = 422, "unsupported_parameter"


class TooManyRequests(LumenosError):
    status, code = 429, "rate_limited"
