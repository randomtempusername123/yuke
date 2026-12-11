# Changelog

## 0.3.2

- `Session(Profile="Chrome")`: pick a profile by name — `"Chrome"`, `"Firefox148"`, `"SafariIos26_0"`, any
  `yuke.Profile` attribute or tls-client name — with IDE completion inside the quotes (`yuke.ProfileNames`).
  `s.Profile` reads or switches the profile. `client_identifier` keeps working; passing both with different
  values raises `SessionConfigurationError`.
- `session.cookies.export()` writes exactly the EditThisCookie / Cookie-Editor format: keys `domain`,
  `expirationDate` (omitted for session cookies), `hostOnly`, `httpOnly`, `name`, `path`, `sameSite`
  (`"lax"`, `"strict"`, `"no_restriction"` or `null`), `secure`, `session`, `storeId` (`null`), `value`, in
  that order, 4-space JSON. The file loads back with `Session(cookies=...)` or into the browser extension.
- `export(url=...)` exports only the cookies that would be sent to that URL.
- `sameSite` values `none` / `None` are normalized to `no_restriction` on import.
- Example `examples/TryCookies.py`: loads a browser export, shows what is sent where, makes a request and
  exports the jar back.
- Documentation is now a single README with the full reference; the `docs/` folder is gone.

## 0.3.1

- First release on PyPI: `pip install yuke`. Wheels for Windows x64, Linux x64 / ARM64 (manylinux 2.28) and
  macOS Intel / Apple Silicon, built and published by GitHub Actions. MIT license; tls-client's BSD 3-Clause
  notice ships in every wheel.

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
- Renamed to the tls-client names: `ja3_string`, `supported_signature_algorithms`, `alpn_protocols`,
  `alps_protocols`, … New: `priority_frames`, `header_priority`, `fill_custom_with_chrome_defaults`.
- Chrome 154 defaults (MLDSA signature algorithms, trust anchors from tls-client's `trust_anchors` package).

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
