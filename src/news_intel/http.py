"""HTTP GET with backoff. The User-Agent is generic on purpose."""

import time
import urllib.error
import urllib.request
from collections.abc import Callable

USER_AGENT = "news-intel/0.1"
BACKOFF_SECONDS = (15, 30, 60, 120, 300)


class FetchError(RuntimeError):
    pass


def get(url: str, timeout: float = 60) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        body: bytes = response.read()
    return body


def get_with_backoff(
    url: str,
    fetch: Callable[[str], bytes] = get,
    sleep: Callable[[float], None] = time.sleep,
    delays: tuple[int, ...] = BACKOFF_SECONDS,
) -> bytes:
    for delay in (*delays, None):
        try:
            return fetch(url)
        except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
            if delay is None:
                raise FetchError(f"gave up on {url}: {error}") from error
            print(f"request failed ({error}); waiting {delay}s", flush=True)
            sleep(delay)
    raise AssertionError("unreachable")
