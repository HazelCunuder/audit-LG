"""En-tête Content-Security-Policy (SEC-06).

Django 5.2 n'a pas de CSP intégrée : ce middleware ajoute une politique stricte
à toutes les réponses. Tout est servi par le site lui-même (CSS Tailwind,
polices, play.js, WebSocket) : aucun script ni style en ligne n'est autorisé.
"""

CONTENT_SECURITY_POLICY = "; ".join([
    "default-src 'self'",
    "script-src 'self'",
    "style-src 'self'",
    "img-src 'self' data:",
    "font-src 'self'",
    "connect-src 'self'",  # WebSocket /ws/game/ sur la même origine
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
])


class ContentSecurityPolicyMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.headers.setdefault("Content-Security-Policy", CONTENT_SECURITY_POLICY)
        return response
