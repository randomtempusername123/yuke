import json
import sys
from pathlib import Path

import yuke

CookieFile = Path(sys.argv[1] if len(sys.argv) > 1 else "cookies.json")
ExportFile = CookieFile.with_name("cookies.export.json")
KeyOrder = ["domain", "expirationDate", "hostOnly", "httpOnly", "name", "path", "sameSite", "secure", "session", "storeId", "value"]

print("yuke", yuke.__version__, "| native", yuke.native_version())

print("\n=== 1. Fake cookies -> httpbin.org (what is actually sent)")
with yuke.Session(yuke.Profile.Chrome) as S:
    S.cookies.load([
        {"domain": ".httpbin.org", "name": "a", "value": "1", "path": "/"},
        {"domain": "httpbin.org", "name": "a", "value": "2", "path": "/", "hostOnly": True},
        {"domain": ".example.com", "name": "other_site", "value": "x", "path": "/"},
    ])
    print("in jar:", len(S.cookies), "| identity (name, domain, path) merged a/.a ->", S.cookies.to_dict(domain="httpbin.org"))
    R = S.get("https://httpbin.org/cookies")
    print("httpbin received:", R.json()["cookies"], "| other_site leaked:", "other_site" in R.text)
    S.get("https://httpbin.org/cookies/set?fresh=yes")
    S.get("https://httpbin.org/cookies/delete?a")
    print("after server set fresh + deleted a:", S.cookies.to_dict(domain="httpbin.org"))

if not CookieFile.exists():
    sys.exit(f"\nPut your browser export into {CookieFile} (or pass a path) to run steps 2-3.")

print(f"\n=== 2. Your cookies from {CookieFile} -> www.etsy.com")
Original = json.loads(CookieFile.read_text(encoding="utf-8"))
with yuke.Session(yuke.Profile.Chrome, cookies=CookieFile) as S:
    Sent = S.cookies.to_dict(url="https://www.etsy.com/")
    print(f"loaded {len(S.cookies)} of {len(Original)} | would send {len(Sent)} cookies to www.etsy.com:", sorted(Sent))
    R = S.get("https://www.etsy.com/")
    print("status", R.status_code, "| http", R.http_version, "| final url", R.url)
    print("server set/updated:", sorted(R.cookies) or "nothing")

    print(f"\n=== 3. Export -> {ExportFile}")
    Exported = S.cookies.export(ExportFile)

Bad = [Item["name"] for Item in Exported if list(Item) != [K for K in KeyOrder if K in Item]]
print("cookies exported:", len(Exported), "| key order ok:", not Bad, Bad or "")
Before = {(Item["domain"], Item["name"], Item["path"]) for Item in Original}
After = {(Item["domain"], Item["name"], Item["path"]) for Item in Exported}
print("missing after round trip:", sorted(Before - After) or "none")
print("new from the server:", sorted(After - Before) or "none")
