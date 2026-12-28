package main

import (
	"net/url"
	"strings"
	"testing"
)

func TestShufflesExtensions(T *testing.T) {
	for Name, Want := range map[string]bool{
		"chrome_103": false, "chrome_109": false, "chrome_110": true, "chrome_158_PSK": true, "brave_146": true,
		"opera_91": false, "firefox_148": false, "safari_ios_26_0": false, "okhttp4_android_13": false, "cloudscraper": false,
	} {
		if Got := ShufflesExtensions(Name); Got != Want {
			T.Errorf("%s: %v", Name, Got)
		}
	}
}

func TestSameSite(T *testing.T) {
	for _, Case := range []struct {
		First, Next string
		Want        bool
	}{
		{"https://example.com/a", "https://example.com/b", true},
		{"https://example.com/", "https://www.example.com/", true},
		{"http://example.com/", "https://www.example.com/", true},
		{"https://example.com/", "http://example.com/", false},
		{"https://example.com/", "https://example.org/", false},
		{"https://a.github.io/", "https://b.github.io/", false},
		{"https://shop.co.uk/", "https://other.co.uk/", false},
		{"http://127.0.0.1:1/", "http://127.0.0.1:2/", true},
		{"http://127.0.0.1:1/", "http://localhost:1/", false},
	} {
		First, _ := url.Parse(Case.First)
		Next, _ := url.Parse(Case.Next)
		if Got := SameSite(First, Next); Got != Case.Want {
			T.Errorf("%s -> %s: %v", Case.First, Case.Next, Got)
		}
	}
}

func TestPlaceTransportHeaders(T *testing.T) {
	Chrome := []string{"sec-ch-ua", "content-type", "user-agent"}
	Firefox := []string{"user-agent", "accept-encoding", "content-type", "origin", "referer", "cookie", "upgrade-insecure-requests"}
	for _, Case := range []struct {
		Order    []string
		Explicit int
		Family   string
		Want     string
	}{
		{Chrome, 0, "chrome", "host,connection,content-length,sec-ch-ua,content-type,user-agent"},
		{Chrome, 1, "chrome", "host,connection,sec-ch-ua,content-length,content-type,user-agent"},
		{Firefox, 0, "firefox", "host,user-agent,accept-encoding,content-type,content-length,origin,connection,referer,cookie,upgrade-insecure-requests"},
		{[]string{"content-length", "host", "a"}, 3, "chrome", "connection,content-length,host,a"},
	} {
		if Got := strings.Join(PlaceTransportHeaders(Case.Order, Case.Explicit, Case.Family), ","); Got != Case.Want {
			T.Errorf("%s: %s", Case.Family, Got)
		}
	}
}

func TestFirefoxCookieAndRefererSlots(T *testing.T) {
	Headers := [][2]string{{"user-agent", "x"}, {"accept-encoding", "x"}, {"upgrade-insecure-requests", "1"}, {"te", "trailers"}}
	if Slot := CookieSlot(Headers, "firefox"); Slot != 2 {
		T.Errorf("cookie slot %d", Slot)
	}
	if Got := SetReferer(Headers, "https://example.com/", "firefox"); HeaderIndex(Got, "referer") != 2 {
		T.Errorf("referer at %d", HeaderIndex(Got, "referer"))
	}
}

func TestWireName(T *testing.T) {
	for Name, Want := range map[string]string{
		"sec-ch-ua": "sec-ch-ua", "dpr": "dpr", "sec-fetch-mode": "Sec-Fetch-Mode", "te": "TE", "x-api-key": "X-Api-Key",
		"X-API-Key": "X-API-Key", "USER-AGENT": "User-Agent",
	} {
		if Got := WireName(Name); Got != Want {
			T.Errorf("%s: %s", Name, Got)
		}
	}
}

func TestMoveClientHints(T *testing.T) {
	Headers := [][2]string{{"sec-ch-ua", "a"}, {"Sec-CH-UA-Mobile", "b"}, {"user-agent", "c"}, {"sec-fetch-dest", "d"}, {"accept-encoding", "e"}}
	for Hop := 0; Hop < 2; Hop++ { // a second redirect keeps the order
		Headers = MoveClientHints(Headers)
		if Got := strings.Join(BuildOrder(nil, Headers), ","); Got != "user-agent,sec-fetch-dest,sec-ch-ua,sec-ch-ua-mobile,accept-encoding" {
			T.Fatal(Got)
		}
	}
	Bare := [][2]string{{"sec-ch-ua", "a"}, {"x", "b"}}
	if Got := MoveClientHints(Bare); Got[0][0] != "sec-ch-ua" {
		T.Error(Got)
	}
}
