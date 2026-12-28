//go:build !stdlib

package main

import (
	"crypto/rand"
	"encoding/binary"
	"math/big"
	"time"

	quic "github.com/bogdanfinn/quic-go-utls"
	"github.com/bogdanfinn/quic-go-utls/quicvarint"
	"github.com/bogdanfinn/tls-client/profiles"
	tls "github.com/bogdanfinn/utls"
)

// SameHello are browser versions whose TLS and HTTP/2 fingerprint is identical to an
// older profile of the engine; only the headers differ. An engine profile wins.
var SameHello = map[string]string{
	"chrome_158":     "chrome_154",
	"chrome_158_PSK": "chrome_154_PSK",
	"chrome_159":     "chrome_154",
	"chrome_159_PSK": "chrome_154_PSK",
}

const ExtTrustAnchors = 0xca34

// Corrections fix engine profiles that differ from captures of the real browser.
var Corrections = map[string]func(*tls.ClientHelloSpec){
	// Firefox 148.0.2 has no DHE suites.
	"firefox_148": func(S *tls.ClientHelloSpec) {
		S.CipherSuites = Filter(S.CipherSuites, func(C uint16) bool { return C != 0x0033 && C != 0x0039 })
	},
	// Firefox 133 and 135 send session_ticket and psk_key_exchange_modes.
	"firefox_133": AddFirefoxTickets,
	"firefox_135": AddFirefoxTickets,
	// Trust anchors start with Chrome 152.
	"chrome_146":     DropTrustAnchors,
	"chrome_146_PSK": DropTrustAnchors,
	"chrome_150":     DropTrustAnchors,
	"chrome_150_PSK": DropTrustAnchors,
	// Safari on iOS 18.0 no longer offers ecdsa_sha1.
	"safari_ios_18_0": func(S *tls.ClientHelloSpec) {
		for _, Ext := range S.Extensions {
			if E, Is := Ext.(*tls.SignatureAlgorithmsExtension); Is {
				E.SupportedSignatureAlgorithms = Filter(E.SupportedSignatureAlgorithms,
					func(A tls.SignatureScheme) bool { return A != tls.ECDSAWithSHA1 })
			}
		}
	},
	// A GREASE key share without GREASE in supported_groups: OpenSSL servers
	// refuse it as an illegal parameter.
	"nike_android_mobile": func(S *tls.ClientHelloSpec) {
		for _, Ext := range S.Extensions {
			if E, Is := Ext.(*tls.KeyShareExtension); Is {
				E.KeyShares = Filter(E.KeyShares, func(K tls.KeyShare) bool { return !IsGrease(uint64(K.Group)) })
			}
		}
	},
}

func init() {
	Mapped := profiles.MappedTLSClients
	for Name, Fix := range Corrections {
		if P, Found := Mapped[Name]; Found {
			Mapped[Name] = WithSpec(P, Fix)
		}
	}
	// The HTTP/3 settings of Chrome 144 are still those of Chrome 159.
	if H3, Found := Mapped["chrome_144"]; Found {
		for Name, P := range Mapped {
			if Family, Major := ProfileBrowser(Name); Family == "chrome" && Major > 144 && len(P.GetHttp3Settings()) == 0 {
				Mapped[Name] = WithHttp3(P, H3)
			}
		}
	}
	for Name, Base := range SameHello {
		P, HasBase := Mapped[Base]
		if _, Found := Mapped[Name]; HasBase && !Found {
			Mapped[Name] = P
		}
	}
}

func Filter[T any](List []T, Keep func(T) bool) []T {
	Out := make([]T, 0, len(List))
	for _, Item := range List {
		if Keep(Item) {
			Out = append(Out, Item)
		}
	}
	return Out
}

func WithSpec(P profiles.ClientProfile, Fix func(*tls.ClientHelloSpec)) profiles.ClientProfile {
	Id := P.GetClientHelloId()
	Original := Id.SpecFactory
	Id.SpecFactory = func() (tls.ClientHelloSpec, error) {
		Spec, Err := Original()
		if Err == nil {
			Fix(&Spec)
		}
		return Spec, Err
	}
	return Rebuild(P, Id, P.GetSettings(), P.GetSettingsOrder(), P.GetPseudoHeaderOrder(),
		P.GetConnectionFlow(), P.GetPriorities(), P.GetHeaderPriority())
}

func WithHttp3(P, H3 profiles.ClientProfile) profiles.ClientProfile {
	return profiles.NewClientProfile(
		P.GetClientHelloId(), P.GetSettings(), P.GetSettingsOrder(), P.GetPseudoHeaderOrder(), P.GetConnectionFlow(),
		P.GetPriorities(), P.GetHeaderPriority(), P.GetStreamID(), P.GetAllowHTTP(), H3.GetHttp3Settings(),
		H3.GetHttp3SettingsOrder(), H3.GetHttp3PriorityParam(), H3.GetHttp3PseudoHeaderOrder(), H3.GetHttp3SendGreaseFrames(),
	)
}

func DropTrustAnchors(S *tls.ClientHelloSpec) {
	S.Extensions = Filter(S.Extensions, func(Ext tls.TLSExtension) bool {
		E, Is := Ext.(*tls.GenericExtension)
		return !Is || E.Id != ExtTrustAnchors
	})
}

func AddFirefoxTickets(S *tls.ClientHelloSpec) {
	Out := make([]tls.TLSExtension, 0, len(S.Extensions)+2)
	for _, Ext := range S.Extensions {
		switch Ext.(type) {
		case *tls.SessionTicketExtension, *tls.PSKKeyExchangeModesExtension:
			return
		}
		Out = append(Out, Ext)
		switch Ext.(type) {
		case *tls.SupportedPointsExtension:
			Out = append(Out, &tls.SessionTicketExtension{})
		case *tls.SignatureAlgorithmsExtension:
			Out = append(Out, &tls.PSKKeyExchangeModesExtension{Modes: []uint8{tls.PskModeDHE}})
		}
	}
	S.Extensions = Out
}

// ---------------------------------------------------------------- QUIC

func Random(Limit int64) int64 {
	N, Err := rand.Int(rand.Reader, big.NewInt(Limit))
	if Err != nil {
		return 0
	}
	return N.Int64()
}

func Shuffle[T any](List []T) {
	for I := len(List) - 1; I > 0; I-- {
		K := Random(int64(I) + 1)
		List[I], List[K] = List[K], List[I]
	}
}

type QuicParam struct {
	Key  uint64
	Data []byte
}

func (P *QuicParam) ID() uint64    { return P.Key }
func (P *QuicParam) Value() []byte { return P.Data }

func Number(Key, Value uint64) tls.TransportParameter {
	return &QuicParam{Key, quicvarint.Append(nil, Value)}
}

const InitialSourceConnectionId = 0xf

// SourceConnectionId finds the one parameter that must be this connection's own.
func SourceConnectionId(Params []byte) []byte {
	for len(Params) > 0 {
		Key, Used, Err := quicvarint.Parse(Params)
		if Err != nil {
			break
		}
		Params = Params[Used:]
		Size, Used, Err := quicvarint.Parse(Params)
		if Err != nil || uint64(len(Params)-Used) < Size {
			break
		}
		if Key == InitialSourceConnectionId {
			return append([]byte{}, Params[Used:Used+int(Size)]...)
		}
		Params = Params[Used+int(Size):]
	}
	return []byte{}
}

func GreaseParam(Size int64) tls.TransportParameter {
	Data := make([]byte, Size)
	rand.Read(Data)
	return &QuicParam{27 + 31*uint64(Random(1<<56)), Data}
}

func VersionInformation(GreaseFirst bool) tls.TransportParameter {
	const V1 = 1
	Grease := uint32(Random(1<<32))&0xf0f0f0f0 | 0x0a0a0a0a
	List := []uint32{V1, V1, Grease}
	if GreaseFirst {
		List = []uint32{V1, Grease, V1}
	}
	var Out []byte
	for _, Version := range List {
		Out = binary.BigEndian.AppendUint32(Out, Version)
	}
	return &QuicParam{0x11, Out}
}

// Transport parameters of Chrome 159 and Firefox 148, from live captures.
func ChromeParams(SourceId []byte) tls.TransportParameters {
	Out := tls.TransportParameters{
		Number(0x1, 30000), Number(0x3, 1472), Number(0x4, 15728640), Number(0x5, 6291456), Number(0x6, 6291456),
		Number(0x7, 6291456), Number(0x8, 100), Number(0x9, 103), Number(0x20, 65536), VersionInformation(false),
		&QuicParam{InitialSourceConnectionId, SourceId}, &QuicParam{0x3128, []byte("ORIG")}, GreaseParam(Random(16)),
	}
	Shuffle(Out)
	return Out
}

func FirefoxParams(SourceId []byte) tls.TransportParameters {
	return tls.TransportParameters{
		Number(0x1, 30000), Number(0x4, 25165824), Number(0x5, 12582912), Number(0x6, 1048576), Number(0x7, 1048576),
		Number(0x8, 100), Number(0x9, 100), Number(0xb, 20), Number(0xe, 8), &QuicParam{InitialSourceConnectionId, SourceId},
		VersionInformation(true), GreaseParam(2), Number(0x20, 65535),
	}
}

// QuicSpec is the ClientHello the browser sends over QUIC. Everything that follows
// the browser version (groups, key shares, trust anchors, ALPS) comes from its TCP one.
func QuicSpec(Tcp tls.ClientHelloSpec, Family string, OurParams []byte, Shuffled bool) tls.ClientHelloSpec {
	H3 := []string{"h3"}
	SourceId := SourceConnectionId(OurParams)
	Out := tls.ClientHelloSpec{
		TLSVersMin: tls.VersionTLS13, TLSVersMax: tls.VersionTLS13,
		CompressionMethods: []uint8{tls.CompressionNone},
	}
	for _, Suite := range Tcp.CipherSuites {
		if Suite>>8 == 0x13 { // TLS 1.3 suites, in the browser's order
			Out.CipherSuites = append(Out.CipherSuites, Suite)
		}
	}
	Add := func(Exts ...tls.TLSExtension) { Out.Extensions = append(Out.Extensions, Exts...) }
	Add(&tls.SNIExtension{}, &tls.ALPNExtension{AlpnProtocols: H3},
		&tls.SupportedVersionsExtension{Versions: []uint16{tls.VersionTLS13}},
		&tls.PSKKeyExchangeModesExtension{Modes: []uint8{tls.PskModeDHE}})
	for _, Ext := range Tcp.Extensions {
		switch E := Ext.(type) {
		case *tls.SupportedCurvesExtension:
			Curves := Filter(E.Curves, func(C tls.CurveID) bool { return !IsGrease(uint64(C)) && C < 0x0100 || C == tls.X25519MLKEM768 })
			Add(&tls.SupportedCurvesExtension{Curves: Curves})
		case *tls.KeyShareExtension:
			Add(&tls.KeyShareExtension{KeyShares: Filter(E.KeyShares, func(K tls.KeyShare) bool { return !IsGrease(uint64(K.Group)) })})
		case *tls.UtlsCompressCertExtension:
			if Family == "firefox" { // zlib, zstd, brotli; over TCP brotli comes before zstd
				E = &tls.UtlsCompressCertExtension{Algorithms: []tls.CertCompressionAlgo{
					tls.CertCompressionZlib, tls.CertCompressionZstd, tls.CertCompressionBrotli}}
			}
			Add(E)
		case *tls.ApplicationSettingsExtension:
			Add(&tls.ApplicationSettingsExtension{SupportedProtocols: H3})
		case *tls.ApplicationSettingsExtensionNew:
			Add(&tls.ApplicationSettingsExtensionNew{SupportedProtocols: H3})
		case *tls.GenericExtension:
			if E.Id == ExtTrustAnchors {
				Add(E)
			}
		case *tls.ExtendedMasterSecretExtension, *tls.RenegotiationInfoExtension, *tls.StatusRequestExtension,
			*tls.DelegatedCredentialsExtension, *tls.FakeRecordSizeLimitExtension:
			if Family == "firefox" {
				Add(Ext)
			}
		case *tls.SignatureAlgorithmsExtension:
			Algorithms := []tls.SignatureScheme{
				tls.ECDSAWithP256AndSHA256, tls.PSSWithSHA256, tls.PKCS1WithSHA256, tls.ECDSAWithP384AndSHA384,
				tls.PSSWithSHA384, tls.PKCS1WithSHA384, tls.PSSWithSHA512, tls.PKCS1WithSHA512, tls.PKCS1WithSHA1,
			}
			if Family == "firefox" {
				Algorithms = []tls.SignatureScheme{
					tls.ECDSAWithP256AndSHA256, tls.ECDSAWithP384AndSHA384, tls.ECDSAWithP521AndSHA512, tls.ECDSAWithSHA1,
					tls.PSSWithSHA256, tls.PSSWithSHA384, tls.PSSWithSHA512, tls.PKCS1WithSHA256, tls.PKCS1WithSHA384,
					tls.PKCS1WithSHA512, tls.PKCS1WithSHA1,
				}
			}
			Add(&tls.SignatureAlgorithmsExtension{SupportedSignatureAlgorithms: Algorithms})
		}
	}
	var Ech tls.TLSExtension
	for _, Ext := range Tcp.Extensions {
		if E, Is := Ext.(*tls.GREASEEncryptedClientHelloExtension); Is {
			Ech = E
		}
	}
	if Family == "firefox" { // the last two never move
		if Shuffled {
			Shuffle(Out.Extensions)
		}
		Add(&tls.QUICTransportParametersExtension{TransportParameters: FirefoxParams(SourceId)})
		if Ech != nil {
			Add(Ech)
		}
		return Out
	}
	Add(&tls.QUICTransportParametersExtension{TransportParameters: ChromeParams(SourceId)})
	if Ech != nil {
		Add(Ech)
	}
	if Shuffled {
		Shuffle(Out.Extensions)
	}
	return Out
}

// QuicHello builds the ClientHello of each HTTP/3 connection. nil keeps the
// engine's: browsers without a known QUIC fingerprint (Safari, OkHttp).
func QuicHello(P profiles.ClientProfile, Family string, Shuffled bool) quic.ClientHelloFunc {
	if Family != "chrome" && Family != "firefox" {
		return nil
	}
	Id := P.GetClientHelloId()
	return func(OurParams []byte) (tls.ClientHelloID, bool) {
		return tls.ClientHelloID{Client: Id.Client + "-quic", Version: Id.Version,
			SpecFactory: func() (tls.ClientHelloSpec, error) {
				Tcp, Err := P.GetClientHelloSpec()
				if Err != nil {
					return Tcp, Err
				}
				return QuicSpec(Tcp, Family, OurParams, Shuffled), nil
			}}, true
	}
}

// QuicConfig makes the connection honour the limits the transport parameters announce.
func QuicConfig(Family string) func(*quic.Config) {
	return func(C *quic.Config) {
		C.MaxIdleTimeout = 30 * time.Second
		C.InitialStreamReceiveWindow, C.InitialConnectionReceiveWindow = 6291456, 15728640
		C.MaxIncomingUniStreams, C.InitialPacketSize = 103, 1250
		if Family == "firefox" {
			C.InitialStreamReceiveWindow, C.InitialConnectionReceiveWindow = 12582912, 25165824
			C.MaxIncomingUniStreams, C.InitialPacketSize = 100, 1252
		}
		C.MaxStreamReceiveWindow = max(C.MaxStreamReceiveWindow, C.InitialStreamReceiveWindow)
		C.MaxConnectionReceiveWindow = max(C.MaxConnectionReceiveWindow, C.InitialConnectionReceiveWindow)
	}
}
