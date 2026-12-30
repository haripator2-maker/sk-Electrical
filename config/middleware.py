"""Lightweight security headers middleware."""


class SecurityHeadersMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.setdefault("X-Content-Type-Options", "nosniff")
        response.setdefault("Referrer-Policy", "same-origin")
        response.setdefault(
            "Permissions-Policy",
            "camera=(), microphone=(), geolocation=(), payment=()",
        )
        # Ensure auth/account/admin pages are never cached by shared proxies.
        path = request.path
        if (
            path.startswith("/shop-admin/")
            or path.startswith("/account/")
            or path.startswith("/login/")
            or path.startswith("/register/")
            or path.startswith("/enquiries/")
        ):
            response["Cache-Control"] = "private, no-store, max-age=0"
        return response
