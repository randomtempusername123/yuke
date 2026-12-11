"""Exception hierarchy. Every error raised by yuke derives from :class:`YukeError`."""

from __future__ import annotations

import builtins
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from .models import Response


class YukeError(Exception):
    """Base class for all yuke errors."""


class LibraryNotFound(YukeError, OSError):
    """The native library could not be found or loaded."""


class NativeError(YukeError):
    """Internal error inside the native library."""


class InvalidArgument(YukeError, ValueError):
    """An argument has an invalid value."""


class SessionConfigurationError(InvalidArgument):
    """Invalid or contradictory session options. Raised before any network I/O."""


class InvalidURL(InvalidArgument):
    """The URL could not be parsed."""


class RequestError(YukeError):
    """The request failed before a response was received."""


class Timeout(RequestError, builtins.TimeoutError):
    """The request timed out."""


class ConnectionError(RequestError, builtins.ConnectionError):  # noqa: A001
    """DNS failure, refused or reset connection."""


class ProxyError(ConnectionError):
    """The proxy could not be reached or refused the request."""


class TLSError(ConnectionError):
    """TLS handshake, certificate verification or pinning failed."""


class TooManyRedirects(RequestError):
    """The redirect limit was exceeded."""


class HTTPError(YukeError):
    """Raised by :meth:`Response.raise_for_status` for 4xx and 5xx responses."""

    def __init__(self, message: str, response: Optional["Response"] = None) -> None:
        super().__init__(message)
        self.response = response


ErrorTypes = {
    "timeout": Timeout,
    "proxy": ProxyError,
    "tls": TLSError,
    "connection": ConnectionError,
    "redirect": TooManyRedirects,
    "invalid_argument": InvalidArgument,
    "config": SessionConfigurationError,
    "invalid_url": InvalidURL,
    "internal": NativeError,
    "request": RequestError,
}


def ErrorFromNative(Kind: str, Message: str) -> YukeError:
    return ErrorTypes.get(Kind, RequestError)(Message)
