"""Values of the client hints Chrome sends to sites that ask for them (``Accept-CH``)."""

from __future__ import annotations

import re
from typing import Any, List, Mapping, Optional, Tuple, Union

ClientHintsType = Union[bool, Mapping[str, Optional[str]]]

# Last stable Windows build of each version (versionhistory.googleapis.com, 2026-12-29).
Builds = {
    103: "5060.134", 104: "5112.102", 105: "5195.128", 106: "5249.121", 107: "5304.123", 108: "5359.126",
    109: "5414.122", 110: "5481.180", 111: "5563.149", 112: "5615.140", 113: "5672.129", 114: "5735.248",
    115: "5790.173", 116: "5845.190", 117: "5938.152", 118: "5993.120", 119: "6045.202", 120: "6099.227",
    121: "6167.189", 122: "6261.131", 123: "6312.124", 124: "6367.210", 125: "6422.176", 126: "6478.185",
    127: "6533.122", 128: "6613.139", 129: "6668.103", 130: "6723.119", 131: "6778.267", 132: "6834.197",
    133: "6943.143", 134: "6998.179", 135: "7049.117", 136: "7103.116", 137: "7151.122", 138: "7204.185",
    139: "7258.157", 140: "7339.210", 141: "7390.125", 142: "7444.177", 143: "7499.194", 144: "7559.135",
    145: "7632.162", 146: "7680.180", 147: "7727.139", 148: "7778.218", 149: "7827.201", 150: "7871.189",
    151: "7922.176", 152: "7977.85", 153: "8010.55", 154: "8037.100", 155: "8059.86", 156: "8078.82",
    157: "8103.81", 158: "8127.110", 159: "8154.113", 160: "8195.45",
}

# Hints newer than the oldest profile, by the Chrome version that introduced them.
Since = {
    "sec-ch-prefers-reduced-motion": 108,
    "sec-ch-prefers-reduced-transparency": 119,
    "sec-ch-ua-form-factors": 124,
}


def ProfileHints(Profile: Optional[str], Headers: Mapping[str, str], Setting: ClientHintsType) -> List[Tuple[str, str]]:
    """Every hint this session could send. The version hints follow the ``sec-ch-ua``
    that is really sent; ``Setting`` (a mapping) overrides values, ``None`` removes one.
    Empty for browsers without client hints and when ``Setting`` is False."""
    Match = re.match(r"chrome_(\d+)", Profile or "")
    Brands = Headers.get("sec-ch-ua")
    if Setting is False or not Match or not Brands:
        return []
    Major = int(Match.group(1))
    Out = {
        "device-memory": "8", "sec-ch-device-memory": "8", "dpr": "1", "sec-ch-dpr": "1",
        "viewport-width": "1920", "sec-ch-viewport-width": "1920", "sec-ch-viewport-height": "945",
        "rtt": "50", "downlink": "10", "ect": "4g",
        "sec-ch-prefers-color-scheme": "light", "sec-ch-prefers-reduced-motion": "no-preference",
        "sec-ch-prefers-reduced-transparency": "no-preference",
    }
    Build = Builds.get(Major)
    if Build and f'"Chromium";v="{Major}"' in Brands:
        Full = f"{Major}.0.{Build}"
        Out["sec-ch-ua-full-version"] = f'"{Full}"'
        Out["sec-ch-ua-full-version-list"] = re.sub(
            r'v="(\d+)"', lambda M: f'v="{Full}"' if M.group(1) == str(Major) else f'v="{M.group(1)}.0.0.0"', Brands)
    if Headers.get("sec-ch-ua-platform") == '"Windows"' and Headers.get("sec-ch-ua-mobile", "?0") == "?0":
        # 19.0.0 and 15.0.0 are Windows 11 releases
        Out.update({
            "sec-ch-ua-arch": '"x86"', "sec-ch-ua-bitness": '"64"', "sec-ch-ua-wow64": "?0", "sec-ch-ua-model": '""',
            "sec-ch-ua-platform-version": '"19.0.0"' if Major >= 142 else '"15.0.0"', "sec-ch-ua-form-factors": '"Desktop"',
        })
    Out = {Name: Value for Name, Value in Out.items() if Major >= Since.get(Name, 0)}
    if isinstance(Setting, Mapping):
        for Name, Value in Setting.items():
            Out.pop(Name.lower(), None)
            if Value is not None:
                Out[Name.lower()] = str(Value)
    return list(Out.items())


def CheckSetting(Setting: Any) -> ClientHintsType:
    if isinstance(Setting, (bool, Mapping)):
        return Setting
    raise TypeError(f"client_hints must be True, False or a mapping of hint values, got {Setting!r}")
