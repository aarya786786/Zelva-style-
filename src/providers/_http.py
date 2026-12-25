import json
import socket
import time
import urllib.error
import urllib.request


class ProviderError(Exception):
    """Provider failure. transient=True means a retry may succeed (network, 429, 5xx)."""

    def __init__(self, message, transient=False):
        super().__init__(message)
        self.transient = transient


def retry(fn, attempts=3, base_delay=1.0):
    """Call fn(); on a transient ProviderError wait base_delay * 2**n and try again.
    Non-transient errors (for example 4xx auth) are raised immediately."""
    for n in range(attempts):
        try:
            return fn()
        except ProviderError as e:
            if not e.transient or n == attempts - 1:
                raise
            time.sleep(base_delay * (2 ** n))


def _send(req, timeout):
    base = req.full_url.split("?")[0]
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read()
    except urllib.error.HTTPError as e:
        body = e.read()[:300].decode("utf-8", "replace")
        transient = e.code == 429 or e.code >= 500
        raise ProviderError("HTTP %s from %s: %s" % (e.code, base, body), transient=transient)
    except urllib.error.URLError as e:
        raise ProviderError("Network error calling %s: %s" % (base, e.reason), transient=True)
    except (socket.timeout, TimeoutError, ConnectionError) as e:
        raise ProviderError("Network error calling %s: %s" % (base, e), transient=True)


def post_json(url, headers, payload, timeout=180, attempts=3, base_delay=1.0):
    data = json.dumps(payload).encode("utf-8")
    h = {"Content-Type": "application/json"}
    h.update(headers)

    def once():
        req = urllib.request.Request(url, data=data, headers=h, method="POST")
        return _send(req, timeout)

    return retry(once, attempts, base_delay)


def get_bytes(url, timeout=120, headers=None, attempts=3, base_delay=1.0):
    def once():
        req = urllib.request.Request(url, headers=headers or {}, method="GET")
        return _send(req, timeout)

    return retry(once, attempts, base_delay)


def post_json_obj(url, headers, payload, timeout=180):
    raw = post_json(url, headers, payload, timeout)
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ProviderError("Response from %s was not valid JSON" % url.split("?")[0])
