"""The session cookie jar.

One cookie per ``(name, domain, path)``: ``example.com`` and ``.example.com`` are the
same domain. A request carries one cookie per name, the most specific one.
Cookies are imported and exported in the browser-export JSON format
(EditThisCookie, Cookie-Editor).
"""

from __future__ import annotations

import http.cookiejar
import json
import os
from typing import TYPE_CHECKING, Any, Dict, Iterator, List, Mapping, Optional, Sequence, Tuple, Union

from . import Native

if TYPE_CHECKING:
    from .sessions import Session

Cookie = Dict[str, Any]
CookieSource = Union[str, "os.PathLike[str]", Mapping[str, str], Sequence[Mapping[str, Any]]]


def SpecificKey(Item: Cookie) -> Tuple[int, int, int, int]:
    Domain = Item["domain"]
    return (0 if Domain else 1, -len(Item["path"]), 0 if Item.get("hostOnly") else 1, -len(Domain.lstrip(".")))


def AppliesTo(Item: Cookie, Host: str) -> bool:
    Domain = Item["domain"].lstrip(".").lower()
    if not Domain:
        return True
    if Item.get("hostOnly"):
        return Host == Domain
    return Host == Domain or Host.endswith("." + Domain)


def FromExport(Item: Mapping[str, Any]) -> Cookie:
    Out: Cookie = {
        "name": Item["name"],
        "value": str(Item.get("value", "")),
        "domain": Item.get("domain") or "",
        "path": Item.get("path") or "/",
        "hostOnly": bool(Item.get("hostOnly", Item.get("host_only", False))),
        "secure": bool(Item.get("secure", False)),
        "httpOnly": bool(Item.get("httpOnly", Item.get("http_only", False))),
    }
    SameSite = Item.get("sameSite") or Item.get("same_site")
    if SameSite:
        Out["sameSite"] = SameSiteNames.get(str(SameSite).lower(), str(SameSite).lower())
    Expires = Item.get("expirationDate", Item.get("expires", Item.get("expiry")))
    if Expires in (None, 0, -1, "") or Item.get("session") is True:
        Out["session"] = True
    else:
        Out["session"] = False
        Out["expirationDate"] = float(Expires)
    return Out


SameSiteNames = {"lax": "lax", "strict": "strict", "none": "no_restriction",
                 "no_restriction": "no_restriction", "unspecified": "unspecified"}


def ToExport(Item: Mapping[str, Any]) -> Cookie:
    Out: Cookie = {"domain": Item.get("domain") or ""}
    if not Item.get("session", True) and Item.get("expirationDate"):
        Out["expirationDate"] = Item["expirationDate"]
    SameSite = SameSiteNames.get(str(Item.get("sameSite") or "").lower())
    Out.update({
        "hostOnly": bool(Item.get("hostOnly")),
        "httpOnly": bool(Item.get("httpOnly")),
        "name": Item["name"],
        "path": Item.get("path") or "/",
        "sameSite": SameSite,
        "secure": bool(Item.get("secure")),
        "session": bool(Item.get("session", True)),
        "storeId": None,
        "value": Item.get("value", ""),
    })
    return Out


def ParseCookieString(Text: str) -> List[Tuple[str, str]]:
    Out = []
    for Part in Text.split(";"):
        Name, Sep, Value = Part.strip().partition("=")
        if Sep and Name.strip():
            Out.append((Name.strip(), Value.strip()))
    return Out


class CookieJar:
    """Cookies of a :class:`Session` (stored in the native library)."""

    def __init__(self, session: "Session") -> None:
        self.Owner = session

    def Sid(self) -> str:
        return self.Owner.SessionId()

    def Import(self, Items: List[Cookie], Url: Optional[str] = None) -> None:
        Native.Call("YukeSetCookies", self.Sid(), {"url": Url or "", "cookies": [FromExport(Item) for Item in Items]})

    def ByName(self, Values: Sequence[Tuple[str, str]]) -> None:
        Payload = {"by_name": True, "cookies": [{"name": Name, "value": str(Value)} for Name, Value in Values]}
        Native.Call("YukeSetCookies", self.Sid(), Payload)

    def list(self, url: Optional[str] = None) -> List[Cookie]:
        """Every cookie, or only those that would be sent to ``url``."""
        return Native.Call("YukeGetCookies", self.Sid(), url or "")["cookies"]

    def export(self, path: Union[str, "os.PathLike[str]", None] = None, *, url: Optional[str] = None) -> List[Cookie]:
        """Every cookie (or those sent to ``url``) in the browser-export format of
        EditThisCookie / Cookie-Editor, ready for :meth:`load` or a browser
        extension. When ``path`` is given the list is also written there as JSON.

        Each cookie has exactly these keys, in this order: ``domain``,
        ``expirationDate`` (omitted for session cookies), ``hostOnly``,
        ``httpOnly``, ``name``, ``path``, ``sameSite`` (``null`` when unset),
        ``secure``, ``session``, ``storeId`` (``null``), ``value``.
        """
        Items = [ToExport(Item) for Item in self.list(url)]
        if path is not None:
            with open(path, "w", encoding="utf-8") as Handle:
                json.dump(Items, Handle, indent=4, ensure_ascii=False)
                Handle.write("\n")
        return Items

    def to_dict(self, domain: Optional[str] = None, url: Optional[str] = None) -> Dict[str, str]:
        """``{name: value}``: cookies sent to ``url``, cookies that apply to
        ``domain``, or the most specific cookie of every name."""
        if url:
            return {Item["name"]: Item["value"] for Item in self.list(url)}
        Items = sorted(self.list(), key=SpecificKey)
        if domain:
            Host = domain.lstrip(".").lower()
            Items = [Item for Item in Items if AppliesTo(Item, Host)]
        Out: Dict[str, str] = {}
        for Item in Items:
            Out.setdefault(Item["name"], Item["value"])
        return Out

    def get_dict(self, url: Optional[str] = None) -> Dict[str, str]:
        """Same as ``to_dict(url=url)``."""
        return self.to_dict(url=url)

    def get(self, name: str, default: Optional[str] = None, domain: Optional[str] = None,
            url: Optional[str] = None) -> Optional[str]:
        """Value of the most specific cookie called ``name``."""
        return self.to_dict(domain=domain, url=url).get(name, default)

    def __getitem__(self, name: str) -> str:
        Value = self.get(name)
        if Value is None:
            raise KeyError(name)
        return Value

    def __setitem__(self, name: str, value: str) -> None:
        self.update({name: value})

    def __delitem__(self, name: str) -> None:
        if not self.remove(name):
            raise KeyError(name)

    def __contains__(self, name: object) -> bool:
        return any(Item["name"] == name for Item in self.list())

    def __iter__(self) -> Iterator[Cookie]:
        return iter(self.list())

    def __len__(self) -> int:
        return len(self.list())

    def get_cookie(self, name: str, domain: Optional[str] = None) -> Optional[http.cookiejar.Cookie]:
        """The most specific cookie called ``name`` as ``http.cookiejar.Cookie``."""
        Items = sorted((Item for Item in self.list() if Item["name"] == name), key=SpecificKey)
        if domain:
            Host = domain.lstrip(".").lower()
            Items = [Item for Item in Items if AppliesTo(Item, Host)]
        if not Items:
            return None
        Item = Items[0]
        Domain = Item["domain"]
        Expires = Item.get("expirationDate")
        return http.cookiejar.Cookie(
            version=0, name=Item["name"], value=Item["value"], port=None, port_specified=False,
            domain=Domain, domain_specified=bool(Domain) and not Item.get("hostOnly"),
            domain_initial_dot=Domain.startswith("."), path=Item["path"], path_specified=True,
            secure=Item.get("secure", False), expires=int(Expires) if Expires else None,
            discard=Item.get("session", True), comment=None, comment_url=None,
            rest={"HttpOnly": None} if Item.get("httpOnly") else {}, rfc2109=False,
        )

    def set(
        self,
        name: str,
        value: str,
        domain: Optional[str] = None,
        path: str = "/",
        *,
        url: Optional[str] = None,
        expires: Optional[float] = None,
        secure: bool = False,
        http_only: bool = False,
        same_site: Optional[str] = None,
    ) -> None:
        """Set a cookie. With ``domain`` it applies to that domain and its
        subdomains; with only ``url`` it is host-only; with neither it
        overwrites every cookie called ``name`` (or is sent to every host if
        there is none)."""
        if not domain and not url:
            self.ByName([(name, value)])
            return
        Item: Cookie = {
            "name": name, "value": value, "path": path or "/", "domain": domain or "",
            "hostOnly": not domain, "secure": secure, "httpOnly": http_only, "session": expires is None,
        }
        if same_site:
            Item["sameSite"] = same_site
        if expires is not None:
            Item["expirationDate"] = float(expires)
        self.Import([Item], url)

    def update(self, cookies: Union[Mapping[str, str], Sequence[Mapping[str, Any]]],
               domain: Optional[str] = None, *, url: Optional[str] = None) -> None:
        """Set several cookies. A ``{name: value}`` mapping without ``domain``
        overwrites existing cookies of the same name instead of adding new
        ones; a list of browser-export dicts is imported as is."""
        if isinstance(cookies, Mapping):
            if domain or url:
                for Name, Value in cookies.items():
                    self.set(Name, Value, domain, url=url)
            else:
                self.ByName(list(cookies.items()))
        else:
            self.Import([dict(Item) for Item in cookies], url)

    def load(self, source: CookieSource, domain: Optional[str] = None, *, url: Optional[str] = None) -> int:
        """Load cookies from a browser-export list, a path to such a JSON file,
        a JSON string, a ``{name: value}`` mapping or a ``Cookie`` header
        string (``"a=1; b=2"``). Returns how many cookies were read."""
        if isinstance(source, Mapping):
            self.update(source, domain, url=url)
            return len(source)
        if isinstance(source, (str, os.PathLike)):
            Text = os.fspath(source)
            Stripped = Text.lstrip()
            if not Stripped.startswith(("[", "{")):
                if os.path.isfile(Text):
                    with open(Text, encoding="utf-8") as Handle:
                        Stripped = Handle.read()
                else:
                    Pairs = ParseCookieString(Text)
                    self.update(dict(Pairs), domain, url=url)
                    return len(Pairs)
            Data = json.loads(Stripped)
            if isinstance(Data, Mapping):
                Data = Data.get("cookies", [Data])
            source = Data
        Items = [dict(Item) for Item in source]
        if domain:
            for Item in Items:
                Item.setdefault("domain", domain)
        self.Import(Items, url)
        return len(Items)

    def remove(self, name: str, domain: Optional[str] = None, path: Optional[str] = None) -> int:
        """Delete cookies called ``name`` (optionally only for ``domain`` / ``path``)."""
        Spec = {"name": name, "domain": domain or "", "path": path or ""}
        return Native.Call("YukeDeleteCookies", self.Sid(), Spec)["deleted"]

    def clear_domain(self, domain: str) -> int:
        """Delete every cookie of ``domain`` and its subdomains."""
        return Native.Call("YukeDeleteCookies", self.Sid(), {"domain": domain, "tree": True})["deleted"]

    def clear(self) -> None:
        """Delete every cookie."""
        Native.Call("YukeClearCookies", self.Sid())

    def __repr__(self) -> str:
        return f"<CookieJar {self.to_dict()!r}>"
