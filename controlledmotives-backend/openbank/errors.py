from rest_framework import status
from rest_framework.exceptions import APIException


class ApiError(APIException):
    """An error with a stable machine-readable code. Shown as {"error": {"code", "message", "details"}}."""
    status_code = status.HTTP_400_BAD_REQUEST

    def __init__(self, code, message, http=400, details=None):
        super().__init__(message)
        self.status_code = http
        self.code = code
        self.message = message
        self.details = details
