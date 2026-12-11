package main

/*
#include <stdlib.h>
*/
import "C"

import (
	"encoding/base64"
	"encoding/json"
	"errors"
	"fmt"
	"runtime/debug"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"unsafe"
)

const LibVersion = "0.3.0"

type ApiError struct {
	Kind string
	Msg  string
}

func (E *ApiError) Error() string { return E.Msg }

func NewErr(Kind, Format string, Args ...any) error {
	return &ApiError{Kind: Kind, Msg: fmt.Sprintf(Format, Args...)}
}

func Classify(Err error) string {
	var Api *ApiError
	if errors.As(Err, &Api) {
		return Api.Kind
	}
	M := strings.ToLower(Err.Error())
	Has := func(Parts ...string) bool {
		for _, P := range Parts {
			if strings.Contains(M, P) {
				return true
			}
		}
		return false
	}
	switch {
	case Has("invalid config"):
		return "config"
	case Has("timeout", "deadline exceeded"):
		return "timeout"
	case Has("proxy", "socks"):
		return "proxy"
	case Has("x509", "certificate", "tls:", "handshake", "pin"):
		return "tls"
	case Has("no such host", "connection refused", "connection reset", "dial ", "eof",
		"actively refused", "connectex", "unreachable"):
		return "connection"
	}
	return "request"
}

var (
	SessionsMu sync.RWMutex
	Sessions   = map[string]*Session{}
	NextID     atomic.Uint64
)

func GetSession(Id string) (*Session, error) {
	SessionsMu.RLock()
	defer SessionsMu.RUnlock()
	if S, Found := Sessions[Id]; Found {
		return S, nil
	}
	return nil, NewErr("invalid_argument", "unknown or closed session %q", Id)
}

func ToC(Value any) *C.char {
	Data, Err := json.Marshal(Value)
	if Err != nil {
		Data = []byte(`{"error":"marshal failed","error_type":"internal"}`)
	}
	return C.CString(string(Data))
}

func Guard(F func() (any, error)) (Result *C.char) {
	defer func() {
		if R := recover(); R != nil {
			Result = ToC(map[string]string{
				"error":      fmt.Sprintf("panic in yuke native library: %v\n%s", R, debug.Stack()),
				"error_type": "internal",
			})
		}
	}()
	Value, Err := F()
	if Err != nil {
		return ToC(map[string]string{"error": Err.Error(), "error_type": Classify(Err)})
	}
	return ToC(Value)
}

func DecodeJson(P *C.char, Target any, What string) error {
	if Err := json.Unmarshal([]byte(C.GoString(P)), Target); Err != nil {
		return NewErr("invalid_argument", "bad %s: %v", What, Err)
	}
	return nil
}

func EncodeB64(Data []byte) string { return base64.StdEncoding.EncodeToString(Data) }

var Ok = map[string]bool{"ok": true}

func WithSession(Id *C.char, F func(*Session) (any, error)) *C.char {
	return Guard(func() (any, error) {
		S, Err := GetSession(C.GoString(Id))
		if Err != nil {
			return nil, Err
		}
		return F(S)
	})
}

//export YukeFree
func YukeFree(P *C.char) {
	if P != nil {
		C.free(unsafe.Pointer(P))
	}
}

//export YukeVersion
func YukeVersion() *C.char {
	return Guard(func() (any, error) {
		return map[string]string{"version": LibVersion, "backend": BackendName}, nil
	})
}

//export YukeProfiles
func YukeProfiles() *C.char {
	return Guard(func() (any, error) {
		return map[string]any{"profiles": ProfileInfos(), "default": DefaultProfileName()}, nil
	})
}

//export YukeNewSession
func YukeNewSession(ConfigJson *C.char) *C.char {
	return Guard(func() (any, error) {
		Cfg := DefaultSessionConfig()
		if Err := DecodeJson(ConfigJson, &Cfg, "session config"); Err != nil {
			return nil, Err
		}
		S, Err := NewSession(Cfg)
		if Err != nil {
			return nil, Err
		}
		Id := "s" + strconv.FormatUint(NextID.Add(1), 10)
		SessionsMu.Lock()
		Sessions[Id] = S
		SessionsMu.Unlock()
		return map[string]string{"session_id": Id}, nil
	})
}

//export YukeConfigureSession
func YukeConfigureSession(Id *C.char, ConfigJson *C.char) *C.char {
	return WithSession(Id, func(S *Session) (any, error) {
		Cfg := DefaultSessionConfig()
		if Err := DecodeJson(ConfigJson, &Cfg, "session config"); Err != nil {
			return nil, Err
		}
		return Ok, S.Configure(Cfg)
	})
}

//export YukeResetSession
func YukeResetSession(Id *C.char) *C.char {
	return WithSession(Id, func(S *Session) (any, error) {
		S.Reset()
		return Ok, nil
	})
}

//export YukeSessionInfo
func YukeSessionInfo(Id *C.char) *C.char {
	return WithSession(Id, func(S *Session) (any, error) {
		return map[string]any{"transports": S.TransportCount(), "config": S.Snapshot()}, nil
	})
}

//export YukeCloseSession
func YukeCloseSession(Id *C.char) *C.char {
	return Guard(func() (any, error) {
		Key := C.GoString(Id)
		SessionsMu.Lock()
		S, Found := Sessions[Key]
		delete(Sessions, Key)
		SessionsMu.Unlock()
		if Found {
			S.Close()
		}
		return Ok, nil
	})
}

//export YukeRequest
func YukeRequest(Id *C.char, RequestJson *C.char) *C.char {
	return WithSession(Id, func(S *Session) (any, error) {
		var R ReqSpec
		if Err := DecodeJson(RequestJson, &R, "request"); Err != nil {
			return nil, Err
		}
		if R.Method == "" {
			R.Method = "GET"
		}
		var Body []byte
		if R.BodyB64 != "" {
			var Err error
			if Body, Err = base64.StdEncoding.DecodeString(R.BodyB64); Err != nil {
				return nil, NewErr("invalid_argument", "bad body encoding: %v", Err)
			}
		}
		return S.Do(&R, Body)
	})
}

//export YukeGetCookies
func YukeGetCookies(Id *C.char, RawUrl *C.char) *C.char {
	return WithSession(Id, func(S *Session) (any, error) {
		Raw := C.GoString(RawUrl)
		if Raw == "" {
			return map[string]any{"cookies": Specs(S.Jar.All())}, nil
		}
		U, Err := ParseUrl(Raw)
		if Err != nil {
			return nil, Err
		}
		return map[string]any{"cookies": Specs(S.Jar.For(U))}, nil
	})
}

type SetCookiesSpec struct {
	Url     string       `json:"url"`
	ByName  bool         `json:"by_name"`
	Cookies []CookieSpec `json:"cookies"`
}

//export YukeSetCookies
func YukeSetCookies(Id *C.char, SpecJson *C.char) *C.char {
	return WithSession(Id, func(S *Session) (any, error) {
		var Spec SetCookiesSpec
		if Err := DecodeJson(SpecJson, &Spec, "cookies"); Err != nil {
			return nil, Err
		}
		if Spec.ByName {
			for _, Item := range Spec.Cookies {
				S.Jar.SetByName(Item.Name, Item.Value)
			}
			return Ok, nil
		}
		if Spec.Url == "" {
			return Ok, S.Jar.Import(nil, Spec.Cookies)
		}
		U, Err := ParseUrl(Spec.Url)
		if Err != nil {
			return nil, Err
		}
		return Ok, S.Jar.Import(U, Spec.Cookies)
	})
}

type DeleteCookieSpec struct {
	Name   string `json:"name"`
	Domain string `json:"domain"`
	Path   string `json:"path"`
	Tree   bool   `json:"tree"`
}

//export YukeDeleteCookies
func YukeDeleteCookies(Id *C.char, SpecJson *C.char) *C.char {
	return WithSession(Id, func(S *Session) (any, error) {
		var D DeleteCookieSpec
		if Err := DecodeJson(SpecJson, &D, "cookie filter"); Err != nil {
			return nil, Err
		}
		if D.Tree {
			return map[string]int{"deleted": S.Jar.DeleteTree(D.Domain)}, nil
		}
		return map[string]int{"deleted": S.Jar.Delete(D.Name, D.Domain, D.Path)}, nil
	})
}

//export YukeClearCookies
func YukeClearCookies(Id *C.char) *C.char {
	return WithSession(Id, func(S *Session) (any, error) {
		S.Jar.Clear()
		return Ok, nil
	})
}

func main() {}
