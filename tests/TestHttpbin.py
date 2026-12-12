"""Behaviour tests against httpbin (https://httpbin.org, or YUKE_HTTPBIN for a local instance)."""

import asyncio
import time
from urllib.parse import quote

import pytest

import yuke
from conftest import RequiresNative, RequiresFullBuild

pytestmark = RequiresNative


def SetCookieUrl(Httpbin, Header):
    return f"{Httpbin}/response-headers?Set-Cookie={quote(Header)}"


def TestGetUsesProfileHeaders(Httpbin):
    with yuke.Session(Profile="Chrome") as S:
        R = S.get(f"{Httpbin}/get", params={"q": "hello world"})
    Data = R.json()
    assert R.ok and Data["args"] == {"q": "hello world"}
    assert "Chrome/154" in Data["headers"]["User-Agent"]
    assert Data["headers"]["Sec-Fetch-Mode"] == "navigate"


def TestSessionAndRequestHeaders(Httpbin):
    with yuke.Session(headers={"X-Session": "1"}) as S:
        S.headers.update({"X-Updated": "2"})
        Data = S.get(f"{Httpbin}/headers", headers={"X-Request": "3", "X-Session": None}).json()["headers"]
    assert Data["X-Updated"] == "2" and Data["X-Request"] == "3" and "X-Session" not in Data


def TestPostBodies(Httpbin):
    with yuke.Session() as S:
        assert S.post(f"{Httpbin}/post", json={"a": [1, 2]}).json()["json"] == {"a": [1, 2]}
        assert S.post(f"{Httpbin}/post", data={"a": "b c"}).json()["form"] == {"a": "b c"}
        assert S.put(f"{Httpbin}/put", data=b"\x00\x01raw").json()["data"]
        R = S.post(f"{Httpbin}/post", data={"key": "uploads/42"}, files={"file": ("blob", b"%PDF-1.7", "application/pdf")})
        Data = R.json()
        assert Data["form"] == {"key": "uploads/42"} and Data["files"]["file"] == "%PDF-1.7"
        assert Data["headers"]["Content-Type"].startswith("multipart/form-data; boundary=----WebKitFormBoundary")


def TestStatusAndErrors(Httpbin):
    with yuke.Session() as S:
        R = S.get(f"{Httpbin}/status/418")
        assert R.status_code == 418 and not R.ok
        with pytest.raises(yuke.HTTPError):
            R.raise_for_status()
        with pytest.raises(yuke.Timeout):
            S.get(f"{Httpbin}/delay/3", timeout=1)
        with pytest.raises(yuke.InvalidURL):
            S.get("not a url")


def TestRedirects(Httpbin):
    with yuke.Session() as S:
        R = S.get(f"{Httpbin}/redirect/3")
        assert R.status_code == 200 and len(R.history) == 3
        assert S.get(f"{Httpbin}/redirect/1", allow_redirects=False).status_code == 302
        with pytest.raises(yuke.TooManyRedirects):
            S.get(f"{Httpbin}/redirect/3", max_redirects=1)
        R = S.post(f"{Httpbin}/redirect-to?url=/anything&status_code=307", data=b"keep")
        assert R.json()["method"] == "POST" and R.json()["data"] == "keep"
        R = S.post(f"{Httpbin}/redirect-to?url=/anything&status_code=302", data=b"drop")
        assert R.json()["method"] == "GET" and R.json()["data"] == ""


def TestCompression(Httpbin):
    with yuke.Session() as S:
        assert S.get(f"{Httpbin}/gzip").json()["gzipped"]
        assert S.get(f"{Httpbin}/deflate").json()["deflated"]


@RequiresFullBuild
def TestBrotli(Httpbin):
    with yuke.Session() as S:
        assert S.get(f"{Httpbin}/brotli").json()["brotli"]


def TestCookiesSetAndDeletedByServer(Httpbin):
    with yuke.Session() as S:
        assert S.get(f"{Httpbin}/cookies/set?a=1&b=2").json()["cookies"] == {"a": "1", "b": "2"}
        assert S.get(f"{Httpbin}/cookies/delete?a").json()["cookies"] == {"b": "2"}
        assert S.cookies.to_dict() == {"b": "2"}


def TestCookieIdentityOnePerName(Httpbin, HttpbinHost):
    with yuke.Session() as S:
        S.get(SetCookieUrl(Httpbin, "sid=hostonly; Path=/"))
        S.get(SetCookieUrl(Httpbin, f"sid=domain; Domain={HttpbinHost}; Path=/"))
        S.get(SetCookieUrl(Httpbin, f"sid=dotted; Domain=.{HttpbinHost}; Path=/"))
        assert len(S.cookies) == 1
        assert S.get(f"{Httpbin}/cookies").json()["cookies"] == {"sid": "dotted"}
        S.get(SetCookieUrl(Httpbin, f"sid=; Domain={HttpbinHost}; Path=/; Max-Age=0"))
        assert len(S.cookies) == 0
        assert S.cookies.to_dict(url="https://example.com/") == {}


def TestCookieOverridesAndDomainless(Httpbin):
    with yuke.Session() as S:
        S.get(f"{Httpbin}/cookies/set?a=jar")
        assert S.get(f"{Httpbin}/cookies", cookies={"a": "request"}).json()["cookies"] == {"a": "request"}
        S.cookies.update({"a": "updated", "fresh": "1"})
        assert S.get(f"{Httpbin}/cookies").json()["cookies"] == {"a": "updated", "fresh": "1"}
        assert len(S.cookies) == 2


def TestReconfigureKeepsCookies(Httpbin):
    with yuke.Session() as S:
        S.get(f"{Httpbin}/cookies/set?keep=1")
        S.http_version = "1.1"
        S.timeout = 20
        S.Profile = "Firefox"
        R = S.get(f"{Httpbin}/cookies")
        assert R.json()["cookies"] == {"keep": "1"} and R.http_version == "1.1"
        assert "Firefox/148" in S.get(f"{Httpbin}/user-agent").json()["user-agent"]
        assert S.transport_count() >= 2


def TestPerRequestHttpVersion(Httpbin):
    with yuke.Session() as S:
        assert S.get(f"{Httpbin}/get", http_version="1.1").http_version == "1.1"
        assert S.get(f"{Httpbin}/get", http_version=1).http_version == "1.1"


def TestAsyncSessionConcurrency(Httpbin):
    async def Main():
        async with yuke.AsyncSession(Profile="Chrome", verify=True) as S:
            assert S.verify is True and S.follow_redirects is True
            R = await S.get(f"{Httpbin}/redirect/1")
            assert R.status_code == 200 and R.history
            Started = time.monotonic()
            Responses = await asyncio.gather(*(S.get(f"{Httpbin}/delay/1") for _ in range(8)))
            Elapsed = time.monotonic() - Started
            Statuses = [Item.status_code for Item in Responses]
            assert Elapsed < 6, f"requests did not run in parallel: {Elapsed:.1f}s"
            assert sum(Item.ok for Item in Responses) >= 6, f"httpbin answered {Statuses}"
            R = await S.post(f"{Httpbin}/post", json={"a": 1}, http_version="1.1")
            assert R.json()["json"] == {"a": 1} and R.http_version == "1.1"

    yuke.AsyncSession.configure_executor(32)
    asyncio.run(Main())


def TestModuleHelpers(Httpbin):
    assert yuke.get(f"{Httpbin}/get", params={"a": 1}).json()["args"] == {"a": "1"}
    assert yuke.post(f"{Httpbin}/post", json=[1]).json()["json"] == [1]
    assert yuke.delete(f"{Httpbin}/delete").ok


@RequiresNative
def TestRedirectReferer(Httpbin):
    from urllib.parse import quote

    Start = f"{Httpbin}/redirect-to?url={quote('/headers')}"
    with yuke.Session() as S:
        assert S.get(Start).json()["headers"]["Referer"] == Start
        assert "Referer" not in S.get(f"{Httpbin}/headers").json()["headers"]
        Own = S.get(Start, headers={"referer": "https://example.com/"}).json()["headers"]
        assert Own["Referer"] == "https://example.com/"
    with yuke.Session(redirect_referer=False) as S:
        assert "Referer" not in S.get(Start).json()["headers"]
