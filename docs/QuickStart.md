# Quick start

## Install

```bash
pip install yuke
```

Wheels contain the native library for your platform. To build from source, see [Building](Building.md).

## One-off requests

```python
import yuke

r = yuke.get("https://httpbin.org/get", params={"q": "yuke"})
print(r.status_code, r.json()["args"])

r = yuke.post("https://httpbin.org/post", json={"hello": "world"})
```

Module-level helpers create a fresh session for every call. Use a `Session` whenever you make more
than one request: it keeps connections, TLS session tickets and cookies.

## Sessions

```python
from yuke import Session, Profile

with Session(Profile.Chrome) as s:
    s.headers.update({"accept-language": "en-GB,en;q=0.9"})
    home = s.get("https://example.com/")
    login = s.post("https://example.com/login", data={"user": "me", "password": "..."})
    print(s.cookies.to_dict(domain="example.com"))
```

With no `client_identifier` a session uses `Profile.Default`, the newest Chrome. The session starts with the
profile's browser headers; inspect them with `s.headers` or `yuke.default_headers("chrome_154")`.

## The response

```python
r.status_code        # 200
r.ok                 # True for < 400
r.headers            # case-insensitive
r.text, r.content    # decoded text / raw bytes (gzip, deflate, br, zstd already undone)
r.json()
r.cookies            # cookies set by this response only
r.history            # redirect responses that led here
r.elapsed            # timedelta
r.url                # final URL
r.http_version       # "1.1" | "2" | "3": what the request actually used
r.used_protocol      # raw protocol string, e.g. "HTTP/2.0"
r.raise_for_status()
```

## Errors

Every exception derives from `yuke.YukeError`:

| Exception | When |
|---|---|
| `SessionConfigurationError` | Invalid or contradictory options; raised before any network I/O |
| `InvalidURL` | The URL cannot be parsed |
| `Timeout` | The request took longer than `timeout` (also a `TimeoutError`) |
| `ConnectionError` | DNS failure, refused or reset connection |
| `ProxyError` | The proxy failed |
| `TLSError` | Handshake, certificate or pinning failure |
| `TooManyRedirects` | More redirects than `max_redirects` |
| `HTTPError` | Raised by `raise_for_status()` |
| `LibraryNotFound` | The native library is missing |

Next: [Requests](Requests.md).
