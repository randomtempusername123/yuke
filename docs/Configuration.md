# Configuration

Every option can be passed to `Session(...)` / `AsyncSession(...)`, changed later by assignment
(`s.timeout = 10`) or with `s.configure(**options)`. A change is validated as a whole before it is
applied; the next request opens a connection with the new settings, and cookies are kept.
`s.settings` shows the current, normalized values.

## Fingerprint

| Option | Default | |
|---|---|---|
| `client_identifier` | `Profile.Default` | Built-in profile; see [Profiles](Profiles.md) |
| `ja3_string` | `None` | Custom client; see [Custom fingerprints](CustomFingerprints.md) |
| `fill_custom_with_chrome_defaults` | `True` | Chrome 154 defaults and GREASE for custom clients |
| `pseudo_header_order` | profile | `'m,a,s,p'` or a list; must match the profile unless `ja3_string` is used |
| `random_tls_extension_order` | `True` | Shuffle extensions on every connection, as Chrome does |
| custom TLS options | `None` | `supported_signature_algorithms`, `key_share_curves`, `supported_versions`, `alpn_protocols`, `alps_protocols`, `cert_compression_algos`, `trust_anchors_payload`, `ech_candidate_*`, `record_size_limit`, `h2_settings`, `h2_settings_order`, `connection_flow`, `priority_frames`, `header_priority` |

## Headers and cookies

| Option | Default | |
|---|---|---|
| `headers` | `None` | Merged into the profile headers in your order; see [Headers](Headers.md) |
| `header_order` | `None` | Explicit order |
| `use_profile_headers` | `True` | Start from the profile's browser headers |
| `cookies` | `None` | Initial cookies; see [Cookies](Cookies.md) |

## Transport

| Option | Default | |
|---|---|---|
| `http_version` | `"auto"` | `"auto"`, `"1.1"`, `"2"`, `"3"`; see [HTTP versions](HttpVersions.md) |
| `force_http1` / `disable_http3` / `with_protocol_racing` | `False` | Low-level views of `http_version` |
| `timeout` | `30.0` | Seconds for the whole request; `None` = none |
| `follow_redirects` | `True` | |
| `max_redirects` | `30` | |
| `proxy` / `proxies` | `None` | `http://`, `https://` or `socks5://` |
| `verify` | `True` | Certificate verification |
| `certificate_pinning` | `None` | `{host: [base64 SPKI SHA-256 pins]}`; `*.host` covers subdomains |
| `server_name_overwrite` | `None` | SNI to send instead of the URL host |
| `local_address` | `None` | Local IP (or `IP:port`) to connect from |
| `disable_ipv4` / `disable_ipv6` | `False` | |
| `disable_session_tickets` | `False` | No TLS session resumption |

## Validation

These combinations raise `SessionConfigurationError` before any network I/O:

- `client_identifier` together with `ja3_string`; custom TLS options without `ja3_string`;
- a `pseudo_header_order` that differs from the profile's;
- `http_version="3"` (or `with_protocol_racing`) with a non-SOCKS5 proxy;
- `http_version` mixed with the low-level flags in one call, or two contradicting flags;
- `disable_ipv4` and `disable_ipv6` together; `certificate_pinning` with `verify=False`;
- unknown profiles (with suggestions), malformed JA3, invalid `http_version`, negative timeouts.

## Connections

```python
s.reset_connection()       # drop pooled connections: the next request does a new TLS handshake
s.transport_count()        # cached Go clients (at most Session.MAX_TRANSPORTS == 8)
s.close()                  # or use the session as a context manager
```
