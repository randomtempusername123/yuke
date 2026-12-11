# Profiles

A profile is everything that identifies a browser on the wire:

| Layer | What the profile fixes |
|---|---|
| TLS | cipher suites, extensions, curves, signature algorithms, ALPN, ALPS, key shares, GREASE |
| HTTP/2 | SETTINGS and their order, WINDOW_UPDATE, PRIORITY frames, **pseudo header order** |
| HTTP/3 | SETTINGS, pseudo header order and GREASE frames (selected profiles) |
| HTTP | **default headers** and their order |

## Choosing a profile

```python
from yuke import Session, Profile

Session(Profile.Chrome)                          # the newest Chrome of this build
Session(Profile.Chrome144)                       # a fixed version
Session("chrome_154")                            # a plain name works too
Session()                                        # Profile.Default == Profile.Chrome
```

`Profile` holds every profile name. `Profile.<TAB>` lists them in your IDE.

| Newest of a family | Fixed versions |
|---|---|
| `Profile.Chrome`, `Profile.ChromePsk` | `Profile.Chrome154`, `Profile.Chrome154Psk`, `Profile.Chrome116PskPq`, … |
| `Profile.Firefox` | `Profile.Firefox148`, `Profile.Firefox147Psk`, … |
| `Profile.Safari`, `Profile.SafariIos`, `Profile.SafariIpad` | `Profile.Safari27_2`, `Profile.SafariIos26_0`, `Profile.SafariIpad15_6`, … |
| `Profile.Brave`, `Profile.Opera`, `Profile.OkHttp` | `Profile.Brave146`, `Profile.Opera91`, `Profile.OkHttp4Android13`, … |
| `Profile.Default` | |

The family names move to the newest version whenever you rebuild yuke against a newer tls-client
(`python tools/GenProfiles.py`); pin a fixed version when your fingerprint must not change.

`client_identifier` is typed as `ClientIdentifiers`, a `Literal` of all 86 names, and the package ships
`py.typed`, so VS Code, PyCharm and mypy complete a quoted name and flag typos. A name read from a config
file (a plain `str`) works just as well; for a type checker write `cast(ClientIdentifiers, name)`.

Typos are also caught at runtime, with suggestions:

```text
SessionConfigurationError: unknown client_identifier 'chrome154'; did you mean: 'chrome_154', 'chrome_152', 'chrome_150'?;
  newest built-in profiles: Profile.Chrome ('chrome_154', default), Profile.ChromePsk ('chrome_154_PSK'), Profile.Firefox ('firefox_148');
  all of them: yuke.Profile.<TAB> or yuke.find("chrome")
```

## Finding profiles

```python
yuke.find("chrome_15")    # ['chrome_150', 'chrome_150_PSK', 'chrome_152', 'chrome_152_PSK', 'chrome_154', 'chrome_154_PSK']
yuke.find("safari_ios")   # every iOS profile
yuke.ALL_IDENTIFIERS      # tuple of all 86
yuke.available_profiles() # what the loaded native library actually contains
```

## Families

| Family | Names |
|---|---|
| Chrome | `chrome_103` … `chrome_154`; `_PSK` variants resume sessions with a pre-shared key, `chrome_116_PSK_PQ` adds post-quantum key exchange |
| Brave | `brave_146`, `brave_146_PSK` |
| Firefox | `firefox_102` … `firefox_148` |
| Safari | `safari_15_6_1`, `safari_16_0`, `safari_27_2`, `safari_ios_15_5` … `safari_ios_26_0`, `safari_ipad_15_6` |
| Opera | `opera_89`, `opera_90`, `opera_91` |
| Android | `okhttp4_android_7` … `okhttp4_android_13` |
| Apps | `zalando_*`, `nike_*`, `mms_ios*`, `mesh_*`, `confirmed_*`, `cloudscraper` |

The sets `PROFILES_WITH_H3_ALPN` and `PROFILES_WITH_HTTP3_SETTINGS` are described in
[HTTP versions](HttpVersions.md).

## Default headers

Every profile starts the session with the headers its browser sends when it opens a page, in that
browser's order:

```python
>>> yuke.default_headers("chrome_154")
[('sec-ch-ua', '"Chromium";v="154", "Google Chrome";v="154", "Not A(Brand";v="99"'),
 ('sec-ch-ua-mobile', '?0'),
 ('sec-ch-ua-platform', '"Windows"'),
 ('upgrade-insecure-requests', '1'),
 ('user-agent', 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/154.0.0.0 Safari/537.36'),
 ('accept', 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,...'),
 ('sec-fetch-site', 'none'), ('sec-fetch-mode', 'navigate'), ('sec-fetch-user', '?1'), ('sec-fetch-dest', 'document'),
 ('accept-encoding', 'gzip, deflate, br, zstd'),
 ('accept-language', 'en-US,en;q=0.9'),
 ('priority', 'u=0, i')]
```

- **Chromium** profiles (Chrome, Brave, Opera) generate `sec-ch-ua` with Chromium's own GREASE-brand
  algorithm, so the brand list matches the real browser of that version.
- **Firefox** profiles send `te: trailers` and Firefox's `accept-language` weighting.
- **Safari** profiles use the macOS, iPhone or iPad user agent; iOS 26 keeps Apple's frozen `iPhone OS 18_6`.
- **OkHttp and app** profiles send a minimal native-app header set.

Turn the defaults off with `Session(use_profile_headers=False)`. When you switch profile
(`s.client_identifier = "firefox_148"`), the profile headers are replaced while the headers you set
yourself are kept.

## Pseudo header order

The HTTP/2 pseudo header order is part of every profile and is always sent:

| Family | Order |
|---|---|
| Chrome, Brave, Opera | `:method, :authority, :scheme, :path` (`m,a,s,p`) |
| Firefox | `:method, :path, :authority, :scheme` (`m,p,a,s`) |
| Safari | the profile's own order |

`s.pseudo_header_order` shows the order in use; `yuke.profile_pseudo_header_order(name)` looks it up.
Passing a different order together with a profile raises `SessionConfigurationError`, because it would
break the profile's fingerprint. A custom order needs a [custom fingerprint](CustomFingerprints.md).
