"""Minimal JSON-over-HTTP helper (stdlib only) with retry on 429/5xx and a global rate limiter."""
import json
import time
import urllib.error
import urllib.request


class RateLimiter:
    """Ensures a minimum gap between calls. DocInt F0 allows ~20 calls/min *including* status polls."""

    def __init__(self, min_interval_s: float):
        self.min_interval_s = min_interval_s
        self._last = 0.0

    def wait(self):
        delta = time.monotonic() - self._last
        if delta < self.min_interval_s:
            time.sleep(self.min_interval_s - delta)
        self._last = time.monotonic()


class HttpError(RuntimeError):
    def __init__(self, status, body):
        super().__init__(f'HTTP {status}: {body[:500]}')
        self.status, self.body = status, body


def request(method, url, *, headers, body=None, raw=None, limiter=None, timeout=300, retries=6):
    """Returns (status, headers, parsed_json_or_None). `body` is JSON-encoded, `raw` is sent as-is."""
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    for attempt in range(retries):
        if limiter:
            limiter.wait()
        try:
            req = urllib.request.Request(url, data=data, headers=headers, method=method)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                payload = r.read()
                return r.status, dict(r.headers), (json.loads(payload) if payload else None)
        except urllib.error.HTTPError as e:
            text = e.read().decode('utf-8', 'replace')
            if e.code == 429 or e.code >= 500:
                wait = float(e.headers.get('Retry-After') or 0) or min(60, 5 * 2 ** attempt)
                time.sleep(wait)
                continue
            raise HttpError(e.code, text) from None
        except (urllib.error.URLError, TimeoutError):
            if attempt == retries - 1:
                raise
            time.sleep(5 * 2 ** attempt)
    raise HttpError(429, 'retries exhausted')
