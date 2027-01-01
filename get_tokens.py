# /// script
# requires-python = ">=3.10"
# dependencies = ["httpx[http2]>=0.28.1,<1"]
# ///
"""Get your own UNA tokens in a private terminal. Run with uv run get_tokens.py
or install httpx[http2] and run python get_tokens.py. No credentials are saved.
"""
import getpass
import json
import os
import re
import ssl
import sys
import uuid


def post(client, path, payload):
    response = client.post(path, json=payload)
    if response.status_code == 410:
        raise SystemExit("Code no longer accepted. Start a fresh sign-in.")
    if response.status_code == 429:
        raise SystemExit("UNA rate limit reached. Wait before trying again.")
    if not response.is_success:
        raise SystemExit(f"UNA returned HTTP {response.status_code}.")
    try:
        data = response.json()
    except ValueError:
        raise SystemExit("UNA returned an unexpected response.") from None
    if not isinstance(data, dict):
        raise SystemExit("Unexpected UNA response format.")
    return data


def sign_in(client):
    phone = getpass.getpass("Your existing UNA number with country code (e.g. +1…): ")
    phone = re.sub(r"[\s().-]", "", phone)
    if not re.fullmatch(r"\+[1-9][0-9]{6,14}", phone):
        raise SystemExit("Include + and your country code. No SMS requested.")

    # UNA uses the sign-up route to send the code for an existing account too.
    sent = post(client, "/auth/sign-up/phone-number", {"phoneNumber": phone})
    if sent.get("smsSent") is not True:
        raise SystemExit("UNA did not confirm an SMS. No automatic retry.")
    code = getpass.getpass("Latest six-digit UNA SMS code: ").strip()
    if not re.fullmatch(r"[0-9]{6}", code):
        raise SystemExit("Expected a six-digit code.")

    verified = post(client, "/auth/sign-in/phone-number/verify",
                    {"phoneNumber": phone, "code": code})
    if verified.get("registrationCompleted") is not True:
        raise SystemExit("UNA did not confirm an existing registered account.")
    tokens = verified.get("tokens")
    fields = ("access_token", "refresh_token")
    if not isinstance(tokens, dict) or not all(
        isinstance(tokens.get(key), str) and tokens[key].strip() for key in fields
    ):
        raise SystemExit("UNA did not return both tokens.")
    return {key: tokens[key] for key in fields}


def main():
    if len(sys.argv) != 1 or os.getenv("CI") or not all(
        stream.isatty() for stream in (sys.stdin, sys.stdout, sys.stderr)
    ):
        raise SystemExit("Use a private interactive terminal with no arguments or redirection.")
    try:
        import httpx
        import h2  # Required for the HTTP/2 transport.
    except ImportError:
        raise SystemExit('Install with python -m pip install "httpx[http2]" or use uv run get_tokens.py.') from None

    headers = {
        "x-device-id": str(uuid.uuid4()),
        "x-android-app-version": "2.2.22",
        "user-agent": "UNA-Store-Reader/1.0 (Python)",
        "accept-encoding": "gzip",
    }
    try:
        with httpx.Client(base_url="https://api.unawatch.com", http2=True, http1=False,
                          verify=ssl.create_default_context(), trust_env=False,
                          follow_redirects=False, timeout=25) as client:
            client.headers.clear()
            client.headers.update(headers)
            tokens = sign_in(client)
    except (EOFError, KeyboardInterrupt):
        raise SystemExit("Sign-in cancelled.") from None
    except httpx.HTTPError:
        raise SystemExit("Unable to reach UNA. No automatic retry.") from None
    print(json.dumps(tokens, indent=2))


if __name__ == "__main__":
    main()
