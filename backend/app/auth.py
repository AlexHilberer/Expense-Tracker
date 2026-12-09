"""OIDC login (authorization code flow, confidential client) with a signed session cookie."""
import logging
from functools import lru_cache

from authlib.integrations.base_client import OAuthError
from authlib.integrations.starlette_client import OAuth
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse

from .config import get_settings

log = logging.getLogger('app.auth')
router = APIRouter()


@lru_cache
def _client(issuer: str, client_id: str, client_secret: str):
    oauth = OAuth()
    return oauth.register(
        'oidc', client_id=client_id, client_secret=client_secret,
        server_metadata_url=f'{issuer.rstrip("/")}/.well-known/openid-configuration',
        client_kwargs={'scope': 'openid profile email', 'code_challenge_method': 'S256'})


def client():
    s = get_settings()
    return _client(s.oidc_issuer, s.oidc_client_id, s.oidc_client_secret)


def require_user(request: Request) -> dict | None:
    if not get_settings().auth_enabled:
        return None
    user = request.session.get('user')
    if not user:
        raise HTTPException(401, 'not logged in')
    return user


@router.get('/api/auth/me')
def me(request: Request):
    enabled = get_settings().auth_enabled
    return {'enabled': enabled, 'user': require_user(request)}


@router.get('/auth/login')
async def login(request: Request):
    if not get_settings().auth_enabled:
        return RedirectResponse('/')
    return await client().authorize_redirect(request, get_settings().oidc_redirect_uri)


@router.get('/auth/callback')
async def callback(request: Request):
    if not get_settings().auth_enabled:
        return RedirectResponse('/')
    try:
        token = await client().authorize_access_token(request)
    except OAuthError as e:
        log.warning('login failed: %s', e.error)
        return RedirectResponse('/?error=login')
    claims = token.get('userinfo') or {}
    request.session['user'] = {
        'sub': claims.get('sub'), 'name': claims.get('name') or claims.get('preferred_username'),
        'email': claims.get('email')}
    return RedirectResponse('/')


@router.post('/auth/logout')
def logout(request: Request):
    request.session.clear()
    return {'ok': True}
