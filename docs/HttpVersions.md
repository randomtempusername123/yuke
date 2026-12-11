# HTTP versions

```python
s = Session(http_version="auto")      # default for every request of the session
r = s.get(url, http_version="1.1")    # this request only
r.http_version                        # what was actually used: "1.1" | "2" | "3"
s.http_version = 3                    # change the session default
```

Accepted values: `1` / `"1.1"` / `"h1"`, `2` / `"h2"`, `3` / `"h3"` / `"quic"`, `None` / `"auto"`.

| Value | What it does | Fingerprint |
|---|---|---|
| `"auto"` (default) | ALPN as in the profile: HTTP/2 with HTTP/1.1 fallback. No QUIC. | the profile, byte for byte |
| `"1.1"` | ALPN forced to `["http/1.1"]` | JA4 changes `…h2_…` → `…h1_…` |
| `"2"` | like `auto`, with `h3` removed from ALPN / ALPS | unchanged for most profiles; profiles in `PROFILES_WITH_H3_ALPN` (currently `chrome_133*`) change and you get a warning |
| `"3"` | Chrome-style protocol racing: QUIC first, HTTP/2 after 300 ms, the winner is cached per host | TLS as in the profile; QUIC layer, see below |

## About `"3"`

- **It is not "HTTP/3 only".** tls-client reaches HTTP/3 only by racing it against HTTP/2. On a host
  without QUIC (for example `tls.peet.ws`) HTTP/2 wins after 300 ms and `r.http_version` is `"2"`. On
  `cloudflare-quic.com` or `www.google.com` you get `"3"`.
- **Proxies must be SOCKS5.** Only SOCKS5 tunnels UDP. With an HTTP proxy, QUIC would bypass the proxy
  and expose your real IP, so yuke raises `SessionConfigurationError` instead.
- **Browser-exact HTTP/3 needs the right profile.** SETTINGS, pseudo header order and GREASE frames
  match the browser only for `PROFILES_WITH_HTTP3_SETTINGS` (currently `chrome_144*`, `firefox_147*`,
  `firefox_148`). With other profiles you get a warning: TLS matches the browser, while QUIC/HTTP/3
  parameters are the library defaults.

## Low-level flags

The tls-client flags still exist and are views of `http_version`:

| Flag | Same as |
|---|---|
| `force_http1=True` | `http_version="1.1"` |
| `disable_http3=True` | `http_version="2"` |
| `with_protocol_racing=True` | `http_version="3"` |

Use either `http_version` or the flags in one call, not both. Reading `s.force_http1` tells you whether
the session currently uses HTTP/1.1.

## One client per transport

A session keeps a pooled Go client for every transport configuration it uses (HTTP version, proxy,
profile, TLS options), up to `Session.MAX_TRANSPORTS` (8), evicting the least recently used. Parallel
requests of one `AsyncSession` with different `http_version=` therefore never interfere, and switching
back and forth keeps warm connections. In async code pass `http_version=` per request rather than
setting `s.http_version`, which every coroutine of that session shares.
