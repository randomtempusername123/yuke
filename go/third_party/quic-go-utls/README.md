github.com/bogdanfinn/quic-go-utls v1.0.13-utls (MIT, see LICENSE) without tests, examples and tools.

Changed for yuke, every place is marked "yuke patch":
- internal/handshake/yuke_client_hello.go, crypto_setup.go, interface.go: the dial context can supply
  a browser ClientHello (the original always sends Go's own over QUIC);
- interface.go, transport.go, http3/transport.go: the dial context can adjust the QUIC config and the
  length of the first destination connection ID;
- internal/protocol: MaxPacketBufferSize 1452 -> 1472, MaxActiveConnectionIDs 4 -> 8, the values
  Chrome and Firefox announce.
To update: copy the new version over and apply the marked changes again.
