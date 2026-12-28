#!/usr/bin/env python3
"""Generate the explicit signatures of Session, AsyncSession and the module
helpers (between the GENERATED markers of sessions.py, aio.py and api.py).

    python tools/GenMethods.py
"""

import re
from pathlib import Path

Root = Path(__file__).resolve().parents[1]

SessionOptions = [
    ("Profile", "Optional[ProfileChoice]", "None", "Browser profile by name: ``\"Chrome\"`` (newest), ``\"Firefox148\"``, ``\"SafariIos26_0\"``, ... Default: newest Chrome."),
    ("profile", "Optional[ProfileChoice]", "None", "Same as ``Profile`` (lower-case spelling)."),
    ("ja3_string", "Optional[str]", "None", "Custom client from a JA3 string instead of a profile."),
    ("fill_custom_with_chrome_defaults", "bool", "True", "Fill unset custom TLS fields with Chrome 159 values and restore GREASE."),
    ("supported_signature_algorithms", "Optional[Sequence[str]]", "None", "Custom client: signature algorithms."),
    ("supported_delegated_credentials_algorithms", "Optional[Sequence[str]]", "None", "Custom client: delegated credentials algorithms."),
    ("supported_versions", "Optional[Sequence[str]]", "None", "Custom client: TLS versions, e.g. ``['GREASE', '1.3', '1.2']``."),
    ("key_share_curves", "Optional[Sequence[str]]", "None", "Custom client: key shares, e.g. ``['GREASE', 'X25519MLKEM768', 'X25519']``."),
    ("alpn_protocols", "Optional[Sequence[str]]", "None", "Custom client: ALPN protocols."),
    ("alps_protocols", "Optional[Sequence[str]]", "None", "Custom client: ALPS protocols."),
    ("cert_compression_algos", "Optional[Sequence[str]]", "None", "Custom client: ``brotli``, ``zlib``, ``zstd``."),
    ("ech_candidate_payloads", "Optional[Sequence[int]]", "None", "Custom client: GREASE ECH payload lengths."),
    ("ech_candidate_cipher_suites", "Optional[Sequence[Tuple[str, str]]]", "None", "Custom client: ``[(kdf, aead)]``."),
    ("record_size_limit", "Optional[int]", "None", "Custom client: record_size_limit value."),
    ("trust_anchors_payload", "Optional[str]", "None", "Custom client: hex payload of extension 51764 (default: Chrome's)."),
    ("h2_settings", "Optional[Mapping[str, int]]", "None", "Custom client: HTTP/2 SETTINGS by name."),
    ("h2_settings_order", "Optional[Sequence[str]]", "None", "Custom client: order of the SETTINGS."),
    ("connection_flow", "Optional[int]", "None", "Custom client: HTTP/2 WINDOW_UPDATE increment."),
    ("priority_frames", "Optional[Sequence[Mapping[str, Any]]]", "None", "Custom client: HTTP/2 PRIORITY frames."),
    ("header_priority", "Optional[Mapping[str, Any]]", "None", "Custom client: priority of the HEADERS frame."),
    ("pseudo_header_order", "Union[str, Sequence[str], None]", "None", "HTTP/2 pseudo header order (``'m,a,s,p'``). Default: the profile's."),
    ("headers", "HeadersType", "None", "Headers for every request; merged into the profile's default headers in your order."),
    ("header_order", "Optional[Sequence[str]]", "None", "Explicit header order; other headers follow."),
    ("use_profile_headers", "bool", "True", "Start from the profile's browser headers (user-agent, sec-ch-ua, accept, ...)."),
    ("client_hints", "ClientHintsType", "True", "Answer ``Accept-CH`` / ``Critical-CH`` like Chrome. A mapping sets values (``{'dpr': '1.25'}``), False turns it off."),
    ("cookies", "Optional[CookieSource]", "None", "Initial cookies: browser export, path, JSON, mapping or ``'a=1; b=2'``."),
    ("timeout", "TimeoutType", "30.0", "Seconds for the whole request including redirects; ``None`` = no timeout."),
    ("follow_redirects", "bool", "True", "Follow 3xx responses."),
    ("max_redirects", "int", "30", "Redirect limit (``TooManyRedirects`` when exceeded)."),
    ("redirect_referer", "bool", "False", "On a redirect, send ``Referer`` with the previous URL (full URL within a site, only the origin across sites). Chrome does not."),
    ("proxy", "Optional[str]", "None", "``socks5://user:pass@host:1080``, ``http://host:8080`` (http, https, socks5, socks5h)."),
    ("retry", "int", "0", "Retry this many extra times after Timeout, ConnectionError, ProxyError or TLSError."),
    ("verify", "bool", "True", "Verify TLS certificates."),
    ("certificate_pinning", "Optional[Mapping[str, Sequence[str]]]", "None", "``{host: [base64 SPKI sha256]}``; ``*.host`` covers subdomains."),
    ("http_version", "HttpVersionInput", '"auto"', "``'auto'``, ``'1.1'``, ``'2'`` or ``'3'`` (also 1/'h1', 2/'h2', 3/'h3'/'quic')."),
    ("force_http1", "bool", "False", "Low-level: same as ``http_version='1.1'``."),
    ("disable_http3", "bool", "False", "Low-level: same as ``http_version='2'``."),
    ("with_protocol_racing", "bool", "False", "Low-level: same as ``http_version='3'``."),
    ("random_tls_extension_order", "Union[bool, str, None]", '"auto"', "Shuffle TLS extensions per connection. ``'auto'``: yes, except Firefox and Safari, which keep their own order; None: only where the browser does (Chromium 110+)."),
    ("disable_ipv6", "bool", "False", "Connect over IPv4 only."),
    ("disable_ipv4", "bool", "False", "Connect over IPv6 only."),
    ("disable_session_tickets", "bool", "False", "Do not resume TLS sessions."),
    ("server_name_overwrite", "Optional[str]", "None", "Send this SNI instead of the URL host."),
    ("local_address", "Optional[str]", "None", "Local IP (or ``IP:port``) to connect from."),
]

RequestParams = [
    ("params", "ParamsType", "None", "Query string parameters."),
    ("headers", "HeadersType", "None", "Headers for this request, merged into the session headers in your order; ``None`` removes one."),
    ("cookies", "CookiesType", "None", "Cookies for this request only; override jar cookies with the same name."),
    ("timeout", "TimeoutType", "UNSET", "Seconds; ``None`` = no timeout. Default: the session's."),
    ("allow_redirects", "Optional[bool]", "None", "Follow redirects. Default: the session's ``follow_redirects``."),
    ("max_redirects", "Optional[int]", "None", "Redirect limit for this request."),
    ("proxy", "Optional[str]", "UNSET", "Proxy for this request, e.g. ``socks5://user:pass@host:1080``; ``None`` = direct."),
    ("retry", "Optional[int]", "None", "Extra attempts after Timeout / ConnectionError / ProxyError / TLSError. Default: the session's."),
    ("http_version", "HttpVersionInput", "None", "HTTP version for this request only."),
    ("header_order", "Optional[Sequence[str]]", "None", "Header order for this request."),
    ("host_override", "Optional[str]", "None", "Host header to send instead of the URL host."),
]
BodyParams = [
    ("data", "DataType", "None", "Body: mapping or pairs (form), str, bytes or a file object."),
    ("json", "Any", "None", "Body serialized as compact JSON."),
    ("files", "FilesType", "None", "Multipart files: ``{'f': (name, content, type)}`` or a list of pairs."),
]
ApiSessionOptions = ["Profile", "profile", "ja3_string", "verify", "use_profile_headers"]
Methods = [("get", False), ("head", False), ("options", False), ("delete", False), ("post", True), ("put", True), ("patch", True)]


def DocBlock(Params, Indent):
    Pad = " " * Indent
    return "\n".join([f"{Pad}Args:"] + [f"{Pad}    {N}: {D}" for N, _, _, D in Params])


def Signature(Params, Indent):
    return "\n".join(f"{' ' * Indent}{N}: {A} = {D}," for N, A, D, _ in Params)


def CallArgs(Params, Indent):
    return "\n".join(f"{' ' * Indent}{N}={N}," for N, _, _, _ in Params)


def RequestMethod(IsAsync):
    Params = BodyParams + RequestParams
    Prefix = "async " if IsAsync else ""
    Body = (
        f"        return await self.Run(\n            self.Sync.request,\n            method,\n            url,\n{CallArgs(Params, 12)}\n        )\n"
        if IsAsync else
        f"        return self.Send(\n            method,\n            url,\n{CallArgs(Params, 12)}\n        )\n"
    )
    return f'''    {Prefix}def request(
        self,
        method: str,
        url: str,
        *,
{Signature(Params, 8)}
    ) -> Response:
        """Send a request and return the :class:`Response`.

{DocBlock(Params, 8)}
        """
{Body}'''


def VerbMethod(Name, HasBody, IsAsync, Kind):
    Head = BodyParams[:2] if HasBody else []
    Rest = (BodyParams[2:] if HasBody else []) + RequestParams
    if Name == "head":
        Rest = [(N, "bool" if N == "allow_redirects" else A, "False" if N == "allow_redirects" else D, Doc) for N, A, D, Doc in Rest]
    if Kind == "api":
        Extra = [O for O in SessionOptions if O[0] in ApiSessionOptions]
        Positional = "".join(f"\n    {N}: {A} = {D}," for N, A, D, _ in Head)
        return f'''def {Name}(
    url: str,{Positional}
    *,
{Signature(Rest + Extra, 4)}
) -> Response:
    """{Name.upper()} request with a one-off :class:`Session`.

{DocBlock(Head + Rest + Extra, 4)}
    """
    return request(
        "{Name.upper()}",
        url,
{CallArgs(Head + Rest + Extra, 8)}
    )
'''
    Prefix, Await = ("async ", "await ") if IsAsync else ("", "")
    Positional = "".join(f"\n        {N}: {A} = {D}," for N, A, D, _ in Head)
    return f'''    {Prefix}def {Name}(
        self,
        url: str,{Positional}
        *,
{Signature(Rest, 8)}
    ) -> Response:
        """{Name.upper()} request. Arguments as in :meth:`request`."""
        return {Await}self.request(
            "{Name.upper()}",
            url,
{CallArgs(Head + Rest, 12)}
        )
'''


def ApiRequest():
    Params = BodyParams + RequestParams
    Extra = [O for O in SessionOptions if O[0] in ApiSessionOptions]
    return f'''def request(
    method: str,
    url: str,
    *,
{Signature(Params + Extra, 4)}
) -> Response:
    """Send one request with a fresh :class:`Session` that is closed afterwards.

{DocBlock(Params + Extra, 4)}
    """
    with Session(
{CallArgs(Extra, 8)}
    ) as Client:
        return Client.request(
            method,
            url,
{CallArgs(Params, 12)}
        )
'''


def SessionInit(IsAsync):
    Params = SessionOptions + ([("max_workers", "Optional[int]", "None", "Resize the shared thread pool of every AsyncSession.")] if IsAsync else [])
    Head = f'''    def __init__(
        self,
        Profile: Optional[ProfileChoice] = None,
        *,
{Signature(Params[1:], 8)}
    ) -> None:
        """
{DocBlock(Params, 8)}
        """
'''
    if IsAsync:
        return Head + f"""        if max_workers:
            AsyncSession.configure_executor(max_workers)
        object.__setattr__(self, "Sync", Session(
{CallArgs(SessionOptions, 12)}
        ))
"""
    return Head + f"""        self.Init(
{CallArgs(SessionOptions, 12)}
        )
"""


def Replace(Target, Code):
    Text = Target.read_text(encoding="utf-8")
    New, Count = re.subn(r"(# --- BEGIN GENERATED[^\n]*\n).*?([ \t]*# --- END GENERATED)",
                         lambda M: M.group(1) + Code.rstrip("\n") + "\n" + M.group(2), Text, flags=re.S)
    if Count != 1:
        raise SystemExit(f"markers not found in {Target}")
    Target.write_text(New, encoding="utf-8")


def main():
    Sync = SessionInit(False) + "\n" + RequestMethod(False) + "".join("\n" + VerbMethod(N, B, False, "session") for N, B in Methods)
    Replace(Root / "yuke" / "sessions.py", Sync)
    Async = SessionInit(True) + "\n" + RequestMethod(True) + "".join("\n" + VerbMethod(N, B, True, "session") for N, B in Methods)
    Replace(Root / "yuke" / "aio.py", Async)
    Api = ApiRequest() + "".join("\n\n" + VerbMethod(N, B, False, "api") for N, B in Methods)
    Replace(Root / "yuke" / "api.py", Api)
    print("generated")


if __name__ == "__main__":
    main()
