"""ctypes binding to the yuke Go library. Every call exchanges UTF-8 JSON;
returned strings are released with ``YukeFree``."""

from __future__ import annotations

import ctypes
import json
import os
import platform
import sys
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

from .exceptions import ErrorFromNative, LibraryNotFound

EnvVar = "YUKE_LIBRARY"

Exported = {
    "YukeVersion": 0,
    "YukeProfiles": 0,
    "YukeNewSession": 1,
    "YukeConfigureSession": 2,
    "YukeResetSession": 1,
    "YukeSessionInfo": 1,
    "YukeCloseSession": 1,
    "YukeRequest": 2,
    "YukeGetCookies": 2,
    "YukeSetCookies": 2,
    "YukeDeleteCookies": 2,
    "YukeClearCookies": 1,
}

Lib: Optional[ctypes.CDLL] = None
LibLock = threading.Lock()
ProfileCache: Optional[Dict[str, List[str]]] = None
DefaultName = ""


def PlatformTag() -> str:
    if sys.platform.startswith("win"):
        OsName, Ext = "windows", "dll"
    elif sys.platform == "darwin":
        OsName, Ext = "darwin", "dylib"
    else:
        OsName, Ext = "linux", "so"
    Machine = platform.machine().lower()
    Arch = {
        "x86_64": "amd64", "amd64": "amd64", "aarch64": "arm64", "arm64": "arm64",
        "armv8l": "arm64", "i386": "386", "i686": "386", "x86": "386", "armv7l": "armv7",
    }.get(Machine, Machine)
    if OsName == "windows" and Arch == "amd64" and sys.maxsize <= 2**32:
        Arch = "386"
    return f"yuke-{OsName}-{Arch}.{Ext}"


def library_path() -> Path:
    """Path of the native library that is (or will be) loaded."""
    Override = os.environ.get(EnvVar)
    if Override:
        return Path(Override)
    return Path(__file__).with_name("bin") / PlatformTag()


def Load() -> ctypes.CDLL:
    Target = library_path()
    if not Target.is_file():
        raise LibraryNotFound(
            f"yuke native library not found at {Target}. Build it with `python build.py lib` "
            f"or point the {EnvVar} environment variable at it."
        )
    try:
        Loaded = ctypes.CDLL(str(Target))
    except OSError as Exc:
        raise LibraryNotFound(f"cannot load {Target}: {Exc}") from Exc
    Loaded.YukeFree.argtypes = [ctypes.c_void_p]
    Loaded.YukeFree.restype = None
    for Name, ArgCount in Exported.items():
        Function = getattr(Loaded, Name)
        Function.argtypes = [ctypes.c_char_p] * ArgCount
        Function.restype = ctypes.c_void_p
    return Loaded


def GetLib() -> ctypes.CDLL:
    global Lib
    if Lib is None:
        with LibLock:
            if Lib is None:
                Lib = Load()
    return Lib


def Encode(Value: Any) -> bytes:
    if isinstance(Value, bytes):
        return Value
    if isinstance(Value, str):
        return Value.encode("utf-8")
    return json.dumps(Value, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def Call(Name: str, *Args: Any) -> Dict[str, Any]:
    """Call an exported function; the GIL is released while Go works."""
    Loaded = GetLib()
    Pointer = getattr(Loaded, Name)(*(Encode(Arg) for Arg in Args))
    if not Pointer:
        raise ErrorFromNative("internal", f"{Name} returned NULL")
    try:
        Raw = ctypes.string_at(Pointer)
    finally:
        Loaded.YukeFree(Pointer)
    Data = json.loads(Raw.decode("utf-8"))
    if isinstance(Data, dict) and Data.get("error"):
        raise ErrorFromNative(Data.get("error_type", "request"), Data["error"])
    return Data


def version() -> Dict[str, str]:
    """``{"version": ..., "backend": "tls-client" | "stdlib"}`` of the loaded library."""
    return Call("YukeVersion")


def ProfileInfos() -> Dict[str, List[str]]:
    global ProfileCache, DefaultName
    if ProfileCache is None:
        Data = Call("YukeProfiles")
        DefaultName = Data.get("default", "")
        ProfileCache = {Item["name"]: list(Item.get("pseudo_header_order") or []) for Item in Data["profiles"]}
    return ProfileCache


def available_profiles() -> List[str]:
    """Profiles compiled into the loaded library."""
    return sorted(ProfileInfos())


def default_profile() -> str:
    """Profile used by the library when none is given."""
    ProfileInfos()
    return DefaultName


def profile_pseudo_header_order(client_identifier: str) -> List[str]:
    """HTTP/2 pseudo header order sent by a built-in profile."""
    return list(ProfileInfos().get(client_identifier, []))
