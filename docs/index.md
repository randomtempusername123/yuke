# yuke

**A requests-style HTTP client for Python that looks exactly like a real browser on the wire.**

yuke wraps [bogdanfinn/tls-client](https://github.com/bogdanfinn/tls-client), a Go HTTP client that
reproduces browser TLS ClientHellos, HTTP/2 frames and HTTP/3 settings, and gives it the API you
already know from `requests`.

```python
import yuke

with yuke.Session() as s:
    r = s.get("https://tls.peet.ws/api/all")
    print(r.status_code, r.http_version, r.json()["tls"]["ja4"])
```

## What you get

- **86 built-in profiles**: Chrome, Brave, Firefox, Safari (macOS, iOS, iPad), Opera, OkHttp and mobile apps.
  Each profile brings the browser's **TLS fingerprint**, its **HTTP/2 settings and pseudo header
  order**, and its **default navigation headers**.
- **Header order you control.** Headers you pass are sent in your order; everything else keeps the
  browser's layout. See [Headers](Headers.md).
- **Custom JA3 clients** with Chrome 154 defaults and automatic GREASE. See [Custom fingerprints](CustomFingerprints.md).
- **HTTP/1.1, HTTP/2 and HTTP/3**, chosen per session or per request. See [HTTP versions](HttpVersions.md).
- **A browser-grade cookie jar** with browser-export import and export. See [Cookies](Cookies.md).
- **`Session` and `AsyncSession`** with identical, fully typed signatures.
- **Early validation**: contradictory options raise `SessionConfigurationError` immediately.
- **No Python dependencies.** The native library is loaded with `ctypes`.

## How it works

```
Python (yuke)                         Go (libyuke)
─────────────                         ────────────
Session / AsyncSession   ── JSON ──▶  session engine: cookies, redirects, header order
options are validated                 up to 8 tls-client clients per session (LRU)
headers are merged                    tls-client: TLS, HTTP/2, HTTP/3 fingerprints
```

Each call crosses the boundary once, as JSON. Bodies travel as base64, so binary data is safe. The
GIL is released while Go works, so threads and `AsyncSession` requests really run in parallel. A panic
inside Go is caught and raised as `yuke.NativeError` instead of crashing your process.

Next: [Quick start](QuickStart.md).
