"""Build a complete replacement directory. Never mutate the last good snapshot."""
import argparse
import json
import os
import re
import shutil
import socket
import ssl
import tempfile
import time
import uuid
from http.client import HTTPException, HTTPSConnection
from pathlib import Path
from urllib.parse import urlsplit

from .catalog import (CDN, MAX_ICON, MAX_PREVIEW, Invalid, collect, populate, populate_previews,
                      preview_files, require, timestamp, validate, write_snapshot)
from .session import configured_session, RenewalFailed, SaveFailed, SignInRequired

ORIGIN = "https://api.unawatch.com"
PAGE = "/apps/store?search=&filters=%5B%5D&page="


def configured_device_id():
    value = os.getenv("UNA_DEVICE_ID", "").strip()
    if not value:
        return str(uuid.uuid4())
    try:
        identifier = uuid.UUID(value)
    except ValueError:
        raise SystemExit("UNA_DEVICE_ID must be a valid UUID.") from None
    return str(identifier)


class RateLimited(Exception):
    pass


class HttpFailure(Invalid):
    pass


class ResponseTooLarge(Invalid):
    pass


def diagnostic(error):
    # Public Actions logs: only fixed labels, validated HTTP codes and local
    # source locations. Never format exception text, URLs, payloads or locals.
    if isinstance(error, RateLimited):
        return "HTTP 429 after retry"
    if isinstance(error, (HttpFailure, SignInRequired)):
        if isinstance(error, SaveFailed):
            return "saving renewed credentials failed"
        if isinstance(error, RenewalFailed):
            label = "renewal failed"
        elif isinstance(error, SignInRequired):
            label = "authorization required"
        else:
            label = "request failed"
        if len(error.args) == 1 and type(error.args[0]) is int and 100 <= error.args[0] <= 599:
            label += f" HTTP {error.args[0]}"
        return label
    for kind, label in (
        (TimeoutError, "timeout"), (socket.gaierror, "DNS error"), (ssl.SSLError, "TLS error"),
        ((HTTPException, ConnectionError), "connection interrupted"),
        (OSError, "I/O error"), (json.JSONDecodeError, "malformed JSON"),
        (ResponseTooLarge, "response exceeds size limit"), (Invalid, "validation failed"),
        (KeyError, "required field missing"), ((TypeError, ValueError), "unexpected data format"),
    ):
        if isinstance(error, kind):
            return label
    return "unexpected failure"


def source_location(error):
    # Identify the exact check even when multiple validations share a stage.
    frame = error.__traceback__
    location = ""
    while frame:
        path = Path(frame.tb_frame.f_code.co_filename)
        if path.parent == Path(__file__).parent and path.name in (
                "sync.py", "session.py", "catalog.py", "metadata.py"):
            if frame.tb_frame.f_code.co_name != "require":
                location = f" (ops/{path.name}#{frame.tb_lineno})"
        frame = frame.tb_next
    return location


def download(url, limit, access=""):
    # A fixed origin per purpose, no redirects, no cookies, and no cross-origin auth.
    if access:
        require(url.startswith(ORIGIN))
        path = url[len(ORIGIN):]
        detail = re.fullmatch(r"/apps/[A-Za-z0-9_-]{1,128}", path)
        require(detail or re.fullmatch(re.escape(PAGE) + r"[0-9]+", path))
    else:
        require(url.startswith(CDN))
    parsed = urlsplit(url)
    headers = {"User-Agent": "UNA-Community-Catalog/1.0"}
    if access:
        headers.update({"Authorization": "Bearer " + access, "Accept": "application/json"})
        if detail:
            headers["x-device-id"] = configured_device_id()
    conn = HTTPSConnection(parsed.hostname, timeout=25)
    try:
        conn.request("GET", parsed.path + ("?" + parsed.query if parsed.query else ""), headers=headers)
        response = conn.getresponse()
        if response.status == 401 and access:
            raise SignInRequired(401)
        if response.status == 429 and access:
            value = response.getheader("Retry-After", "")
            if not value or (value.isdecimal() and int(value) <= 120):
                raise RateLimited(120)
        if response.status != 200:
            raise HttpFailure(response.status)
        payload = response.read(limit + 1)
        if len(payload) > limit:
            raise ResponseTooLarge()
        return payload
    finally:
        conn.close()


def store_json(path, token):
    # Space out authenticated requests, including the first detail after pagination.
    time.sleep(1.2)
    try:
        payload = download(ORIGIN + path, 4 * 1024 * 1024, token)
    except RateLimited as delay:
        time.sleep(delay.args[0])
        payload = download(ORIGIN + path, 4 * 1024 * 1024, token)
    require(token.encode() not in payload)
    return json.loads(payload)


def store_page(page, token):
    return store_json(PAGE + str(page), token)


def store_detail(app_id, token):
    return store_json("/apps/" + app_id, token)


def sync(previous, target, session, *, request=store_page, request_detail=store_detail,
         fetch_image=lambda url: download(url, MAX_PREVIEW),
         fetch_icon=lambda url: download(url, MAX_ICON), now=timestamp,
         publish_only=False, scheduled=False):
    previous, target = Path(previous), Path(target)
    snapshot, status, icons = validate(previous)
    require(not target.exists() and previous.resolve() not in target.resolve().parents)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        folder = Path(temp) / "data"
        (folder / "icons").mkdir(parents=True)
        state = status["state"]
        skip = publish_only or (scheduled and state == "paused")
        if not skip:
            position = "start"

            def progress(stage, **positions):
                nonlocal position
                position = stage + "".join(f" {k}={v}" for k, v in positions.items())

            try:
                rows = collect(lambda p: session.fetch(request, p), progress=progress)
                progress("icon cache")
                populate(previous, folder, rows, fetch_icon, progress=progress)
                progress("preview cache")
                populate_previews(previous, folder, rows,
                                  lambda key: session.fetch(request_detail, key), fetch_image,
                                  progress=progress)
                progress("snapshot write")
                finished = now()
                write_snapshot(folder, rows, finished, finished, "ok")
                progress("snapshot validation")
                validate(folder)
                state = "ok"
            except Exception as error:
                state = "paused" if isinstance(error, SignInRequired) else "delayed"
                print(f"::warning::Catalog {state} at {position} - "
                      f"{diagnostic(error)}{source_location(error)}. Keeping previous snapshot.",
                      flush=True)
        if skip or state != "ok":
            folder = Path(temp) / "fallback"
            (folder / "icons").mkdir(parents=True)
            for name in icons:
                shutil.copyfile(previous / "icons" / name, folder / "icons" / name)
            (folder / "previews").mkdir()
            for name in preview_files(snapshot["data"]):
                shutil.copyfile(previous / "previews" / name, folder / "previews" / name)
            write_snapshot(folder, snapshot["data"], snapshot["retrieved"],
                           status["lastAttempt"] if skip else now(), state)
        validate(folder)
        folder.rename(target)
    return state


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("--publish-only", action="store_true")
    parser.add_argument("--scheduled", action="store_true")
    args = parser.parse_args()
    session = configured_session()
    try:
        state = sync(args.previous, args.target, session, publish_only=args.publish_only,
                     scheduled=args.scheduled)
    except Exception:
        raise SystemExit("Snapshot validation or staging failed. Existing publication retained.") from None
    if "GITHUB_OUTPUT" in os.environ:
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
            print("state=" + state, file=output)
    print("Prepared catalog. Public status is " + state + ".")


if __name__ == "__main__":
    main()
