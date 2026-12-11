package main

import (
	"net"
	"net/http"
	"net/url"
	"sort"
	"strings"
	"sync"
	"time"
)

// Cookie identity is (name, domain, path); "example.com" and ".example.com" are the
// same domain. A cookie with an empty domain is "domainless": it is sent to
// every host until a Set-Cookie with the same name replaces it.

type CookieKey struct{ Name, Domain, Path string }

type StoredCookie struct {
	Name, Value, Domain, Path  string
	HostOnly, Secure, HTTPOnly bool
	SameSite                   string
	Expires                    time.Time
	Creation                   time.Time
	Seq                        uint64
}

func (C *StoredCookie) AnyDomain() bool { return C.Domain == "" }

type CookieSpec struct {
	Name           string  `json:"name"`
	Value          string  `json:"value"`
	Domain         string  `json:"domain"`
	Path           string  `json:"path"`
	HostOnly       bool    `json:"hostOnly"`
	Secure         bool    `json:"secure"`
	HTTPOnly       bool    `json:"httpOnly"`
	SameSite       string  `json:"sameSite,omitempty"`
	Session        bool    `json:"session"`
	ExpirationDate float64 `json:"expirationDate,omitempty"`
}

type CookieJar struct {
	Mu      sync.Mutex
	Cookies map[CookieKey]*StoredCookie
	Counter uint64
}

func NewCookieJar() *CookieJar { return &CookieJar{Cookies: map[CookieKey]*StoredCookie{}} }

var Now = time.Now

func NormDomain(Domain string) string {
	return strings.TrimPrefix(strings.ToLower(strings.TrimSpace(Domain)), ".")
}

func IsIP(Host string) bool { return net.ParseIP(strings.Trim(Host, "[]")) != nil }

func DomainMatch(Host, Domain string) bool {
	if Host == Domain {
		return true
	}
	return !IsIP(Host) && strings.HasSuffix(Host, "."+Domain)
}

func PathMatch(RequestPath, CookiePath string) bool {
	if RequestPath == CookiePath {
		return true
	}
	if strings.HasPrefix(RequestPath, CookiePath) {
		return strings.HasSuffix(CookiePath, "/") || RequestPath[len(CookiePath)] == '/'
	}
	return false
}

func DefaultPath(Path string) string {
	if Path == "" || Path[0] != '/' {
		return "/"
	}
	if I := strings.LastIndex(Path, "/"); I > 0 {
		return Path[:I]
	}
	return "/"
}

func (J *CookieJar) store(C *StoredCookie) {
	Key := CookieKey{C.Name, C.Domain, C.Path}
	if Old, Found := J.Cookies[Key]; Found {
		C.Creation, C.Seq = Old.Creation, Old.Seq
	} else {
		J.Counter++
		C.Creation, C.Seq = Now(), J.Counter
	}
	J.Cookies[Key] = C
}

func (J *CookieJar) dropDomainless(Name string) {
	for Key := range J.Cookies {
		if Key.Name == Name && Key.Domain == "" {
			delete(J.Cookies, Key)
		}
	}
}

func (J *CookieJar) SetFromResponse(U *url.URL, Lines []string) {
	if len(Lines) == 0 {
		return
	}
	Host := strings.ToLower(U.Hostname())
	Moment := Now()
	J.Mu.Lock()
	defer J.Mu.Unlock()
	for _, Line := range Lines {
		C, Err := http.ParseSetCookie(Line)
		if Err != nil || C.Name == "" {
			continue
		}
		Domain, HostOnly := NormDomain(C.Domain), false
		if Domain == "" {
			Domain, HostOnly = Host, true
		} else if !DomainMatch(Host, Domain) || (!strings.Contains(Domain, ".") && Domain != Host) {
			continue
		}
		Path := C.Path
		if Path == "" || Path[0] != '/' {
			Path = DefaultPath(U.Path)
		}
		J.dropDomainless(C.Name)
		Key := CookieKey{C.Name, Domain, Path}
		if C.MaxAge < 0 || (C.MaxAge == 0 && !C.Expires.IsZero() && !C.Expires.After(Moment)) {
			delete(J.Cookies, Key)
			continue
		}
		Stored := &StoredCookie{
			Name: C.Name, Value: C.Value, Domain: Domain, Path: Path, HostOnly: HostOnly,
			Secure: C.Secure, HTTPOnly: C.HttpOnly, SameSite: SameSiteName(C.SameSite),
		}
		if C.MaxAge > 0 {
			Stored.Expires = Moment.Add(time.Duration(C.MaxAge) * time.Second)
		} else if !C.Expires.IsZero() {
			Stored.Expires = C.Expires
		}
		J.store(Stored)
	}
}

func SameSiteName(Mode http.SameSite) string {
	switch Mode {
	case http.SameSiteLaxMode:
		return "lax"
	case http.SameSiteStrictMode:
		return "strict"
	case http.SameSiteNoneMode:
		return "no_restriction"
	}
	return ""
}

func (J *CookieJar) live(Moment time.Time) []*StoredCookie {
	Out := make([]*StoredCookie, 0, len(J.Cookies))
	for Key, C := range J.Cookies {
		if !C.Expires.IsZero() && !C.Expires.After(Moment) {
			delete(J.Cookies, Key)
			continue
		}
		Copy := *C
		Out = append(Out, &Copy)
	}
	return Out
}

// For returns the cookies to send to U: one per name, the most specific one.
func (J *CookieJar) For(U *url.URL) []*StoredCookie {
	Host := strings.ToLower(U.Hostname())
	Path := U.EscapedPath()
	if Path == "" {
		Path = "/"
	}
	Secure := U.Scheme == "https" || U.Scheme == "wss"

	J.Mu.Lock()
	All := J.live(Now())
	J.Mu.Unlock()

	var Matched []*StoredCookie
	for _, C := range All {
		switch {
		case C.AnyDomain():
		case C.HostOnly && Host != C.Domain, !C.HostOnly && !DomainMatch(Host, C.Domain):
			continue
		}
		if PathMatch(Path, C.Path) && (!C.Secure || Secure) {
			Matched = append(Matched, C)
		}
	}
	SortSpecific(Matched)
	Seen := map[string]bool{}
	Out := Matched[:0]
	for _, C := range Matched {
		if !Seen[C.Name] {
			Seen[C.Name] = true
			Out = append(Out, C)
		}
	}
	return Out
}

func SortSpecific(List []*StoredCookie) {
	sort.Slice(List, func(I, K int) bool { return MoreSpecific(List[I], List[K]) })
}

func MoreSpecific(A, B *StoredCookie) bool {
	if A.AnyDomain() != B.AnyDomain() {
		return !A.AnyDomain()
	}
	if len(A.Path) != len(B.Path) {
		return len(A.Path) > len(B.Path)
	}
	if A.HostOnly != B.HostOnly {
		return A.HostOnly
	}
	if len(A.Domain) != len(B.Domain) {
		return len(A.Domain) > len(B.Domain)
	}
	return A.Seq < B.Seq
}

func (J *CookieJar) All() []*StoredCookie {
	J.Mu.Lock()
	Out := J.live(Now())
	J.Mu.Unlock()
	sort.Slice(Out, func(I, K int) bool {
		X, Y := Out[I], Out[K]
		if X.Domain != Y.Domain {
			return X.Domain < Y.Domain
		}
		if X.Path != Y.Path {
			return X.Path < Y.Path
		}
		return X.Name < Y.Name
	})
	return Out
}

// Import stores cookies in browser-export format. An expired entry deletes
// the stored cookie with the same identity.
func (J *CookieJar) Import(DefaultURL *url.URL, Specs []CookieSpec) error {
	Moment := Now()
	J.Mu.Lock()
	defer J.Mu.Unlock()
	for _, S := range Specs {
		if S.Name == "" {
			return NewErr("invalid_argument", "cookie without a name")
		}
		HostOnly := S.HostOnly
		Raw := strings.TrimSpace(S.Domain)
		switch {
		case Raw == "" && DefaultURL != nil:
			Raw, HostOnly = DefaultURL.Hostname(), true
		case strings.HasPrefix(Raw, "."):
			HostOnly = false
		}
		C := &StoredCookie{
			Name: S.Name, Value: S.Value, Domain: NormDomain(Raw), Path: S.Path,
			HostOnly: HostOnly && Raw != "", Secure: S.Secure, HTTPOnly: S.HTTPOnly, SameSite: S.SameSite,
		}
		if C.Path == "" || C.Path[0] != '/' {
			C.Path = "/"
		}
		if !S.Session && S.ExpirationDate > 0 {
			Seconds := int64(S.ExpirationDate)
			C.Expires = time.Unix(Seconds, int64((S.ExpirationDate-float64(Seconds))*1e9))
			if !C.Expires.After(Moment) {
				delete(J.Cookies, CookieKey{C.Name, C.Domain, C.Path})
				continue
			}
		}
		if C.Domain != "" {
			J.dropDomainless(C.Name)
		}
		J.store(C)
	}
	return nil
}

// SetByName overwrites every cookie called Name; when there is none it
// stores a domainless cookie.
func (J *CookieJar) SetByName(Name, Value string) {
	J.Mu.Lock()
	defer J.Mu.Unlock()
	Found := false
	for _, C := range J.Cookies {
		if C.Name == Name {
			C.Value, Found = Value, true
		}
	}
	if !Found {
		J.store(&StoredCookie{Name: Name, Value: Value, Path: "/"})
	}
}

func (J *CookieJar) Delete(Name, Domain, Path string) int {
	Domain = NormDomain(Domain)
	J.Mu.Lock()
	defer J.Mu.Unlock()
	Count := 0
	for Key := range J.Cookies {
		if (Name == "" || Key.Name == Name) && (Domain == "" || Key.Domain == Domain) && (Path == "" || Key.Path == Path) {
			delete(J.Cookies, Key)
			Count++
		}
	}
	return Count
}

func (J *CookieJar) DeleteTree(Domain string) int {
	Domain = NormDomain(Domain)
	J.Mu.Lock()
	defer J.Mu.Unlock()
	Count := 0
	for Key := range J.Cookies {
		if Key.Domain != "" && (Key.Domain == Domain || strings.HasSuffix(Key.Domain, "."+Domain)) {
			delete(J.Cookies, Key)
			Count++
		}
	}
	return Count
}

func (J *CookieJar) Clear() {
	J.Mu.Lock()
	J.Cookies = map[CookieKey]*StoredCookie{}
	J.Mu.Unlock()
}

func (C *StoredCookie) Spec() CookieSpec {
	S := CookieSpec{
		Name: C.Name, Value: C.Value, Domain: C.Domain, Path: C.Path, HostOnly: C.HostOnly,
		Secure: C.Secure, HTTPOnly: C.HTTPOnly, SameSite: C.SameSite, Session: C.Expires.IsZero(),
	}
	if !C.HostOnly && C.Domain != "" {
		S.Domain = "." + C.Domain
	}
	if !C.Expires.IsZero() {
		S.ExpirationDate = float64(C.Expires.UnixNano()) / 1e9
	}
	return S
}

func Specs(List []*StoredCookie) []CookieSpec {
	Out := make([]CookieSpec, 0, len(List))
	for _, C := range List {
		Out = append(Out, C.Spec())
	}
	return Out
}
