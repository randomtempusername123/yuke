"""URL, form, JSON and multipart encoding."""

from __future__ import annotations

import json as JsonModule
import mimetypes
import os
import secrets
import string
from typing import IO, Any, Iterable, List, Mapping, Optional, Sequence, Tuple, Union
from urllib.parse import urlencode, urlsplit, urlunsplit

HeadersType = Union[Mapping[str, Optional[str]], Sequence[Tuple[str, Optional[str]]], None]
ParamsType = Union[Mapping[str, Any], Sequence[Tuple[str, Any]], str, None]
DataType = Union[Mapping[str, Any], Sequence[Tuple[str, Any]], str, bytes, IO[bytes], None]
CookiesType = Union[Mapping[str, str], Sequence[Tuple[str, str]], None]
FileContent = Union[bytes, str, IO[bytes]]
FileSpec = Union[
    FileContent,
    Tuple[Optional[str], FileContent],
    Tuple[Optional[str], FileContent, str],
    Tuple[Optional[str], FileContent, str, Mapping[str, str]],
]
FilesType = Union[Mapping[str, FileSpec], Sequence[Tuple[str, FileSpec]], None]

BoundaryAlphabet = string.ascii_letters + string.digits


def Pairs(Obj: Any) -> List[Tuple[str, Any]]:
    if Obj is None:
        return []
    if isinstance(Obj, Mapping):
        return list(Obj.items())
    return list(Obj)


def ToStr(Value: Any) -> str:
    if isinstance(Value, bytes):
        return Value.decode("utf-8")
    if isinstance(Value, bool):
        return "true" if Value else "false"
    return str(Value)


def Expand(Items: Iterable[Tuple[str, Any]]) -> List[Tuple[str, str]]:
    Out: List[Tuple[str, str]] = []
    for Key, Value in Items:
        if Value is None:
            continue
        if isinstance(Value, (list, tuple)):
            Out.extend((str(Key), ToStr(Item)) for Item in Value)
        else:
            Out.append((str(Key), ToStr(Value)))
    return Out


def PrepareUrl(Url: str, Params: ParamsType = None) -> str:
    if not Params:
        return Url
    Query = Params if isinstance(Params, str) else urlencode(Expand(Pairs(Params)))
    Parts = urlsplit(Url)
    Joined = f"{Parts.query}&{Query}" if Parts.query else Query
    return urlunsplit((Parts.scheme, Parts.netloc, Parts.path, Joined, Parts.fragment))


def EscapeName(Value: str) -> str:
    return Value.replace('"', "%22").replace("\r", "%0D").replace("\n", "%0A")


def chrome_boundary() -> str:
    """A multipart boundary in Chrome's format: ``----WebKitFormBoundary`` + 16 characters."""
    return "----WebKitFormBoundary" + "".join(secrets.choice(BoundaryAlphabet) for _ in range(16))


def encode_multipart(
    fields: Sequence[Tuple[str, Any]] = (),
    files: FilesType = None,
    boundary: Optional[str] = None,
) -> Tuple[bytes, str]:
    """Encode ``multipart/form-data`` exactly like Chrome.

    Plain fields come first, in their order, without a ``Content-Type``; then the
    files. ``files`` is a mapping or a list of ``(field, spec)`` pairs where
    ``spec`` is the content or ``(filename, content[, content_type[, headers]])``.
    A ``None`` filename makes the part a plain field.

    Returns ``(body, content_type_header)``.
    """
    Boundary = boundary or chrome_boundary()
    Out = bytearray()
    for Name, Value in Expand(fields):
        Out += f'--{Boundary}\r\nContent-Disposition: form-data; name="{EscapeName(Name)}"\r\n\r\n'.encode()
        Out += Value.encode("utf-8") + b"\r\n"
    for Name, Spec in Pairs(files):
        ContentType: Optional[str] = None
        ExtraHeaders: Mapping[str, str] = {}
        if isinstance(Spec, tuple):
            FileName, Content = Spec[0], Spec[1]
            if len(Spec) > 2:
                ContentType = Spec[2]
            if len(Spec) > 3:
                ExtraHeaders = Spec[3]
        else:
            Content = Spec
            FileName = os.path.basename(getattr(Spec, "name", "") or "") or "blob"
        if hasattr(Content, "read"):
            Content = Content.read()
        if isinstance(Content, str):
            Content = Content.encode("utf-8")
        Disposition = f'form-data; name="{EscapeName(Name)}"'
        if FileName is not None:
            FileName = os.path.basename(str(FileName))
            Disposition += f'; filename="{EscapeName(FileName)}"'
            ContentType = ContentType or mimetypes.guess_type(FileName)[0] or "application/octet-stream"
        Out += f"--{Boundary}\r\nContent-Disposition: {Disposition}\r\n".encode()
        if ContentType:
            Out += f"Content-Type: {ContentType}\r\n".encode()
        for HeaderName, HeaderValue in ExtraHeaders.items():
            Out += f"{HeaderName}: {HeaderValue}\r\n".encode()
        Out += b"\r\n" + bytes(Content) + b"\r\n"
    Out += f"--{Boundary}--\r\n".encode()
    return bytes(Out), f"multipart/form-data; boundary={Boundary}"


def EncodeForm(Items: Iterable[Tuple[str, str]]) -> bytes:
    """``application/x-www-form-urlencoded`` as browsers serialize forms: ``*`` stays, ``~`` becomes ``%7E``."""
    return urlencode(list(Items), safe="*").replace("~", "%7E").encode("ascii")


def EncodeBody(Data: DataType = None, Json: Any = None, Files: FilesType = None) -> Tuple[bytes, Optional[str]]:
    if Files:
        Fields = [] if Data is None or isinstance(Data, (str, bytes)) else Pairs(Data)
        return encode_multipart(Fields, Files)
    if Json is not None:
        return JsonModule.dumps(Json, separators=(",", ":"), ensure_ascii=False).encode("utf-8"), "application/json"
    if Data is None:
        return b"", None
    if isinstance(Data, bytes):
        return Data, None
    if isinstance(Data, str):
        return Data.encode("utf-8"), None
    if hasattr(Data, "read"):
        return Data.read(), None
    return EncodeForm(Expand(Pairs(Data))), "application/x-www-form-urlencoded"
