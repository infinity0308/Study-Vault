import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from apps.assistant.models import Conversation, Question

User = get_user_model()


@pytest.mark.django_db
def test_root_opens_chat_without_login(settings):
    # Personal mode: no landing page, no sign-in wall. Root is the chat.
    settings.PERSONAL_MODE = True
    client = Client()
    res = client.get("/")
    assert res.status_code == 200
    content = res.content.decode()
    assert "Ask your notes" in content
    assert "Study from your own sources" not in content
    assert "Sign in" not in content
    # The single personal account is signed in automatically.
    assert User.objects.filter(username="personal").exists()


@pytest.mark.django_db
def test_root_authenticated_is_chat():
    user = User.objects.create_user(username="viewer", email="viewer@example.com", password="password123")
    client = Client()
    client.force_login(user)

    res = client.get("/")
    assert res.status_code == 200
    content = res.content.decode()
    assert "Ask your notes" in content
    assert "Ask about your documents" in content


@pytest.mark.django_db
def test_ask_route_is_chat(settings):
    settings.PERSONAL_MODE = True
    client = Client()
    res = client.get("/ask/")
    assert res.status_code == 200
    assert "Ask your notes" in res.content.decode()


@pytest.mark.django_db
def test_login_register_settings_pages_removed():
    client = Client()
    assert client.get("/accounts/login/").status_code == 404
    assert client.get("/accounts/register/").status_code == 404
    assert client.get("/accounts/settings/").status_code == 404


@pytest.mark.django_db
def test_conversation_detail_view_authenticated():
    user = User.objects.create_user(username="convuser", email="conv@example.com", password="password123")
    client = Client()
    client.force_login(user)

    conv = Conversation.objects.create(owner=user, title="Organic Chemistry Reactions")
    Question.objects.create(
        owner=user,
        conversation=conv,
        question="What is an SN2 reaction?",
        answer="An SN2 reaction is a type of nucleophilic substitution...",
        is_grounded=True,
    )

    res = client.get(f"/c/{conv.id}/")
    assert res.status_code == 200
    content = res.content.decode()
    assert "Organic Chemistry Reactions" in content
    assert "What is an SN2 reaction?" in content


@pytest.mark.django_db
def test_library_and_collections_views_authenticated():
    user = User.objects.create_user(username="libuser", email="lib@example.com", password="password123")
    client = Client()
    client.force_login(user)

    res_lib = client.get("/library/")
    assert res_lib.status_code == 200
    assert "Documents" in res_lib.content.decode()

    res_col = client.get("/library/collections/")
    assert res_col.status_code == 200
    assert "Collections" in res_col.content.decode()
