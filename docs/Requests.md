# Requests

`get`, `post`, `put`, `patch`, `delete`, `head`, `options` and `request` all spell out their
parameters, so your IDE shows them as you type and a typo such as `order=` instead of
`header_order=` is a `TypeError` immediately.

```python
r = s.post(
    url,
    data=None,             # form mapping / pairs, str, bytes or a file object
    json=None,             # serialized compactly as application/json
    files=None,            # multipart, see below
    params=None,           # query string
    headers=None,          # merged into the session headers in your order
    cookies=None,          # this request only; override jar cookies by name
    timeout=UNSET,         # seconds, None = no timeout, default = session timeout
    allow_redirects=None,  # default = session follow_redirects
    max_redirects=None,
    proxy=UNSET,           # None = direct, default = session proxy
    http_version=None,     # "auto" | "1.1" | "2" | "3" for this request only
    header_order=None,     # explicit order for this request
    host_override=None,    # Host header instead of the URL host
)
```

## Bodies

```python
s.post(url, json={"a": 1})                # application/json
s.post(url, data={"a": "1", "b": "2"})    # application/x-www-form-urlencoded
s.post(url, data=b"\x00raw")              # sent as is
s.put(url, data=open("big.bin", "rb"))    # file object
```

## Multipart

Multipart bodies are built byte for byte like Chrome's: the boundary is `----WebKitFormBoundary`
followed by 16 random letters and digits, lines end with CRLF, and plain fields carry no
`Content-Type`. Fields from `data` come first, in their order, then the files. This matters for
signed uploads such as S3 presigned POSTs, where the field order is part of the signature.

```python
s.post(
    presigned["url"],
    data={"key": "uploads/42", "policy": presigned["policy"], "x-amz-signature": sig},
    files={"file": ("report.pdf", pdf_bytes, "application/pdf")},
)

# exact part order with a list of pairs; a None filename makes a plain field
files = [
    ("meta", (None, '{"v": 1}', "application/json")),
    ("photo", ("cat.jpg", open("cat.jpg", "rb"))),
]
```

`yuke.encode_multipart(fields, files)` returns `(body, content_type)` if you need the bytes yourself.

## Redirects

Redirects are followed by default, up to `max_redirects` (30). Like a browser, yuke:

- turns `POST` into `GET` and drops the body on 301, 302 and 303;
- keeps method and body on 307 and 308;
- drops `Authorization` when the redirect leaves the host;
- stores cookies set by every intermediate response.

```python
r = s.get("https://httpbin.org/redirect/3")
[h.status_code for h in r.history]           # [302, 302, 302]
s.get(url, allow_redirects=False)            # the 3xx itself
s.get(url, max_redirects=2)                  # TooManyRedirects after two hops
```

## Timeouts

`timeout` covers the whole request, redirects included. `(connect, read)` tuples are accepted and
summed. `None` disables the timeout.

## Proxies

```python
Session(proxy="http://user:pass@host:8080")
Session(proxy="socks5://user:pass@host:1080")
Session(proxies={"https": "http://host:8080"})     # requests style
s.proxy = "http://other:8080"                      # later
s.get(url, proxy=None)                             # this request goes direct
```

Each proxy gets its own pooled client, so concurrent requests through different proxies never mix.
HTTP/3 needs a `socks5://` proxy; see [HTTP versions](HttpVersions.md).
