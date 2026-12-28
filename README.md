<div align="center">

# yuke

[![PyPI](https://img.shields.io/pypi/v/yuke?cacheSeconds=3600)](https://pypi.org/project/yuke/)
[![Python](https://img.shields.io/pypi/pyversions/yuke?cacheSeconds=3600)](https://pypi.org/project/yuke/)
[![Build](https://github.com/randomtempusername123/yuke/actions/workflows/build.yml/badge.svg)](https://github.com/randomtempusername123/yuke/actions/workflows/build.yml)
[![License](https://img.shields.io/badge/license-MIT-blue)](https://github.com/randomtempusername123/yuke/blob/main/LICENSE)

</div>

```bash

pip install yuke

```

```python
import yuke

s = yuke.Session(Profile="Chrome", timeout=20)
s.headers.update({"referer": "https://example.com"})

r = s.get("https://tls.peet.ws/api/all")
print(r.status_code, r.http_version, r.json()["tls"]["ja4"])
```

Wheels for **Windows x64**, **Linux x64 / ARM64** and **macOS Intel / Apple Silicon**, Python 3.9+.
No Python dependencies. Fully typed.

---

## Contents

| | | |
|---|---|---|
| [Session](#session) | [Profiles](#profiles) | [Cookies](#cookies) |
| [Requests](#requests) | [Headers](#headers) | [Async](#async) |
| [Response](#response) | [HTTP versions](#http-versions) | [Errors](#errors) |
| [Redirects](#redirects) | [Client hints](#client-hints) | [Utilities](#utilities) |
| [Changing settings](#changing-settings) | [TLS extension order](#tls-extension-order) | [Building](#building-from-source) |
| [Retries](#retries) | [Custom fingerprints](#custom-fingerprints) | |

---

## Session

A `Session` keeps one fingerprint, its connection pools and a cookie jar. Use it as a context manager or call `close()`.
`yuke.session` is the same class, and `profile=` is the same as `Profile=`: write it whichever way you like.

```python
with yuke.Session(
    Profile="Chrome",                    # browser profile (default: newest Chrome)
    proxy="socks5://user:pass@host:1080",
    timeout=20,
    retry=2,                             # repeat on timeouts and network errors
    headers={"accept-language": "de-DE"},
    cookies="session=abc; theme=dark",
) as s:
    r = s.get("https://example.com")

with yuke.session(profile="Chrome", timeout=20) as s:   # identical
    r = s.get("https://example.com")
```

<details open>
<summary><b>All session options</b></summary>

| Option | Default | What it does |
|---|---|---|
| `Profile` / `profile` | `"Chrome"` | Browser profile by name: `"Chrome"`, `"Firefox148"`, `"SafariIos26_0"`, … |
| `headers` | — | Headers for every request, merged into the profile headers **in your order** |
| `header_order` | — | Explicit header order; other headers follow |
| `use_profile_headers` | `True` | Start with the profile's real browser headers |
| `cookies` | — | Browser-export JSON, file path, dict or `"a=1; b=2"` |
| `timeout` | `30.0` | Seconds for the whole request incl. redirects; `None` = none |
| `follow_redirects` | `True` | Follow 3xx |
| `max_redirects` | `30` | Limit; exceeding it raises `TooManyRedirects` |
| `client_hints` | `True` | Answer `Accept-CH` / `Critical-CH` like Chrome, see [Client hints](#client-hints); a mapping sets values, `False` turns it off |
| `redirect_referer` | `False` | `True`: send the previous address as `Referer` on redirects (full URL within a site, origin only across sites). Chrome does not, but a few sites let such requests through more easily. A `referer` you pass yourself is kept on every redirect, like in Chrome |
| `retry` | `0` | Extra attempts after `Timeout`, `ConnectionError`, `ProxyError` or `TLSError` — see [Retries](#retries) |
| `proxy` | — | One proxy URL: `scheme://[user:pass@]host:port`, scheme `http`, `https`, `socks5` or `socks5h` |
| `verify` | `True` | Verify TLS certificates |
| `certificate_pinning` | — | `{host: [base64 SPKI sha256]}`; `*.host` covers subdomains |
| `http_version` | `"auto"` | `"auto"`, `"1.1"`, `"2"`, `"3"` — see [HTTP versions](#http-versions) |
| `force_http1` / `disable_http3` / `with_protocol_racing` | `False` | Same as `http_version="1.1"` / `"2"` / `"3"` |
| `random_tls_extension_order` | `"auto"` | Shuffle TLS extensions per connection, as Chrome does. `"auto"`: on, except for Firefox and Safari profiles, which keep their browser's order. `None`: only where the profile's browser does it (Chromium 110+); `True` / `False` force it |
| `pseudo_header_order` | profile | HTTP/2 pseudo header order, `"m,a,s,p"` |
| `server_name_overwrite` | — | SNI to send instead of the URL host |
| `local_address` | — | Local IP (or `IP:port`) to connect from |
| `disable_ipv4` / `disable_ipv6` | `False` | IPv6-only / IPv4-only |
| `disable_session_tickets` | `False` | No TLS session resumption |
| `ja3_string` + TLS options | — | Custom fingerprint, see [Custom fingerprints](#custom-fingerprints) |

</details>

| Member | |
|---|---|
| `s.headers` | Ordered, case-insensitive [headers](#headers) |
| `s.cookies` | The [cookie jar](#cookies) |
| `s.settings` | Current options as a dict |
| `s.configure(**options)` | Change several options at once |
| `s.reset_connection()` | Drop pooled connections: the next request does a fresh TLS handshake |
| `s.transport_count()` | Cached Go clients (at most `Session.MAX_TRANSPORTS` = 8) |
| `s.close()`, `s.closed` | Close the session |

---

## Requests

```python
s.get(url, params={"q": "shoes"})
s.post(url, json={"a": 1})
s.post(url, data={"user": "me", "password": "..."})       # form
s.put(url, data=b"\x00raw bytes")
s.patch(url, json={"op": "replace"})
s.delete(url)
s.head(url)
s.options(url)
s.request("PROPFIND", url)
```

Every method spells out its parameters, so your IDE shows them and a typo is a `TypeError` immediately.
`get`, `head`, `options` and `delete` take no body; for a body with another method use `s.request("GET", url, json=...)`.

| Parameter | |
|---|---|
| `params` | Query string (dict or list of pairs) |
| `data` | Form dict / pairs, `str`, `bytes` or a file object |
| `json` | Serialized compactly; sends `content-type: application/json` and `accept: application/json` (the profile's page `accept` is swapped, an `accept` you set yourself is kept) |
| `files` | Multipart upload, see below |
| `headers` | Merged into the session headers in your order; `None` removes one |
| `cookies` | This request only; override jar cookies with the same name |
| `timeout` | Seconds; `None` = none; default = session timeout |
| `allow_redirects`, `max_redirects` | Override the session's redirect settings |
| `proxy` | Proxy for this request (same format); `None` = direct |
| `retry` | Extra attempts for this request; default = session `retry` |
| `http_version` | HTTP version for this request only |
| `header_order` | Header order for this request |
| `host_override` | `Host` header to send instead of the URL host |

**Multipart, byte for byte like Chrome.** Boundary `----WebKitFormBoundary` + 16 characters, CRLF, no
`Content-Type` on plain fields, `data` fields first in their order — exactly what signed uploads such as
S3 presigned POSTs expect.

```python
s.post(url, data={"key": "uploads/42", "policy": policy},
       files={"file": ("report.pdf", pdf_bytes, "application/pdf")})

files = [("meta", (None, '{"v": 1}', "application/json")),   # None filename = plain field
         ("photo", ("cat.jpg", open("cat.jpg", "rb")))]       # a list keeps the exact order
```

Redirects are followed by default, see [Redirects](#redirects).

---

## Redirects

| On a redirect | What happens |
|---|---|
| Method and body | 301 / 302 after a POST and every 303 become a GET without a body; 307 / 308 repeat method and body |
| `Set-Cookie` | Stored from every hop and used on the next one |
| `cookies=` / a `Cookie` header | Stay within the site (`example.com`, `www.example.com`); never sent to another site or from https to http |
| `Authorization` | Dropped when the host changes |
| `Referer` | None by default, like Chrome. A `referer` you set yourself is kept on every hop |
| Client hints | Chrome profiles move the `sec-ch-*` block behind `sec-fetch-dest`, as Chrome does |

`r.history` lists the redirect responses, `r.url` is the final address.

```python
r = s.get("https://example.com", allow_redirects=False)     # see the 3xx itself
s = yuke.Session(max_redirects=5)                            # more raise TooManyRedirects
s = yuke.Session(redirect_referer=True)                      # send the previous address as Referer
```

---

## Response

| Member | |
|---|---|
| `r.status_code`, `r.ok`, `r.reason` | Status; `ok` is `True` below 400 |
| `r.headers` | Case-insensitive headers; `r.headers_list` keeps every raw pair |
| `r.text`, `r.content`, `r.json()` | Body (gzip, deflate, br and zstd already decoded) |
| `r.encoding` | Charset from `Content-Type`; assignable |
| `r.cookies` | Cookies set by this response only; `r.set_cookies` has the raw lines |
| `r.history` | Redirect responses that led here |
| `r.url`, `r.method`, `r.elapsed` | Final URL, method, `timedelta` |
| `r.http_version` | Protocol actually used: `"1.1"`, `"2"` or `"3"` (`r.used_protocol` = raw string) |
| `r.is_redirect` | 3xx with a `Location` |
| `r.raise_for_status()` | Raises `HTTPError` for 4xx / 5xx |

---

## Profiles

A profile is a complete browser identity: TLS ClientHello, HTTP/2 settings and priorities, pseudo header
order, HTTP/3 settings (where available) **and the browser's default headers**.

```python
yuke.Session(Profile="Chrome")          # newest Chrome in this build
yuke.Session(Profile="Chrome144")       # a fixed version
yuke.Session(Profile="SafariIos")       # newest Safari on iPhone
yuke.Session()                          # the default: newest Chrome

s.Profile = "Firefox"                   # switch later; cookies stay, profile headers follow
```

Lower-case spellings work the same: `yuke.session(profile="chrome")`, `s.profile = "Firefox"`,
`yuke.get(url, profile="Firefox")`, `yuke.asyncsession(...)`.

`Profile=` takes any name from the table below; your IDE completes it inside the quotes. Lower-case
names work too (`Profile="chrome_154"`), and every name also exists as a constant if you prefer
(`yuke.Profile.Chrome == "chrome_159"`).

| Always the newest | Fixed versions |
|---|---|
| `"Chrome"`, `"ChromePsk"` | `"Chrome103"` … `"Chrome159"`, `"Chrome159Psk"`, `"Chrome116PskPq"` |
| `"Firefox"` | `"Firefox102"` … `"Firefox148"`, `"Firefox147Psk"` |
| `"Safari"`, `"SafariIos"`, `"SafariIpad"` | `"Safari15_6_1"`, `"Safari27_2"`, `"SafariIos15_5"` … `"SafariIos26_0"`, `"SafariIpad15_6"` |
| `"Brave"`, `"Opera"`, `"OkHttp"` | `"Brave146"`, `"Opera89"` … `"Opera91"`, `"OkHttp4Android7"` … `"OkHttp4Android13"` |
| `"Default"` | apps: `"ZalandoIosMobile"`, `"NikeAndroidMobile"`, `"MmsIos"`, `"MeshAndroid"`, `"ConfirmedIos"`, `"Cloudscraper"`, … |

`Psk` profiles resume TLS sessions with a pre-shared key, like a returning browser. Pin a fixed version when
your fingerprint must not change between yuke releases.

```python
yuke.find("chrome_15")     # ['chrome_150', 'chrome_150_PSK', 'chrome_152', 'chrome_152_PSK', 'chrome_154', 'chrome_154_PSK', 'chrome_158', 'chrome_158_PSK', 'chrome_159', 'chrome_159_PSK']
yuke.ALL_IDENTIFIERS       # all 90 names
yuke.default_headers("chrome_154")              # the profile's headers, in order
yuke.profile_pseudo_header_order("firefox_148") # [':method', ':path', ':authority', ':scheme']
```

A typo never silently falls back to another browser:

```text
SessionConfigurationError: unknown Profile 'Chrom154'; did you mean: 'chrome_154', 'chrome_159', 'chrome_158'?;
  newest built-in profiles: Profile="Chrome" ('chrome_159', default), ...
```

<details>
<summary><b>What the default headers look like</b></summary>

```text
sec-ch-ua: "Google Chrome";v="159", "Not/A)Brand";v="8", "Chromium";v="159"
sec-ch-ua-mobile: ?0
sec-ch-ua-platform: "Windows"
upgrade-insecure-requests: 1
user-agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36
accept: text/html,application/xhtml+xml,application/xml;q=0.9,image/jxl,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7
sec-fetch-site: none
sec-fetch-mode: navigate
sec-fetch-user: ?1
sec-fetch-dest: document
accept-encoding: gzip, deflate, br, zstd
accept-language: en-US,en;q=0.9
priority: u=0, i
```

`sec-ch-ua` is generated with Chromium's own brand algorithm, so it matches the real browser of each version.
Firefox profiles send Firefox's headers (with `te: trailers`), Safari profiles the macOS, iPhone or iPad set.
Turn them off with `use_profile_headers=False`.

</details>

---

## Headers

Header order is part of the fingerprint. Three rules decide it:

1. **The profile defines the layout** — a new session starts with the browser's headers in the browser's order.
2. **Your order wins** — headers you pass keep the browser's *positions*, but those positions are filled
   in *your* order. New headers go to the end, `None` removes a header.
3. **`header_order` beats everything** — listed headers first, the rest after.

```python
s.headers.update({"accept-language": "de-DE", "user-agent": "MyAgent/1.0"})
# ..., accept-language, accept, ..., user-agent, priority   ← swapped, as you passed them

s.get(url, headers={"referer": "https://example.com/"})     # this request only
s.get(url, headers={"sec-fetch-user": None})             # drop a header
s.get(url, header_order=["user-agent", "accept"])        # explicit order
```

`Host`, `Connection`, `Content-Length`, `Content-Type`, `Cookie` and `Referer` go where the profile's browser puts them
(Chrome and Firefox differ). Over HTTP/1.1 names are spelled like in the browser (`User-Agent`, but `sec-ch-ua`); a name
you write with capitals keeps your spelling. `priority` (Chrome) and `te` (Firefox) are sent over HTTP/2 and HTTP/3 only.

---

## HTTP versions

```python
s = yuke.Session(http_version="auto")      # default for the session
r = s.get(url, http_version="1.1")         # this request only
r.http_version                             # what was really used
s.http_version = 3                         # also 1/"h1", 2/"h2", "h3", "quic", None/"auto"
```

| Value | Behaviour | Fingerprint |
|---|---|---|
| `"auto"` | ALPN as in the profile: HTTP/2, fallback HTTP/1.1 | identical to the browser |
| `"1.1"` | ALPN forced to `http/1.1` | JA4 `…h2_…` → `…h1_…` |
| `"2"` | `h3` removed from ALPN / ALPS | unchanged for most profiles; `chrome_133*` changes (warning) |
| `"3"` | Chrome-style racing: QUIC first, HTTP/2 after 300 ms, winner cached per host | TLS as in the profile |

HTTP/3 needs a `socks5://` proxy (an HTTP proxy would leak your IP over UDP — rejected up front). The QUIC
ClientHello, transport parameters and HTTP/3 settings are the browser's for Chrome and Brave 144+, `firefox_147*` and
`firefox_148`; other profiles warn.

Each transport configuration (version, proxy, profile, TLS options) gets its own pooled client, up to 8 per
session, so parallel requests with different settings never share a connection.

---

## Client hints

`User-Agent` no longer tells much about Chrome: every Windows PC sends `Chrome/159.0.0.0` and `Windows NT 10.0`. The
details moved to separate request headers, the *client hints*. Chrome always sends three of them; the rest only goes to
sites that ask. yuke's Chrome profiles do the same, automatically.

```text
1.  you  -> site    sec-ch-ua, sec-ch-ua-mobile, sec-ch-ua-platform
2.  site -> you     Accept-CH: Sec-CH-UA-Arch, Sec-CH-UA-Full-Version-List, DPR
3.  you  -> site    dpr, sec-ch-ua, sec-ch-ua-mobile, sec-ch-ua-arch, sec-ch-ua-platform, sec-ch-ua-full-version-list
```

```python
with yuke.Session() as s:                 # Chrome 159
    s.get("https://www.google.com/")      # the answer asks for more hints
    s.get("https://www.google.com/")      # this request carries them
```

**Rules**, all taken from a live Chrome 159 over HTTP/1.1 and HTTP/2:

- A session remembers `Accept-CH` per origin (scheme, host **and** port). Other sites and subdomains do not get the hints.
- A new `Accept-CH` replaces the list, an empty one clears it, an answer without the header changes nothing.
- An `Accept-CH` on a redirect answer counts too.
- It is honoured over `https` and on `localhost` / `127.0.0.1` only.
- `Critical-CH` names hints the site needs right away. If one was not sent and is also listed in `Accept-CH`, the request is
  repeated once with the hints. This applies to `GET` and `HEAD`; you only see the second answer.
- Hints have a fixed place among the headers, which changes after a redirect and in a `Critical-CH` repeat. yuke follows it.

The memory lives as long as the `Session`. One-off calls such as `yuke.get()` start without it.

<details open>
<summary><b>All hints and their values</b></summary>

| Hint | Default value | Meaning |
|---|---|---|
| `sec-ch-ua-full-version-list`, `sec-ch-ua-full-version` | `159.0.8154.113` for Chrome 159 | Full browser version: the last stable build of the profile's version |
| `sec-ch-ua-platform-version` | `"19.0.0"`, `"15.0.0"` before Chrome 142 | Windows release; 13 and above is Windows 11 |
| `sec-ch-ua-arch`, `sec-ch-ua-bitness`, `sec-ch-ua-wow64` | `"x86"`, `"64"`, `?0` | 64-bit Intel / AMD processor |
| `sec-ch-ua-model`, `sec-ch-ua-form-factors` | `""`, `"Desktop"` | Device model (phones only) and kind of device |
| `dpr`, `sec-ch-dpr` | `1` | Screen scaling, 1.25 = 125 % |
| `viewport-width`, `sec-ch-viewport-width`, `sec-ch-viewport-height` | `1920`, `1920`, `945` | Size of the page area |
| `device-memory`, `sec-ch-device-memory` | `8` | Memory in GB |
| `rtt`, `downlink`, `ect` | `50`, `10`, `4g` | Latency in ms, bandwidth in Mbit/s, kind of network |
| `sec-ch-prefers-color-scheme` | `light` | `light` or `dark` |
| `sec-ch-prefers-reduced-motion`, `sec-ch-prefers-reduced-transparency` | `no-preference` | Accessibility settings |

The values describe one ordinary Windows 11 PC and stay the same for the whole session. Older profiles leave out hints
their Chrome did not know yet.

</details>

**Your own values.** Pass a mapping; `None` leaves a hint out. Text values need their inner quotes, as on the wire:

```python
s = yuke.Session(client_hints={
    "dpr": "1.25",
    "viewport-width": "1536",
    "sec-ch-ua-platform-version": '"15.0.0"',
    "rtt": None,                               # never send it
})

s.client_hints = False                         # ignore Accept-CH from now on
s.configure(client_hints=True)                 # back to the defaults
```

A hint you put into `headers` is always sent, whether the site asks or not, and keeps your value.

**Keep the story consistent.** The version hints follow the `sec-ch-ua` that is really sent. If you change
`sec-ch-ua-platform`, the Windows-only hints are left out until you supply matching ones.

**Not covered:** Brave, Opera and `ja3_string` clients ignore `Accept-CH`. So do Firefox and Safari, but there the real
browsers do too.

---

## TLS extension order

Chrome 110 and later send their TLS extensions in a new order on every connection, so its JA3 changes each time while JA4
stays the same. Firefox and Safari always use one order. A Firefox with a changing JA3 is easy to spot, and so is a
Chrome with a constant one.

| `random_tls_extension_order` | Chrome 110+ | Firefox, Safari | Older Chrome, OkHttp, apps |
|---|---|---|---|
| `"auto"` (default) | shuffled | browser's order | shuffled |
| `None` | shuffled | browser's order | profile's order |
| `True` | shuffled | shuffled | shuffled |
| `False` | profile's order | profile's order | profile's order |

`None` is the closest to the real client for every profile. The default follows the profile when you change `s.Profile`;
a value you set yourself does not.

---

## Custom fingerprints

Build a client from a JA3 string instead of a profile. Everything JA3 cannot express is filled with
**Chrome 159** values, and GREASE is restored automatically for Chromium JA3 strings printed without it — a
bare Chrome JA3 produces the same JA4 and peetprint as the profile.

```python
s = yuke.Session(ja3_string="771,4865-4866-4867-49195-...,0-23-65281-10-11-35-16-5-13-18-51-45-43-27-17613-65037,4588-29-23-24,0")
```

<details>
<summary><b>All fingerprint options and their Chrome defaults</b></summary>

| Option | Default |
|---|---|
| `supported_signature_algorithms` | GREASE, MLDSA44, MLDSA65, MLDSA87, ECDSAWithP256AndSHA256, PSSWithSHA256, PKCS1WithSHA256, ECDSAWithP384AndSHA384, PSSWithSHA384, PKCS1WithSHA384, PSSWithSHA512, PKCS1WithSHA512 |
| `supported_versions` | GREASE, 1.3, 1.2 |
| `key_share_curves` | GREASE, X25519MLKEM768, X25519 |
| `alpn_protocols` / `alps_protocols` | h2, http/1.1 / h2 |
| `cert_compression_algos` | brotli |
| `ech_candidate_cipher_suites` / `ech_candidate_payloads` | (HKDF_SHA256, AEAD_AES_128_GCM) / 128, 160, 192, 224 |
| `trust_anchors_payload` | Chrome's trust anchors (extension 51764) |
| `supported_delegated_credentials_algorithms`, `record_size_limit` | Firefox values when extensions 34 / 28 are present |
| `h2_settings`, `h2_settings_order`, `connection_flow` | HEADER_TABLE_SIZE 65536, ENABLE_PUSH 0, INITIAL_WINDOW_SIZE 6291456, MAX_HEADER_LIST_SIZE 262144; 15663105 |
| `pseudo_header_order`, `priority_frames`, `header_priority` | Chrome's |
| `fill_custom_with_chrome_defaults` | `True`; `False` = no defaults, no GREASE restoration |

```python
yuke.Session(
    ja3_string="771,4865-...,0-23-...,4588-29-23-24,0",
    key_share_curves=["GREASE", "X25519MLKEM768", "X25519"],
    alpn_protocols=["h2", "http/1.1"],
    h2_settings={"HEADER_TABLE_SIZE": 65536, "INITIAL_WINDOW_SIZE": 6291456},
    pseudo_header_order="m,a,s,p",
    priority_frames=[{"streamID": 3, "priorityParam": {"weight": 201, "streamDep": 0, "exclusive": False}}],
)
```

`Profile` and `ja3_string` are mutually exclusive; TLS options without `ja3_string` raise
`SessionConfigurationError`.

</details>

---

## Cookies

`s.cookies` is a real browser jar: one cookie per **(name, domain, path)** — `example.com` and `.example.com` are
the same — one cookie per name on the wire (the most specific), never sent to other hosts, and a server's
`Max-Age=0` really deletes it.

```python
s = yuke.Session(cookies=json.load(open("account.json")))   # browser export (EditThisCookie, Cookie-Editor)

s.cookies.load("a=1; b=2", domain=".example.com")           # Cookie header string, JSON, file, dict
s.cookies.update({"datadome": value})                       # no domain: overwrites the existing one
s.cookies.set("x", "1", domain=".example.com", secure=True, http_only=True, same_site="Lax")
s.cookies["sid"] = "abc"

s.cookies.get("datadome")                 # most specific value
s.cookies.to_dict(domain="example.com")      # {name: value} that apply to example.com
s.cookies.to_dict(url="https://www.example.com/cart")   # exactly what that request sends
s.cookies.get_cookie("datadome")          # http.cookiejar.Cookie
s.cookies.export("account.json")          # save in browser-export format (returns the list too)
s.cookies.export(url="https://www.example.com/")   # only cookies sent to that URL

s.cookies.remove("datadome", domain=".example.com")
s.cookies.clear_domain("example.com")        # domain and subdomains
s.cookies.clear()
```

`export()` writes exactly what EditThisCookie / Cookie-Editor produce, so the file goes straight back into a
browser or into `Session(cookies=...)`:

```json
[
    {
        "domain": ".example.com",
        "expirationDate": 1828536434.532912,
        "hostOnly": false,
        "httpOnly": false,
        "name": "datadome",
        "path": "/",
        "sameSite": "lax",
        "secure": true,
        "session": false,
        "storeId": null,
        "value": "..."
    }
]
```

`expirationDate` is a Unix time in seconds with microsecond precision, exactly as Chrome stores it. Values
loaded from a browser export come back unchanged. A cookie set by a server with `Max-Age` gets its own
"now + Max-Age", taken when that cookie is stored — so several cookies from one response differ in the
last digits, like in a browser export. (Before 0.4.0 every cookie of one response shared one timestamp and
was written with nanosecond digits.)

Cookies survive profile, proxy and HTTP version changes. `s.get(url, cookies={...})` overrides jar cookies for one request;
on redirects they stay within the same site (`example.com`, `www.example.com`) and never go to another one.

---

## Changing settings

Every option is an attribute. Change it between requests; cookies stay, the next request uses a client with the new settings.

```python
s.Profile = "Firefox"                         # profile headers switch too, your own headers stay
s.profile = "Firefox"                         # the same
s.http_version = "1.1"
s.proxy = "http://other:8080"
s.timeout = 10
s.configure(verify=False, disable_session_tickets=True)
s.reset_connection()                          # fresh TLS handshake on the next request
```

Contradictions are rejected **before** any network I/O with `SessionConfigurationError`: profile + JA3,
HTTP/3 with an HTTP proxy, IPv4 and IPv6 both disabled, pinning with `verify=False`, a pseudo header order
that differs from the profile, unknown profiles (with suggestions).

---

## Async

`AsyncSession` (or `yuke.asyncsession`) has the same options, attributes and cookie jar; request methods are coroutines. Requests
really run in parallel — the GIL is released while Go works.

```python
import asyncio, yuke

async def main(urls):
    async with yuke.AsyncSession(Profile="Chrome") as s:
        rs = await asyncio.gather(*(s.get(u) for u in urls))
        r = await s.post(url, json={"a": 1}, http_version="1.1")   # per-request settings

    async with yuke.asyncsession(profile="Firefox") as s:           # identical spelling
        r = await s.get(urls[0])

yuke.AsyncSession.configure_executor(128)    # shared thread pool size (default 64)
```

In concurrent code pass `proxy=` / `http_version=` per request: session attributes are shared by all coroutines.
`s.sync` is the underlying `Session`.

---

## Retries

`retry=N` repeats a request up to N more times when it fails with `Timeout`, `ConnectionError`,
`ProxyError` or `TLSError`. HTTP status codes are never retried — a 503 is a response, check it yourself.
Configuration errors and invalid URLs fail at once.

```python
s = yuke.Session(retry=3)          # 1 attempt + up to 3 retries
s.get(url, retry=0)                # no retries for this request
s.retry = 1                        # change later
```

---

## Errors

All exceptions derive from `yuke.YukeError`.

| Exception | Raised when |
|---|---|
| `SessionConfigurationError` | Invalid or contradictory options — before any network I/O |
| `InvalidURL` | The URL cannot be parsed |
| `Timeout` | The request exceeded `timeout` (also a `TimeoutError`) |
| `ConnectionError` | DNS failure, refused or reset connection |
| `ProxyError` | The proxy failed |
| `TLSError` | Handshake, certificate or pinning failure |
| `TooManyRedirects` | More than `max_redirects` redirects |
| `HTTPError` | `raise_for_status()` on 4xx / 5xx (`e.response` attached) |
| `LibraryNotFound` | The native library is missing |

---

## Utilities

| | |
|---|---|
| `yuke.get / post / put / patch / delete / head / options / request` | One-off request with a fresh session (`Profile=` / `profile=` choose its profile; it does not use a `Session` you created) |
| `yuke.session`, `yuke.asyncsession` | Same as `yuke.Session`, `yuke.AsyncSession` |
| `yuke.default_headers(name)` | A profile's default headers, in order |
| `yuke.find(text)` / `yuke.ALL_IDENTIFIERS` | Search / list profiles |
| `yuke.available_profiles()` | Profiles compiled into the loaded library |
| `yuke.profile_pseudo_header_order(name)` | A profile's HTTP/2 pseudo header order |
| `yuke.encode_multipart(fields, files)` | Chrome-exact multipart body and `Content-Type` |
| `yuke.chrome_boundary()` | A `----WebKitFormBoundary…` boundary |
| `yuke.normalize_http_version(v)` | `3` → `"3"`, `"h1"` → `"1.1"`, … |
| `yuke.Headers`, `yuke.CaseInsensitiveDict` | The header containers |
| `yuke.native_version()`, `yuke.library_path()` | Loaded native library |

---

## Building from source

<details>
<summary><b>Build, test and release</b></summary>

Requires **Go 1.24+** and a **C compiler** for cgo (Windows: MinGW-w64 gcc, Linux: gcc, macOS: Xcode CLT).

```bash
python tools/build.py lib              # yuke/bin/yuke-<os>-<arch>.(dll|so|dylib)
python tools/build.py lib --update     # re-fetch the Go dependencies
python tools/GenProfiles.py            # regenerate yuke/profiles.py from the built library
python tools/build.py wheel            # dist/yuke-<version>-py3-none-<platform>.whl
pip install -e ".[test]"

cd go && go test ./...                 # Go engine: cookie jar, header order, JA3 / GREASE
pytest                                 # tests/TestUnit.py offline; TestHttpbin.py and TestFingerprint.py need network
```

`python tools/build.py lib --stdlib` builds a test library on Go's standard library (same engine, no
fingerprinting) for running the suite without the full build. `YUKE_HTTPBIN` points the tests at your own httpbin;
`YUKE_LIBRARY` overrides which native library is loaded. On Windows, `tools\Setup.bat` does all of the above.

**Releasing.** Bump `version` in `pyproject.toml` and `__version__` in `yuke/__init__.py`, update
`CHANGELOG.md` and push to `main`. When no tag `vX.Y.Z` exists yet for that version, the workflow builds
wheels for all platforms, publishes them to PyPI via Trusted Publishing and creates the tag and the GitHub
release with the wheels attached.

</details>

---

<div align="center">

MIT — see [LICENSE](https://github.com/randomtempusername123/yuke/blob/main/LICENSE) · [third-party notices](https://github.com/randomtempusername123/yuke/blob/main/licenses/ThirdPartyNotices.txt) ·
[Changelog](https://github.com/randomtempusername123/yuke/blob/main/CHANGELOG.md)

</div>
