package main

import (
	"net/url"
	"strings"
	"testing"
)

func Order(Headers [][2]string) string { return strings.Join(BuildOrder(nil, Headers), ",") }

func TestAddHints(T *testing.T) {
	Headers := [][2]string{{"sec-ch-ua", "a"}, {"sec-ch-ua-mobile", "b"}, {"sec-ch-ua-platform", "c"}, {"user-agent", "u"}, {"accept", "x"}, {"sec-fetch-site", "none"}}
	Values := [][2]string{{"dpr", "1"}, {"sec-ch-ua-arch", "x86"}, {"rtt", "50"}}
	Wanted := map[string]bool{"dpr": true, "sec-ch-ua-arch": true, "unknown": true}
	if Got := Order(AddHints(Headers, Values, Wanted, "")); Got != "dpr,sec-ch-ua,sec-ch-ua-mobile,sec-ch-ua-arch,sec-ch-ua-platform,user-agent,accept,sec-fetch-site" {
		T.Error(Got)
	}
	if Got := Order(AddHints(Headers, Values, Wanted, "sec-fetch-site")); Got != "user-agent,accept,dpr,sec-ch-ua,sec-ch-ua-mobile,sec-ch-ua-arch,sec-ch-ua-platform,sec-fetch-site" {
		T.Error(Got)
	}
	Own := append([][2]string{{"DPR", "2"}}, Headers...)
	if Got := AddHints(Own, Values, Wanted, ""); Got[HeaderIndex(Got, "dpr")][1] != "2" || strings.Count(Order(Got), "dpr") != 1 {
		T.Error(Got)
	}
	Apart := [][2]string{{"sec-ch-ua", "a"}, {"user-agent", "u"}, {"sec-ch-ua-mobile", "b"}}
	if Got := Order(AddHints(Apart, Values, Wanted, "")); Got != "dpr,sec-ch-ua-arch,sec-ch-ua,user-agent,sec-ch-ua-mobile" {
		T.Error(Got)
	}
	if Got := Order(AddHints([][2]string{{"user-agent", "u"}}, Values, Wanted, "")); Got != "user-agent" {
		T.Error(Got)
	}
}

func TestHintStore(T *testing.T) {
	var H HintStore
	Site, _ := url.Parse("https://Example.com/a")
	Same, _ := url.Parse("https://example.com:443/b")
	Port, _ := url.Parse("https://example.com:8443/")
	Plain, _ := url.Parse("http://example.com/")
	H.Learn(Site, [][2]string{{"Accept-Ch", "DPR, Sec-CH-UA-Arch"}, {"accept-ch", "RTT"}})
	if Got := H.For(Same); len(Got) != 3 || !Got["sec-ch-ua-arch"] || !Got["rtt"] {
		T.Error(Got)
	}
	if len(H.For(Port)) != 0 {
		T.Error("another port is another origin")
	}
	H.Learn(Site, nil)
	if len(H.For(Site)) != 3 {
		T.Error("no header must keep the list")
	}
	H.Learn(Site, [][2]string{{"accept-ch", ""}})
	if len(H.For(Site)) != 0 {
		T.Error("an empty list must clear")
	}
	H.Learn(Plain, [][2]string{{"accept-ch", "DPR"}})
	if len(H.For(Plain)) != 0 {
		T.Error("plain http must be ignored")
	}
}
