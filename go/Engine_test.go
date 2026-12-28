package main

import (
	"net/url"
	"strings"
	"testing"
	"time"
)

func MustUrl(Raw string) *url.URL {
	U, Err := url.Parse(Raw)
	if Err != nil {
		panic(Err)
	}
	return U
}

func Pairs(List []*StoredCookie) string {
	var Out []string
	for _, C := range List {
		Out = append(Out, C.Name+"="+C.Value)
	}
	return strings.Join(Out, "; ")
}

func TestJarIdentity(T *testing.T) {
	J := NewCookieJar()
	Www := MustUrl("https://www.example.com/listing/1")
	J.SetFromResponse(MustUrl("https://example.com/"), []string{"uaid=hostonly; Path=/"})
	J.SetFromResponse(Www, []string{"uaid=a; Domain=example.com; Path=/", "uaid=b; Domain=.example.com; Path=/"})
	if N := len(J.All()); N != 1 {
		T.Fatalf("want 1 stored cookie, got %d", N)
	}
	if Got := Pairs(J.For(Www)); Got != "uaid=b" {
		T.Fatalf("got %q", Got)
	}
	if Got := Pairs(J.For(MustUrl("https://example.org/"))); Got != "" {
		T.Fatalf("leaked: %q", Got)
	}
}

func TestJarHostOnlyBeatsDomain(T *testing.T) {
	J := NewCookieJar()
	J.SetFromResponse(MustUrl("https://www.example.com/"), []string{"s=www; Path=/", "s=parent; Domain=.example.com; Path=/"})
	if Got := Pairs(J.For(MustUrl("https://www.example.com/"))); Got != "s=www" {
		T.Fatalf("www: %q", Got)
	}
	if Got := Pairs(J.For(MustUrl("https://api.example.com/"))); Got != "s=parent" {
		T.Fatalf("api: %q", Got)
	}
}

func TestJarLongestPathWins(T *testing.T) {
	J := NewCookieJar()
	U := MustUrl("https://a.com/x/y")
	J.SetFromResponse(U, []string{"s=root; Path=/", "s=deep; Path=/x"})
	if Got := Pairs(J.For(U)); Got != "s=deep" {
		T.Fatalf("got %q", Got)
	}
}

func TestJarDeletion(T *testing.T) {
	J := NewCookieJar()
	U := MustUrl("https://example.com/")
	J.SetFromResponse(U, []string{"a=1; Domain=.example.com; Path=/", "b=2; Path=/", "c=3; Path=/"})
	J.SetFromResponse(U, []string{
		"a=; Domain=example.com; Path=/; Max-Age=0",
		"b=; Path=/; Expires=Thu, 01 Jan 1970 00:00:00 GMT",
		"c=x; Path=/; Max-Age=3600",
	})
	if Got := Pairs(J.For(U)); Got != "c=x" {
		T.Fatalf("got %q", Got)
	}
}

func TestJarDomainless(T *testing.T) {
	J := NewCookieJar()
	J.SetByName("datadome", "first")
	if Got := Pairs(J.For(MustUrl("https://any.host/"))); Got != "datadome=first" {
		T.Fatalf("domainless not sent: %q", Got)
	}
	J.SetFromResponse(MustUrl("https://www.example.com/"), []string{"datadome=server; Domain=.example.com; Path=/"})
	if N := len(J.All()); N != 1 {
		T.Fatalf("Set-Cookie must replace the domainless cookie, have %d", N)
	}
	J.SetByName("datadome", "updated")
	if Got := Pairs(J.For(MustUrl("https://example.com/"))); Got != "datadome=updated" {
		T.Fatalf("got %q", Got)
	}
	if Got := Pairs(J.For(MustUrl("https://other.com/"))); Got != "" {
		T.Fatalf("got %q", Got)
	}
}

func TestJarDeleteTree(T *testing.T) {
	J := NewCookieJar()
	J.SetFromResponse(MustUrl("https://www.example.com/"), []string{"a=1", "b=2; Domain=.example.com"})
	J.SetFromResponse(MustUrl("https://example.org/"), []string{"c=3"})
	if N := J.DeleteTree("example.com"); N != 2 {
		T.Fatalf("deleted %d", N)
	}
	if N := len(J.All()); N != 1 {
		T.Fatalf("left %d", N)
	}
}

func TestJarExpiryAndSecure(T *testing.T) {
	J := NewCookieJar()
	U := MustUrl("https://example.com/")
	J.SetFromResponse(U, []string{"s=1; Secure; Path=/", "t=1; Max-Age=1; Path=/"})
	if Got := Pairs(J.For(MustUrl("http://example.com/"))); Got != "t=1" {
		T.Fatalf("secure over http: %q", Got)
	}
	defer func() { Now = time.Now }()
	Now = func() time.Time { return time.Now().Add(5 * time.Second) }
	if Got := Pairs(J.For(U)); Got != "s=1" {
		T.Fatalf("expired still sent: %q", Got)
	}
}

func TestBuildOrderAndCookieSlot(T *testing.T) {
	H := [][2]string{{"User-Agent", "x"}, {"Accept", "y"}, {"Priority", "u=0, i"}}
	if Got := strings.Join(BuildOrder([]string{"accept"}, H), ","); Got != "accept,user-agent,priority" {
		T.Fatalf("got %s", Got)
	}
	if Slot := CookieSlot(H, "chrome"); Slot != 2 {
		T.Fatalf("cookie slot %d", Slot)
	}
}

func TestFixupJa3(T *testing.T) {
	In := "771,4865-4866-4867-49195,0-23-65281-10-11-35-16-5-13-18-51-45-43-27-17613-65037,4588-29-23-24,0"
	Out, Exts, Err := FixupJa3(In, true)
	if Err != nil {
		T.Fatal(Err)
	}
	F := strings.Split(Out, ",")
	if !strings.HasPrefix(F[1], "2570-4865") || !strings.HasPrefix(F[2], "2570-0-") ||
		!strings.HasSuffix(F[2], "-65037-2570") || !strings.HasPrefix(F[3], "2570-4588") || Exts[0] != "2570" {
		T.Fatalf("grease not restored: %s", Out)
	}
	if Out, _, _ := FixupJa3("771,56026-4865,6682-0-17613-14906,10794-29,0", true); Out != "771,2570-4865,2570-0-17613-2570,2570-29,0" {
		T.Fatalf("got %s", Out)
	}
	Ff := "771,4865-4867,0-23-65281-10-11-35-16-5-34-51-43-13-45-28-65037,4588-29-23,0"
	if Out, _, _ := FixupJa3(Ff, true); strings.Contains(Out, "2570") {
		T.Fatalf("firefox changed: %s", Out)
	}
	if Out, _, _ := FixupJa3(In, false); strings.Contains(Out, "2570") {
		T.Fatalf("restore=false changed: %s", Out)
	}
	if _, _, Err := FixupJa3("771,1,2", true); Err == nil {
		T.Fatal("want error")
	}
}

func TestLocalAddress(T *testing.T) {
	if A, Err := ParseLocalAddress("10.0.0.2:0"); Err != nil || A.IP.String() != "10.0.0.2" {
		T.Fatalf("%v %v", A, Err)
	}
	if _, Err := ParseLocalAddress("not-an-ip"); Err == nil {
		T.Fatal("want error")
	}
}

func TestJarExpiryPerCookieMicroseconds(T *testing.T) {
	J := NewCookieJar()
	Tick := time.Date(2026, 12, 11, 12, 0, 0, 123456789, time.UTC)
	defer func() { Now = time.Now }()
	Now = func() time.Time {
		Tick = Tick.Add(1357 * time.Nanosecond)
		return Tick
	}
	J.SetFromResponse(MustUrl("https://www.example.com/"), []string{
		"a=1; Max-Age=31536000; Path=/", "b=2; Max-Age=31536000; Path=/", "c=3; Max-Age=86400; Path=/",
	})
	Seen := map[float64]bool{}
	for _, Item := range Specs(J.All()) {
		if Seen[Item.ExpirationDate] {
			T.Fatalf("two cookies share expirationDate %v", Item.ExpirationDate)
		}
		Seen[Item.ExpirationDate] = true
		Micro := Item.ExpirationDate * 1e6
		if Micro != float64(int64(Micro+0.5)) {
			T.Fatalf("expirationDate %v has more than microsecond precision", Item.ExpirationDate)
		}
	}
}

func TestJarImportKeepsBrowserExpiry(T *testing.T) {
	J := NewCookieJar()
	Values := []float64{1828538293.57016, 1828538293.333039, 1831188993.92633}
	for I, Value := range Values {
		Name := string(rune('a' + I))
		if Err := J.Import(nil, []CookieSpec{{Name: Name, Value: "1", Domain: ".example.com", Path: "/", ExpirationDate: Value}}); Err != nil {
			T.Fatal(Err)
		}
	}
	for I, Item := range Specs(J.All()) {
		if Item.ExpirationDate != Values[I] {
			T.Fatalf("expirationDate changed on round trip: %v -> %v", Values[I], Item.ExpirationDate)
		}
	}
}

func TestRefererFor(T *testing.T) {
	Cases := [][3]string{
		{"https://etsy.com/", "https://www.etsy.com/", "https://etsy.com/"},
		{"https://example.com/a/b?q=1#x", "https://example.com/c", "https://example.com/a/b?q=1"},
		{"https://u:p@example.com/a", "https://example.com/c", "https://example.com/a"},
		{"https://example.com/a", "https://other.org/", "https://example.com/"},
		{"https://example.com/a", "http://example.com/", ""},
		{"http://example.com/a", "https://example.com/", "http://example.com/"},
	}
	for _, C := range Cases {
		if Got := RefererFor(MustUrl(C[0]), MustUrl(C[1])); Got != C[2] {
			T.Fatalf("RefererFor(%s, %s) = %q, want %q", C[0], C[1], Got, C[2])
		}
	}
}

func TestSetRefererChromeSlot(T *testing.T) {
	Headers := [][2]string{{"user-agent", "x"}, {"sec-fetch-dest", "document"}, {"accept-encoding", "gzip"}, {"priority", "u=0, i"}}
	Got := SetReferer(Headers, "https://etsy.com/", "chrome")
	if Got[2][0] != "Referer" || Got[3][0] != "accept-encoding" {
		T.Fatalf("Referer in the wrong place: %v", Got)
	}
	Got = SetReferer(Got, "https://www.etsy.com/", "chrome")
	if len(Got) != 5 || Got[2][1] != "https://www.etsy.com/" {
		T.Fatalf("Referer not replaced: %v", Got)
	}
	if Got = SetReferer(Got, "", "chrome"); HeaderIndex(Got, "referer") >= 0 {
		T.Fatalf("empty Referer must remove it: %v", Got)
	}
}
