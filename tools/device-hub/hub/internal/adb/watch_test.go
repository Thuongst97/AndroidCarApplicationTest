package adb

import (
	"bytes"
	"encoding/binary"
	"testing"
)

type seen struct {
	active, busy int
	model        string
}

func (s *seen) Active()        { s.active++ }
func (s *seen) Busy(n int)     { s.busy += n }
func (s *seen) Model(m string) { s.model = m }

func pack(command, a, b uint32, data string) []byte {
	var out bytes.Buffer
	for _, v := range []uint32{command, a, b, uint32(len(data)), 0, command ^ 0xffffffff} {
		binary.Write(&out, binary.LittleEndian, v)
	}
	out.WriteString(data)
	return out.Bytes()
}
func start(t *testing.T) (*Watch, *seen) {
	t.Helper()
	s := &seen{}
	w := NewWatch(Rules{Quiet: []string{"logcat", "track-"}, Busy: []string{"am instrument"}}, s)
	if err := w.FromHost(pack(cnxn, 1, 2, "host::")); err != nil {
		t.Fatal(err)
	}
	return w, s
}

func TestPacketsInPieces(t *testing.T) {
	w, s := start(t)
	all := append(pack(cnxn, 1, 2, "device::ro.product.name=x;ro.product.model=Pi 4;features=a\x00"), pack(okayForTest, 9, 1, "")...)
	for _, b := range all {
		if err := w.FromDevice([]byte{b}); err != nil {
			t.Fatal(err)
		}
	}
	if s.model != "Pi 4" {
		t.Fatalf("%q", s.model)
	}
	big := append(pack(wrte, 1, 9, string(make([]byte, 200_000))), pack(open, 2, 0, "shell:ls\x00")...)
	if err := w.FromHost(big); err != nil || s.active != 2 {
		t.Fatal(err, s.active)
	}
}

const okayForTest = 0x59414b4f

func TestLogcatIsQuiet(t *testing.T) {
	w, s := start(t)
	w.FromHost(pack(open, 1, 0, "shell,v2,raw:export X; exec logcat\x00"))
	w.FromDevice(pack(wrte, 9, 1, "a line"))
	if s.active != 0 {
		t.Fatal("the log counted as use")
	}
	w.FromHost(pack(open, 2, 0, "shell:top\x00"))
	w.FromDevice(pack(wrte, 10, 2, "a line"))
	if s.active != 2 {
		t.Fatal(s.active)
	}
}

func TestTestRunIsBusyUntilItEnds(t *testing.T) {
	w, s := start(t)
	w.FromHost(pack(open, 1, 0, "shell:am instrument -w x\x00"))
	if s.busy != 1 {
		t.Fatal("not busy")
	}
	w.FromDevice(pack(clse, 9, 1, ""))
	w.FromHost(pack(clse, 1, 9, "")) // both sides close
	if s.busy != 0 {
		t.Fatal(s.busy)
	}
}

func TestOtherTrafficIsRefused(t *testing.T) {
	w := NewWatch(Rules{}, &seen{})
	if w.FromHost([]byte("GET / HTTP/1.1\r\nHost: router\r\n\r\n")) == nil {
		t.Error("http went through")
	}
	if NewWatch(Rules{}, &seen{}).FromHost(pack(open, 1, 0, "shell:ls\x00")) == nil {
		t.Error("no greeting")
	}
}

func TestEncrypted(t *testing.T) {
	w, s := start(t)
	w.FromHost(pack(stls, 1, 0, ""))
	if err := w.FromHost([]byte("anything")); err != nil || s.active != 1 {
		t.Fatal(err, s.active)
	}
}
