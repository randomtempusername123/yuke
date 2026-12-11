# Building and testing

## Requirements

- **Go 1.24+**
- **A C compiler for cgo**
  - Windows: MinGW-w64 gcc, e.g. `winget install BrechtSanders.WinLibs.POSIX.UCRT` or MSYS2
  - Linux: `gcc`
  - macOS: `xcode-select --install`

## Native library and wheel

```bash
python build.py lib              # yuke/bin/yuke-<os>-<arch>.(dll|so|dylib); fetches tls-client master the first time
python build.py lib --update     # re-fetch tls-client (TLS_CLIENT_VERSION=v1.x.y pins a version)
python tools/GenProfiles.py      # regenerate yuke/profiles.py from the library you just built
python build.py wheel            # dist/yuke-<version>-py3-none-<platform>.whl
pip install -e ".[test]"
```

`YUKE_LIBRARY=/path/to/lib` overrides which native library is loaded.

`python tools/GenMethods.py` regenerates the explicit method signatures of `Session`,
`AsyncSession` and the module helpers after you change their parameter lists.

## Continuous integration and releases

`.github/workflows/build.yml` runs on every push and pull request. For each platform it builds the
native library, runs the Go tests and the offline Python tests, runs the network tests (non-blocking)
and builds a wheel:

| Runner | Wheel tag |
|---|---|
| `windows-latest` | `win_amd64` |
| `macos-15` | `macosx_11_0_arm64` |
| `macos-15-intel` | `macosx_11_0_x86_64` |
| `ubuntu-latest` in `manylinux_2_28_x86_64` | `manylinux_2_28_x86_64` (verified with `auditwheel`) |
| `ubuntu-24.04-arm` in `manylinux_2_28_aarch64` | `manylinux_2_28_aarch64` |

Wheels are tagged `py3-none-<platform>`: one wheel per platform serves every Python 3.9+, because the
library is loaded with `ctypes`. `YUKE_PLAT_NAME` sets the platform tag when building a wheel by hand.

To release:

1. Bump `version` in `pyproject.toml` and `__version__` in `yuke/__init__.py`, and update `CHANGELOG.md`.
2. Commit, then tag and push: `git tag v0.3.2 && git push origin main v0.3.2`.
3. The workflow checks that the tag matches the version, builds all wheels, publishes them to PyPI
   through Trusted Publishing (no token) and creates a GitHub release with the wheels attached.

One-time PyPI setup: on pypi.org open *Your account → Publishing → Add a new pending publisher*
and enter project `yuke`, the repository owner and name, workflow `build.yml` and environment `pypi`.

## Tests

```bash
cd go && go test ./...           # engine: cookie jar, header order, JA3 / GREASE
pytest                           # Python suite
```

| File | Needs | Covers |
|---|---|---|
| `tests/TestUnit.py` | nothing (validation tests need any native build) | encoding, multipart bytes, headers merge, profiles, options, cookie API |
| `tests/TestHttpbin.py` | network | requests, bodies, redirects, cookies, compression, async, reconfiguration |
| `tests/TestFingerprint.py` | real tls-client build + network | JA4, pseudo header order, header order, HTTP/1.1 ALPN, custom JA3 |

By default `TestHttpbin.py` uses `https://httpbin.org`; set `YUKE_HTTPBIN` to use your own instance:

```bash
pip install httpbin gunicorn
gunicorn -b 127.0.0.1:8099 httpbin:app &
YUKE_HTTPBIN=http://127.0.0.1:8099 pytest
```

`YUKE_PEET` overrides the tls.peet.ws URL; `YUKE_HTTP3_TESTS=1` enables the HTTP/3 racing test (needs UDP).

Without tls-client you can still run everything except the fingerprint tests against a test build that
uses Go's standard library (same engine, no fingerprinting):

```bash
python build.py lib --stdlib     # tests/NativeBuild/yuke-stdlib.*
cd go && go test -tags stdlib ./...
```
