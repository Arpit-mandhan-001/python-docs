class ServiceError(Exception):
    """Base error for application service rules."""


class ValidationError(ServiceError):
    """Raised when input data violates business rules."""


class UnauthorizedError(ServiceError):
    """Raised when an API token is missing or invalid."""


class BoundaryNotFoundError(ServiceError):
    """Raised when a path is missing or outside allowed workspaces (hides existence)."""


class RateLimitError(ServiceError):
    """Raised when a caller exceeds the configured request rate."""


class PayloadTooLargeError(ServiceError):
    """Raised when a request body exceeds the maximum allowed size."""
