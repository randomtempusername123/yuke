package main

import (
	"net"
	"net/url"
	"strings"
	"sync"
)

// HintOrder is the order in which Chrome sends client hints (live capture of
// Chrome 159), the three it always sends included.
var HintOrder = []string{
	"device-memory", "sec-ch-device-memory", "dpr", "sec-ch-dpr", "viewport-width", "sec-ch-viewport-width",
	"sec-ch-viewport-height", "rtt", "downlink", "ect", "sec-ch-ua", "sec-ch-ua-mobile", "sec-ch-ua-full-version",
	"sec-ch-ua-arch", "sec-ch-ua-platform", "sec-ch-ua-platform-version", "sec-ch-ua-model", "sec-ch-ua-bitness",
	"sec-ch-ua-wow64", "sec-ch-ua-full-version-list", "sec-ch-ua-form-factors", "sec-ch-prefers-color-scheme",
	"sec-ch-prefers-reduced-motion", "sec-ch-prefers-reduced-transparency",
}

// HintStore remembers which client hints each origin asked for with Accept-CH.
type HintStore struct {
	Mu      sync.Mutex
	Origins map[string]map[string]bool
}

func Origin(U *url.URL) string {
	Port := U.Port()
	if Port == "" {
		Port = map[string]string{"https": "443", "http": "80"}[U.Scheme]
	}
	return U.Scheme + "://" + strings.ToLower(U.Hostname()) + ":" + Port
}

// Trustworthy: Chrome honours Accept-CH over https and on the local machine only.
func Trustworthy(U *url.URL) bool {
	Host := strings.ToLower(U.Hostname())
	Ip := net.ParseIP(Host)
	return U.Scheme == "https" || Host == "localhost" || strings.HasSuffix(Host, ".localhost") || Ip != nil && Ip.IsLoopback()
}

func (H *HintStore) For(U *url.URL) map[string]bool {
	H.Mu.Lock()
	defer H.Mu.Unlock()
	return H.Origins[Origin(U)]
}

func HintNames(Headers [][2]string, Name string) (map[string]bool, bool) {
	Names, Found := map[string]bool{}, false
	for _, Kv := range Headers {
		if strings.EqualFold(Kv[0], Name) {
			Found = true
			for _, Item := range strings.Split(Kv[1], ",") {
				if Item = strings.ToLower(strings.TrimSpace(Item)); Item != "" {
					Names[Item] = true
				}
			}
		}
	}
	return Names, Found
}

// Learn applies Accept-CH of a response: a new list replaces the old one, an
// empty one clears it, no header keeps it.
func (H *HintStore) Learn(U *url.URL, Headers [][2]string) {
	Names, Found := HintNames(Headers, "accept-ch")
	if !Found || !Trustworthy(U) {
		return
	}
	H.Mu.Lock()
	defer H.Mu.Unlock()
	if H.Origins == nil {
		H.Origins = map[string]map[string]bool{}
	}
	H.Origins[Origin(U)] = Names
}

// CriticalMissing: the response lists a hint in Critical-CH that Chrome could
// send now but did not, so Chrome repeats the request at once.
func CriticalMissing(Response, Sent, Values [][2]string, Wanted map[string]bool) bool {
	Critical, _ := HintNames(Response, "critical-ch")
	for Name := range Critical {
		if Wanted[Name] && HeaderIndex(Values, Name) >= 0 && HeaderIndex(Sent, Name) < 0 {
			return true
		}
	}
	return false
}

// AddHints merges the wanted hints into the headers. They surround sec-ch-ua in
// HintOrder; Before names the header the whole block goes in front of ("" = it
// stays where it is). Hints the caller set are kept.
func AddHints(Headers, Values [][2]string, Wanted map[string]bool, Before string) [][2]string {
	First, Last, Known := -1, -1, map[string][2]string{}
	for I, Kv := range Headers {
		Name := strings.ToLower(Kv[0])
		if IndexOf(HintOrder, Name) >= 0 {
			if First < 0 {
				First = I
			}
			Last = I
			Known[Name] = Kv
		}
	}
	if First < 0 {
		return Headers // not Chrome's headers
	}
	Contiguous := Last-First+1 == len(Known)
	Added := false
	for _, Kv := range Values {
		Name := strings.ToLower(Kv[0])
		if _, Set := Known[Name]; Wanted[Name] && !Set {
			Known[Name] = Kv
			Added = true
		}
	}
	if !Added && Before == "" {
		return Headers
	}
	var Block, Rest [][2]string
	Pos := First
	if Contiguous {
		for I, Kv := range Headers {
			if I < First || I > Last {
				Rest = append(Rest, Kv)
			}
		}
	} else { // the caller arranged the hints: leave those alone
		Rest = Headers
		for _, Kv := range Headers {
			delete(Known, strings.ToLower(Kv[0]))
		}
	}
	for _, Name := range HintOrder {
		if Kv, Found := Known[Name]; Found {
			Block = append(Block, Kv)
		}
	}
	if I := HeaderIndex(Rest, Before); Before != "" && I >= 0 && Contiguous {
		Pos = I
	}
	Out := append([][2]string{}, Rest[:Pos]...)
	return append(append(Out, Block...), Rest[Pos:]...)
}
