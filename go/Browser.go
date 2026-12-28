package main

import (
	"net"
	"net/textproto"
	"net/url"
	"strconv"
	"strings"

	"golang.org/x/net/publicsuffix"
)

// ProfileBrowser is the engine family of a profile ("chrome", "firefox", "safari" or
// "" for apps) and, for Chromium browsers and Firefox, the engine version.
func ProfileBrowser(Name string) (string, int) {
	Parts := strings.Split(strings.ToLower(Name), "_")
	Major := 0
	if len(Parts) > 1 {
		Major, _ = strconv.Atoi(Parts[1])
	}
	switch Parts[0] {
	case "chrome", "brave":
		return "chrome", Major
	case "opera": // Opera 89 is Chromium 103
		return "chrome", Major + 14
	case "firefox":
		return "firefox", Major
	case "safari":
		return "safari", 0
	case "cloudscraper":
		return "chrome", 0
	}
	return "", 0
}

// ShufflesExtensions tells whether the browser sends its TLS extensions in a new
// order on every connection: Chromium does since version 110, nobody else.
func ShufflesExtensions(Name string) bool {
	Family, Major := ProfileBrowser(Name)
	return Family == "chrome" && Major >= 110
}

// SameSite reports whether cookies given for one request may follow it from
// First to Next: the same host or another host of the same registrable domain
// (example.com, www.example.com), never from https to http.
func SameSite(First, Next *url.URL) bool {
	if First.Scheme == "https" && Next.Scheme != "https" {
		return false
	}
	A, B := strings.ToLower(First.Hostname()), strings.ToLower(Next.Hostname())
	if A == B {
		return true
	}
	if net.ParseIP(A) != nil || net.ParseIP(B) != nil {
		return false
	}
	SiteA, ErrA := publicsuffix.EffectiveTLDPlusOne(A)
	SiteB, ErrB := publicsuffix.EffectiveTLDPlusOne(B)
	return ErrA == nil && ErrB == nil && SiteA == SiteB
}

func IndexOf(List []string, Names ...string) int {
	for I, Item := range List {
		for _, Name := range Names {
			if Item == Name {
				return I
			}
		}
	}
	return -1
}

func InsertAt(List []string, Pos int, Name string) []string {
	return append(List[:Pos], append([]string{Name}, List[Pos:]...)...)
}

// PlaceTransportHeaders adds the headers the engine writes itself (host, connection,
// content-length) to the order, where the browser sends them. Explicit is how many
// leading names come from header_order: those stay first.
//
//	Chrome:  host, connection, content-length, ...
//	Firefox: host, ..., accept-encoding, content-type, content-length, origin, connection, referer, cookie, ...
func PlaceTransportHeaders(Order []string, Explicit int, Family string) []string {
	Order = append([]string(nil), Order...)
	if IndexOf(Order, "content-length") < 0 {
		Pos := Explicit
		if Family != "chrome" {
			if I := IndexOf(Order, "content-type"); I >= 0 {
				Pos = max(Pos, I+1)
			} else if I := IndexOf(Order, "accept-encoding"); I >= 0 && Family == "firefox" {
				Pos = max(Pos, I+1)
			} else {
				Pos = len(Order)
			}
		}
		Order = InsertAt(Order, Pos, "content-length")
	}
	if IndexOf(Order, "connection") < 0 {
		Pos := 0
		if Family == "firefox" {
			if Pos = IndexOf(Order, "referer", "cookie", "upgrade-insecure-requests"); Pos < 0 {
				Pos = len(Order)
			}
		} else if Family != "chrome" {
			Pos = len(Order)
		}
		Order = InsertAt(Order, Pos, "connection")
	}
	if IndexOf(Order, "host") < 0 {
		Order = InsertAt(Order, 0, "host")
	}
	return Order
}

// MoveClientHints reorders the headers of a redirected request like Chromium, which
// adds the client hints (sec-ch-*) anew on every redirect: they follow sec-fetch-dest.
func MoveClientHints(Headers [][2]string) [][2]string {
	var Hints, Rest [][2]string
	for _, Kv := range Headers {
		if strings.HasPrefix(strings.ToLower(Kv[0]), "sec-ch-") {
			Hints = append(Hints, Kv)
		} else {
			Rest = append(Rest, Kv)
		}
	}
	Pos := HeaderIndex(Rest, "sec-fetch-dest")
	if Pos < 0 {
		return Headers
	}
	return append(Rest[:Pos+1:Pos+1], append(Hints, Rest[Pos+1:]...)...)
}

// EngineHeaders are looked up by the engine under exactly this spelling.
var EngineHeaders = map[string]bool{
	"User-Agent": true, "Accept-Encoding": true, "Host": true, "Content-Length": true, "Connection": true,
	"Transfer-Encoding": true, "Range": true, "Expect": true, "Upgrade": true, "Trailer": true, "Cookie": true,
}

// WireName is how a header name is spelled over HTTP/1.1 (later versions send lower
// case): the caller's spelling if it has capitals, otherwise the browsers'.
func WireName(Name string) string {
	Canonical := textproto.CanonicalMIMEHeaderKey(Name)
	if EngineHeaders[Canonical] {
		return Canonical
	}
	Lower := strings.ToLower(Name)
	switch {
	case Name != Lower:
		return Name
	case strings.HasPrefix(Lower, "sec-ch-"), IndexOf(HintOrder, Lower) >= 0:
		return Lower
	case Lower == "dnt" || Lower == "te":
		return strings.ToUpper(Lower)
	case Lower == "sec-gpc":
		return "Sec-GPC"
	}
	return Canonical
}
