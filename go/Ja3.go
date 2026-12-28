package main

import (
	"strconv"
	"strings"
)

const GreaseValue = "2570"

func IsGrease(V uint64) bool { return V&0x0f0f == 0x0a0a && V>>8 == V&0xff }

// IsChromeJa3 recognizes Chromium by extensions only it sends (ALPS, trust anchors).
func IsChromeJa3(Ja3 string) bool {
	Fields := strings.Split(strings.TrimSpace(Ja3), ",")
	if len(Fields) != 5 {
		return false
	}
	for _, Ext := range strings.Split(Fields[2], "-") {
		if Ext == "17513" || Ext == "17613" || Ext == "51764" {
			return true
		}
	}
	return false
}

// FixupJa3 normalizes GREASE values to the placeholder. When Restore is set
// and a Chromium JA3 (ALPS or trust anchors present) carries no GREASE, it is
// put back where Chrome sends it: first cipher, first and last extension,
// first curve. Returns the JA3 and its extension list.
func FixupJa3(Ja3 string, Restore bool) (string, []string, error) {
	Fields := strings.Split(strings.TrimSpace(Ja3), ",")
	if len(Fields) != 5 {
		return "", nil, NewErr("config", "ja3 must have 5 comma separated fields, got %d", len(Fields))
	}
	Lists := make([][]string, 5)
	HasGrease := false
	for I := 1; I <= 3; I++ {
		for _, Item := range strings.Split(Fields[I], "-") {
			if Item == "" {
				continue
			}
			V, Err := strconv.ParseUint(Item, 10, 16)
			if Err != nil {
				return "", nil, NewErr("config", "bad ja3 value %q", Item)
			}
			if IsGrease(V) {
				HasGrease, Item = true, GreaseValue
			}
			Lists[I] = append(Lists[I], Item)
		}
	}
	if Restore && !HasGrease && IsChromeJa3(Ja3) {
		Lists[1] = append([]string{GreaseValue}, Lists[1]...)
		Lists[2] = append(append([]string{GreaseValue}, Lists[2]...), GreaseValue)
		Lists[3] = append([]string{GreaseValue}, Lists[3]...)
	}
	for I := 1; I <= 3; I++ {
		Fields[I] = strings.Join(Lists[I], "-")
	}
	return strings.Join(Fields, ","), Lists[2], nil
}
