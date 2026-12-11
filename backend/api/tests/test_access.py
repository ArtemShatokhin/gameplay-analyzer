"""The API behind Cloudflare Access: every request carries Access's token, checked as Cloudflare's docs say
(backend/api/AGENTS.md, deploy/AGENTS.md)."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from gameplay_api.access import AccessVerifier
from gameplay_api.app import create_app

TEAM = "https://studio.cloudflareaccess.com"
AUD = "a1b2c3"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def token(key=KEY, aud=AUD, iss=TEAM, expires_in=timedelta(minutes=5), email="reviewer@studio.com") -> str:
    claims = {"aud": [aud], "iss": iss, "exp": datetime.now(UTC) + expires_in, "email": email}
    return jwt.encode(claims, key, algorithm="RS256", headers={"kid": "k1"})


class Keys:
    """Stands in for Access's certs endpoint: the signing key for a token's kid."""

    def get_signing_key_from_jwt(self, t: str):
        return SimpleNamespace(key=KEY.public_key())


@pytest.fixture
def access():
    return AccessVerifier(TEAM, AUD, keys=Keys())


@pytest.fixture
def guarded(services, access):
    services.access = access
    return TestClient(create_app(services))


def test_a_valid_token_gives_the_reviewer_s_email(access):
    assert access.verify(token()) == "reviewer@studio.com"


@pytest.mark.parametrize(
    "bad",
    [
        token(aud="another-app"),  # a valid signature alone is not this application's token
        token(iss="https://other.cloudflareaccess.com"),
        token(expires_in=timedelta(minutes=-1)),
        token(key=OTHER_KEY),
        "not a token",
    ],
)
def test_requests_without_a_valid_token_get_401(guarded, bad):
    assert guarded.get("/games", headers={"Cf-Access-Jwt-Assertion": bad}).status_code == 401


def test_requests_with_access_s_token_go_through(guarded):
    assert guarded.get("/games", headers={"Cf-Access-Jwt-Assertion": token()}).status_code == 200
    assert guarded.get("/games").status_code == 401  # no token at all


def test_without_access_settings_the_api_has_the_fixed_analyst(client):
    assert client.get("/games").status_code == 200  # Docker Compose: no Access in front


def test_access_needs_both_settings():
    assert AccessVerifier.from_settings(SimpleNamespace(access_team_domain=None, access_aud=None)) is None
    with pytest.raises(ValueError, match="both"):
        AccessVerifier.from_settings(SimpleNamespace(access_team_domain=TEAM, access_aud=None))
    made = AccessVerifier.from_settings(SimpleNamespace(access_team_domain=TEAM, access_aud=AUD))
    assert made is not None and made.keys.uri == f"{TEAM}/cdn-cgi/access/certs"
