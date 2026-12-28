"""Default navigation headers for every built-in profile, in browser order."""

from __future__ import annotations

import re
from typing import List, Optional, Tuple

from . import Native
from .profiles import ResolveProfile

HeaderList = List[Tuple[str, str]]

ChromeAccept = (
    "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,"
    "*/*;q=0.8,application/signed-exchange;v=b3;q=0.7"
)
# Chrome 155+ advertises JPEG XL; Chrome 107 and older weighted signed exchanges q=0.9.
ChromeAcceptJxl = ChromeAccept.replace("image/avif,", "image/jxl,image/avif,")
ChromeAcceptOld = ChromeAccept.replace("v=b3;q=0.7", "v=b3;q=0.9")
# sec-ch-ua from captures where Chrome did not yet use today's GREASE algorithm.
LegacyBrands = {
    103: '".Not/A)Brand";v="99", "Google Chrome";v="103", "Chromium";v="103"',
    104: '"Chromium";v="104", " Not A;Brand";v="99", "Google Chrome";v="104"',
}
PlainAccept = "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
GreaseChars = [" ", "(", ":", "-", ".", "/", ")", ";", "=", "?", "_"]
GreaseVersions = ["8", "99", "24"]
BrandOrders = [(0, 1, 2), (0, 2, 1), (1, 0, 2), (1, 2, 0), (2, 0, 1), (2, 1, 0)]
OperaChromium = {89: 103, 90: 104, 91: 105}
AppNames = {"zalando": "Zalando", "nike": "Nike", "mms": "MMS", "mesh": "Mesh", "confirmed": "Confirmed"}


def BrandList(Seed: int, Brand: str, BrandVersion: int, ChromiumVersion: int) -> str:
    """``sec-ch-ua`` value, generated with Chromium's GREASE brand algorithm."""
    Grease = (f"Not{GreaseChars[Seed % 11]}A{GreaseChars[(Seed + 1) % 11]}Brand", GreaseVersions[Seed % 3])
    Slots: List[Optional[Tuple[str, str]]] = [None, None, None]
    Order = BrandOrders[Seed % 6]
    Slots[Order[0]] = Grease
    Slots[Order[1]] = ("Chromium", str(ChromiumVersion))
    Slots[Order[2]] = (Brand, str(BrandVersion))
    return ", ".join(f'"{Name}";v="{Version}"' for Name, Version in Slots if Name)


def Chromium(Major: int, Brand: str = "Google Chrome", BrandVersion: Optional[int] = None, Suffix: str = "") -> HeaderList:
    UserAgent = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
        f"Chrome/{Major}.0.0.0 Safari/537.36{Suffix}"
    )
    Brands = LegacyBrands.get(Major) if Brand == "Google Chrome" else None
    if Brand == "Google Chrome" and Major <= 102:
        Brands = f'" Not A;Brand";v="99", "Chromium";v="{Major}", "Google Chrome";v="{Major}"'
    Accept = ChromeAcceptJxl if Major >= 155 else ChromeAcceptOld if Major <= 107 else ChromeAccept
    Headers: HeaderList = [
        ("sec-ch-ua", Brands or BrandList(Major, Brand, BrandVersion or Major, Major)),
        ("sec-ch-ua-mobile", "?0"),
        ("sec-ch-ua-platform", '"Windows"'),
        ("upgrade-insecure-requests", "1"),
        ("user-agent", UserAgent),
        ("accept", Accept),
        ("sec-fetch-site", "none"),
        ("sec-fetch-mode", "navigate"),
        ("sec-fetch-user", "?1"),
        ("sec-fetch-dest", "document"),
        ("accept-encoding", "gzip, deflate, br, zstd" if Major >= 123 else "gzip, deflate, br"),
        ("accept-language", "en-US,en;q=0.9"),
    ]
    if Major >= 124:
        Headers.append(("priority", "u=0, i"))
    return Headers


def Firefox(Major: int) -> HeaderList:
    Headers: HeaderList = [
        ("user-agent", f"Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:{Major}.0) Gecko/20100101 Firefox/{Major}.0"),
        ("accept", PlainAccept if Major >= 128 else "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8"),
        ("accept-language", "en-US,en;q=0.5"),
        ("accept-encoding", "gzip, deflate, br, zstd" if Major >= 126 else "gzip, deflate, br"),
        ("upgrade-insecure-requests", "1"),
        ("sec-fetch-dest", "document"),
        ("sec-fetch-mode", "navigate"),
        ("sec-fetch-site", "none"),
        ("sec-fetch-user", "?1"),
    ]
    if Major >= 128:
        Headers.append(("priority", "u=0, i"))
    Headers.append(("te", "trailers"))
    return Headers


def Safari(Version: str, Device: str) -> HeaderList:
    """Safari's navigation headers. Captured orders: up to 16.3 no Fetch Metadata
    (UA, accept, language, encoding); 16.4-17 the 17.x order; 18+ the 18.x order
    with priority. iPadOS Safari asks for the desktop site, so it sends the Mac UA."""
    Parts = [int(Part) for Part in Version.split(".")]
    Major = Parts[0]
    if Device == "ipad":
        Device = "mac"
    if Device == "mac":
        UserAgent = (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
            f"(KHTML, like Gecko) Version/{Version} Safari/605.1.15"
        )
    else:
        OsVersion = "18_6" if Major >= 26 else Version.replace(".", "_")
        UserAgent = (
            f"Mozilla/5.0 (iPhone; CPU iPhone OS {OsVersion} like Mac OS X) AppleWebKit/605.1.15 "
            f"(KHTML, like Gecko) Version/{Version} Mobile/15E148 Safari/604.1"
        )
    Language = ("accept-language", "en-US,en;q=0.9")
    Encoding = ("accept-encoding", "gzip, deflate, br, zstd" if Major >= 26 else "gzip, deflate, br")
    if Parts[:2] < [16, 4]:
        return [("user-agent", UserAgent), ("accept", PlainAccept), Language, Encoding]
    if Major < 18:
        return [
            ("accept", PlainAccept),
            ("sec-fetch-site", "none"),
            Encoding,
            ("sec-fetch-mode", "navigate"),
            ("user-agent", UserAgent),
            Language,
            ("sec-fetch-dest", "document"),
        ]
    return [
        ("sec-fetch-dest", "document"),
        ("user-agent", UserAgent),
        ("accept", PlainAccept),
        ("sec-fetch-site", "none"),
        ("sec-fetch-mode", "navigate"),
        Language,
        ("priority", "u=0, i"),
        Encoding,
    ]


def MobileApp(App: str, Platform: str) -> HeaderList:
    if Platform == "android":
        UserAgent = f"{App}/1.0 (Android 14) okhttp/4.12.0"
    else:
        UserAgent = f"{App}/1.0 CFNetwork/1568.100.1 Darwin/24.0.0"
    return [
        ("accept", "*/*"),
        ("accept-language", "en-US,en;q=0.9"),
        ("accept-encoding", "gzip, deflate, br"),
        ("user-agent", UserAgent),
    ]


def OkHttp() -> HeaderList:
    return [
        ("user-agent", "okhttp/4.12.0"),
        ("accept-encoding", "gzip"),
    ]


def ProfileVersion(Name: str) -> str:
    Match = re.search(r"(\d+(?:_\d+)*)", Name)
    return Match.group(1).replace("_", ".") if Match else ""


def default_headers(profile: str) -> List[Tuple[str, str]]:
    """Default headers (and their order) for a built-in profile: what the
    browser sends when it opens a page. Unknown names get Chrome's headers.

    >>> dict(default_headers("firefox_148"))["user-agent"]
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:148.0) Gecko/20100101 Firefox/148.0'
    """
    Name = ResolveProfile(profile).lower().replace("_psk", "").replace("_pq", "")
    Family = Name.split("_", 1)[0]
    Version = ProfileVersion(Name)
    Major = int(Version.split(".")[0]) if Version else 0

    if Family == "chrome" and Major:
        return Chromium(Major)
    if Family == "brave" and Major:
        return Chromium(Major, "Brave")
    if Family == "opera" and Major:
        Base = OperaChromium.get(Major, Major + 14)
        return Chromium(Base, "Opera", Major, f" OPR/{Major}.0.0.0")
    if Family == "firefox" and Major:
        return Firefox(Major)
    if Family == "safari":
        if "_ios_" in Name:
            return Safari(Version, "iphone")
        if "_ipad_" in Name:
            return Safari(Version, "ipad")
        return Safari(Version, "mac")
    if Family == "okhttp4":
        return OkHttp()
    if Family in AppNames:
        return MobileApp(AppNames[Family], "android" if "android" in Name else "ios")
    if Family == "cloudscraper":
        return Chromium(120)
    return Chromium(154)


def profile_pseudo_header_order(profile: str) -> List[str]:
    """HTTP/2 pseudo header order a profile sends: ``profile_pseudo_header_order("Firefox")``."""
    return Native.PseudoHeaderOrder(ResolveProfile(profile))
