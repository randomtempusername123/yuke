# Cookies

`s.cookies` is a `yuke.CookieJar`. Cookies live inside the native session and are shared by all of its
clients, so they survive profile, proxy and HTTP version changes.

## Identity rules

- A cookie is identified by **(name, domain, path)**. `etsy.com` and `.etsy.com` are the same domain,
  so there are never duplicates, either in the jar or in the `Cookie` header.
- A request carries **one cookie per name**: the most specific one (longest path, then host-only, then
  longest domain). A host-only `www.etsy.com` cookie wins on `www.etsy.com`; `api.etsy.com` gets the
  `.etsy.com` one.
- Cookies never leak to other hosts.
- A `Set-Cookie` with `Max-Age=0` or an `Expires` in the past **deletes** the cookie, including
  `Domain=.example.com` against a cookie stored for `example.com`.
- Cookies set by intermediate redirects are stored too. `r.cookies` contains only what that response set.

## Setting cookies

```python
s = Session(cookies=json.load(open("account.json")))       # browser export: domain, path, httpOnly, expirationDate...
s.cookies.load("a=1; b=2", domain=".example.com")          # a Cookie header string
s.cookies.update({"datadome": value})                      # no domain: overwrites the existing datadome
s.cookies.update({"datadome": value}, domain=".etsy.com")
s.cookies.set("x", "1", domain=".etsy.com", path="/", expires=1767225600,
              secure=True, http_only=True, same_site="Lax")
s.cookies["sid"] = "abc"                                   # same as update({"sid": "abc"})
```

A cookie set **without a domain** (`update({...})` or `set()` with neither `domain` nor `url`)
overwrites every cookie with that name. If none exists, it is stored "domainless" and sent to every
host until a server `Set-Cookie` with the same name replaces it.

`load()` accepts a browser-export list, a path to such a JSON file, a JSON string, a `{name: value}`
mapping or a `Cookie` header string.

## Reading cookies

```python
s.cookies.get("datadome")               # value of the most specific one
s.cookies["datadome"]                   # KeyError if missing
s.cookies.get_cookie("datadome")        # http.cookiejar.Cookie
s.cookies.to_dict(domain="etsy.com")    # {name: value} that apply to etsy.com
s.cookies.to_dict(url="https://www.etsy.com/cart")   # exactly what that request would send
s.cookies.list()                        # every cookie as a dict
len(s.cookies), "sid" in s.cookies
```

## Removing cookies

```python
s.cookies.remove("datadome", domain=".etsy.com")
s.cookies.clear_domain("etsy.com")      # the domain and its subdomains
s.cookies.clear()
```

## Browser export

```python
s.cookies.export("account.json")        # writes and returns the list
```

The format is the JSON of EditThisCookie and Cookie-Editor: `domain`, `name`, `value`, `path`,
`hostOnly`, `secure`, `httpOnly`, `sameSite`, `session`, `expirationDate`. Domain cookies are exported
with a leading dot; host-only cookies without one.

## Per-request cookies

```python
s.get(url, cookies={"ab_test": "B"})    # overrides a jar cookie with the same name, this request only
```
