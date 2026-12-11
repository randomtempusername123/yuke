"""Fingerprint tests against https://tls.peet.ws (real tls-client build + network)."""

import os

import pytest

import yuke
from conftest import RequiresTlsClient

pytestmark = RequiresTlsClient


def HeaderName(Line):
    if Line.startswith(":"):
        return ":" + Line[1:].split(":", 1)[0].strip()
    return Line.split(":", 1)[0].strip().lower()


def SentHeaders(Data):
    if Data.get("http2"):
        for Frame in Data["http2"]["sent_frames"]:
            if Frame["frame_type"] == "HEADERS":
                return [HeaderName(Line) for Line in Frame["headers"]]
    return [HeaderName(Line) for Line in Data["http1"]["headers"]]


def Pseudo(Data):
    return Data["http2"]["akamai_fingerprint"].rsplit("|", 1)[1]


def StripGrease(Ja3):
    def IsGrease(Value):
        Value = int(Value)
        return Value & 0x0F0F == 0x0A0A and Value >> 8 == Value & 0xFF

    Fields = Ja3.split(",")
    Lists = ["-".join(Item for Item in Field.split("-") if Item and not IsGrease(Item)) for Field in Fields[1:4]]
    return ",".join([Fields[0], *Lists, Fields[4]])


def TestDefaultProfile(Peet):
    with yuke.Session() as S:
        Data = S.get(Peet).json()
    assert Data["http_version"] == "h2"
    assert Data["tls"]["ja4"].startswith("t13d")
    assert Pseudo(Data) == "m,a,s,p"
    Sent = [Name for Name in SentHeaders(Data) if not Name.startswith(":") and Name != "cookie"]
    assert Sent == [Name for Name, _ in yuke.default_headers("chrome_154")]


def TestCallerOrderWins(Peet):
    with yuke.Session() as S:
        S.headers.update({"accept-language": "de-DE", "user-agent": S.headers["user-agent"]})
        Sent = SentHeaders(S.get(Peet).json())
        assert Sent.index("accept-language") < Sent.index("user-agent")
        Sent = SentHeaders(S.get(Peet, header_order=["user-agent", "accept"]).json())
        assert [Name for Name in Sent if not Name.startswith(":")][:2] == ["user-agent", "accept"]


@pytest.mark.parametrize("Identifier, Order", [("chrome_154", "m,a,s,p"), ("firefox_148", "m,p,a,s")])
def TestPseudoHeaderOrderFromProfile(Peet, Identifier, Order):
    with yuke.Session(Identifier) as S:
        assert Pseudo(S.get(Peet).json()) == Order


def TestHttp11ChangesAlpn(Peet):
    with yuke.Session(http_version="1.1") as S:
        Data = S.get(Peet).json()
    assert Data["http_version"].upper().startswith("HTTP/1.1")
    assert Data["tls"]["ja4"][8:10] == "h1"


def TestRandomExtensionOrderKeepsJa4(Peet):
    with yuke.Session() as S:
        First = S.get(Peet).json()["tls"]
        S.reset_connection()
        Second = S.get(Peet).json()["tls"]
    assert First["ja4"] == Second["ja4"]


def TestBareChromeJa3MatchesProfile(Peet):
    with yuke.Session(yuke.Profile.Chrome) as S:
        Reference = S.get(Peet).json()["tls"]
    with yuke.Session(ja3_string=StripGrease(Reference["ja3"])) as S:
        Custom = S.get(Peet).json()["tls"]
    assert Custom["ja4"] == Reference["ja4"]
    assert Custom["peetprint_hash"] == Reference["peetprint_hash"]


@pytest.mark.skipif(not os.environ.get("YUKE_HTTP3_TESTS"), reason="set YUKE_HTTP3_TESTS=1 (needs UDP)")
def TestHttp3Racing():
    with yuke.Session(yuke.Profile.Chrome144, http_version=3) as S:
        S.get("https://cloudflare-quic.com/")
        assert S.get("https://cloudflare-quic.com/").http_version == "3"
