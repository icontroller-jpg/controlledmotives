# wallet/throttles.py

from rest_framework.throttling import UserRateThrottle


class OTPThrottle(UserRateThrottle):
    scope = "otp"


class WithdrawalThrottle(UserRateThrottle):
    scope = "withdrawal"