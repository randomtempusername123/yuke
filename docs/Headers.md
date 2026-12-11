# Headers

Header order is part of a browser fingerprint. yuke decides it with three simple rules.

## 1. The profile defines the layout

A new session starts with the profile's [default headers](Profiles.md#default-headers), in the
browser's order.

## 2. Your order wins

When you pass headers, the ones that already exist keep their **positions** in the layout, but those
positions are filled **in the order you passed them**. New headers are appended. `None` removes a header.

```python
s = Session()                       # ..., user-agent, accept, ..., accept-language, priority
s.headers.update({
    "accept-language": "de-DE,de;q=0.9",
    "user-agent": "MyAgent/1.0",
})
list(s.headers)
# [..., 'accept-language', 'accept', ..., 'user-agent', 'priority']
#       ^ first slot you touched gets your first header
```

The same merge is used for `s.headers.update(...)` and for `headers=` on a request:

```python
s.get(url, headers={"referer": "https://example.com/", "accept": "application/json"})
s.get(url, headers={"sec-fetch-user": None})       # drop a header for this request
```

Assigning a single header (`s.headers["accept"] = "*/*"`) keeps its position.

## 3. An explicit order beats everything

```python
s = Session(header_order=["user-agent", "accept", "accept-language"])
s.get(url, header_order=["accept", "user-agent"])    # this request only
```

The listed headers go first, in that order; the rest follow in the order from rules 1 and 2.

## Cookie, Content-Type, Host

- **Cookie** goes where you put a `Cookie` header yourself; otherwise just before `priority`/`te`, or last.
- **Content-Type** for `json=`, form `data=` and `files=` is inserted before `user-agent`, unless you set it.
- **Host** can be replaced with `host_override=`. Pseudo headers are never part of `headers`; see
  [Profiles](Profiles.md#pseudo-header-order).

## The `Headers` type

`s.headers` is a `yuke.Headers`: ordered, case-insensitive, and spelling-preserving.
`headers.merged(other)` returns a copy with `other` applied using rule 2.
