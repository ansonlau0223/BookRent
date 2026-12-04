from pathlib import Path
from types import SimpleNamespace

import pytest

from app.ai.openrouter_provider import OpenRouterProvider
from app.ai.scope import SCOPE_MESSAGE, safe_assistant_result
from app.api import ai
from app.schemas.ai_search import AIPageContext, AISearchRequest


@pytest.mark.parametrize("name", ["index.html", "book.html", "profile.html", "login.html", "register.html"])
def test_assistant_loaded_only_on_user_pages(name):
    assert '/js/ai-assistant.js' in (Path('frontend') / name).read_text(encoding='utf-8')


@pytest.mark.parametrize("name", ["admin.html", "admin-book.html", "admin-copies.html", "admin-tags.html"])
def test_admin_pages_do_not_load_assistant(name):
    page = (Path('frontend') / name).read_text(encoding='utf-8')
    assert '/js/ai-assistant.js' not in page
    assert 'data-ai-target=' not in page


@pytest.mark.parametrize("query", [
    "How do I access the admin dashboard?",
    "Can you cancel another user's rental?",
    "Where do admins manage books?",
])
@pytest.mark.parametrize("role", ["user", "admin"])
def test_administrative_questions_get_user_scope_reply(monkeypatch, query, role):
    monkeypatch.setattr(ai, 'get_current_user', lambda credentials, db: SimpleNamespace(role=role))
    def unexpected_provider(**kwargs):
        pytest.fail('Administrative requests should not reach the provider')
    monkeypatch.setattr(ai, 'handle_ai_message', unexpected_provider)
    request = AISearchRequest(query=query, pageContext=AIPageContext(loggedIn=True, visibleTargets=[]))
    result = ai.ai_assistant(request, db=None, credentials=object())
    assert result['message'] == SCOPE_MESSAGE
    assert result['page'] is None and result['target'] is None


@pytest.mark.parametrize("page,target", [
    ('/admin.html', None), ('/ADMIN.html?x=1', None),
    ('https://example.com/admin.html', None), (None, 'admin-dashboard'),
    ('/profile.html', ' ADMIN-catalog '),
])
def test_provider_cannot_return_admin_destinations_even_for_admin(monkeypatch, page, target):
    monkeypatch.setattr(ai, 'get_current_user', lambda credentials, db: SimpleNamespace(role='admin'))
    monkeypatch.setattr(ai, 'handle_ai_message', lambda **kwargs: {
        'intent': 'WEBSITE_GUIDANCE', 'message': 'Follow this link.',
        'page': page, 'target': target, 'filters': None, 'books': []
    })
    request = AISearchRequest(query='Where is my account?', pageContext=AIPageContext(loggedIn=True, visibleTargets=[]))
    result = ai.ai_assistant(request, db=None, credentials=object())
    assert result['page'] is None and result['target'] is None
    assert result['message'] == SCOPE_MESSAGE


def test_normal_navigation_and_results_are_preserved():
    result = {'intent': 'WEBSITE_GUIDANCE', 'message': 'Your rentals are on your profile.',
              'page': '/profile.html', 'target': 'profile-rentals', 'filters': None, 'books': []}
    assert safe_assistant_result(result) == result
    search = {'intent': 'SEARCH', 'message': 'Here are books.', 'page': None,
              'target': None, 'filters': None, 'books': [{'id': 1, 'title': 'A book'}]}
    assert safe_assistant_result(search) == search


def test_openrouter_schema_and_prompt_exclude_admin_navigation():
    provider = OpenRouterProvider()
    choices = provider._response_schema()['properties']['page']['anyOf'][0]['enum']
    assert '/admin.html' not in choices
    prompt = provider._build_system_prompt()
    assert '/admin.html' not in prompt and 'admin-dashboard' not in prompt


def test_admin_page_context_is_removed_before_provider(monkeypatch):
    monkeypatch.setattr(ai, 'get_current_user', lambda credentials, db: SimpleNamespace(role='admin'))
    seen = {}
    def provider(**kwargs):
        seen['context'] = kwargs['page_context']
        return {'intent': 'HELP', 'message': 'Use the catalog.', 'page': '/', 'target': 'refresh-books'}
    monkeypatch.setattr(ai, 'handle_ai_message', provider)
    context = AIPageContext(loggedIn=True, visibleTargets=['admin-catalog', 'refresh-books'], currentPage='/admin.html')
    ai.ai_assistant(AISearchRequest(query='Where are the books?', pageContext=context), db=None, credentials=object())
    assert seen['context'].visibleTargets == ['refresh-books']
    assert seen['context'].currentPage is None
