import http.client
import json
import time
import urllib.error
import urllib.request


class FactsError(RuntimeError):
    pass


def _fetch_once(url, timeout):
    """Return ('done', data), ('retry', exc) or ('stop', exc)."""
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            payload = response.read()
    except urllib.error.HTTPError as exc:
        return ("retry", exc) if exc.code in (429,) or exc.code >= 500 else ("stop", exc)
    except (OSError, http.client.IncompleteRead) as exc:
        return "retry", exc
    except Exception as exc:
        return "stop", exc
    try:
        return "done", json.loads(payload)
    except ValueError as exc:
        return "stop", exc


def http_get_json(url, *, attempts=4, base_delay=1.0, sleep=time.sleep, timeout=10):
    label = url.split("?")[0]
    error = None
    delay = base_delay
    for index in range(attempts):
        verdict, value = _fetch_once(url, timeout)
        if verdict == "done":
            return value
        if verdict == "stop":
            raise FactsError(f"GET {label} cannot be used: {type(value).__name__}") from value
        error = value
        if index + 1 < attempts:
            sleep(delay)
            delay *= 2
    raise FactsError(f"GET {label} failed after {attempts} attempts: {type(error).__name__}") from error
