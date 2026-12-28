"""Offline tests: encoding, headers, profiles, validation."""

import inspect
import typing
from datetime import timedelta

import pytest

import yuke
from conftest import RequiresNative
from yuke.Body import EncodeBody, PrepareUrl
from yuke.Config import NormalizePseudo, TimeoutMs
from yuke.exceptions import ErrorFromNative
from yuke.models import Headers, MergeOrdered, Response


def MakeResponse(Status=200, HeaderList=(), Content=b"", Protocol="HTTP/2.0"):
    return Response(status_code=Status, headers_list=list(HeaderList), content=Content, url="https://x/",
                    used_protocol=Protocol, method="GET", elapsed=timedelta(0))


def TestMergeKeepsSlotsInCallerOrder():
    Base = [("user-agent", "a"), ("accept", "b"), ("accept-language", "c"), ("priority", "d")]
    Merged = MergeOrdered(Base, [("accept-language", "x"), ("user-agent", "y"), ("x-new", "z")])
    assert Merged == [("accept-language", "x"), ("accept", "b"), ("user-agent", "y"), ("priority", "d"), ("x-new", "z")]
    assert MergeOrdered(Base, [("accept", None)]) == [Base[0], Base[2], Base[3]]


def TestHeadersUpdateFollowsCallerOrder():
    H = Headers([("User-Agent", "a"), ("Accept", "b"), ("Accept-Language", "c")])
    H.update({"accept-language": "de", "user-agent": "ua"})
    assert list(H.items()) == [("accept-language", "de"), ("Accept", "b"), ("user-agent", "ua")]
    H["accept"] = "*/*"
    assert list(H) == ["accept-language", "accept", "user-agent"]
    Copy = H.merged({"x": "1"})
    assert "x" in Copy and "x" not in H


def TestPrepareUrl():
    assert PrepareUrl("http://a/b", {"q": "1 2", "l": [1, 2]}) == "http://a/b?q=1+2&l=1&l=2"
    assert PrepareUrl("http://a/b?x=1", [("y", 2)]) == "http://a/b?x=1&y=2"


def TestEncodeBody():
    assert EncodeBody(Json={"a": "é"}) == ('{"a":"é"}'.encode(), "application/json")
    assert EncodeBody(Data={"a": "1", "b": None}) == (b"a=1", "application/x-www-form-urlencoded")
    assert EncodeBody(Data=b"raw") == (b"raw", None)


def TestMultipartIsChromeExact():
    Body, ContentType = yuke.encode_multipart(
        [("key", "uploads/42"), ("policy", "p")],
        {"file": ("blob", b"%PDF", "application/pdf")},
        boundary="----WebKitFormBoundaryABCDEFGHIJKLMNOP",
    )
    assert ContentType == "multipart/form-data; boundary=----WebKitFormBoundaryABCDEFGHIJKLMNOP"
    assert Body == (
        b"------WebKitFormBoundaryABCDEFGHIJKLMNOP\r\n"
        b'Content-Disposition: form-data; name="key"\r\n\r\nuploads/42\r\n'
        b"------WebKitFormBoundaryABCDEFGHIJKLMNOP\r\n"
        b'Content-Disposition: form-data; name="policy"\r\n\r\np\r\n'
        b"------WebKitFormBoundaryABCDEFGHIJKLMNOP\r\n"
        b'Content-Disposition: form-data; name="file"; filename="blob"\r\nContent-Type: application/pdf\r\n\r\n%PDF\r\n'
        b"------WebKitFormBoundaryABCDEFGHIJKLMNOP--\r\n"
    )
    Boundary = yuke.chrome_boundary()
    assert Boundary.startswith("----WebKitFormBoundary") and len(Boundary) == 38 and Boundary[22:].isalnum()


def TestTimeoutAndPseudo():
    assert TimeoutMs(None) == 0 and TimeoutMs(1.5) == 1500 and TimeoutMs((2, 3)) == 5000
    assert NormalizePseudo("m,a,s,p") == [":method", ":authority", ":scheme", ":path"]
    with pytest.raises(yuke.SessionConfigurationError):
        NormalizePseudo("m,a,s")


@pytest.mark.parametrize("Value, Expected", [
    (None, "auto"), ("auto", "auto"), (1, "1.1"), ("h1", "1.1"), ("1.1", "1.1"),
    (2, "2"), ("h2", "2"), (3, "3"), ("h3", "3"), ("quic", "3"),
])
def TestHttpVersionAliases(Value, Expected):
    assert yuke.normalize_http_version(Value) == Expected


def TestResponse():
    R = MakeResponse(200, [("Content-Type", "application/json"), ("Set-Cookie", "a=1"), ("Set-Cookie", "b=2")], b'{"ok":1}')
    assert R.json() == {"ok": 1} and R.cookies == {"a": "1", "b": "2"}
    assert R.http_version == "2" and R.used_protocol == "HTTP/2.0"
    assert MakeResponse(Protocol="HTTP/1.1").http_version == "1.1"
    with pytest.raises(yuke.HTTPError):
        MakeResponse(503).raise_for_status()


def TestErrorMapping():
    assert isinstance(ErrorFromNative("timeout", "x"), TimeoutError)
    assert isinstance(ErrorFromNative("config", "x"), yuke.SessionConfigurationError)


def TestDefaultHeadersPerProfile():
    Chrome = dict(yuke.default_headers("chrome_154"))
    assert Chrome["user-agent"].endswith("Chrome/154.0.0.0 Safari/537.36")
    assert '"Google Chrome";v="154"' in Chrome["sec-ch-ua"] and Chrome["priority"] == "u=0, i"
    Chrome = dict(yuke.default_headers("chrome_158"))  # live capture of Chrome 158 on Windows
    assert Chrome["sec-ch-ua"] == '"Chromium";v="158", "Not.A/Brand";v="24", "Google Chrome";v="158"'
    assert "image/jxl,image/avif" in Chrome["accept"]
    assert dict(yuke.default_headers("chrome_120"))["sec-ch-ua"] == '"Not_A Brand";v="8", "Chromium";v="120", "Google Chrome";v="120"'
    assert dict(yuke.default_headers("chrome_131"))["sec-ch-ua"] == '"Google Chrome";v="131", "Chromium";v="131", "Not_A Brand";v="24"'
    Firefox = yuke.default_headers("firefox_148")
    assert Firefox[0][0] == "user-agent" and Firefox[-1] == ("te", "trailers")
    assert "iPhone" in dict(yuke.default_headers("safari_ios_26_0"))["user-agent"]
    for Name in yuke.ALL_IDENTIFIERS:
        assert dict(yuke.default_headers(Name)).get("user-agent"), Name


def TestNoRuntimeDependencies():
    Toml = pytest.importorskip("tomllib")
    from pathlib import Path

    Data = Toml.loads((Path(__file__).parents[1] / "pyproject.toml").read_text())
    assert not Data["project"].get("dependencies")


@pytest.mark.parametrize("Cls", [yuke.Session, yuke.AsyncSession])
def TestExplicitParameters(Cls):
    for Name in ("get", "post", "put", "patch", "delete", "head", "options", "request"):
        Params = inspect.signature(getattr(Cls, Name)).parameters
        assert not any(P.kind is P.VAR_KEYWORD for P in Params.values())
        assert {"params", "headers", "cookies", "timeout", "proxy", "header_order", "host_override", "http_version"} <= set(Params)
    Init = inspect.signature(Cls.__init__).parameters
    assert "client_identifier" not in Init and "proxies" not in Init
    assert list(Init)[1] == "Profile" and Init["retry"].default == 0
    assert Init["redirect_referer"].default is False
    assert {"Profile", "random_tls_extension_order", "force_http1", "disable_http3",
            "with_protocol_racing", "local_address", "ja3_string", "priority_frames"} <= set(Init)
    assert Init["random_tls_extension_order"].default == "auto"


def TestProfilesTyping():
    Names = typing.get_args(yuke.ClientIdentifiers)
    assert len(Names) == len(yuke.ALL_IDENTIFIERS) >= 86
    assert yuke.Profile.Chrome159 == "chrome_159" == yuke.Profile.Chrome == yuke.Profile.Default
    assert yuke.Profile.Firefox == "firefox_148" and yuke.Profile.SafariIos == "safari_ios_26_0"
    assert yuke.Profile.Safari15_6_1 == "safari_15_6_1" and yuke.Profile.OkHttp4Android13 == "okhttp4_android_13"
    Constants = [Value for Key, Value in vars(yuke.Profile).items() if Key[:1].isupper()]
    assert set(Constants) == set(Names)
    assert yuke.find("chrome_15") == ["chrome_150", "chrome_150_PSK", "chrome_152", "chrome_152_PSK", "chrome_154", "chrome_154_PSK",
                                     "chrome_158", "chrome_158_PSK", "chrome_159", "chrome_159_PSK"]
    assert all("safari_ios" in N for N in yuke.find("safari_ios"))


@RequiresNative
@pytest.mark.parametrize("Kwargs, Message", [
    ({"Profile": "Chrome", "ja3_string": "771,4865,0,29,0"}, "mutually exclusive"),
    ({"alpn_protocols": ["h2"]}, "custom client"),
    ({"ja3_string": "771,4865,0"}, "5 comma"),
    ({"http_version": "3", "proxy": "http://p:1"}, "socks5"),
    ({"with_protocol_racing": True, "proxy": "http://p:1"}, "socks5"),
    ({"force_http1": True, "with_protocol_racing": True}, "contradict"),
    ({"http_version": "2", "force_http1": True}, "not both"),
    ({"disable_ipv4": True, "disable_ipv6": True}, "both"),
    ({"certificate_pinning": {"a.com": ["x"]}, "verify": False}, "verify"),
    ({"http_version": "4"}, "http_version"),
    ({"Profile": "Chrom154"}, "unknown Profile 'Chrom154'; did you mean: 'chrome_154'.*Profile=\"Chrome\""),
    ({"Profile": "Chrome", "pseudo_header_order": "m,p,a,s"}, "m,a,s,p"),
    ({"proxy": "host:1080"}, "socks5://user:pass@host:1080"),
    ({"proxy": "socks4://host:1080"}, "schemes"),
    ({"proxy": "socks5://user:pass@host"}, "proxy must look like"),
    ({"proxy": "http://host:99999"}, "proxy must look like"),
    ({"proxy": {"https": "http://h:1"}}, "proxy must look like"),
    ({"retry": -1}, "retry"),
    ({"retry": 1.5}, "retry"),
])
def TestInvalidOptions(Kwargs, Message):
    with pytest.raises(yuke.SessionConfigurationError, match=Message):
        yuke.Session(**Kwargs)


@RequiresNative
def TestSessionDefaultsAndReconfigure():
    with yuke.Session() as S:
        assert S.Profile == yuke.Profile.Default and S.random_tls_extension_order == "auto" and S.retry == 0
        assert S.pseudo_header_order == [":method", ":authority", ":scheme", ":path"]
        assert list(S.headers)[0] == "sec-ch-ua"
        S.headers.update({"accept-language": "de-DE", "user-agent": "Custom"})
        Keys = list(S.headers)
        assert Keys.index("accept-language") < Keys.index("user-agent")
        S.Profile = "Firefox148"
        assert S.headers["user-agent"] == "Custom" and S.headers["accept-language"] == "de-DE"
        assert "sec-ch-ua" not in S.headers and S.pseudo_header_order[1] == ":path"
        S.force_http1 = True
        assert S.http_version == "1.1" and S.force_http1
        S.force_http1 = False
        assert S.http_version == "auto"
        import warnings

        with warnings.catch_warnings():
            warnings.simplefilter("error")
            S.http_version = 3
        assert S.with_protocol_racing
        S.http_version = "auto"
        S.Profile = "Safari"
        with pytest.warns(UserWarning, match="HTTP/3"):
            S.http_version = "h3"
        with pytest.raises(yuke.SessionConfigurationError):
            S.http_version = "x"
        assert S.http_version == "3"
        with pytest.warns(UserWarning, match="ALPN"):
            S.configure(Profile="Chrome133", http_version="2")
        S.local_address = "127.0.0.1"
        S.reset_connection()
    with pytest.raises(TypeError):
        yuke.Session().get("https://x", allow_redirect=False)


@RequiresNative
def TestCookieJarApi(tmp_path):
    with yuke.Session(cookies=[{"domain": ".example.com", "name": "datadome", "value": "a", "path": "/"}]) as S:
        S.cookies.update({"datadome": "b"})
        assert len(S.cookies) == 1 and S.cookies["datadome"] == "b"
        S.cookies.set("x", "1", domain=".example.com", path="/", secure=True, http_only=True, same_site="Lax")
        S.cookies.load("a=1; b=2", domain=".example.org")
        assert S.cookies.to_dict(domain="api.example.com") == {"datadome": "b", "x": "1"}
        assert S.cookies.to_dict(domain="example.org") == {"a": "1", "b": "2"}
        Cookie = S.cookies.get_cookie("x")
        assert Cookie.domain == ".example.com" and Cookie.secure and Cookie.has_nonstandard_attr("HttpOnly")
        Exported = S.cookies.export(tmp_path / "account.json")
        assert {C["name"] for C in Exported} == {"datadome", "x", "a", "b"}
        assert S.cookies.remove("x", domain=".example.com") == 1
        assert S.cookies.clear_domain("example.com") == 1
        S.cookies.update({"free": "1"})
        assert S.cookies.get("free") == "1" and S.cookies.to_dict(domain="anything.org")["free"] == "1"
    with yuke.Session(cookies=tmp_path / "account.json") as Again:
        assert len(Again.cookies) == 4


@RequiresNative
def TestCookieExportMatchesBrowserFormat(tmp_path):
    import json

    Original = [
        {"domain": "www.example.com", "hostOnly": True, "httpOnly": False, "name": "recent", "path": "/",
         "sameSite": None, "secure": False, "session": True, "storeId": None, "value": "{\"ids\":[1,2]}"},
        {"domain": "www.example.com", "expirationDate": 1828536432.469568, "hostOnly": True, "httpOnly": False,
         "name": "ua", "path": "/", "sameSite": None, "secure": False, "session": False, "storeId": None, "value": "abc"},
        {"domain": ".example.com", "expirationDate": 1803938472.954079, "hostOnly": False, "httpOnly": True,
         "name": "session-key", "path": "/", "sameSite": None, "secure": True, "session": False, "storeId": None, "value": "k|1"},
        {"domain": ".example.com", "expirationDate": 1828536434.532912, "hostOnly": False, "httpOnly": False,
         "name": "datadome", "path": "/", "sameSite": "lax", "secure": True, "session": False, "storeId": None, "value": "d~1"},
        {"domain": ".www.example.com", "expirationDate": 1804773459.894602, "hostOnly": False, "httpOnly": True,
         "name": "binding", "path": "/", "sameSite": "no_restriction", "secure": True, "session": False, "storeId": None, "value": "j.w.t"},
    ]
    Source = tmp_path / "cookies.json"
    Source.write_text(json.dumps(Original, indent=4))
    with yuke.Session(cookies=Source) as S:
        Exported = S.cookies.export(tmp_path / "out.json")
    Key = lambda Item: (Item["domain"], Item["name"])
    assert sorted(Exported, key=Key) == sorted(Original, key=Key)
    for Item in Exported:
        Expected = ["domain", "expirationDate", "hostOnly", "httpOnly", "name", "path", "sameSite", "secure", "session", "storeId", "value"]
        if Item["session"]:
            Expected.remove("expirationDate")
        assert list(Item) == Expected
    Written = (tmp_path / "out.json").read_text()
    assert Written.startswith("[\n    {\n        \"domain\"") and json.loads(Written) == Exported


@RequiresNative
def TestProfileKeyword():
    with yuke.Session(Profile="Chrome") as S:
        assert S.Profile == yuke.Profile.Chrome
    with yuke.Session(Profile="Firefox148", timeout=None) as S:
        assert S.Profile == "firefox_148" and S.timeout is None
        assert S.headers["user-agent"].endswith("Firefox/148.0")
        S.Profile = "chrome"
        assert S.Profile == yuke.Profile.Chrome and "sec-ch-ua" in S.headers
    with yuke.Session(Profile="chrome_154") as S:
        assert S.Profile == "chrome_154"
    with yuke.Session(Profile=yuke.Profile.SafariIos) as S:
        assert S.Profile == yuke.Profile.SafariIos
    with pytest.raises(TypeError):
        yuke.Session(client_identifier="firefox_148")
    with pytest.raises(TypeError):
        yuke.Session(proxies={"https": "http://h:1"})
    with pytest.raises(yuke.SessionConfigurationError, match="did you mean"):
        yuke.Session(Profile="Chrom154")
    assert "Chrome" in typing.get_args(yuke.ProfileNames) and "SafariIos26_0" in typing.get_args(yuke.ProfileNames)


@RequiresNative
def TestValidProxies():
    for Proxy in ("socks5://user:pass@host:1080", "socks5h://host:1080", "http://host:8080",
                  "https://u:p@10.0.0.1:3128", "http://[::1]:8080"):
        with yuke.Session(proxy=Proxy) as S:
            assert S.proxy == Proxy
    with yuke.Session() as S:
        with pytest.raises(yuke.SessionConfigurationError):
            S.proxy = "nonsense"
        with pytest.raises(yuke.SessionConfigurationError):
            S.build_payload("GET", "http://x/", proxy="host:1")


@RequiresNative
def TestRetryRepeatsNetworkErrors():
    import time

    with yuke.Session(timeout=2, retry=2) as S:
        Started = time.monotonic()
        with pytest.raises(yuke.ConnectionError):
            S.get("http://127.0.0.1:1/")
        Calls = []
        Original = yuke.Native.Call

        def Counting(Name, *Args):
            if Name == "YukeRequest":
                Calls.append(Name)
            return Original(Name, *Args)

        yuke.Native.Call = Counting
        try:
            with pytest.raises(yuke.ConnectionError):
                S.get("http://127.0.0.1:1/")
            assert len(Calls) == 3
            Calls.clear()
            with pytest.raises(yuke.ConnectionError):
                S.get("http://127.0.0.1:1/", retry=0)
            assert len(Calls) == 1
            Calls.clear()
            with pytest.raises(yuke.InvalidURL):
                S.get("not a url")
            assert len(Calls) == 1
        finally:
            yuke.Native.Call = Original


@RequiresNative
def TestExportExpiryLikeBrowser(tmp_path):
    import json

    Values = [1828538293.57016, 1828538293.333039, 1831188993.92633]
    Source = [{"domain": ".example.com", "name": f"c{I}", "value": "1", "path": "/", "expirationDate": V,
               "hostOnly": False, "session": False} for I, V in enumerate(Values)]
    with yuke.Session(cookies=Source) as S:
        Exported = {Item["name"]: Item["expirationDate"] for Item in S.cookies.export()}
    assert [Exported[f"c{I}"] for I in range(3)] == Values


@RequiresNative
def TestJsonBodyHeaders():
    def Sent(Payload):
        return {Key.lower(): Value for Key, Value in Payload["headers"]}

    with yuke.Session() as S:
        Json = Sent(S.build_payload("POST", "http://x/", json={"a": 1}))
        assert Json["accept"] == "application/json" and Json["content-type"] == "application/json"
        Keys = [Key.lower() for Key, _ in S.build_payload("POST", "http://x/", json={})["headers"]]
        assert Keys.index("accept") == Keys.index("user-agent") + 1
        Form = Sent(S.build_payload("POST", "http://x/", data={"a": 1}))
        assert Form["accept"].startswith("text/html") and Form["content-type"] == "application/x-www-form-urlencoded"
        assert Sent(S.build_payload("GET", "http://x/"))["accept"].startswith("text/html")
        Own = Sent(S.build_payload("POST", "http://x/", json={}, headers={"Accept": "*/*"}))
        assert Own["accept"] == "*/*"
        S.headers["accept"] = "application/vnd.api+json"
        assert Sent(S.build_payload("POST", "http://x/", json={}))["accept"] == "application/vnd.api+json"
    with yuke.Session(use_profile_headers=False) as S:
        Json = Sent(S.build_payload("POST", "http://x/", json=[1]))
        assert Json["accept"] == "application/json" and Json["content-type"] == "application/json"


@RequiresNative
def TestLowerCaseSpellings():
    assert yuke.session is yuke.Session and yuke.asyncsession is yuke.AsyncSession and not hasattr(yuke, "async_session")
    with yuke.session(profile="Chrome144") as S:
        assert S.Profile == S.profile == "chrome_144"
        S.profile = "Firefox148"
        assert S.Profile == "firefox_148" and "Firefox/148" in S.headers["user-agent"]
        S.configure(profile="Chrome")
        assert S.Profile == yuke.Profile.Chrome
    with yuke.Session(Profile="Chrome144", profile="chrome_144") as S:
        assert S.Profile == "chrome_144"
    with pytest.raises(yuke.SessionConfigurationError, match="disagree"):
        yuke.Session(Profile="Chrome", profile="Firefox")
    assert "profile" in inspect.signature(yuke.get).parameters
    assert yuke.Session("Chrome144").Profile == "chrome_144"


# Header orders captured from real browsers (curl-impersonate tests/signatures, MIT).
Captured = {
    "chrome_154": ["sec-ch-ua", "sec-ch-ua-mobile", "sec-ch-ua-platform", "upgrade-insecure-requests", "user-agent",
                   "accept", "sec-fetch-site", "sec-fetch-mode", "sec-fetch-user", "sec-fetch-dest",
                   "accept-encoding", "accept-language", "priority"],
    "safari_15_6_1": ["user-agent", "accept", "accept-language", "accept-encoding"],
    "safari_ios_17_0": ["accept", "sec-fetch-site", "accept-encoding", "sec-fetch-mode", "user-agent",
                        "accept-language", "sec-fetch-dest"],
    "safari_ios_18_0": ["sec-fetch-dest", "user-agent", "accept", "sec-fetch-site", "sec-fetch-mode",
                        "accept-language", "priority", "accept-encoding"],
    "safari_ios_26_0": ["sec-fetch-dest", "user-agent", "accept", "sec-fetch-site", "sec-fetch-mode",
                        "accept-language", "priority", "accept-encoding"],
    "firefox_148": ["user-agent", "accept", "accept-language", "accept-encoding", "upgrade-insecure-requests",
                    "sec-fetch-dest", "sec-fetch-mode", "sec-fetch-site", "sec-fetch-user", "priority", "te"],
}


def TestProfileHeadersMatchCaptures():
    for Profile, Order in Captured.items():
        assert [Name for Name, _ in yuke.default_headers(Profile)] == Order, Profile
    Values = dict(yuke.default_headers("chrome_104"))
    assert Values["sec-ch-ua"] == '"Chromium";v="104", " Not A;Brand";v="99", "Google Chrome";v="104"'
    assert Values["accept"].endswith("signed-exchange;v=b3;q=0.9")
    assert dict(yuke.default_headers("chrome_110"))["accept"].endswith("signed-exchange;v=b3;q=0.7")
    assert "image/jxl," in yuke.BrowserHeaders.Chromium(158)[5][1]
    Ipad = dict(yuke.default_headers("safari_ipad_15_6"))["user-agent"]
    assert "Macintosh" in Ipad and "Mobile" not in Ipad
    assert "iPhone OS 18_6" in dict(yuke.default_headers("safari_ios_26_0"))["user-agent"]


def TestFormEncodedLikeBrowsers():
    assert EncodeBody({"a": "~*-._ '()!"})[0] == b"a=%7E*-._+%27%28%29%21"


@RequiresNative
def TestContentTypePlace():
    for Profile, Before, After in (("Chrome", "upgrade-insecure-requests", "user-agent"), ("Firefox", "accept-encoding", "upgrade-insecure-requests")):
        with yuke.Session(Profile=Profile) as S:
            Names = [K.lower() for K, _ in S.build_payload("POST", "https://example.com/", data={"a": 1})["headers"]]
        Index = Names.index("content-type")
        assert (Names[Index - 1], Names[Index + 1]) == (Before, After)


@RequiresNative
def TestExtensionOrderDefault():
    from yuke import Config

    def Sent(S):
        return Config.ToNative(S.Options)["random_tls_extension_order"]

    for Profile, Want in (("Chrome", True), ("OkHttp", True), ("Firefox", None), ("Safari", None), ("SafariIos", None)):
        with yuke.Session(Profile=Profile) as S:
            assert Sent(S) is Want, Profile
    with yuke.Session(Profile="Chrome") as S:
        S.Profile = "Firefox"  # the default follows the profile
        assert Sent(S) is None
        S.random_tls_extension_order = True  # an explicit value does not
        assert Sent(S) is True
    with pytest.raises(yuke.SessionConfigurationError):
        yuke.Session(random_tls_extension_order="yes")


@RequiresNative
def TestClientHintValues():
    def Hints(**Options):
        with yuke.Session(**Options) as S:
            return dict(S.build_payload("GET", "https://example.com/").get("client_hints", []))

    Chrome = Hints(Profile="Chrome159")
    assert Chrome["sec-ch-ua-full-version-list"] == '"Google Chrome";v="159.0.8154.113", "Not/A)Brand";v="8.0.0.0", "Chromium";v="159.0.8154.113"'
    assert Chrome["sec-ch-ua-platform-version"] == '"19.0.0"' and Chrome["dpr"] == "1"
    assert "sec-ch-ua-form-factors" not in Hints(Profile="Chrome120")
    assert not Hints(Profile="Firefox") and not Hints(Profile="Safari") and not Hints(Profile="Chrome", client_hints=False)
    Own = Hints(client_hints={"DPR": "1.25", "rtt": None})
    assert Own["dpr"] == "1.25" and "rtt" not in Own and Own["ect"] == "4g"
    Mac = Hints(headers={"sec-ch-ua-platform": '"macOS"'})  # no Windows details for another platform
    assert "sec-ch-ua-platform-version" not in Mac and "sec-ch-ua-full-version-list" in Mac
    with pytest.raises(TypeError):
        yuke.Session(client_hints="yes")
