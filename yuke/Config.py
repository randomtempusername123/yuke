"""Session options: defaults, normalization, validation and the native config."""

from __future__ import annotations

import warnings
from typing import Any, Dict, List, Literal, Mapping, Optional, Sequence, Union

from . import Native
from .exceptions import SessionConfigurationError
from .profiles import PROFILES_WITH_H3_ALPN, PROFILES_WITH_HTTP3_SETTINGS, DefaultProfile, ResolveProfile, ValidateIdentifier

HttpVersion = Literal["auto", "1.1", "2", "3"]
HttpVersionInput = Union[HttpVersion, Literal["h1", "h2", "h3", "quic", "1", "http/1.1"], int, float, None]

HttpVersionAliases = {
    "auto": "auto", "none": "auto", "": "auto",
    "1": "1.1", "1.1": "1.1", "h1": "1.1", "http/1.1": "1.1", "http1": "1.1",
    "2": "2", "2.0": "2", "h2": "2", "http/2": "2", "http2": "2",
    "3": "3", "3.0": "3", "h3": "3", "quic": "3", "http/3": "3", "http3": "3",
}

LowLevelFlags = ("force_http1", "disable_http3", "with_protocol_racing")

CustomTlsOptions = (
    "supported_signature_algorithms", "supported_delegated_credentials_algorithms", "supported_versions",
    "key_share_curves", "alpn_protocols", "alps_protocols", "cert_compression_algos", "ech_candidate_payloads",
    "ech_candidate_cipher_suites", "record_size_limit", "trust_anchors_payload", "h2_settings", "h2_settings_order",
    "connection_flow", "priority_frames", "header_priority",
)

NativeCustomNames = {
    "supported_signature_algorithms": "signature_algorithms",
    "supported_delegated_credentials_algorithms": "delegated_credentials",
    "supported_versions": "supported_versions",
    "key_share_curves": "key_share_curves",
    "alpn_protocols": "alpn",
    "alps_protocols": "alps",
    "cert_compression_algos": "cert_compression_algos",
    "ech_candidate_payloads": "ech_candidate_payloads",
    "record_size_limit": "record_size_limit",
    "trust_anchors_payload": "trust_anchors_payload",
    "h2_settings": "h2_settings",
    "h2_settings_order": "h2_settings_order",
    "connection_flow": "connection_flow",
}

Defaults: Dict[str, Any] = {
    "client_identifier": None,
    "ja3_string": None,
    "fill_custom_with_chrome_defaults": True,
    **{Name: None for Name in CustomTlsOptions},
    "pseudo_header_order": None,
    "timeout": 30.0,
    "follow_redirects": True,
    "max_redirects": 30,
    "proxy": None,
    "verify": True,
    "certificate_pinning": None,
    "http_version": "auto",
    "random_tls_extension_order": True,
    "disable_ipv6": False,
    "disable_ipv4": False,
    "disable_session_tickets": False,
    "server_name_overwrite": None,
    "local_address": None,
}

PseudoNames = {"m": ":method", "a": ":authority", "s": ":scheme", "p": ":path"}


def normalize_http_version(value: HttpVersionInput) -> str:
    """``1``/``"h1"`` -> ``"1.1"``, ``2``/``"h2"`` -> ``"2"``, ``3``/``"h3"``/``"quic"`` -> ``"3"``, ``None`` -> ``"auto"``."""
    Key = "auto" if value is None else str(value).strip().lower()
    if Key not in HttpVersionAliases:
        raise SessionConfigurationError(
            f"http_version must be one of 'auto', '1.1', '2', '3' (or 1/'h1', 2/'h2', 3/'h3'/'quic'), got {value!r}"
        )
    return HttpVersionAliases[Key]


def NormalizePseudo(Order: Union[str, Sequence[str], None]) -> Optional[List[str]]:
    if not Order:
        return None
    Items = Order.replace(" ", "").split(",") if isinstance(Order, str) else list(Order)
    Out = []
    for Item in Items:
        Key = Item.strip().lstrip(":").lower()
        Full = PseudoNames.get(Key) or f":{Key}"
        if Full not in PseudoNames.values():
            raise SessionConfigurationError(f"unknown pseudo header {Item!r}; use m, a, s, p")
        Out.append(Full)
    if sorted(Out) != sorted(PseudoNames.values()):
        raise SessionConfigurationError("pseudo_header_order must list :method, :authority, :scheme and :path once each")
    return Out


def ShortPseudo(Order: Sequence[str]) -> str:
    return ",".join(Item.lstrip(":")[0] for Item in Order)


def TimeoutMs(Timeout: Any) -> int:
    if Timeout is None:
        return 0
    if isinstance(Timeout, (tuple, list)):
        Timeout = sum(Part for Part in Timeout if Part)
    Seconds = float(Timeout)
    if Seconds < 0:
        raise SessionConfigurationError("timeout must be >= 0 or None")
    return max(1, int(Seconds * 1000))


def HttpVersionFromFlags(Changes: Mapping[str, Any]) -> Optional[str]:
    Flags = [Name for Name in LowLevelFlags if Changes.get(Name)]
    if len(Flags) > 1:
        raise SessionConfigurationError(f"{' and '.join(Flags)} contradict each other")
    if "http_version" in Changes and any(Name in Changes for Name in LowLevelFlags):
        raise SessionConfigurationError(
            "use either http_version or force_http1 / disable_http3 / with_protocol_racing, not both in one call"
        )
    if Flags:
        return {"force_http1": "1.1", "disable_http3": "2", "with_protocol_racing": "3"}[Flags[0]]
    if any(Name in Changes for Name in LowLevelFlags):
        return "auto"
    return None


def CheckTransport(Version: str, Proxy: Optional[str], Identifier: Optional[str], Custom: bool) -> None:
    if Version == "3" and Proxy and not Proxy.lower().startswith("socks5"):
        raise SessionConfigurationError(
            "HTTP/3 runs over UDP and needs a socks5:// proxy; with an "
            f"{Proxy.split('://', 1)[0]}:// proxy QUIC would bypass it and expose your real IP"
        )
    if Version == "2" and Identifier in PROFILES_WITH_H3_ALPN:
        warnings.warn(
            f"http_version='2' removes h3 from the ALPN/ALPS of {Identifier}: its ClientHello no longer matches the profile",
            stacklevel=4,
        )
    if Version == "3" and (Custom or Identifier not in PROFILES_WITH_HTTP3_SETTINGS):
        warnings.warn(
            f"{Identifier or 'custom ja3'} has no browser HTTP/3 settings: TLS matches the profile, "
            "QUIC/h3 parameters are the library defaults "
            f"(browser-exact h3: {', '.join(sorted(PROFILES_WITH_HTTP3_SETTINGS))})",
            stacklevel=4,
        )


def ApplyProfileAlias(Changes: Mapping[str, Any]) -> Dict[str, Any]:
    Changes = dict(Changes)
    Alias = Changes.pop("Profile", None)
    if Alias is None:
        return Changes
    Resolved = ResolveProfile(str(Alias))
    Given = Changes.get("client_identifier")
    if Given and Given != Resolved:
        raise SessionConfigurationError(
            f"Profile={Alias!r} and client_identifier={Given!r} disagree: pass only one of them"
        )
    Changes["client_identifier"] = Resolved
    return Changes


def Validate(Options: Dict[str, Any], Changes: Mapping[str, Any]) -> Dict[str, Any]:
    """Merge ``Changes`` into ``Options`` and return the validated result."""
    Changes = ApplyProfileAlias(Changes)
    Result = dict(Options)
    FromFlags = HttpVersionFromFlags(Changes)
    for Key, Value in Changes.items():
        if Key not in LowLevelFlags:
            Result[Key] = Value
    if FromFlags is not None:
        Result["http_version"] = FromFlags
    Result["http_version"] = normalize_http_version(Result["http_version"])

    if "ja3_string" in Changes and Changes["ja3_string"] and "client_identifier" not in Changes:
        Result["client_identifier"] = None
    if "client_identifier" in Changes and Changes["client_identifier"] and "ja3_string" not in Changes:
        Result["ja3_string"] = None
    Identifier, Ja3 = Result["client_identifier"], Result["ja3_string"]
    if Identifier and Ja3:
        raise SessionConfigurationError("client_identifier and ja3_string are mutually exclusive")
    CustomSet = [Name for Name in CustomTlsOptions if Result.get(Name) not in (None, [], {}, "", 0)]
    if CustomSet and not Ja3:
        raise SessionConfigurationError(f"{', '.join(CustomSet)} only apply to a custom client: pass ja3_string=...")
    if Ja3 and len(Ja3.split(",")) != 5:
        raise SessionConfigurationError("ja3_string must have 5 comma separated fields: version,ciphers,extensions,curves,points")
    if not Ja3:
        Result["client_identifier"] = ValidateIdentifier(Identifier or DefaultProfile)
        Identifier = Result["client_identifier"]

    ProfileChanged = "client_identifier" in Changes or "ja3_string" in Changes
    if ProfileChanged and "pseudo_header_order" not in Changes:
        Result["pseudo_header_order"] = None
    Pseudo = NormalizePseudo(Result["pseudo_header_order"])
    if not Ja3:
        Expected = Native.profile_pseudo_header_order(Identifier)
        if Pseudo and Expected and Pseudo != Expected:
            raise SessionConfigurationError(
                f"{Identifier} sends pseudo headers as {ShortPseudo(Expected)}, got {ShortPseudo(Pseudo)}. "
                "The order is part of the profile's fingerprint; use ja3_string=... for a custom order."
            )
        Pseudo = Expected or Pseudo
    elif not Pseudo:
        Pseudo = list(PseudoNames.values())
    Result["pseudo_header_order"] = Pseudo

    if Result["disable_ipv4"] and Result["disable_ipv6"]:
        raise SessionConfigurationError("disable_ipv4 and disable_ipv6 cannot both be set")
    if Result["certificate_pinning"] and not Result["verify"]:
        raise SessionConfigurationError("certificate_pinning needs certificate verification: remove verify=False")
    if Result["max_redirects"] is not None and Result["max_redirects"] < 0:
        raise SessionConfigurationError("max_redirects must be >= 0")
    TimeoutMs(Result["timeout"])
    if any(Key in Changes for Key in ("http_version", "proxy", "client_identifier", "ja3_string", *LowLevelFlags)):
        CheckTransport(Result["http_version"], Result["proxy"], Identifier, bool(Ja3))
    return Result


def PriorityParam(Value: Mapping[str, Any]) -> Dict[str, Any]:
    return {
        "streamDep": int(Value.get("streamDep", Value.get("stream_dep", 0))),
        "exclusive": bool(Value.get("exclusive", False)),
        "weight": int(Value.get("weight", 0)),
    }


def ToNative(Options: Mapping[str, Any]) -> Dict[str, Any]:
    Custom: Optional[Dict[str, Any]] = None
    if Options["ja3_string"]:
        Custom = {"ja3": Options["ja3_string"], "no_chrome_defaults": not Options["fill_custom_with_chrome_defaults"]}
        for Public, Internal in NativeCustomNames.items():
            if Options.get(Public):
                Custom[Internal] = Options[Public]
        if Options.get("ech_candidate_cipher_suites"):
            Custom["ech_candidate_cipher_suites"] = [list(Pair) for Pair in Options["ech_candidate_cipher_suites"]]
        if Options.get("priority_frames"):
            Custom["priority_frames"] = [
                {"streamID": int(Frame.get("streamID", Frame.get("stream_id", 0))),
                 "priorityParam": PriorityParam(Frame.get("priorityParam", Frame.get("priority_param", {})))}
                for Frame in Options["priority_frames"]
            ]
        if Options.get("header_priority"):
            Custom["header_priority"] = PriorityParam(Options["header_priority"])
    Version = Options["http_version"]
    return {
        "profile": "" if Custom else Options["client_identifier"],
        "custom": Custom,
        "http_version": "" if Version == "auto" else Version,
        "proxy": Options["proxy"] or "",
        "insecure_skip_verify": not Options["verify"],
        "random_tls_extension_order": Options["random_tls_extension_order"],
        "disable_ipv6": Options["disable_ipv6"],
        "disable_ipv4": Options["disable_ipv4"],
        "disable_session_tickets": Options["disable_session_tickets"],
        "server_name_overwrite": Options["server_name_overwrite"] or "",
        "local_address": Options["local_address"] or "",
        "certificate_pins": {Host: list(Pins) for Host, Pins in (Options["certificate_pinning"] or {}).items()} or None,
        "pseudo_header_order": Options["pseudo_header_order"],
        "timeout_ms": TimeoutMs(Options["timeout"]),
        "follow_redirects": Options["follow_redirects"],
        "max_redirects": 30 if Options["max_redirects"] is None else Options["max_redirects"],
    }
