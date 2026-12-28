//go:build !stdlib

package main

import (
	"bytes"
	"context"
	"encoding/hex"
	"errors"
	"io"
	"net"
	"net/url"
	"sort"
	"strings"

	"github.com/andybalholm/brotli"
	http "github.com/bogdanfinn/fhttp"
	"github.com/bogdanfinn/fhttp/http2"
	"github.com/bogdanfinn/fhttp/httptrace"
	quic "github.com/bogdanfinn/quic-go-utls"
	TlsClient "github.com/bogdanfinn/tls-client"
	"github.com/bogdanfinn/tls-client/profiles"
	"github.com/bogdanfinn/tls-client/trust_anchors"
	tls "github.com/bogdanfinn/utls"
	"github.com/klauspost/compress/zstd"
)

const BackendName = "native"

// The engine enforces timeouts through the request context.
const ClientTimeoutMs = 24 * 60 * 60 * 1000

func init() {
	ExtraDecoders["br"] = func(Data []byte) ([]byte, error) {
		return io.ReadAll(brotli.NewReader(bytes.NewReader(Data)))
	}
	ExtraDecoders["zstd"] = func(Data []byte) ([]byte, error) {
		if len(Data) < 4 || Data[0] != 0x28 || Data[1] != 0xb5 || Data[2] != 0x2f || Data[3] != 0xfd {
			return nil, ErrNotEncoded
		}
		Decoder, Err := zstd.NewReader(nil)
		if Err != nil {
			return nil, Err
		}
		defer Decoder.Close()
		return Decoder.DecodeAll(Data, nil)
	}
}

type ProfileInfo struct {
	Name              string   `json:"name"`
	PseudoHeaderOrder []string `json:"pseudo_header_order"`
}

func ProfileInfos() []ProfileInfo {
	Out := make([]ProfileInfo, 0, len(profiles.MappedTLSClients))
	for Name, P := range profiles.MappedTLSClients {
		Out = append(Out, ProfileInfo{Name: Name, PseudoHeaderOrder: P.GetPseudoHeaderOrder()})
	}
	sort.Slice(Out, func(I, K int) bool { return Out[I].Name < Out[K].Name })
	return Out
}

func DefaultProfileName() string {
	for _, Name := range []string{"chrome_159", "chrome_158", "chrome_154"} {
		if _, Found := profiles.MappedTLSClients[Name]; Found {
			return Name
		}
	}
	Want := profiles.DefaultClientProfile.GetClientHelloStr()
	var Names []string
	for Name, P := range profiles.MappedTLSClients {
		if P.GetClientHelloStr() == Want {
			Names = append(Names, Name)
		}
	}
	sort.Strings(Names)
	if len(Names) == 0 {
		return ""
	}
	return Names[0]
}

// ChromeBase fills everything a custom JA3 client leaves unset.
func ChromeBase() profiles.ClientProfile {
	for _, Name := range []string{"chrome_159", "chrome_154", "chrome_152"} {
		if P, Found := profiles.MappedTLSClients[Name]; Found {
			return P
		}
	}
	return profiles.DefaultClientProfile
}

func Rebuild(Base profiles.ClientProfile, Id tls.ClientHelloID, Settings map[http2.SettingID]uint32,
	SettingsOrder []http2.SettingID, Pseudo []string, Flow uint32, Priorities []http2.Priority,
	HeaderPriority *http2.PriorityParam) profiles.ClientProfile {
	return profiles.NewClientProfile(
		Id, Settings, SettingsOrder, Pseudo, Flow, Priorities, HeaderPriority,
		Base.GetStreamID(), Base.GetAllowHTTP(), Base.GetHttp3Settings(), Base.GetHttp3SettingsOrder(),
		Base.GetHttp3PriorityParam(), Base.GetHttp3PseudoHeaderOrder(), Base.GetHttp3SendGreaseFrames(),
	)
}

func Without(List []string, Drop string) []string {
	Out := make([]string, 0, len(List))
	for _, Item := range List {
		if Item != Drop {
			Out = append(Out, Item)
		}
	}
	return Out
}

// RewriteAlpn applies http_version "1.1" (ALPN = http/1.1) or "2" (no h3 in ALPN / ALPS).
func RewriteAlpn(Spec *tls.ClientHelloSpec, Mode string) bool {
	Changed := false
	for _, Ext := range Spec.Extensions {
		switch E := Ext.(type) {
		case *tls.ALPNExtension:
			if Mode == "1.1" && strings.Join(E.AlpnProtocols, ",") != "http/1.1" {
				E.AlpnProtocols, Changed = []string{"http/1.1"}, true
			} else if Mode == "2" && len(Without(E.AlpnProtocols, "h3")) != len(E.AlpnProtocols) {
				E.AlpnProtocols, Changed = Without(E.AlpnProtocols, "h3"), true
			}
		case *tls.ApplicationSettingsExtension:
			if Mode == "2" && len(Without(E.SupportedProtocols, "h3")) != len(E.SupportedProtocols) {
				E.SupportedProtocols, Changed = Without(E.SupportedProtocols, "h3"), true
			}
		case *tls.ApplicationSettingsExtensionNew:
			if Mode == "2" && len(Without(E.SupportedProtocols, "h3")) != len(E.SupportedProtocols) {
				E.SupportedProtocols, Changed = Without(E.SupportedProtocols, "h3"), true
			}
		}
	}
	return Changed
}

func WithAlpnMode(P profiles.ClientProfile, Mode string) profiles.ClientProfile {
	if Mode != "1.1" && Mode != "2" {
		return P
	}
	Probe, Err := P.GetClientHelloSpec()
	if Err != nil || !RewriteAlpn(&Probe, Mode) {
		return P
	}
	Base := P.GetClientHelloId()
	Id := tls.ClientHelloID{Client: Base.Client + "-alpn" + Mode, Version: Base.Version,
		SpecFactory: func() (tls.ClientHelloSpec, error) {
			Spec, Err := P.GetClientHelloSpec()
			if Err == nil {
				RewriteAlpn(&Spec, Mode)
			}
			return Spec, Err
		}}
	return Rebuild(P, Id, P.GetSettings(), P.GetSettingsOrder(), P.GetPseudoHeaderOrder(),
		P.GetConnectionFlow(), P.GetPriorities(), P.GetHeaderPriority())
}

type NoopJar struct{}

func (NoopJar) SetCookies(*url.URL, []*http.Cookie) {}
func (NoopJar) Cookies(*url.URL) []*http.Cookie     { return nil }

type TlsTransport struct {
	Client  TlsClient.HttpClient
	Family  string
	Proxied bool
	Racing  bool
	Hello   quic.ClientHelloFunc
}

func NewTransport(Cfg TransportConfig) (Transport, error) {
	var Profile profiles.ClientProfile
	if Cfg.Custom != nil {
		if Cfg.Profile != "" {
			return nil, NewErr("config", "a profile and a custom JA3 client cannot be combined")
		}
		P, Err := CustomProfile(Cfg.Custom, Cfg.PseudoHeaderOrder)
		if Err != nil {
			return nil, Err
		}
		Profile = P
	} else {
		Profile = profiles.DefaultClientProfile
		if Name := Cfg.Profile; Name != "" {
			P, Found := profiles.MappedTLSClients[Name]
			if !Found {
				return nil, NewErr("config", "unknown client profile %q", Name)
			}
			Profile = P
		}
		if len(Cfg.PseudoHeaderOrder) > 0 && strings.Join(Cfg.PseudoHeaderOrder, ",") != strings.Join(Profile.GetPseudoHeaderOrder(), ",") {
			return nil, NewErr("config", "profile %q sends pseudo headers in order %v, got %v",
				Cfg.Profile, Profile.GetPseudoHeaderOrder(), Cfg.PseudoHeaderOrder)
		}
	}
	Family, _ := ProfileBrowser(Cfg.Profile)
	Shuffled := ShufflesExtensions(Cfg.Profile)
	if Cfg.Custom != nil {
		Family, Shuffled = "chrome", IsChromeJa3(Cfg.Custom.Ja3)
	}
	QuicShuffled := Shuffled || Family == "firefox"
	if Cfg.RandomTlsExtensionOrder != nil {
		Shuffled = *Cfg.RandomTlsExtensionOrder
		QuicShuffled = Shuffled
	}
	Hello := QuicHello(Profile, Family, QuicShuffled)
	Profile = WithAlpnMode(Profile, Cfg.HttpVersion)

	Options := []TlsClient.HttpClientOption{
		TlsClient.WithTimeoutMilliseconds(ClientTimeoutMs),
		TlsClient.WithClientProfile(Profile),
		TlsClient.WithCookieJar(NoopJar{}),
		TlsClient.WithNotFollowRedirects(),
		TlsClient.WithCatchPanics(),
		// Bodies are decoded here: the engine fails when a server declares an
		// encoding it did not apply.
		TlsClient.WithTransportOptions(&TlsClient.TransportOptions{DisableCompression: true}),
	}
	switch Cfg.HttpVersion {
	case "", "auto":
	case "1.1":
		Options = append(Options, TlsClient.WithForceHttp1())
	case "2":
		Options = append(Options, TlsClient.WithDisableHttp3())
	case "3":
		Options = append(Options, TlsClient.WithProtocolRacing())
	default:
		return nil, NewErr("config", "unknown http_version %q", Cfg.HttpVersion)
	}
	if Cfg.Proxy != "" {
		Options = append(Options, TlsClient.WithProxyUrl(Cfg.Proxy))
	}
	if Cfg.InsecureSkipVerify {
		Options = append(Options, TlsClient.WithInsecureSkipVerify())
	}
	if Shuffled {
		Options = append(Options, TlsClient.WithRandomTLSExtensionOrder())
	}
	if Cfg.DisableIPv6 {
		Options = append(Options, TlsClient.WithDisableIPV6())
	}
	if Cfg.DisableIPv4 {
		Options = append(Options, TlsClient.WithDisableIPV4())
	}
	if Cfg.DisableSessionTickets {
		Options = append(Options, TlsClient.WithDisableSessionTickets())
	}
	if Cfg.ServerNameOverwrite != "" {
		Options = append(Options, TlsClient.WithServerNameOverwrite(Cfg.ServerNameOverwrite))
	}
	if Cfg.LocalAddress != "" {
		Addr, Err := ParseLocalAddress(Cfg.LocalAddress)
		if Err != nil {
			return nil, Err
		}
		Options = append(Options, TlsClient.WithLocalAddr(*Addr))
	}
	if len(Cfg.CertificatePins) > 0 {
		Options = append(Options, TlsClient.WithCertificatePinning(Cfg.CertificatePins, TlsClient.DefaultBadPinHandler))
	}

	Client, Err := TlsClient.NewHttpClient(TlsClient.NewNoopLogger(), Options...)
	if Err != nil {
		return nil, NewErr("config", "%v", Err)
	}
	if Client == nil {
		return nil, NewErr("config", "the TLS engine returned no client")
	}
	return &TlsTransport{Client: Client, Family: Family, Proxied: Cfg.Proxy != "", Racing: Cfg.HttpVersion == "3", Hello: Hello}, nil
}

// Http1Headers drops what the browser sends over HTTP/2 only, once the connection
// turned out to be HTTP/1.1. Values the caller changed stay.
func (T *TlsTransport) Http1Headers(Header http.Header) func(httptrace.GotConnInfo) {
	return func(Info httptrace.GotConnInfo) {
		if C, Is := Info.Conn.(interface{ ConnectionState() tls.ConnectionState }); Is && C.ConnectionState().NegotiatedProtocol == "h2" {
			return
		}
		if V := Header["Priority"]; T.Family == "chrome" && len(V) == 1 && V[0] == "u=0, i" {
			delete(Header, "Priority")
		}
		if V := Header["TE"]; T.Family == "firefox" && len(V) == 1 && V[0] == "trailers" {
			delete(Header, "TE")
		}
	}
}

func (T *TlsTransport) RoundTrip(Ctx context.Context, R *RawRequest) (*RawResponse, error) {
	if T.Hello != nil {
		Ctx = context.WithValue(Ctx, quic.ClientHelloContextKey, T.Hello)
		Ctx = context.WithValue(Ctx, quic.ConfigContextKey, QuicConfig(T.Family))
		if T.Family == "chrome" {
			Ctx = context.WithValue(Ctx, quic.InitialIDLenContextKey, 8)
		}
	}
	Header := http.Header{"Connection": {"keep-alive"}}
	if !T.Racing { // while racing, two connections read the headers at once
		Ctx = httptrace.WithClientTrace(Ctx, &httptrace.ClientTrace{GotConn: T.Http1Headers(Header)})
	}
	var Body io.Reader
	if len(R.Body) > 0 {
		Body = bytes.NewReader(R.Body)
	}
	Req, Err := http.NewRequestWithContext(Ctx, R.Method, R.Url, Body)
	if Err != nil {
		return nil, NewErr("invalid_argument", "%v", Err)
	}
	Req.Header = Header
	Spelled := map[string]string{}
	for _, Kv := range R.Headers {
		if strings.EqualFold(Kv[0], "host") {
			Req.Host = Kv[1]
			continue
		}
		Lower := strings.ToLower(Kv[0])
		Name, Seen := Spelled[Lower]
		if !Seen {
			Name = WireName(Kv[0])
			Spelled[Lower] = Name
			delete(Header, Name)
		}
		Header[Name] = append(Header[Name], Kv[1])
	}
	if R.Host != "" {
		Req.Host = R.Host
	}
	if len(R.Order) > 0 {
		Req.Header[http.HeaderOrderKey] = R.Order
	}

	Resp, Err := T.Client.Do(Req)
	if Err != nil {
		var Dial *net.OpError
		if T.Proxied && Ctx.Err() == nil && errors.As(Err, &Dial) && Dial.Op == "dial" {
			return nil, NewErr("proxy", "cannot connect to the proxy: %v", Err)
		}
		return nil, Err
	}
	defer Resp.Body.Close()
	Raw, Err := io.ReadAll(Resp.Body)
	if Err != nil {
		if Ctx.Err() != nil {
			return nil, NewErr("timeout", "timed out reading body: %v", Err)
		}
		return nil, NewErr("connection", "reading body: %v", Err)
	}
	if !Resp.Uncompressed {
		Raw = DecodeBody(Resp.Header.Get("Content-Encoding"), Raw)
	}
	Out := &RawResponse{Status: Resp.StatusCode, Body: Raw, Proto: Resp.Proto}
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

func (T *TlsTransport) Close() { T.Client.CloseIdleConnections() }

var (
	ChromeSigAlgs = []string{
		"GREASE", "MLDSA44", "MLDSA65", "MLDSA87", "ECDSAWithP256AndSHA256", "PSSWithSHA256",
		"PKCS1WithSHA256", "ECDSAWithP384AndSHA384", "PSSWithSHA384", "PKCS1WithSHA384",
		"PSSWithSHA512", "PKCS1WithSHA512",
	}
	ChromeVersions     = []string{"GREASE", "1.3", "1.2"}
	ChromeKeyShares    = []string{"GREASE", "X25519MLKEM768", "X25519"}
	ChromeAlpn         = []string{"h2", "http/1.1"}
	ChromeAlps         = []string{"h2"}
	ChromeCertComp     = []string{"brotli"}
	ChromeEchPayloads  = []uint16{128, 160, 192, 224}
	ChromeEchSuites    = []TlsClient.CandidateCipherSuites{{KdfId: "HKDF_SHA256", AeadId: "AEAD_AES_128_GCM"}}
	FirefoxDelegated   = []string{"ECDSAWithP256AndSHA256", "ECDSAWithP384AndSHA384", "ECDSAWithP521AndSHA512", "ECDSAWithSHA1"}
	DefaultRecordLimit = uint16(0x4001)
)

func Or[T any](Value, Default []T, Fill bool) []T {
	if len(Value) > 0 || !Fill {
		return Value
	}
	return Default
}

func CustomProfile(C *CustomTls, Pseudo []string) (profiles.ClientProfile, error) {
	Fill := !C.NoChromeDefaults
	Base := ChromeBase()
	Ja3, Exts, Err := FixupJa3(C.Ja3, Fill)
	if Err != nil {
		return profiles.ClientProfile{}, Err
	}
	Has := func(Id string) bool {
		for _, E := range Exts {
			if E == Id {
				return true
			}
		}
		return false
	}

	Anchors := C.TrustAnchorsPayload
	if Anchors == "" && Fill && Has("51764") {
		Anchors = hex.EncodeToString(trust_anchors.ChromeSorted())
	}
	Delegated := C.DelegatedCredentials
	if len(Delegated) == 0 && Fill && Has("34") {
		Delegated = FirefoxDelegated
	}
	RecordLimit := C.RecordSizeLimit
	if RecordLimit == 0 && Fill && Has("28") {
		RecordLimit = DefaultRecordLimit
	}
	var EchSuites []TlsClient.CandidateCipherSuites
	for _, Pair := range C.EchCandidateCipherSuites {
		EchSuites = append(EchSuites, TlsClient.CandidateCipherSuites{KdfId: Pair[0], AeadId: Pair[1]})
	}
	if len(EchSuites) == 0 && Fill {
		EchSuites = ChromeEchSuites
	}

	Factory, Err := TlsClient.GetSpecFactoryFromJa3String(
		Ja3,
		Or(C.SignatureAlgorithms, ChromeSigAlgs, Fill),
		Delegated,
		Or(C.SupportedVersions, ChromeVersions, Fill),
		Or(C.KeyShareCurves, ChromeKeyShares, Fill),
		Or(C.Alpn, ChromeAlpn, Fill),
		Or(C.Alps, ChromeAlps, Fill),
		EchSuites,
		Or(C.EchCandidatePayloads, ChromeEchPayloads, Fill),
		Or(C.CertCompressionAlgos, ChromeCertComp, Fill),
		RecordLimit,
		Anchors,
	)
	if Err != nil {
		return profiles.ClientProfile{}, NewErr("config", "custom ja3 client: %v", Err)
	}
	if _, Err := Factory(); Err != nil {
		return profiles.ClientProfile{}, NewErr("config", "custom ja3 client: %v", Err)
	}

	Settings, SettingsOrder := Base.GetSettings(), Base.GetSettingsOrder()
	if len(C.H2Settings) > 0 {
		Settings = map[http2.SettingID]uint32{}
		for Name, Value := range C.H2Settings {
			Id, Found := TlsClient.H2SettingsMap[Name]
			if !Found {
				return profiles.ClientProfile{}, NewErr("config", "unknown h2 setting %q", Name)
			}
			Settings[Id] = Value
		}
		Names := C.H2SettingsOrder
		if len(Names) == 0 {
			for Name := range C.H2Settings {
				Names = append(Names, Name)
			}
			sort.Slice(Names, func(I, K int) bool { return TlsClient.H2SettingsMap[Names[I]] < TlsClient.H2SettingsMap[Names[K]] })
		}
		SettingsOrder = nil
		for _, Name := range Names {
			Id, Found := TlsClient.H2SettingsMap[Name]
			if !Found {
				return profiles.ClientProfile{}, NewErr("config", "unknown h2 setting %q", Name)
			}
			SettingsOrder = append(SettingsOrder, Id)
		}
	}
	Flow := Base.GetConnectionFlow()
	if C.ConnectionFlow != 0 {
		Flow = C.ConnectionFlow
	}
	if len(Pseudo) == 0 {
		Pseudo = Base.GetPseudoHeaderOrder()
	}
	Priorities := Base.GetPriorities()
	if len(C.PriorityFrames) > 0 {
		Priorities = nil
		for _, F := range C.PriorityFrames {
			Priorities = append(Priorities, http2.Priority{StreamID: F.StreamID, PriorityParam: http2.PriorityParam{
				StreamDep: F.PriorityParam.StreamDep, Exclusive: F.PriorityParam.Exclusive, Weight: F.PriorityParam.Weight}})
		}
	}
	HeaderPriority := Base.GetHeaderPriority()
	if C.HeaderPriority != nil {
		HeaderPriority = &http2.PriorityParam{StreamDep: C.HeaderPriority.StreamDep,
			Exclusive: C.HeaderPriority.Exclusive, Weight: C.HeaderPriority.Weight}
	}

	Id := tls.ClientHelloID{Client: "YukeCustom", Version: "1", SpecFactory: Factory}
	return Rebuild(Base, Id, Settings, SettingsOrder, Pseudo, Flow, Priorities, HeaderPriority), nil
}
