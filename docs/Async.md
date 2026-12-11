# Async

`AsyncSession` takes the same options and has the same methods, attributes and cookie jar as
`Session`. Request methods are coroutines.

```python
import asyncio
import yuke

async def main(urls):
    async with yuke.AsyncSession(yuke.Profile.Chrome, proxy="socks5://host:1080") as s:
        rs = await asyncio.gather(*(s.get(u) for u in urls))
        return [r.status_code for r in rs]

asyncio.run(main(["https://example.com"] * 20))
```

## How it runs

Each request runs in a thread pool shared by every `AsyncSession`. The native call releases the GIL,
so the requests really run in parallel inside Go. The pool has 64 threads by default:

```python
yuke.AsyncSession.configure_executor(128)
# or
yuke.AsyncSession(max_workers=128)
```

## Shared state

Session attributes (`http_version`, `proxy`, `client_identifier`, …) are shared by every coroutine
that uses the session. For per-request variation pass the argument to the request instead:

```python
await asyncio.gather(
    s.get(url, http_version="1.1"),
    s.get(url, http_version="2"),
    s.get(url, proxy="socks5://a:1080"),
    s.get(url, proxy="socks5://b:1080"),
)
```

Each transport configuration has its own pooled client (see [HTTP versions](HttpVersions.md)), so these
requests never share a connection by mistake.

`s.sync` is the underlying `Session`, if you need to share cookies with synchronous code.
