"""One renewal per run, followed by immediate credential persistence."""
import base64
import json
import math
import os
from http.client import HTTPSConnection
import subprocess
import time
from dataclasses import dataclass


class SignInRequired(Exception):
    pass


class RenewalFailed(SignInRequired):
    pass


class SaveFailed(SignInRequired):
    pass


@dataclass(frozen=True, repr=False)
class Credentials:
    access: str
    refresh: str = ""


def expires_at(token):
    # An unverified timestamp is only a scheduling hint. UNA decides validity.
    try:
        _, payload, _ = token.split(".")
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        exp = claims["exp"]
        if type(exp) in (int, float) and math.isfinite(exp):
            return exp
    except (ValueError, KeyError, TypeError, OverflowError):
        pass
    return None


def valid_token(token):
    return isinstance(token, str) and 0 < len(token) <= 16384 and token.isascii() and (
        token.isprintable() and " " not in token)


def renew_una(old):
    """UNA companion contract. Only send the refresh token to the fixed API host."""
    if not valid_token(old.refresh):
        raise SignInRequired()
    conn = HTTPSConnection("api.unawatch.com", timeout=25)
    try:
        conn.request("POST", "/auth/refresh-token", body=b"{}", headers={
            "Authorization": "Bearer " + old.refresh,
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "UNA-Community-Catalog/1.0",
        })
        response = conn.getresponse()
        if response.status not in (200, 201):
            raise RenewalFailed(response.status)
        raw = response.read(65537)
        if len(raw) > 65536:
            raise SignInRequired()
        tokens = json.loads(raw)["tokens"]
        new = Credentials(tokens["access_token"], tokens["refresh_token"])
        if not valid_token(new.access) or not valid_token(new.refresh):
            raise SignInRequired()
        return new
    except RenewalFailed:
        raise
    except Exception:
        raise RenewalFailed() from None
    finally:
        conn.close()


def save_to_environment(credentials, old, run=subprocess.run):
    """GH_TOKEN must be a scoped App installation token."""
    settings = {"GH_TOKEN": os.environ["GH_TOKEN"], "PATH": os.environ["PATH"],
                "GH_PROMPT_DISABLED": "1", "GH_NO_UPDATE_NOTIFIER": "1"}
    repo = os.environ["GITHUB_REPOSITORY"]
    # Save a replacement refresh credential first in case the next write fails.
    for key, value in (("UNA_REFRESH_TOKEN", credentials.refresh),
                       ("UNA_ACCESS_TOKEN", credentials.access)):
        if key == "UNA_REFRESH_TOKEN" and old.refresh == value:
            continue
        run(["gh", "secret", "set", key, "--env", "una-sync", "--repo", repo],
            input=value, text=True, env=settings, capture_output=True, check=True, timeout=25)


def configured_session():
    access = os.getenv("UNA_ACCESS_TOKEN", "").strip()
    refresh = os.getenv("UNA_REFRESH_TOKEN", "").strip()
    # Never consume a rotating credential without the authority to store its replacement.
    if refresh and os.getenv("GH_TOKEN") and os.getenv("GITHUB_REPOSITORY"):
        return Session(Credentials(access, refresh), renew=renew_una, persist=save_to_environment)
    return Session(Credentials(access))


class Session:
    def __init__(self, credentials, *, renew=None, persist=None, clock=time.time):
        self.credentials = credentials
        self.renew, self.persist, self.clock = renew, persist, clock
        self.attempted = False

    def rotate(self):
        old = self.credentials
        if self.attempted or not (self.renew and self.persist and old.refresh):
            raise SignInRequired()
        self.attempted = True
        try:
            # Adapter must explicitly return the current refresh token if reusable.
            new = self.renew(old)
            if not valid_token(new.access) or not valid_token(new.refresh):
                raise SignInRequired()
        except RenewalFailed:
            raise
        except Exception:
            raise RenewalFailed() from None
        try:
            self.persist(new, old)
        except Exception:
            # Never repeat a potentially single-use request after an ambiguous result.
            raise SaveFailed() from None
        self.credentials = new

    def fetch(self, request, page):
        expiry = expires_at(self.credentials.access)
        if not self.credentials.access or (
                expiry is not None and expiry <= self.clock() + (600 if self.renew and not self.attempted else 0)):
            self.rotate()
        try:
            return request(page, self.credentials.access)
        except SignInRequired:
            if self.attempted or not (self.renew and self.persist and self.credentials.refresh):
                raise
            self.rotate()
            return request(page, self.credentials.access)
