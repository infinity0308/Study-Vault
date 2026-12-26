"""Shell context for the app chrome (sidebar conversation history + nav count).

Provided to every template so the sidebar renders the same on chat, library
and collection pages. Views may override any of these keys in their context.
Kept deliberately lean: one count query + one sliced conversation query.
"""
from apps.assistant.models import Conversation
from apps.library.models import Document


def shell_context(request):
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return {}

    conversations = (
        Conversation.objects.filter(owner=user)
        .order_by("-updated_at")[:50]
    )
    from apps.assistant.views import _group_conversations

    return {
        "sidebar_doc_count": Document.objects.filter(owner=user)
        .exclude(status=Document.Status.DELETING)
        .count(),
        "grouped_conversations": _group_conversations(conversations),
    }
