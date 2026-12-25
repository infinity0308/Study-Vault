from django.contrib import admin
from django.urls import path, include
from django.views.generic import RedirectView
from apps.core.views import HealthCheckView, HealthLiveView, HealthReadyView
from apps.assistant.views import (
    chat_view,
    AskAPIView,
    ConversationListCreateAPIView,
    ConversationDetailAPIView,
)

urlpatterns = [
    # Admin
    path("admin/", admin.site.urls),

    # Personal chat is the home surface: root opens the chat directly.
    path("", chat_view, name="home"),
    path("overview/", RedirectView.as_view(pattern_name="home", permanent=False), name="overview"),
    path("c/<uuid:conversation_id>/", chat_view, name="root_conversation_detail"),

    # HTML Sections (no accounts UI: personal mode signs in automatically)
    path("library/", include("apps.library.urls", namespace="library")),
    path("ask/", include("apps.assistant.urls", namespace="assistant")),

    # REST API v1
    path("api/v1/auth/", include("apps.accounts.api_urls")),
    path("api/v1/", include("apps.library.api_urls")),
    path("api/v1/ask/", AskAPIView.as_view(), name="api_ask"),
    path("api/v1/conversations/", ConversationListCreateAPIView.as_view(), name="api_conversations"),
    path("api/v1/conversations/<uuid:pk>/", ConversationDetailAPIView.as_view(), name="api_conversation_detail"),
    path("api/v1/health/", HealthCheckView.as_view(), name="api_health_check"),
    path("api/v1/health/live/", HealthLiveView.as_view(), name="api_health_live"),
    path("api/v1/health/ready/", HealthReadyView.as_view(), name="api_health_ready"),

    # Root Health Probes
    path("health/", HealthCheckView.as_view(), name="health_check"),
    path("health/live/", HealthLiveView.as_view(), name="health_live"),
    path("health/ready/", HealthReadyView.as_view(), name="health_ready"),
]
