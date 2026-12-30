package adb

import (
	"context"
	"encoding/binary"
	"io"
	"net"
	"strings"
	"sync"
)

const (
	okay    = 0x59414b4f
	version = 0x01000001
	largest = 256 << 10
)

// bridge answers the adb of a member as if it was the device, and opens each service on the real device through the
// adb server of this machine. So a USB device needs no network port, and only this machine must be allowed on it.
type bridge struct {
	local     *Local
	transport string
	conn      net.Conn
	ctx       context.Context
	stop      context.CancelFunc
	banner    string
	largest   int

	writing sync.Mutex
	mu      sync.Mutex
	streams map[uint32]*stream // by our number
	next    uint32
}
type stream struct {
	mine, theirs uint32
	in           chan []byte   // from the member. adb waits for OKAY, so there is never more than one
	ready        chan struct{} // the member took the last packet
	done         chan struct{}
	once         sync.Once
}

func (s *stream) close() { s.once.Do(func() { close(s.done) }) }

func (b *bridge) send(command, arg0, arg1 uint32, data []byte) error {
	packet := make([]byte, 24, 24+len(data))
	sum := uint32(0)
	for _, v := range data { // older versions of adb check it
		sum += uint32(v)
	}
	for i, v := range []uint32{command, arg0, arg1, uint32(len(data)), sum, command ^ 0xffffffff} {
		binary.LittleEndian.PutUint32(packet[i*4:], v)
	}
	b.writing.Lock()
	defer b.writing.Unlock()
	_, err := b.conn.Write(append(packet, data...))
	return err
}

func (b *bridge) run() {
	defer b.stop()
	context.AfterFunc(b.ctx, func() { b.conn.Close() })
	head := make([]byte, 24)
	for {
		if _, err := io.ReadFull(b.conn, head); err != nil {
			return
		}
		word := func(i int) uint32 { return binary.LittleEndian.Uint32(head[i*4:]) }
		command, arg0, arg1, size := word(0), word(1), word(2), word(3)
		if word(5) != command^0xffffffff || size > 1<<20 {
			return
		}
		data := make([]byte, size)
		if _, err := io.ReadFull(b.conn, data); err != nil {
			return
		}
		switch command {
		case cnxn:
			b.largest = min(largest, max(4096, int(arg1)))
			if b.send(cnxn, min(version, arg0), largest, []byte(b.banner)) != nil {
				return
			}
		case open:
			if b.largest == 0 {
				return
			}
			b.mu.Lock()
			b.next++
			s := &stream{mine: b.next, theirs: arg0, in: make(chan []byte, 1), ready: make(chan struct{}, 1), done: make(chan struct{})}
			b.streams[s.mine] = s
			b.mu.Unlock()
			go b.serve(s, strings.TrimRight(string(data), "\x00"))
		case okay, wrte, clse:
			b.mu.Lock()
			s := b.streams[arg1]
			b.mu.Unlock()
			if s == nil {
				continue
			}
			switch command {
			case okay:
				select {
				case s.ready <- struct{}{}:
				default:
				}
			case wrte:
				select {
				case s.in <- data:
				case <-s.done:
				case <-b.ctx.Done():
				}
			case clse:
				s.close()
			}
		}
	}
}

// refused are services that would work on the wrong computer or open a way around the hub.
func refused(service string) bool {
	return strings.HasPrefix(service, "tcpip:") || strings.HasPrefix(service, "reverse:")
}

func (b *bridge) serve(s *stream, service string) {
	defer func() {
		s.close()
		b.mu.Lock()
		delete(b.streams, s.mine)
		b.mu.Unlock()
	}()
	if refused(service) {
		b.send(clse, 0, s.theirs, nil)
		return
	}
	c, err := b.local.open(b.transport, service)
	if err != nil {
		b.send(clse, 0, s.theirs, nil)
		return
	}
	if b.send(okay, s.mine, s.theirs, nil) != nil {
		c.Close()
		return
	}
	go func() { // member to device
		defer c.Close()
		for {
			select {
			case data := <-s.in:
				if _, err := c.Write(data); err != nil {
					return
				}
				b.send(okay, s.mine, s.theirs, nil)
			case <-s.done:
				select { // what came before the end still goes to the device
				case data := <-s.in:
					c.Write(data)
				default:
				}
				return
			case <-b.ctx.Done():
				return
			}
		}
	}()
	buffer := make([]byte, b.largest)
	for {
		n, err := c.Read(buffer)
		if n > 0 {
			if b.send(wrte, s.mine, s.theirs, buffer[:n]) != nil {
				return
			}
			select {
			case <-s.ready:
			case <-s.done:
				return
			case <-b.ctx.Done():
				return
			}
		}
		if err != nil {
			b.send(clse, s.mine, s.theirs, nil)
			return
		}
	}
}
