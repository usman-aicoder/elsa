"""Google Calendar and Gmail: OAuth and the few calls Elsa needs.

Sign-in is the "desktop app" loopback flow with PKCE, made to work from a Pi with no screen:
Elsa gives a link, Google sends the browser to http://localhost:8080/?code=..., that page does
not open (nothing listens there), and the address is pasted back into Settings. The code is
useless without the PKCE verifier, which never leaves the Pi.

The client secret and the tokens live in secrets.json (mode 600) and are never logged or
returned. Error messages are written for the user and carry no tokens.
"""

import json
import logging
import time
from typing import Any
from urllib.parse import urlencode

import httpx

from app.services.secrets import SecretStore

log = logging.getLogger(__name__)

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
CALENDAR = "https://www.googleapis.com/calendar/v3"
GMAIL = "https://gmail.googleapis.com/gmail/v1/users/me"
REDIRECT = "http://localhost:8080/"

# calendar.events: read and add events on my calendars (Elsa only ever adds). gmail.readonly:
# read mail, nothing else - it cannot send, delete or change a message. gmail.compose: make
# drafts. Google's permission would also allow sending, but Elsa only ever calls
# drafts.create; the person presses Send in Gmail themselves.
SCOPES = {
    "calendar": "https://www.googleapis.com/auth/calendar.events",
    "gmail": "https://www.googleapis.com/auth/gmail.readonly",
    "drafts": "https://www.googleapis.com/auth/gmail.compose",
}
CLIENT_ID = "google_client_id"
CLIENT_SECRET = "google_client_secret"
TOKENS = "google_tokens"  # JSON: refresh_token, access_token, expires_at, features, email
TIMEOUT = 20


class GoogleError(Exception):
    """The message is written for the user and never contains a token or the client secret."""

    def __init__(self, message: str, kind: str):
        super().__init__(message)
        self.kind = kind  # no_client | not_connected | bad_client | expired | offline |
        # rate_limited | denied | api_off | bad_paste | error


def auth_url(client_id: str, features: list[str], state: str, challenge: str) -> str:
    return (
        AUTH_URL
        + "?"
        + urlencode(
            {
                "client_id": client_id,
                "redirect_uri": REDIRECT,
                "response_type": "code",
                "scope": " ".join(SCOPES[f] for f in features),
                "access_type": "offline",  # a refresh token, so it keeps working without me
                "prompt": "consent",  # Google only sends the refresh token on a fresh consent
                "state": state,
                "code_challenge": challenge,
                "code_challenge_method": "S256",
            }
        )
    )


class Google:
    def __init__(self, http: httpx.AsyncClient, secrets: SecretStore):
        self.http, self.secrets = http, secrets

    # -- credentials -----------------------------------------------------------------------

    def client(self) -> tuple[str, str]:
        client_id, secret = self.secrets.get(CLIENT_ID), self.secrets.get(CLIENT_SECRET)
        if not client_id or not secret:
            raise GoogleError("Add the Google client ID and secret first.", "no_client")
        return client_id, secret

    def tokens(self) -> dict[str, Any] | None:
        raw = self.secrets.get(TOKENS)
        try:
            data = json.loads(raw) if raw else None
        except ValueError:
            return None
        return data if isinstance(data, dict) and data.get("refresh_token") else None

    def save_tokens(self, data: dict[str, Any]) -> None:
        self.secrets.set(TOKENS, json.dumps(data))

    # -- OAuth -----------------------------------------------------------------------------

    async def _token_request(self, form: dict[str, str]) -> dict[str, Any]:
        client_id, secret = self.client()
        try:
            resp = await self.http.post(
                TOKEN_URL,
                data={**form, "client_id": client_id, "client_secret": secret},
                timeout=TIMEOUT,
            )
        except httpx.TimeoutException as exc:
            raise GoogleError("Google did not answer in time.", "offline") from exc
        except httpx.HTTPError as exc:
            raise GoogleError(
                "Could not reach Google. Is the internet connection up?", "offline"
            ) from exc
        try:
            body = resp.json()
        except ValueError:
            body = {}
        if resp.status_code >= 400:
            code = str(body.get("error") or "")
            if code == "invalid_grant":
                raise GoogleError(
                    "Google no longer accepts this sign-in. Connect Google again.", "expired"
                )
            if code in ("invalid_client", "unauthorized_client"):
                raise GoogleError(
                    "Google does not accept this client ID and secret. Check them in Google "
                    "Cloud (APIs & Services, Credentials).",
                    "bad_client",
                )
            raise GoogleError(f"Google refused the sign-in ({code or resp.status_code}).", "error")
        return body

    async def exchange(self, code: str, verifier: str, features: list[str]) -> dict[str, Any]:
        body = await self._token_request(
            {
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": REDIRECT,
                "code_verifier": verifier,
            }
        )
        refresh = body.get("refresh_token")
        if not refresh:
            raise GoogleError(
                "Google did not give a lasting sign-in. Remove Elsa under "
                "myaccount.google.com/permissions and connect again.",
                "error",
            )
        granted = str(body.get("scope") or "").split()
        got = [f for f in features if SCOPES[f] in granted] or features
        tokens = {
            "refresh_token": refresh,
            "access_token": body.get("access_token", ""),
            "expires_at": time.time() + float(body.get("expires_in") or 0),
            "features": got,
        }
        self.save_tokens(tokens)
        return tokens

    async def access_token(self) -> str:
        tokens = self.tokens()
        if tokens is None:
            raise GoogleError("Google is not connected.", "not_connected")
        if tokens.get("access_token") and float(tokens.get("expires_at") or 0) > time.time() + 60:
            return str(tokens["access_token"])
        body = await self._token_request(
            {"grant_type": "refresh_token", "refresh_token": str(tokens["refresh_token"])}
        )
        tokens["access_token"] = body.get("access_token", "")
        tokens["expires_at"] = time.time() + float(body.get("expires_in") or 0)
        self.save_tokens(tokens)
        return str(tokens["access_token"])

    async def revoke(self) -> None:
        """Best effort: tell Google to forget this sign-in. Failing to is not an error."""
        tokens = self.tokens()
        if not tokens:
            return
        try:
            await self.http.post(
                REVOKE_URL, data={"token": tokens["refresh_token"]}, timeout=TIMEOUT
            )
        except httpx.HTTPError:
            log.info("Could not tell Google to revoke the sign-in; it is removed here anyway")

    # -- API calls -------------------------------------------------------------------------

    async def call(
        self,
        method: str,
        url: str,
        params: dict[str, Any] | None = None,
        body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        token = await self.access_token()
        try:
            resp = await self.http.request(
                method,
                url,
                params=params,
                json=body,
                headers={"Authorization": f"Bearer {token}"},
                timeout=TIMEOUT,
            )
        except httpx.TimeoutException as exc:
            raise GoogleError("Google did not answer in time.", "offline") from exc
        except httpx.HTTPError as exc:
            raise GoogleError(
                "Could not reach Google. Is the internet connection up?", "offline"
            ) from exc
        try:
            data = resp.json()
        except ValueError:
            data = {}
        if resp.status_code < 400:
            return data if isinstance(data, dict) else {}
        error = data.get("error") if isinstance(data, dict) else None
        error = error if isinstance(error, dict) else {}
        reasons = {str(e.get("reason")) for e in error.get("errors") or [] if isinstance(e, dict)}
        if resp.status_code == 401:
            raise GoogleError("Google no longer accepts this sign-in. Connect again.", "expired")
        if resp.status_code == 429 or reasons & {"rateLimitExceeded", "userRateLimitExceeded"}:
            raise GoogleError("Google asks to slow down; it will try again.", "rate_limited")
        if resp.status_code == 403 and (
            "accessNotConfigured" in reasons or "has not been used" in str(error.get("message"))
        ):
            raise GoogleError(
                "That API is switched off in your Google Cloud project. Turn on the Google "
                "Calendar API and the Gmail API (APIs & Services, Library).",
                "api_off",
            )
        if resp.status_code == 403:
            raise GoogleError("Google did not allow that. Connect Google again.", "denied")
        what = str(error.get("message") or f"HTTP {resp.status_code}")[:160]
        raise GoogleError(f"Google refused the request: {what}", "error")
