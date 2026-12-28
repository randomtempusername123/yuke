# Changelog

## 0.4.5

Profile headers checked against real browser captures (curl-impersonate signatures):

- Safari: header set and order per generation. Up to 16.3 there is no Fetch Metadata (`user-agent`,
  `accept`, `accept-language`, `accept-encoding`); 16.4-17 and 18+ use their own captured orders; 26+
  advertises `zstd`. Safari on iPad sends the desktop (Mac) user agent, as iPadOS Safari does by default.
- Chrome 107 and older: `accept` ends with `signed-exchange;v=b3;q=0.9`; Chrome 103-104 (and the generator
  for 102 and older) use the `sec-ch-ua` brands those versions really sent. Chrome 155+ adds `image/jxl`.

## 0.4.4

- The lower-case async alias is `yuke.asyncsession` (= `yuke.AsyncSession`), matching `yuke.session`;
  `yuke.async_session` from 0.4.3 is removed.

## 0.4.3

- Lower-case spellings: `yuke.session` (= `yuke.Session`), `yuke.async_session` (= `yuke.AsyncSession`) and
  `profile=` next to `Profile=` everywhere it is accepted (`Session`, `AsyncSession`, `configure`, `yuke.get`
  and the other one-off helpers), plus the `s.profile` attribute. Passing both with different profiles raises
  `SessionConfigurationError`.

## 0.4.2

- `json=` sends `accept: application/json` next to `content-type: application/json`. The profile's page
  `accept` (`text/html,...`) is swapped in its place; an `accept` you set for the request or changed on the
  session is kept. Other bodies (`data=`, `files=`) and requests without a body keep the profile headers.

## 0.4.1

- Redirects now send `Referer` like a browser (`redirect_referer=True`, on by default): the full previous
  URL within one origin, only the origin across origins (`strict-origin-when-cross-origin`), nothing from
  https to http. It goes where Chrome puts it, right before `accept-encoding`. A `referer` header you pass
  yourself is kept. Some anti-bot setups block the hop after a redirect without it (for example
  `example.com` → `www.example.com`). `Session(redirect_referer=False)` turns it off.
- Custom clients (`ja3_string`) send the trust anchors extension sorted, as Chrome 154 and later do.

## 0.4.0

Breaking changes:

- `client_identifier` is gone: choose the profile with `Profile=` only (`Session(Profile="Chrome")`,
  `s.Profile = "Firefox148"`). Lower-case names such as `"chrome_154"` are still accepted by `Profile=`.
- `proxies=` is gone. `proxy=` takes one URL and is checked strictly when the session is created:
  `scheme://[user:pass@]host:port` with scheme `http`, `https`, `socks5` or `socks5h`
  (`"socks5://user:pass@host:1080"`). Anything else raises `SessionConfigurationError` before any network I/O.
- The native backend reports itself as `"native"` (was the engine's name).

New:

- `retry=N` (session option and per request): repeat a request up to N more times on `Timeout`,
  `ConnectionError`, `ProxyError` or `TLSError`. HTTP status codes are never retried.

Fixed:

- `cookies.export()` `expirationDate`: every cookie set with `Max-Age` now gets its own timestamp, taken when
  it is stored, instead of one shared timestamp for the whole response; values are written with microsecond
  precision like Chrome (6 decimals, not 7–9). Imported browser values round-trip unchanged.
- PyPI page: Python version classifiers (3.9–3.14), so the "Python" badge resolves.

Other:

- `build.py`, `Setup.bat` and `Setup.ps1` moved to `tools/`; third-party license notices to `licenses/`.
- `examples/TryCookies.py` removed; cookie export stays documented in the README.
- Package summary on PyPI left empty for now.

## 0.3.2

- `Session(Profile="Chrome")`: pick a profile by name — `"Chrome"`, `"Firefox148"`, `"SafariIos26_0"`, any
  `yuke.Profile` attribute or lower-case name — with IDE completion inside the quotes (`yuke.ProfileNames`).
  `s.Profile` reads or switches the profile. `client_identifier` keeps working; passing both with different
  values raises `SessionConfigurationError`.
- `session.cookies.export()` writes exactly the EditThisCookie / Cookie-Editor format: keys `domain`,
  `expirationDate` (omitted for session cookies), `hostOnly`, `httpOnly`, `name`, `path`, `sameSite`
  (`"lax"`, `"strict"`, `"no_restriction"` or `null`), `secure`, `session`, `storeId` (`null`), `value`, in
  that order, 4-space JSON. The file loads back with `Session(cookies=...)` or into the browser extension.
- `export(url=...)` exports only the cookies that would be sent to that URL.
- `sameSite` values `none` / `None` are normalized to `no_restriction` on import.
- Documentation is now a single README with the full reference; the `docs/` folder is gone.

## 0.3.1

- First release on PyPI: `pip install yuke`. Wheels for Windows x64, Linux x64 / ARM64 (manylinux 2.28) and
  macOS Intel / Apple Silicon, built and published by GitHub Actions. MIT license; third-party
  notices ship in every wheel.

- `Profiles` is now `Profile`, with readable names: `Profile.Chrome154`, `Profile.Firefox148`,
  `Profile.SafariIos26_0`, and family names that always point to the newest version:
  `Profile.Chrome`, `Profile.ChromePsk`, `Profile.Firefox`, `Profile.Safari`, `Profile.SafariIos`,
  `Profile.SafariIpad`, `Profile.Brave`, `Profile.Opera`, `Profile.OkHttp`, `Profile.Default`.
- Removed `CHROME_LATEST`, `CHROME_LATEST_PSK`, `FIREFOX_LATEST`, `DEFAULT_PROFILE` and `Profiles.LATEST_*`.

## 0.3.0

### Profiles and headers
- Every profile now starts the session with its browser's default navigation headers, in browser order
  (`yuke.default_headers(name)`; disable with `use_profile_headers=False`). Chromium `sec-ch-ua` brands
  use Chromium's GREASE-brand algorithm.
- The HTTP/2 pseudo header order of every profile is sent explicitly and shown in `s.pseudo_header_order`.
- `client_identifier` replaces `profile`; default `chrome_154`. New: `ClientIdentifiers`, `ALL_IDENTIFIERS`,
  `find()`, `PROFILES_WITH_H3_ALPN`, `PROFILES_WITH_HTTP3_SETTINGS`. Typos show the closest names.
- Headers you pass are sent in your order (`s.headers.update(...)` and per request); `yuke.Headers`.

### Transport
- `http_version` accepts `1`/`"h1"`, `2`/`"h2"`, `3`/`"h3"`/`"quic"`, `None`/`"auto"`. `"1.1"` forces ALPN
  `http/1.1`; `"2"` strips `h3` from ALPN/ALPS (with a warning for `chrome_133*`); `"3"` warns for profiles
  without browser HTTP/3 settings.
- Low-level `force_http1`, `disable_http3`, `with_protocol_racing` are back as views of `http_version`.
- New options: `local_address`, `server_name_overwrite` (was `server_name`), `certificate_pinning`
  (was `certificate_pins`). `random_tls_extension_order` now defaults to `True`.
- `s.reset_connection()`, `Session.MAX_TRANSPORTS`.

### Custom fingerprints
- Renamed to the engine's option names: `ja3_string`, `supported_signature_algorithms`, `alpn_protocols`,
  `alps_protocols`, … New: `priority_frames`, `header_priority`, `fill_custom_with_chrome_defaults`.
- Chrome 154 defaults (MLDSA signature algorithms, Chrome's trust anchors).

### Cookies
- `CookieJar` API: `load` (export, file, JSON, mapping or `"a=1; b=2"`), `update` without a domain overwrites
  by name, `set(..., same_site=)`, `get`, `[]`, `get_cookie` (`http.cookiejar.Cookie`), `remove`,
  `clear_domain`, `export`, `to_dict(domain=|url=)`. `Session(cookies=...)`.
- Domainless cookies are replaced by a server `Set-Cookie` with the same name.

### Other
- Multipart is byte-exact Chrome (`----WebKitFormBoundary` + 16 characters); `yuke.chrome_boundary()`.
- `AsyncSession.configure_executor(n)` replaces `set_max_workers`.
- `Response.used_protocol` replaces `Response.proto`.
- Tests run against httpbin and tls.peet.ws; internal code and Go files use PascalCase names.

## 0.2.0

- Own cookie jar and redirect engine in Go, an LRU of clients per transport configuration, custom JA3
  clients, `http_version`, explicit method signatures, validation before any network I/O.

## 0.1.0

- First version: ctypes wrapper, `Session` / `AsyncSession`, profiles, wheels.
