import json
import time
from http.client import IncompleteRead
from urllib.error import HTTPError, URLError
from urllib.request import urlopen


class FactsError(RuntimeError):
    pass


_TRANSIENT = (URLError, OSError, IncompleteRead)


def http_get_json(url, *, attempts=4, base_delay=1.0, sleep=time.sleep, timeout=10):
    public = url.partition("?")[0]
    failure = None
    for number in range(1, attempts + 1):
        try:
            with urlopen(url, timeout=timeout) as reply:
                raw = reply.read()
            return json.loads(raw.decode("utf-8"))
        except HTTPError as err:
            if not (err.code == 429 or err.code >= 500):
                raise FactsError("GET %s refused with HTTP %d" % (public, err.code)) from err
            failure = err
        except _TRANSIENT as err:
            failure = err
        except Exception as err:
            raise FactsError("GET %s unusable (%s)" % (public, type(err).__name__)) from err
        if number < attempts:
            sleep(base_delay * (2 ** (number - 1)))
    raise FactsError("GET %s failed after %d attempts (%s)" % (public, attempts, type(failure).__name__)) from failure
