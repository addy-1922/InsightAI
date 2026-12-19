from rest_framework import exceptions
from rest_framework.authentication import CSRFCheck
from rest_framework_simplejwt.authentication import JWTAuthentication


class CookieJWTAuthentication(JWTAuthentication):
    """Authenticate using an HttpOnly access-token cookie and enforce CSRF."""

    def authenticate(self, request):
        raw_token = request.COOKIES.get("insight_access")
        if not raw_token:
            return None

        validated_token = self.get_validated_token(raw_token)
        self.enforce_csrf(request)
        return self.get_user(validated_token), validated_token

    @staticmethod
    def enforce_csrf(request):
        django_request = request._request
        check = CSRFCheck(lambda req: None)
        check.process_request(django_request)
        reason = check.process_view(django_request, lambda req: None, (), {})
        if reason:
            raise exceptions.PermissionDenied(f"CSRF validation failed: {reason}")
