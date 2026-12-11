"""Headers and Response."""

from __future__ import annotations

import json as JsonModule
import re
from collections.abc import MutableMapping
from datetime import timedelta
from http import HTTPStatus
from http.cookies import SimpleCookie
from typing import Any, Dict, Iterator, List, Mapping, Optional, Tuple

from .exceptions import HTTPError


class CaseInsensitiveDict(MutableMapping):
    """Dict with case-insensitive keys that keeps insertion order and the
    original spelling of every key."""

    def __init__(self, data: Optional[Any] = None, **kwargs: Any) -> None:
        self.Store: Dict[str, Tuple[str, Any]] = {}
        self.update(data or {}, **kwargs)

    def __setitem__(self, key: str, value: Any) -> None:
        self.Store[key.lower()] = (key, value)

    def __getitem__(self, key: str) -> Any:
        return self.Store[key.lower()][1]

    def __delitem__(self, key: str) -> None:
        del self.Store[key.lower()]

    def __iter__(self) -> Iterator[str]:
        return (Original for Original, _ in self.Store.values())

    def __len__(self) -> int:
        return len(self.Store)

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Mapping):
            return dict(self.lower_items()) == dict(CaseInsensitiveDict(other).lower_items())
        return NotImplemented

    def lower_items(self) -> Iterator[Tuple[str, Any]]:
        return ((Key, Value[1]) for Key, Value in self.Store.items())

    def copy(self) -> "CaseInsensitiveDict":
        return type(self)(list(self.items()))

    def __repr__(self) -> str:
        return repr(dict(self.items()))


def MergeOrdered(Base: List[Tuple[str, Any]], Incoming: List[Tuple[str, Any]]) -> List[Tuple[str, Any]]:
    """Merge ``Incoming`` into ``Base``. Headers present in both take the
    positions they had in ``Base`` but in the order of ``Incoming``; new
    headers are appended; a ``None`` value removes the header."""
    Latest: Dict[str, Tuple[str, Any]] = {}
    for Key, Value in Incoming:
        Latest[Key.lower()] = (Key, Value)
    BaseKeys = {Key.lower() for Key, _ in Base}
    Shared = iter([Lower for Lower in Latest if Lower in BaseKeys])
    Result: List[Tuple[str, Any]] = []
    for Key, Value in Base:
        Result.append(Latest[next(Shared)] if Key.lower() in Latest else (Key, Value))
    Result.extend(Item for Lower, Item in Latest.items() if Lower not in BaseKeys)
    return [(Key, Value) for Key, Value in Result if Value is not None]


class Headers(CaseInsensitiveDict):
    """Ordered, case-insensitive headers.

    ``update()`` follows the caller's order: headers that already exist keep
    their slots, but those slots are refilled in the order you pass them; new
    headers go to the end; ``None`` removes a header.

    >>> h = Headers([("user-agent", "x"), ("accept", "*/*"), ("accept-language", "en")])
    >>> h.update({"accept-language": "de", "user-agent": "y"})
    >>> list(h)
    ['accept-language', 'accept', 'user-agent']
    """

    def update(self, other: Any = (), **kwargs: Any) -> None:  # type: ignore[override]
        Incoming = list(other.items()) if isinstance(other, Mapping) else list(other or ())
        Incoming += list(kwargs.items())
        Merged = MergeOrdered(list(self.items()), Incoming)
        self.Store = {}
        for Key, Value in Merged:
            self.Store[Key.lower()] = (Key, Value)

    def merged(self, other: Any) -> "Headers":
        """A copy with ``other`` applied through :meth:`update`."""
        Copy = Headers(list(self.items()))
        if other:
            Copy.update(other)
        return Copy


CharsetPattern = re.compile(r"charset\s*=\s*['\"]?([\w.:-]+)", re.I)


class Response:
    """The result of a request; mirrors the common parts of ``requests.Response``."""

    def __init__(
        self,
        *,
        status_code: int,
        headers_list: List[Tuple[str, str]],
        content: bytes,
        url: str,
        used_protocol: str,
        method: str,
        elapsed: timedelta,
        history: Optional[List["Response"]] = None,
    ) -> None:
        self.status_code = status_code
        self.headers_list = headers_list
        self.content = content
        self.url = url
        self.used_protocol = used_protocol
        self.method = method
        self.elapsed = elapsed
        self.history: List[Response] = history or []
        self.ForcedEncoding: Optional[str] = None

        Grouped: Dict[str, List[str]] = {}
        Spelling: Dict[str, str] = {}
        for Key, Value in headers_list:
            Grouped.setdefault(Key.lower(), []).append(Value)
            Spelling.setdefault(Key.lower(), Key)
        self.headers = CaseInsensitiveDict(
            {Spelling[Key]: ", ".join(Values) for Key, Values in Grouped.items() if Key != "set-cookie"}
        )
        self.set_cookies: List[str] = Grouped.get("set-cookie", [])
        if self.set_cookies:
            self.headers[Spelling["set-cookie"]] = self.set_cookies[-1]

    @property
    def http_version(self) -> str:
        """Protocol the request actually used: ``"1.1"``, ``"2"`` or ``"3"``."""
        Version = self.used_protocol.upper().replace("HTTP/", "")
        return {"2.0": "2", "3.0": "3"}.get(Version, Version)

    @property
    def reason(self) -> str:
        try:
            return HTTPStatus(self.status_code).phrase
        except ValueError:
            return ""

    @property
    def ok(self) -> bool:
        return self.status_code < 400

    @property
    def is_redirect(self) -> bool:
        return self.status_code in (301, 302, 303, 307, 308) and "location" in self.headers

    def raise_for_status(self) -> "Response":
        """Raise :class:`HTTPError` for 4xx / 5xx responses; return ``self`` otherwise."""
        if 400 <= self.status_code < 600:
            Kind = "Client" if self.status_code < 500 else "Server"
            raise HTTPError(f"{self.status_code} {Kind} Error: {self.reason} for url: {self.url}", response=self)
        return self

    @property
    def encoding(self) -> str:
        if self.ForcedEncoding:
            return self.ForcedEncoding
        Match = CharsetPattern.search(self.headers.get("content-type", ""))
        return Match.group(1) if Match else "utf-8"

    @encoding.setter
    def encoding(self, value: str) -> None:
        self.ForcedEncoding = value

    @property
    def text(self) -> str:
        try:
            return self.content.decode(self.encoding, errors="replace")
        except LookupError:
            return self.content.decode("utf-8", errors="replace")

    def json(self, **kwargs: Any) -> Any:
        return JsonModule.loads(self.content.decode(self.encoding) if self.ForcedEncoding else self.content, **kwargs)

    @property
    def cookies(self) -> Dict[str, str]:
        """Cookies set by this response only."""
        Jar: Dict[str, str] = {}
        for Header in self.set_cookies:
            Parsed = SimpleCookie()
            try:
                Parsed.load(Header)
            except Exception:
                Name, _, Rest = Header.partition("=")
                Jar[Name.strip()] = Rest.split(";", 1)[0].strip()
                continue
            for Morsel in Parsed.values():
                Jar[Morsel.key] = Morsel.value
        return Jar

    def __bool__(self) -> bool:
        return self.ok

    def __repr__(self) -> str:
        return f"<Response [{self.status_code}]>"
