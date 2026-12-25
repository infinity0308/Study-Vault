"""Personal-mode middleware.

When PERSONAL_MODE is enabled the app is a single-user local tool: every
request is signed in automatically as one local account, so there is no
login page and no user switching. The Django auth user and owner-scoped
queries underneath are unchanged; this only removes the sign-in step.
Admin, static files and health probes are excluded.
"""
from django.conf import settings
from django.contrib.auth import get_user_model, login

_SKIP_PREFIXES = ("/admin/", "/static/", "/health", "/favicon.ico")


class PersonalUserMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if getattr(settings, "PERSONAL_MODE", False) and not request.user.is_authenticated:
            if not request.path.startswith(_SKIP_PREFIXES):
                username = getattr(settings, "PERSONAL_USERNAME", "personal") or "personal"
                user, _created = get_user_model().objects.get_or_create(
                    username=username,
                    defaults={"email": "personal@localhost"},
                )
                if not user.is_active:
                    user.is_active = True
                    user.save(update_fields=["is_active"])
                login(request, user)
        return self.get_response(request)
