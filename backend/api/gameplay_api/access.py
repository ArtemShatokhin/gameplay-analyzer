"""Cloudflare Access in front of the hosted API (deploy/AGENTS.md). Access signs each request that passes its login
with a token in the `Cf-Access-Jwt-Assertion` header; the API checks it as Cloudflare's docs say ("Validate JWTs"):
RS256, signed by a key from the team's certs endpoint matched by `kid`, the application's AUD tag in `aud`, the team
domain as `iss`, and `exp`. Without it the Railway address is useless on its own. The certs are fetched through
PyJWT's client, which keeps them and fetches again for an unknown `kid` (Access rotates its key every 6 weeks)."""

from typing import Any

import jwt
from fastapi import HTTPException

HEADER = "Cf-Access-Jwt-Assertion"


class AccessVerifier:
    def __init__(self, team_domain: str, aud: str, keys: Any = None):
        self.team_domain, self.aud = team_domain, aud
        self.keys = keys or jwt.PyJWKClient(f"{team_domain}/cdn-cgi/access/certs")

    @classmethod
    def from_settings(cls, settings: Any) -> "AccessVerifier | None":
        """None when Access is not set up (Docker Compose: the fixed analyst)."""
        team, aud = settings.access_team_domain, settings.access_aud
        if team is None and aud is None:
            return None
        if team is None or aud is None:
            raise ValueError("Cloudflare Access needs both GA_ACCESS_TEAM_DOMAIN and GA_ACCESS_AUD")
        return cls(team, aud)

    def verify(self, token: str | None) -> str:
        """The signed-in reviewer's email; 401 for a missing or invalid token, 503 when the certs can't be fetched."""
        if not token:
            raise HTTPException(401, "sign in through Cloudflare Access")
        try:
            key = self.keys.get_signing_key_from_jwt(token).key
            claims = jwt.decode(
                token,
                key,
                algorithms=["RS256"],
                audience=self.aud,
                issuer=self.team_domain,
                options={"require": ["exp", "iss", "aud"]},
            )
        except jwt.PyJWKClientConnectionError as e:
            raise HTTPException(503, "Cloudflare Access's keys could not be fetched") from e
        except jwt.PyJWTError as e:
            raise HTTPException(401, "invalid Cloudflare Access token") from e
        return str(claims.get("email", ""))  # service tokens have none; nothing reads the user yet
