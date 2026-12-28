"""yuke: a requests-style HTTP client with real browser TLS, HTTP/2 and HTTP/3 fingerprints."""

from . import profiles
from .Body import chrome_boundary, encode_multipart
from .BrowserHeaders import default_headers, profile_pseudo_header_order
from .Config import HttpVersion, normalize_http_version
from .Native import available_profiles, default_profile, library_path
from .Native import version as native_version
from .aio import AsyncSession
from .api import delete, get, head, options, patch, post, put, request
from .cookies import CookieJar
from .exceptions import (
    ConnectionError,
    HTTPError,
    InvalidArgument,
    InvalidURL,
    LibraryNotFound,
    NativeError,
    ProxyError,
    RequestError,
    SessionConfigurationError,
    Timeout,
    TLSError,
    TooManyRedirects,
    YukeError,
)
from .models import CaseInsensitiveDict, Headers, Response
from .profiles import (
    ALL_IDENTIFIERS,
    PROFILES_WITH_H3_ALPN,
    PROFILES_WITH_HTTP3_SETTINGS,
    ClientIdentifier,
    ClientIdentifiers,
    Profile,
    ProfileChoice,
    ProfileNames,
    find,
)
from .sessions import UNSET, Session

session = Session
async_session = AsyncSession

__version__ = "0.4.3"

__all__ = [
    "Session", "session", "AsyncSession", "async_session", "Response", "Headers", "CaseInsensitiveDict", "CookieJar",
    "Profile", "ProfileNames", "ProfileChoice", "ClientIdentifiers", "ClientIdentifier", "ALL_IDENTIFIERS", "find", "profiles",
    "PROFILES_WITH_H3_ALPN", "PROFILES_WITH_HTTP3_SETTINGS", "HttpVersion", "UNSET",
    "request", "get", "head", "options", "post", "put", "patch", "delete",
    "default_headers", "encode_multipart", "chrome_boundary", "normalize_http_version",
    "available_profiles", "default_profile", "profile_pseudo_header_order", "library_path", "native_version",
    "YukeError", "LibraryNotFound", "NativeError", "InvalidArgument", "SessionConfigurationError",
    "InvalidURL", "RequestError", "Timeout", "ConnectionError", "ProxyError", "TLSError",
    "TooManyRedirects", "HTTPError",
]
