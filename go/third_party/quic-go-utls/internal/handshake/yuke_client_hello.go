package handshake

import (
	"context"

	tls "github.com/bogdanfinn/utls"
)

// yuke patch. A ClientHelloFunc in the dial context replaces Go's own TLS
// ClientHello with a browser's. It gets the marshaled transport parameters of
// this connection and returns the ClientHello to send, or false to keep Go's.
type ClientHelloFunc func(ourParams []byte) (tls.ClientHelloID, bool)

type clientHelloContextKey struct{}

// ClientHelloContextKey is the context key of a ClientHelloFunc.
var ClientHelloContextKey = clientHelloContextKey{}

type quicConn interface {
	Start(ctx context.Context) error
	NextEvent() tls.QUICEvent
	Close() error
	HandleData(level tls.QUICEncryptionLevel, data []byte) error
	SendSessionTicket(opts tls.QUICSessionTicketOptions) error
	StoreSession(session *tls.SessionState) error
	ConnectionState() tls.ConnectionState
	SetTransportParameters(params []byte)
}

func (h *cryptoSetup) mimicClientHello(ctx context.Context) {
	build, ok := ctx.Value(ClientHelloContextKey).(ClientHelloFunc)
	if !ok {
		return
	}
	params := h.ourParams.Marshal(h.perspective)
	id, ok := build(params)
	if !ok {
		return
	}
	// The browser's ClientHello carries no pre_shared_key, so there is nothing to store.
	conf := h.tlsConf.Clone()
	conf.ClientSessionCache = nil
	h.allow0RTT = false
	h.conn = tls.UQUICClient(&tls.QUICConfig{TLSConfig: conf, EnableSessionEvents: true}, id)
	h.conn.SetTransportParameters(params)
}
