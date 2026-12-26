class AppError(Exception):
    """An expected failure whose message is safe to show to the user."""

    status = 400


class NotFoundError(AppError):
    status = 404


class ConflictError(AppError):
    status = 409


class ForbiddenError(AppError):
    status = 403


class UnauthorizedError(AppError):
    status = 401


class RateLimitedError(AppError):
    status = 429


class UpstreamError(AppError):
    """GitHub, Cloudflare, Docker or another dependency refused or failed."""

    status = 502
