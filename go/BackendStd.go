//go:build stdlib

// Test transport on net/http (go build -tags stdlib): same engine, no fingerprinting.

package main

import (
	"bytes"
	"context"
	"crypto/tls"
	"io"
	"net"
	"net/http"
	"net/url"
	"sort"
	"strings"
)

const BackendName = "stdlib"

type ProfileInfo struct {
	Name              string   `json:"name"`
	PseudoHeaderOrder []string `json:"pseudo_header_order"`
}

var (
	ChromeOrder  = []string{":method", ":authority", ":scheme", ":path"}
	FirefoxOrder = []string{":method", ":path", ":authority", ":scheme"}
	SafariOrder  = []string{":method", ":scheme", ":authority", ":path"}
)

func ProfileInfos() []ProfileInfo {
	var Out []ProfileInfo
	for _, Name := range []string{"chrome_133", "chrome_144", "chrome_154", "chrome_154_PSK", "chrome_158", "chrome_158_PSK", "chrome_159", "chrome_159_PSK", "firefox_148", "safari_ios_26_0"} {
		Order := ChromeOrder
		if strings.HasPrefix(Name, "firefox") {
			Order = FirefoxOrder
		} else if strings.HasPrefix(Name, "safari") {
			Order = SafariOrder
		}
		Out = append(Out, ProfileInfo{Name, Order})
	}
	return Out
}

func DefaultProfileName() string { return "chrome_159" }

type StdTransport struct {
	Client *http.Client
	Tr     *http.Transport
}

func NewTransport(Cfg TransportConfig) (Transport, error) {
	if Cfg.Profile != "" {
		Found := false
		for _, P := range ProfileInfos() {
			if P.Name == Cfg.Profile {
				Found = true
				if len(Cfg.PseudoHeaderOrder) > 0 && strings.Join(Cfg.PseudoHeaderOrder, ",") != strings.Join(P.PseudoHeaderOrder, ",") {
					return nil, NewErr("config", "profile %s uses pseudo header order %v", P.Name, P.PseudoHeaderOrder)
				}
			}
		}
		if !Found {
			return nil, NewErr("config", "unknown client profile %q", Cfg.Profile)
		}
	}
	Tr := &http.Transport{
		Proxy:              http.ProxyFromEnvironment,
		TLSClientConfig:    &tls.Config{InsecureSkipVerify: Cfg.InsecureSkipVerify},
		ForceAttemptHTTP2:  Cfg.HttpVersion != "1.1",
		DisableCompression: true,
	}
	if Cfg.HttpVersion == "1.1" {
		Tr.TLSNextProto = map[string]func(string, *tls.Conn) http.RoundTripper{}
	}
	if Cfg.Proxy != "" {
		U, Err := url.Parse(Cfg.Proxy)
		if Err != nil {
			return nil, NewErr("proxy", "bad proxy url: %v", Err)
		}
		Tr.Proxy = http.ProxyURL(U)
	}
	if Cfg.LocalAddress != "" {
		Addr, Err := ParseLocalAddress(Cfg.LocalAddress)
		if Err != nil {
			return nil, Err
		}
		Tr.DialContext = (&net.Dialer{LocalAddr: Addr}).DialContext
	}
	Client := &http.Client{
		Transport:     Tr,
		CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse },
	}
	return &StdTransport{Client: Client, Tr: Tr}, nil
}

func (T *StdTransport) RoundTrip(Ctx context.Context, R *RawRequest) (*RawResponse, error) {
	var Body io.Reader
	if len(R.Body) > 0 {
		Body = bytes.NewReader(R.Body)
	}
	Req, Err := http.NewRequestWithContext(Ctx, R.Method, R.Url, Body)
	if Err != nil {
		return nil, NewErr("invalid_argument", "%v", Err)
	}
	for _, Kv := range R.Headers {
		if strings.EqualFold(Kv[0], "host") {
			Req.Host = Kv[1]
			continue
		}
		Req.Header.Add(Kv[0], Kv[1])
	}
	if R.Host != "" {
		Req.Host = R.Host
	}
	Resp, Err := T.Client.Do(Req)
	if Err != nil {
		return nil, Err
	}
	defer Resp.Body.Close()
	Raw, Err := io.ReadAll(Resp.Body)
	if Err != nil {
		return nil, NewErr("connection", "reading body: %v", Err)
	}
	Out := &RawResponse{Status: Resp.StatusCode, Body: DecodeBody(Resp.Header.Get("Content-Encoding"), Raw), Proto: Resp.Proto}
	Keys := make([]string, 0, len(Resp.Header))
	for K := range Resp.Header {
		Keys = append(Keys, K)
	}
	sort.Strings(Keys)
	for _, K := range Keys {
		for _, V := range Resp.Header[K] {
			Out.Headers = append(Out.Headers, [2]string{K, V})
		}
	}
	return Out, nil
}

func (T *StdTransport) Close() { T.Tr.CloseIdleConnections() }
