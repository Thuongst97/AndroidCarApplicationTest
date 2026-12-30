// Package adb reads the traffic between adb and a device, to tell use of the device from background noise.
package adb

import (
	"encoding/binary"
	"errors"
	"strings"
	"sync"
)

const (
	cnxn = 0x4e584e43
	open = 0x4e45504f
	clse = 0x45534c43
	wrte = 0x45545257
	stls = 0x534c5453

	keep = 512 // of each packet, enough for the name of a service
)

// ErrNotADB means that somebody uses the tunnel for another kind of traffic.
var ErrNotADB = errors.New("this is not adb traffic")

type packet struct {
	command, arg0, arg1 uint32
	data                []byte
}

// reader cuts a stream of bytes into packets of adb, whatever the size of each read.
type reader struct {
	head []byte
	left int
	now  packet
}

func (r *reader) feed(p []byte, each func(packet)) error {
	for len(p) > 0 {
		if len(r.head) < 24 {
			n := min(24-len(r.head), len(p))
			r.head = append(r.head, p[:n]...)
			p = p[n:]
			if len(r.head) < 24 {
				return nil
			}
			word := func(i int) uint32 { return binary.LittleEndian.Uint32(r.head[i*4:]) }
			if word(5) != word(0)^0xffffffff || word(3) > 16<<20 {
				return ErrNotADB
			}
			r.now, r.left = packet{command: word(0), arg0: word(1), arg1: word(2)}, int(word(3))
		}
		n := min(r.left, len(p))
		if room := keep - len(r.now.data); room > 0 {
			r.now.data = append(r.now.data, p[:min(n, room)]...)
		}
		p, r.left = p[n:], r.left-n
		if r.left == 0 {
			each(r.now)
			r.head = r.head[:0]
		}
	}
	return nil
}

// Rules are parts of service names. They come from the config of the server.
type Rules struct {
	// Quiet services run in the background, such as logcat of an open Android Studio. Their output is no activity.
	Quiet []string `json:"quiet"`
	// Busy services are work until they end, also when they print nothing, such as a long test.
	Busy []string `json:"busy"`
}

type Events interface {
	Active()
	Busy(change int)
	Model(model string)
}

type kind int

const (
	normal kind = iota
	quiet
	busy
)

type Watch struct {
	mu           sync.Mutex
	rules        Rules
	events       Events
	host, device reader
	streams      map[uint32]kind // by the number that the host gave
	started      bool
	secret       bool // after STLS all is encrypted
}

func NewWatch(rules Rules, events Events) *Watch {
	return &Watch{rules: rules, events: events, streams: map[uint32]kind{}}
}

func (w *Watch) sort(service string) kind {
	for _, part := range w.rules.Busy {
		if strings.Contains(service, part) {
			return busy
		}
	}
	for _, part := range w.rules.Quiet {
		if strings.Contains(service, part) {
			return quiet
		}
	}
	return normal
}
func (w *Watch) end(stream uint32) {
	if w.streams[stream] == busy {
		w.events.Busy(-1)
	}
	delete(w.streams, stream)
}

// FromHost looks at bytes that adb sends to the device.
func (w *Watch) FromHost(p []byte) error {
	w.mu.Lock()
	defer w.mu.Unlock()
	if w.secret {
		w.events.Active()
		return nil
	}
	var bad error
	err := w.host.feed(p, func(p packet) {
		if !w.started && p.command != cnxn {
			bad = ErrNotADB
		}
		w.started = true
		switch p.command {
		case open:
			// Numbers are not used twice while a stream is open, but an old one may have ended without a CLSE.
			w.end(p.arg0)
			k := w.sort(string(p.data))
			w.streams[p.arg0] = k
			if k == busy {
				w.events.Busy(1)
			}
			if k != quiet {
				w.events.Active()
			}
		case wrte: // typing, touches of scrcpy, files
			w.events.Active()
		case clse:
			w.end(p.arg0)
		case stls:
			w.secret = true
		}
	})
	return errors.Join(err, bad)
}

// FromDevice looks at bytes that the device sends back.
func (w *Watch) FromDevice(p []byte) error {
	w.mu.Lock()
	defer w.mu.Unlock()
	if w.secret {
		return nil
	}
	return w.device.feed(p, func(p packet) {
		switch p.command {
		case cnxn:
			w.events.Model(model(string(p.data)))
		case wrte:
			// A stream that the device opened, such as the video of scrcpy, is not in the list and does not count.
			if k, known := w.streams[p.arg1]; known && k != quiet {
				w.events.Active()
			}
		case clse:
			w.end(p.arg1)
		}
	})
}

// model finds the name in "device::ro.product.name=x;ro.product.model=Pixel 5;...".
func model(banner string) string {
	_, rest, _ := strings.Cut(banner, "ro.product.model=")
	name, _, _ := strings.Cut(rest, ";")
	return strings.TrimRight(name, "\x00")
}
