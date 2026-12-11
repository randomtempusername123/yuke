#!/usr/bin/env python3
"""Build the yuke native library and wheel.

    python build.py lib                        native library for this machine -> yuke/bin/
    python build.py lib --update               re-fetch tls-client master (or TLS_CLIENT_VERSION=v1.x.y)
    python build.py lib --target windows-amd64 cross-compile (needs a matching C compiler)
    python build.py lib --stdlib               test build without tls-client -> tests/NativeBuild/
    python build.py wheel                      wheel with the libraries in yuke/bin/ -> dist/
    python build.py all                        lib + wheel

Requirements: Go >= 1.24 and a C compiler for cgo (Windows: MinGW-w64 gcc).
"""

from __future__ import annotations

import argparse
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from typing import List, Optional

Root = Path(__file__).resolve().parent
GoDir = Root / "go"
BinDir = Root / "yuke" / "bin"
TlsClient = "github.com/bogdanfinn/tls-client"
Extensions = {"windows": "dll", "linux": "so", "darwin": "dylib"}
CrossCompilers = {
    "windows-amd64": "x86_64-w64-mingw32-gcc",
    "windows-386": "i686-w64-mingw32-gcc",
    "linux-arm64": "aarch64-linux-gnu-gcc",
}


def HostTarget() -> str:
    OsName = {"win32": "windows", "darwin": "darwin"}.get(sys.platform, "linux")
    Machine = platform.machine().lower()
    Arch = {"x86_64": "amd64", "amd64": "amd64", "aarch64": "arm64", "arm64": "arm64",
            "i386": "386", "i686": "386", "x86": "386"}.get(Machine, Machine)
    return f"{OsName}-{Arch}"


def Run(Command: List[str], **Kwargs) -> None:
    print("+", " ".join(Command), flush=True)
    subprocess.run(Command, check=True, **Kwargs)


def EnsureGoDeps(Update: bool) -> None:
    if not Update and TlsClient in (GoDir / "go.mod").read_text() and (GoDir / "go.sum").is_file():
        return
    Version = os.environ.get("TLS_CLIENT_VERSION", "master")
    Run(["go", "get", f"{TlsClient}@{Version}"], cwd=GoDir)
    Run(["go", "mod", "tidy"], cwd=GoDir)


def BuildLib(Target: Optional[str], Stdlib: bool, Update: bool) -> Path:
    if shutil.which("go") is None:
        sys.exit("Go is not installed: https://go.dev/dl/")
    Target = Target or HostTarget()
    GoOs, GoArch = Target.split("-", 1)
    Env = dict(os.environ, CGO_ENABLED="1", GOOS=GoOs, GOARCH=GoArch)
    if Target != HostTarget() and "CC" not in os.environ and Target in CrossCompilers:
        Env["CC"] = CrossCompilers[Target]
    if Stdlib:
        Output = Root / "tests" / "NativeBuild" / f"yuke-stdlib.{Extensions[GoOs]}"
        Tags = ["-tags", "stdlib"]
    else:
        EnsureGoDeps(Update)
        Output = BinDir / f"yuke-{Target}.{Extensions[GoOs]}"
        Tags = []
    Output.parent.mkdir(parents=True, exist_ok=True)
    Run(["go", "build", *Tags, "-buildmode=c-shared", "-trimpath", "-buildvcs=false", "-ldflags=-s -w", "-o", str(Output), "."],
        cwd=GoDir, env=Env)
    Output.with_suffix(".h").unlink(missing_ok=True)
    print(f"built {Output.relative_to(Root)} ({Output.stat().st_size // 1024} KiB)")
    if not Stdlib:
        print("refresh the profile list with: python tools/GenProfiles.py")
    return Output


def BuildWheel() -> None:
    if not [P for P in BinDir.glob("yuke-*") if P.suffix in (".dll", ".so", ".dylib")]:
        sys.exit("yuke/bin is empty: run `python build.py lib` first")
    shutil.rmtree(Root / "build", ignore_errors=True)
    Run([sys.executable, "-m", "pip", "wheel", "--no-deps", "-w", "dist", "."], cwd=Root)


def main() -> None:
    Parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    Parser.add_argument("command", choices=["lib", "wheel", "all"])
    Parser.add_argument("--target", help="os-arch, e.g. windows-amd64, linux-arm64, darwin-arm64")
    Parser.add_argument("--stdlib", action="store_true", help="test build without tls-client")
    Parser.add_argument("--update", action="store_true", help="re-fetch tls-client")
    Args = Parser.parse_args()
    if Args.command in ("lib", "all"):
        BuildLib(Args.target, Args.stdlib, Args.update)
    if Args.command in ("wheel", "all"):
        BuildWheel()


if __name__ == "__main__":
    main()
