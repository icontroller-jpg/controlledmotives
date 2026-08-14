from rest_framework.throttling import UserRateThrottle


class OTPThrottle(UserRateThrottle):
    scope = "otp"


class WithdrawalThrottle(UserRateThrottle):
    scope = "withdrawal"


class WithdrawalOTPThrottle(UserRateThrottle):
    scope = "withdrawal_otp"