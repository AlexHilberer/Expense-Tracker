"""Login gate: API requires a session once OIDC is configured; the provider is faked."""
from urllib.parse import urlparse

import pytest
from authlib.integrations.base_client import OAuthError
from fastapi.responses import RedirectResponse

from app import auth
from app.config import get_settings


class FakeProvider:
    def __init__(self, fail=False):
        self.fail = fail

    async def authorize_redirect(self, request, redirect_uri):
        return RedirectResponse(f'https://idp.test/authorize?redirect_uri={redirect_uri}&client_id=expense-tracker')

    async def authorize_access_token(self, request):
        if self.fail:
            raise OAuthError(error='mismatching_state')
        return {'userinfo': {'sub': 'u1', 'name': 'Alex', 'email': 'a@example.org'}}


@pytest.fixture
def secured(client, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, 'oidc_issuer', 'https://idp.test/application/o/expenses/')
    monkeypatch.setattr(s, 'oidc_redirect_uri', 'https://app.test/auth/callback')
    provider = FakeProvider()
    monkeypatch.setattr(auth, 'client', lambda: provider)
    client.provider = provider
    return client


def test_login_is_off_without_issuer(client):
    assert client.get('/api/receipts').status_code == 200
    assert client.get('/api/auth/me').json() == {'enabled': False, 'user': None}


def test_api_needs_login_but_health_is_open(secured):
    for url in ['/api/receipts', '/api/stats/overview', '/api/export/items', '/api/stats/insights', '/api/auth/me']:
        assert secured.get(url).status_code == 401, url
    assert secured.get('/api/health').status_code == 200


def test_login_redirects_to_provider(secured):
    r = secured.get('/auth/login', follow_redirects=False)
    assert r.status_code == 307 and urlparse(r.headers['location']).netloc == 'idp.test'
    assert 'redirect_uri=https://app.test/auth/callback' in r.headers['location']


def test_callback_creates_session_and_logout_clears_it(secured):
    r = secured.get('/auth/callback?code=x&state=y', follow_redirects=False)
    assert r.headers['location'] == '/'
    assert secured.get('/api/auth/me').json()['user'] == {'sub': 'u1', 'name': 'Alex', 'email': 'a@example.org'}
    assert secured.get('/api/receipts').status_code == 200
    secured.post('/auth/logout')
    assert secured.get('/api/receipts').status_code == 401


def test_failed_callback_returns_to_login_with_error(secured):
    secured.provider.fail = True
    r = secured.get('/auth/callback?code=x&state=bad', follow_redirects=False)
    assert r.headers['location'] == '/?error=login'
    assert secured.get('/api/auth/me').status_code == 401
