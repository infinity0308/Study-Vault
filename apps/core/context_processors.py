"""Shell context for the app chrome (sidebar documents, conversations, collections).

Provided to every template so the sidebar renders the same on chat, library
and collection pages. Views may override any of these keys in their context.
"""
from django.db.models import Count

from apps.assistant.models import Conversation
from apps.library.models import Collection, Document


def shell_context(request):
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return {}

    sidebar_docs = (
        Document.objects.filter(owner=user)
        .exclude(status=Document.Status.DELETING)
        .order_by("-updated_at")[:30]
    )
    conversations = (
        Conversation.objects.filter(owner=user)
        .annotate(question_count=Count("questions"))
        .order_by("-updated_at")[:50]
    )
    from apps.assistant.views import _group_conversations

    return {
        "sidebar_docs": sidebar_docs,
        "shell_collections": Collection.objects.filter(owner=user).order_by("name")[:30],
        "shell_conversations": conversations,
        "grouped_conversations": _group_conversations(conversations),
    }
