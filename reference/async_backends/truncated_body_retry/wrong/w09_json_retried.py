"""Wrong on purpose, rule 4: a complete body that is not valid JSON is retried."""
import http.client
import json
import time
import urllib.error
import urllib.request


class FactsError(RuntimeError):
    """The collection step could not get the data."""


def http_get_json(url, *, attempts=4, base_delay=1.0, sleep=time.sleep, timeout=10):
    shown = url.split("?", 1)[0]
    last = None
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(url, timeout=timeout) as response:
                try:
                    return json.loads(response.read().decode("utf-8"))
                except ValueError as exc:
                    last = exc
        except urllib.error.HTTPError as exc:
            if exc.code != 429 and exc.code < 500:
                raise FactsError(f"GET {shown} was refused: HTTP {exc.code}") from exc
            last = exc
        except (urllib.error.URLError, OSError, http.client.IncompleteRead) as exc:
            last = exc
        except Exception as exc:
            raise FactsError(f"GET {shown} cannot be used: {type(exc).__name__}") from exc
        if attempt < attempts - 1:
            sleep(base_delay * 2 ** attempt)
    raise FactsError(f"GET {shown} failed after {attempts} attempts: {type(last).__name__}") from last
