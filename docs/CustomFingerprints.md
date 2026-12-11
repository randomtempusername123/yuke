# Custom fingerprints

Pass a JA3 string instead of a profile:

```python
s = Session(
    ja3_string="771,4865-4866-4867-49195-49199-49196-49200-52393-52392-49171-49172-156-157-47-53,"
               "0-23-65281-10-11-35-16-5-13-18-51-45-43-27-17613-65037-51764,4588-29-23-24,0",
)
```

`client_identifier` and `ja3_string` are mutually exclusive.

## What JA3 cannot express

A JA3 string lists cipher suites, extensions, curves and point formats, but not what is inside the
extensions. Unless you set them, yuke fills these fields with **Chrome 154** values, and only where the
extension appears in your JA3:

| Option | Chrome 154 default |
|---|---|
| `supported_signature_algorithms` | GREASE, MLDSA44, MLDSA65, MLDSA87, ECDSAWithP256AndSHA256, PSSWithSHA256, PKCS1WithSHA256, ECDSAWithP384AndSHA384, PSSWithSHA384, PKCS1WithSHA384, PSSWithSHA512, PKCS1WithSHA512 |
| `supported_versions` | GREASE, 1.3, 1.2 |
| `key_share_curves` | GREASE, X25519MLKEM768, X25519 |
| `alpn_protocols` | h2, http/1.1 |
| `alps_protocols` | h2 |
| `cert_compression_algos` | brotli |
| `ech_candidate_cipher_suites` / `ech_candidate_payloads` | (HKDF_SHA256, AEAD_AES_128_GCM) / 128, 160, 192, 224 |
| `trust_anchors_payload` (extension 51764) | Chrome's trust anchors |
| `h2_settings`, `h2_settings_order`, `connection_flow` | HEADER_TABLE_SIZE 65536, ENABLE_PUSH 0, INITIAL_WINDOW_SIZE 6291456, MAX_HEADER_LIST_SIZE 262144; flow 15663105 |
| `pseudo_header_order`, `priority_frames`, `header_priority` | Chrome's |

Firefox-only extensions also get sensible values: delegated credentials (34) and record size limit (28).

## GREASE

Fingerprinting sites usually print JA3 **without** GREASE. When a Chromium JA3 (one with ALPS
17513/17613 or trust anchors 51764) has no GREASE, yuke puts it back where Chrome sends it: first
cipher, first curve, and first and last extension. A bare Chrome JA3 therefore produces the same JA4 and
peetprint as the matching profile. JA3 strings that already contain GREASE, and non-Chromium JA3
strings, are left alone; GREASE values are normalized to the placeholder.

## Full control

```python
s = Session(
    ja3_string="771,4865-...,51764-27-65037-...,4588-29-23-24,0",
    supported_signature_algorithms=["ECDSAWithP256AndSHA256", "PSSWithSHA256", "PKCS1WithSHA256"],
    key_share_curves=["GREASE", "X25519MLKEM768", "X25519"],
    supported_versions=["GREASE", "1.3", "1.2"],
    alpn_protocols=["h2", "http/1.1"],
    alps_protocols=["h2"],
    cert_compression_algos=["brotli"],
    trust_anchors_payload="00b8...",            # hex of the extension 51764 data
    h2_settings={"HEADER_TABLE_SIZE": 65536, "ENABLE_PUSH": 0, "INITIAL_WINDOW_SIZE": 6291456,
                 "MAX_HEADER_LIST_SIZE": 262144},
    h2_settings_order=["HEADER_TABLE_SIZE", "ENABLE_PUSH", "INITIAL_WINDOW_SIZE", "MAX_HEADER_LIST_SIZE"],
    connection_flow=15663105,
    pseudo_header_order=[":method", ":authority", ":scheme", ":path"],
    priority_frames=[{"streamID": 3, "priorityParam": {"weight": 201, "streamDep": 0, "exclusive": False}}],
    header_priority={"weight": 256, "streamDep": 0, "exclusive": True},
    fill_custom_with_chrome_defaults=False,     # no defaults, no GREASE restoration
)
```

Names accepted by the list options:

- **Signature algorithms**: `PKCS1WithSHA256/384/512`, `PSSWithSHA256/384/512`,
  `ECDSAWithP256AndSHA256`, `ECDSAWithP384AndSHA384`, `ECDSAWithP521AndSHA512`, `PKCS1WithSHA1`,
  `ECDSAWithSHA1`, `Ed25519`, `SHA224_RSA`, `SHA224_ECDSA`, `MLDSA44/65/87`, `GREASE`, or a hex code.
- **Curves**: `GREASE`, `P256`, `P384`, `P521`, `X25519`, `X25519MLKEM768`, `X25519Kyber768`, …
- **Versions**: `GREASE`, `1.3`, `1.2`, `1.1`, `1.0`.
- **Certificate compression**: `zlib`, `brotli`, `zstd`.
- **HTTP/2 settings**: `HEADER_TABLE_SIZE`, `ENABLE_PUSH`, `MAX_CONCURRENT_STREAMS`,
  `INITIAL_WINDOW_SIZE`, `MAX_FRAME_SIZE`, `MAX_HEADER_LIST_SIZE`.

Custom options without `ja3_string` raise `SessionConfigurationError`.
