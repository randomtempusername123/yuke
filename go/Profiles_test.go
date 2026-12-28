//go:build !stdlib

package main

import (
	"testing"

	"github.com/bogdanfinn/quic-go-utls/quicvarint"
	"github.com/bogdanfinn/tls-client/profiles"
	tls "github.com/bogdanfinn/utls"
)

func Spec(T *testing.T, Name string) tls.ClientHelloSpec {
	T.Helper()
	S, Err := profiles.MappedTLSClients[Name].GetClientHelloSpec()
	if Err != nil {
		T.Fatal(Name, Err)
	}
	return S
}

func Count(S tls.ClientHelloSpec, Is func(tls.TLSExtension) bool) (N int) {
	for _, Ext := range S.Extensions {
		if Is(Ext) {
			N++
		}
	}
	return N
}

func TestProfileCorrections(T *testing.T) {
	for _, Suite := range Spec(T, "firefox_148").CipherSuites {
		if Suite == 0x33 || Suite == 0x39 {
			T.Errorf("firefox_148 offers %#x", Suite)
		}
	}
	Tickets := func(E tls.TLSExtension) bool {
		switch E.(type) {
		case *tls.SessionTicketExtension, *tls.PSKKeyExchangeModesExtension:
			return true
		}
		return false
	}
	for _, Name := range []string{"firefox_133", "firefox_135", "firefox_148"} {
		if N := Count(Spec(T, Name), Tickets); N != 2 {
			T.Errorf("%s: %d of 2 ticket extensions", Name, N)
		}
	}
	Anchors := func(E tls.TLSExtension) bool {
		G, Is := E.(*tls.GenericExtension)
		return Is && G.Id == ExtTrustAnchors
	}
	for Name, Want := range map[string]int{"chrome_146": 0, "chrome_150_PSK": 0, "chrome_152": 1, "chrome_158": 1} {
		if N := Count(Spec(T, Name), Anchors); N != Want {
			T.Errorf("%s: %d trust anchor extensions", Name, N)
		}
	}
	if len(profiles.MappedTLSClients["chrome_158"].GetHttp3Settings()) == 0 {
		T.Error("chrome_158 has no HTTP/3 settings")
	}
}

func TestQuicSpecKeepsSourceConnectionId(T *testing.T) {
	var Ours []byte
	for _, P := range []struct {
		Key  uint64
		Data []byte
	}{{4, []byte{1}}, {InitialSourceConnectionId, []byte{9, 8, 7}}, {1, []byte{2}}} {
		Ours = append(quicvarint.Append(quicvarint.Append(Ours, P.Key), uint64(len(P.Data))), P.Data...)
	}
	for Name, Family := range map[string]string{"chrome_158": "chrome", "firefox_148": "firefox"} {
		Found := false
		for _, Ext := range QuicSpec(Spec(T, Name), Family, Ours, true).Extensions {
			if E, Is := Ext.(*tls.QUICTransportParametersExtension); Is {
				for _, P := range E.TransportParameters {
					Found = Found || P.ID() == InitialSourceConnectionId && string(P.Value()) == string([]byte{9, 8, 7})
				}
			}
		}
		if !Found {
			T.Errorf("%s: source connection id lost", Name)
		}
	}
}
