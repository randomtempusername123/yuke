package main

import (
	"bytes"
	"compress/flate"
	"compress/gzip"
	"compress/zlib"
	"context"
	"encoding/json"
	"errors"
	"io"
	"net"
	"net/url"
	"strconv"
	"strings"
	"sync"
	"time"
)

const MaxTransports = 8

type PriorityParam struct {
	StreamDep uint32 `json:"streamDep"`
	Exclusive bool   `json:"exclusive"`
	Weight    uint8  `json:"weight"`
}

type PriorityFrame struct {
	StreamID      uint32        `json:"streamID"`
	PriorityParam PriorityParam `json:"priorityParam"`
}

type CustomTls struct {
	Ja3                      string            `json:"ja3"`
	SignatureAlgorithms      []string          `json:"signature_algorithms,omitempty"`
	DelegatedCredentials     []string          `json:"delegated_credentials,omitempty"`
	SupportedVersions        []string          `json:"supported_versions,omitempty"`
	KeyShareCurves           []string          `json:"key_share_curves,omitempty"`
	Alpn                     []string          `json:"alpn,omitempty"`
	Alps                     []string          `json:"alps,omitempty"`
	CertCompressionAlgos     []string          `json:"cert_compression_algos,omitempty"`
	EchCandidatePayloads     []uint16          `json:"ech_candidate_payloads,omitempty"`
	EchCandidateCipherSuites [][2]string       `json:"ech_candidate_cipher_suites,omitempty"`
	RecordSizeLimit          uint16            `json:"record_size_limit,omitempty"`
	TrustAnchorsPayload      string            `json:"trust_anchors_payload,omitempty"`
	H2Settings               map[string]uint32 `json:"h2_settings,omitempty"`
	H2SettingsOrder          []string          `json:"h2_settings_order,omitempty"`
	ConnectionFlow           uint32            `json:"connection_flow,omitempty"`
	PriorityFrames           []PriorityFrame   `json:"priority_frames,omitempty"`
	HeaderPriority           *PriorityParam    `json:"header_priority,omitempty"`
	NoChromeDefaults         bool              `json:"no_chrome_defaults,omitempty"`
}

type TransportConfig struct {
	Profile                 string              `json:"profile,omitempty"`
	Custom                  *CustomTls          `json:"custom,omitempty"`
	HttpVersion             string              `json:"http_version,omitempty"`
	Proxy                   string              `json:"proxy,omitempty"`
	InsecureSkipVerify      bool                `json:"insecure_skip_verify,omitempty"`
	RandomTlsExtensionOrder *bool               `json:"random_tls_extension_order,omitempty"` // nil: as the browser does
	DisableIPv6             bool                `json:"disable_ipv6,omitempty"`
	DisableIPv4             bool                `json:"disable_ipv4,omitempty"`
	DisableSessionTickets   bool                `json:"disable_session_tickets,omitempty"`
	ServerNameOverwrite     string              `json:"server_name_overwrite,omitempty"`
	LocalAddress            string              `json:"local_address,omitempty"`
	CertificatePins         map[string][]string `json:"certificate_pins,omitempty"`
	PseudoHeaderOrder       []string            `json:"pseudo_header_order,omitempty"`
}

type SessionConfig struct {
	TransportConfig
	TimeoutMs       int  `json:"timeout_ms"`
	FollowRedirects bool `json:"follow_redirects"`
	MaxRedirects    int  `json:"max_redirects"`
	RedirectReferer bool `json:"redirect_referer"`
}

func DefaultSessionConfig() SessionConfig {
	return SessionConfig{TimeoutMs: 30000, FollowRedirects: true, MaxRedirects: 30}
}

func (T TransportConfig) Key() string {
	Data, _ := json.Marshal(T)
	return string(Data)
}

type ReqSpec struct {
	Method          string      `json:"method"`
	Url             string      `json:"url"`
	Headers         [][2]string `json:"headers"`
	HeaderOrder     []string    `json:"header_order"`
	Cookies         [][2]string `json:"cookies"`
	BodyB64         string      `json:"body_b64"`
	TimeoutMs       *int        `json:"timeout_ms"`
	FollowRedirects *bool       `json:"follow_redirects"`
	MaxRedirects    *int        `json:"max_redirects"`
	Proxy           *string     `json:"proxy"`
	HttpVersion     string      `json:"http_version"`
	HostOverride    string      `json:"host_override"`
	ClientHints     [][2]string `json:"client_hints"` // values to answer Accept-CH with
}

type HistoryEntry struct {
	Status  int         `json:"status"`
	Url     string      `json:"url"`
	Headers [][2]string `json:"headers"`
}

type RespSpec struct {
	Status  int            `json:"status"`
	Headers [][2]string    `json:"headers"`
	BodyB64 string         `json:"body_b64"`
	Url     string         `json:"url"`
	Proto   string         `json:"proto"`
	History []HistoryEntry `json:"history"`
}

type RawRequest struct {
	Method  string
	Url     string
	Headers [][2]string
	Order   []string
	Body    []byte
	Host    string
}

type RawResponse struct {
	Status  int
	Headers [][2]string
	Body    []byte
	Proto   string
}

type Transport interface {
	RoundTrip(Ctx context.Context, R *RawRequest) (*RawResponse, error)
	Close()
}

type LruEntry struct {
	Client Transport
	Used   uint64
}

type Session struct {
	Mu      sync.Mutex
	Config  SessionConfig
	Jar     *CookieJar
	Clients map[string]*LruEntry
	Tick    uint64
	Hints   HintStore
}

func Normalize(Cfg SessionConfig) SessionConfig {
	if Cfg.MaxRedirects < 0 {
		Cfg.MaxRedirects = 30
	}
	if Cfg.HttpVersion == "auto" {
		Cfg.HttpVersion = ""
	}
	return Cfg
}

func NewSession(Cfg SessionConfig) (*Session, error) {
	S := &Session{Config: Normalize(Cfg), Jar: NewCookieJar(), Clients: map[string]*LruEntry{}}
	if _, Err := S.Transport(S.Config.TransportConfig); Err != nil {
		return nil, Err
	}
	return S, nil
}

func (S *Session) Configure(Cfg SessionConfig) error {
	Cfg = Normalize(Cfg)
	if _, Err := S.Transport(Cfg.TransportConfig); Err != nil {
		return Err
	}
	S.Mu.Lock()
	S.Config = Cfg
	S.Mu.Unlock()
	return nil
}

func (S *Session) Snapshot() SessionConfig {
	S.Mu.Lock()
	defer S.Mu.Unlock()
	return S.Config
}

func (S *Session) Transport(T TransportConfig) (Transport, error) {
	if T.HttpVersion == "auto" {
		T.HttpVersion = ""
	}
	Key := T.Key()
	S.Mu.Lock()
	defer S.Mu.Unlock()
	S.Tick++
	if Entry, Found := S.Clients[Key]; Found {
		Entry.Used = S.Tick
		return Entry.Client, nil
	}
	Client, Err := NewTransport(T)
	if Err != nil {
		return nil, Err
	}
	if len(S.Clients) >= MaxTransports {
		OldKey, Oldest := "", ^uint64(0)
		for K, Entry := range S.Clients {
			if Entry.Used < Oldest {
				OldKey, Oldest = K, Entry.Used
			}
		}
		S.Clients[OldKey].Client.Close()
		delete(S.Clients, OldKey)
	}
	S.Clients[Key] = &LruEntry{Client: Client, Used: S.Tick}
	return Client, nil
}

func (S *Session) TransportCount() int {
	S.Mu.Lock()
	defer S.Mu.Unlock()
	return len(S.Clients)
}

func (S *Session) Reset() {
	S.Mu.Lock()
	defer S.Mu.Unlock()
	for Key, Entry := range S.Clients {
		Entry.Client.Close()
		delete(S.Clients, Key)
	}
}

func (S *Session) Close() { S.Reset() }

func HeaderIndex(Headers [][2]string, Name string) int {
	for I, Kv := range Headers {
		if strings.EqualFold(Kv[0], Name) {
			return I
		}
	}
	return -1
}

func RemoveHeaders(Headers [][2]string, Names ...string) [][2]string {
	Out := make([][2]string, 0, len(Headers))
	for _, Kv := range Headers {
		Drop := false
		for _, Name := range Names {
			if strings.EqualFold(Kv[0], Name) {
				Drop = true
			}
		}
		if !Drop {
			Out = append(Out, Kv)
		}
	}
	return Out
}

func ParseCookieHeader(Value string) [][2]string {
	var Out [][2]string
	for _, Part := range strings.Split(Value, ";") {
		if Part = strings.TrimSpace(Part); Part != "" {
			Name, Val, _ := strings.Cut(Part, "=")
			Out = append(Out, [2]string{strings.TrimSpace(Name), strings.TrimSpace(Val)})
		}
	}
	return Out
}

// BuildOrder returns the complete lower-case header order: the explicit order
// first, then the remaining headers as they appear in the request.
func BuildOrder(Explicit []string, Headers [][2]string) []string {
	Seen := map[string]bool{}
	Order := make([]string, 0, len(Explicit)+len(Headers))
	for _, Name := range Explicit {
		if Name = strings.ToLower(Name); !Seen[Name] {
			Seen[Name] = true
			Order = append(Order, Name)
		}
	}
	for _, Kv := range Headers {
		if Name := strings.ToLower(Kv[0]); !Seen[Name] {
			Seen[Name] = true
			Order = append(Order, Name)
		}
	}
	return Order
}

// CookieSlot is where a Cookie header goes when the caller did not place one:
// before "priority" / "te" (Chrome's position; Firefox: before
// "upgrade-insecure-requests"), otherwise last.
func CookieSlot(Headers [][2]string, Family string) int {
	if I := HeaderIndex(Headers, "upgrade-insecure-requests"); Family == "firefox" && I >= 0 {
		return I
	}
	for I, Kv := range Headers {
		if Name := strings.ToLower(Kv[0]); Name == "priority" || Name == "te" {
			return I
		}
	}
	return len(Headers)
}

// RefererFor is the Referer a browser sends when it moves from Previous to
// Next (policy strict-origin-when-cross-origin): the full URL within one
// origin, only the origin across origins, nothing from https to http.
func RefererFor(Previous, Next *url.URL) string {
	if Previous.Scheme == "https" && Next.Scheme != "https" {
		return ""
	}
	if strings.EqualFold(Previous.Scheme, Next.Scheme) && strings.EqualFold(Previous.Host, Next.Host) {
		Copy := *Previous
		Copy.User, Copy.Fragment, Copy.RawFragment = nil, "", ""
		return Copy.String()
	}
	return Previous.Scheme + "://" + Previous.Host + "/"
}

// SetReferer puts Referer where Chrome sends it: after sec-fetch-dest, before
// accept-encoding (or before the cookie slot when there is no accept-encoding).
// Firefox sends it right before the cookies.
func SetReferer(Headers [][2]string, Value, Family string) [][2]string {
	Headers = RemoveHeaders(Headers, "referer")
	if Value == "" {
		return Headers
	}
	Pos := HeaderIndex(Headers, "accept-encoding")
	if Pos < 0 || Family == "firefox" {
		Pos = CookieSlot(Headers, Family)
	}
	return append(Headers[:Pos], append([][2]string{{"Referer", Value}}, Headers[Pos:]...)...)
}

func IsRedirect(Status int) bool {
	return Status == 301 || Status == 302 || Status == 303 || Status == 307 || Status == 308
}

func (S *Session) Do(R *ReqSpec, Body []byte) (*RespSpec, error) {
	Cfg := S.Snapshot()
	Tc := Cfg.TransportConfig
	if R.Proxy != nil {
		Tc.Proxy = *R.Proxy
	}
	if R.HttpVersion != "" {
		Tc.HttpVersion = R.HttpVersion
	}
	Client, Err := S.Transport(Tc)
	if Err != nil {
		return nil, Err
	}

	TimeoutMs := Cfg.TimeoutMs
	if R.TimeoutMs != nil {
		TimeoutMs = *R.TimeoutMs
	}
	Ctx := context.Background()
	if TimeoutMs > 0 {
		var Cancel context.CancelFunc
		Ctx, Cancel = context.WithTimeout(Ctx, time.Duration(TimeoutMs)*time.Millisecond)
		defer Cancel()
	}
	Follow := Cfg.FollowRedirects
	if R.FollowRedirects != nil {
		Follow = *R.FollowRedirects
	}
	Limit := Cfg.MaxRedirects
	if R.MaxRedirects != nil {
		Limit = *R.MaxRedirects
	}

	Headers := append([][2]string(nil), R.Headers...)
	AutoReferer := Cfg.RedirectReferer && HeaderIndex(Headers, "referer") < 0
	CookiePos := HeaderIndex(Headers, "cookie")
	var Overrides [][2]string
	for _, Kv := range Headers {
		if strings.EqualFold(Kv[0], "cookie") {
			Overrides = append(Overrides, ParseCookieHeader(Kv[1])...)
		}
	}
	Overrides = append(Overrides, R.Cookies...)
	Headers = RemoveHeaders(Headers, "cookie")

	Method := strings.ToUpper(R.Method)
	Current, Err := ParseUrl(R.Url)
	if Err != nil {
		return nil, Err
	}
	First := Current
	Family, _ := ProfileBrowser(Tc.Profile)
	if Tc.Custom != nil {
		Family = "chrome"
	}
	var History []HistoryEntry
	Repeated := false // the request is a repeat caused by Critical-CH

	for Hop := 0; ; Hop++ {
		Values := map[string]string{}
		var Names []string
		for _, C := range S.Jar.For(Current) {
			if _, Found := Values[C.Name]; !Found {
				Names = append(Names, C.Name)
			}
			Values[C.Name] = C.Value
		}
		for _, Kv := range Overrides {
			if !SameSite(First, Current) {
				break // cookies= and a Cookie header belong to the site they were given for
			}
			if _, Found := Values[Kv[0]]; !Found {
				Names = append(Names, Kv[0])
			}
			Values[Kv[0]] = Kv[1]
		}
		HopHeaders := append([][2]string(nil), Headers...)
		if len(R.ClientHints) > 0 {
			Before := ""
			if Repeated {
				Before = "sec-fetch-site" // where Chrome has them in the repeated request
			}
			HopHeaders = AddHints(HopHeaders, R.ClientHints, S.Hints.For(Current), Before)
		}
		if len(Names) > 0 {
			Parts := make([]string, len(Names))
			for I, Name := range Names {
				Parts[I] = Name + "=" + Values[Name]
			}
			Pos := CookiePos
			if Pos < 0 || Pos > len(HopHeaders) {
				Pos = CookieSlot(HopHeaders, Family)
			}
			HopHeaders = append(HopHeaders[:Pos], append([][2]string{{"Cookie", strings.Join(Parts, "; ")}}, HopHeaders[Pos:]...)...)
		}

		Order := PlaceTransportHeaders(BuildOrder(R.HeaderOrder, HopHeaders), len(BuildOrder(R.HeaderOrder, nil)), Family)
		Raw := &RawRequest{Method: Method, Url: Current.String(), Headers: HopHeaders, Order: Order, Body: Body}
		if R.HostOverride != "" && Current.Host == First.Host {
			Raw.Host = R.HostOverride
		}

		Resp, Err := Client.RoundTrip(Ctx, Raw)
		if Err != nil {
			if Ctx.Err() != nil {
				return nil, NewErr("timeout", "request timed out after %dms: %v", TimeoutMs, Err)
			}
			return nil, Err
		}
		var SetCookies []string
		for _, Kv := range Resp.Headers {
			if strings.EqualFold(Kv[0], "set-cookie") {
				SetCookies = append(SetCookies, Kv[1])
			}
		}
		S.Jar.SetFromResponse(Current, SetCookies)

		if len(R.ClientHints) > 0 {
			S.Hints.Learn(Current, Resp.Headers)
			if !Repeated && (Method == "GET" || Method == "HEAD") && Trustworthy(Current) &&
				CriticalMissing(Resp.Headers, HopHeaders, R.ClientHints, S.Hints.For(Current)) {
				Repeated = true
				Hop--
				continue
			}
		}
		Repeated = false

		Location := ""
		if I := HeaderIndex(Resp.Headers, "location"); I >= 0 {
			Location = Resp.Headers[I][1]
		}
		if !Follow || !IsRedirect(Resp.Status) || Location == "" {
			return &RespSpec{Status: Resp.Status, Headers: Resp.Headers, Url: Current.String(),
				Proto: Resp.Proto, History: History, BodyB64: EncodeB64(Resp.Body)}, nil
		}
		if Hop >= Limit {
			return nil, NewErr("redirect", "exceeded %d redirects (last: %s)", Limit, Current.String())
		}
		History = append(History, HistoryEntry{Status: Resp.Status, Url: Current.String(), Headers: Resp.Headers})

		Next, Err := Current.Parse(Location)
		if Err != nil {
			return nil, NewErr("redirect", "bad Location %q: %v", Location, Err)
		}
		if Resp.Status == 303 && Method != "HEAD" || (Resp.Status == 301 || Resp.Status == 302) && Method == "POST" {
			Method, Body = "GET", nil
			Headers = RemoveHeaders(Headers, "content-type", "content-length", "transfer-encoding")
		}
		if !strings.EqualFold(Next.Host, Current.Host) {
			Headers = RemoveHeaders(Headers, "authorization")
		}
		if Next.Fragment == "" && Current.Fragment != "" {
			Next.Fragment = Current.Fragment
		}
		if Family == "chrome" && len(R.HeaderOrder) == 0 {
			Headers = MoveClientHints(Headers)
		}
		if AutoReferer {
			Headers = SetReferer(Headers, RefererFor(Current, Next), Family)
			if CookiePos >= 0 && CookiePos < len(Headers) && strings.EqualFold(Headers[CookiePos][0], "referer") {
				CookiePos++
			}
		}
		Current = Next
	}
}

var ExtraDecoders = map[string]func([]byte) ([]byte, error){}

var ErrNotEncoded = errors.New("body does not look encoded")

func DecodeBody(Encoding string, Body []byte) []byte {
	Encoding = strings.ToLower(strings.TrimSpace(Encoding))
	if Encoding == "" || len(Body) == 0 {
		return Body
	}
	Parts := strings.Split(Encoding, ",")
	for I := len(Parts) - 1; I >= 0; I-- {
		Decoded, Err := DecodeOne(strings.TrimSpace(Parts[I]), Body)
		if Err != nil {
			return Body
		}
		Body = Decoded
	}
	return Body
}

func DecodeOne(Encoding string, Data []byte) ([]byte, error) {
	switch Encoding {
	case "", "identity":
		return Data, nil
	case "gzip", "x-gzip":
		if len(Data) < 2 || Data[0] != 0x1f || Data[1] != 0x8b {
			return nil, ErrNotEncoded
		}
		Reader, Err := gzip.NewReader(bytes.NewReader(Data))
		if Err != nil {
			return nil, Err
		}
		defer Reader.Close()
		return io.ReadAll(Reader)
	case "deflate":
		if Reader, Err := zlib.NewReader(bytes.NewReader(Data)); Err == nil {
			defer Reader.Close()
			if Out, Err := io.ReadAll(Reader); Err == nil {
				return Out, nil
			}
		}
		Reader := flate.NewReader(bytes.NewReader(Data))
		defer Reader.Close()
		return io.ReadAll(Reader)
	}
	if Decoder, Found := ExtraDecoders[Encoding]; Found {
		return Decoder(Data)
	}
	return nil, ErrNotEncoded
}

func ParseUrl(Raw string) (*url.URL, error) {
	U, Err := url.Parse(Raw)
	if Err != nil || U.Scheme == "" || U.Host == "" {
		return nil, NewErr("invalid_url", "invalid url %q", Raw)
	}
	return U, nil
}

func ParseLocalAddress(Raw string) (*net.TCPAddr, error) {
	Host, Port := Raw, 0
	if H, P, Err := net.SplitHostPort(Raw); Err == nil {
		Host = H
		Port, _ = strconv.Atoi(P)
	}
	Ip := net.ParseIP(strings.Trim(Host, "[]"))
	if Ip == nil {
		return nil, NewErr("config", "local_address must be an IP or IP:port, got %q", Raw)
	}
	return &net.TCPAddr{IP: Ip, Port: Port}, nil
}
