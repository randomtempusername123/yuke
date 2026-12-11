import os
from pathlib import Path
from urllib.parse import urlsplit

import pytest

TestLibraries = list((Path(__file__).parent / "NativeBuild").glob("yuke-stdlib.*"))
if "YUKE_LIBRARY" not in os.environ:
    from yuke.Native import library_path

    if not library_path().is_file() and TestLibraries:
        os.environ["YUKE_LIBRARY"] = str(TestLibraries[0])

HttpbinUrl = os.environ.get("YUKE_HTTPBIN", "https://httpbin.org").rstrip("/")
PeetUrl = os.environ.get("YUKE_PEET", "https://tls.peet.ws/api/all")


def NativeAvailable() -> bool:
    from yuke.Native import library_path

    return library_path().is_file()


def Backend() -> str:
    import yuke

    return yuke.native_version()["backend"] if NativeAvailable() else ""


RequiresNative = pytest.mark.skipif(not NativeAvailable(), reason="native library not built")
RequiresFullBuild = pytest.mark.skipif(Backend() != "native", reason="needs the full native build (python tools/build.py lib)")


@pytest.fixture(scope="session")
def Httpbin() -> str:
    return HttpbinUrl


@pytest.fixture(scope="session")
def HttpbinHost() -> str:
    return urlsplit(HttpbinUrl).hostname or ""


@pytest.fixture(scope="session")
def Peet() -> str:
    return PeetUrl
