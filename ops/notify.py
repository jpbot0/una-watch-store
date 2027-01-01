"""Report each synchronization result to an optional HTTPS webhook."""
import json
import os
import re
import time
from http.client import HTTPSConnection
from urllib.parse import urlsplit


def send(url, event, run_id, *, connect=HTTPSConnection, sleep=time.sleep):
    if event not in ("ok", "reauth_required", "sync_failed"):
        raise ValueError("Unknown event")
    if not re.fullmatch(r"[0-9]{1,24}-[0-9]{1,8}", run_id):
        raise ValueError("Bad run ID")
    parts = urlsplit(url)
    if (parts.scheme != "https" or not parts.hostname or parts.username is not None
            or parts.fragment):
        raise ValueError("Invalid webhook")
    payload = json.dumps({"event": event, "id": run_id}).encode()
    for delay in (0, 2, 5):
        if delay:
            sleep(delay)
        try:
            connection = connect(parts.hostname, parts.port, timeout=10)
            try:
                path = (parts.path or "/") + ("?" + parts.query if parts.query else "")
                connection.request("POST", path, payload, {"Content-Type": "application/json"})
                code = connection.getresponse().status
                if 200 <= code < 300:
                    return
                if code < 500 and code not in (408, 429):
                    break
            finally:
                connection.close()
        except Exception:
            continue
    raise RuntimeError("Webhook delivery failed")


def outcome(state, deployed):
    if state == "paused":
        return "reauth_required"
    return "ok" if state == "ok" and deployed else "sync_failed"


def main():
    event = outcome(os.getenv("SYNC_STATE"), os.getenv("DEPLOYED") == "success")
    url = os.getenv("WEBHOOK_URL", "").strip()
    if url:
        try:
            send(url, event, os.environ["GITHUB_RUN_ID"] + "-" + os.environ["GITHUB_RUN_ATTEMPT"])
        except Exception:
            print("::warning::Optional webhook delivery failed. Check the endpoint configuration.")
    if event != "ok":
        raise SystemExit("Catalog requires attention. The last complete snapshot remains available.")


if __name__ == "__main__":
    main()
