import json
import urllib.error
import urllib.request


class ProviderError(Exception):
    pass


def post_json(url, headers, payload, timeout=180):
    data = json.dumps(payload).encode("utf-8")
    h = {"Content-Type": "application/json"}
    h.update(headers)
    req = urllib.request.Request(url, data=data, headers=h, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read()
    except urllib.error.HTTPError as e:
        body = e.read()[:300].decode("utf-8", "replace")
        raise ProviderError("HTTP %s from %s: %s" % (e.code, url.split("?")[0], body))
    except urllib.error.URLError as e:
        raise ProviderError("Network error calling %s: %s" % (url.split("?")[0], e.reason))


def post_json_obj(url, headers, payload, timeout=180):
    return json.loads(post_json(url, headers, payload, timeout).decode("utf-8"))
