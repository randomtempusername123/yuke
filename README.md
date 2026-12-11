<div align="center">

# yuke

**A requests-style HTTP client for Python that looks exactly like a real browser on the wire.**

TLS (JA3 / JA4 / peetprint) · HTTP/2 (SETTINGS, priorities, pseudo headers) · HTTP/3 · header order · cookies

Powered by [bogdanfinn/tls-client](https://github.com/bogdanfinn/tls-client) · zero Python dependencies · fully typed

</div>

---

```python
import yuke

with yuke.Session(yuke.Profile.Chrome) as s:   # newest Chrome (also the default)
    r = s.get("https://tls.peet.ws/api/all")
    print(r.http_version, r.json()["tls"]["ja4"])
```

## Why yuke

| | |
|---|---|
| **86 browser profiles** | Chrome 103–154, Brave, Firefox 102–148, Safari macOS / iOS / iPad, Opera, OkHttp, mobile apps. `client_identifier` is a `Literal`, so your IDE completes it and catches typos. |
| **Real browser headers** | Every profile ships its browser's navigation headers (`user-agent`, `sec-ch-ua`, `accept`, `sec-fetch-*`, `priority`, …) in the browser's order, plus its HTTP/2 pseudo header order. |
| **Your order wins** | Pass headers in a different order and yuke sends them in *your* order, keeping the profile's layout for everything else. |
| **Custom fingerprints** | Build a client from a JA3 string; everything JA3 can't express is filled with Chrome 154 values and GREASE is restored automatically. |
| **HTTP/1.1, 2, 3** | `http_version="auto" | "1.1" | "2" | "3"` per session or per request; `r.http_version` tells you what was actually used. |
| **A cookie jar that behaves** | One cookie per `(name, domain, path)`, one per name on the wire, server deletions honoured, browser-export import/export. |
| **Sync and async** | `Session` and `AsyncSession` share one interface; async requests run truly in parallel. |
| **Fails early** | Contradictory options raise `SessionConfigurationError` before anything touches the network. |

## Install

```bash
pip install yuke
```

Wheels for Windows (x64), Linux (x64, ARM64, manylinux 2.28) and macOS (Intel, Apple Silicon) include the
native library; Python 3.9+. To build from source see [Building](https://github.com/randomtempusername123/yuke/blob/main/docs/Building.md).

## A tour

```python
import asyncio
import yuke
from yuke import Profile

s = yuke.Session(
    Profile.Firefox,
    proxy="socks5://user:pass@host:1080",
    timeout=20,
)
s.headers.update({"accept-language": "de-DE,de;q=0.9"})
s.cookies.load("cookies.json")                    # browser export

r = s.post("https://httpbin.org/post", json={"a": 1}, http_version="1.1")
r.raise_for_status()
print(r.status_code, r.http_version, r.cookies, r.history, r.elapsed)

# Presigned S3 POST: form fields first, multipart byte-for-byte like Chrome
s.post(url, data={"key": "uploads/42", "policy": "..."},
       files={"file": ("blob", pdf_bytes, "application/pdf")})

s.client_identifier = Profile.Chrome              # switch profile, cookies stay
s.http_version = 3                                # HTTP/3 with HTTP/2 fallback
s.reset_connection()                              # force a fresh TLS handshake

async def main():
    async with yuke.AsyncSession() as a:
        rs = await asyncio.gather(*(a.get(u) for u in urls))

yuke.find("chrome_15")    # ['chrome_150', 'chrome_150_PSK', 'chrome_152', ...]
```

## Documentation

| | |
|---|---|
| [Quick start](https://github.com/randomtempusername123/yuke/blob/main/docs/QuickStart.md) | Install, first requests, sessions |
| [Requests](https://github.com/randomtempusername123/yuke/blob/main/docs/Requests.md) | Parameters, bodies, multipart, redirects, timeouts, proxies, errors |
| [Profiles](https://github.com/randomtempusername123/yuke/blob/main/docs/Profiles.md) | The 86 profiles, typing, default headers, pseudo headers |
| [Headers](https://github.com/randomtempusername123/yuke/blob/main/docs/Headers.md) | How header order is decided |
| [HTTP versions](https://github.com/randomtempusername123/yuke/blob/main/docs/HttpVersions.md) | `auto`, `1.1`, `2`, `3` and what they do to your fingerprint |
| [Custom fingerprints](https://github.com/randomtempusername123/yuke/blob/main/docs/CustomFingerprints.md) | JA3 clients, Chrome defaults, GREASE, HTTP/2 tuning |
| [Cookies](https://github.com/randomtempusername123/yuke/blob/main/docs/Cookies.md) | The cookie jar, identity rules, browser export |
| [Async](https://github.com/randomtempusername123/yuke/blob/main/docs/Async.md) | `AsyncSession` and the shared thread pool |
| [Configuration](https://github.com/randomtempusername123/yuke/blob/main/docs/Configuration.md) | Every session option, changing options at runtime |
| [Building](https://github.com/randomtempusername123/yuke/blob/main/docs/Building.md) | Native library, wheels, CI, tests |

Serve the docs locally with `pip install mkdocs-material && mkdocs serve -f ci/DocsSite.yml`.

## License

MIT, see [LICENSE](https://github.com/randomtempusername123/yuke/blob/main/LICENSE). The bundled native library is built from
[tls-client](https://github.com/bogdanfinn/tls-client) (BSD 3-Clause, see [LICENSE-TLS-CLIENT](https://github.com/randomtempusername123/yuke/blob/main/LICENSE-TLS-CLIENT)).
