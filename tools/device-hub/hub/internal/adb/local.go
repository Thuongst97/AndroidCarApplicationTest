package adb

import (
	"context"
	"errors"
	"fmt"
	"io"
	"net"
	"regexp"
	"strconv"
	"strings"
	"sync"
	"time"
)

// ErrNoAdb means that this machine has no adb with the name in the config.
var ErrNoAdb = errors.New("adb was not found")

var network = regexp.MustCompile(`^[\w.-]+:\d+$`)

// IsNetwork tells 192.168.1.20:5555 from the serial of a device that is plugged into this machine.
func IsNetwork(address string) bool { return network.MatchString(address) }

// Found is a device that the adb of this machine sees.
type Found struct {
	// Address is the serial, or usb:1-2 when two devices have the same serial.
	Address, Serial string
	// State is device when it can be used. Others: unauthorized, offline, no-permissions, recovery...
	State                 string
	Model, Android, Build string
	transport             string
}

// Local talks to the adb server of this machine, the same one that Android Studio uses.
type Local struct {
	Server string // 127.0.0.1:5037
	Path   string // of adb, to start its server. Empty means that it is looked for.

	mu      sync.Mutex
	last    map[string]Found
	bridges map[*bridge]string // to the transport that each one uses
}

func (l *Local) dial() (net.Conn, error) { return net.DialTimeout("tcp", l.Server, 3*time.Second) }

// ask sends one request and reads the answer OKAY or FAIL.
func ask(c net.Conn, request string) error {
	if len(request) > 0xffff {
		return fmt.Errorf("the request is too long")
	}
	if _, err := fmt.Fprintf(c, "%04x%s", len(request), request); err != nil {
		return err
	}
	answer := make([]byte, 4)
	if _, err := io.ReadFull(c, answer); err != nil {
		return err
	}
	if string(answer) == "OKAY" {
		return nil
	}
	text, _ := block(c)
	return fmt.Errorf("adb: %s", text)
}
func block(c net.Conn) (string, error) {
	size := make([]byte, 4)
	if _, err := io.ReadFull(c, size); err != nil {
		return "", err
	}
	n, err := strconv.ParseUint(string(size), 16, 16)
	if err != nil {
		return "", err
	}
	data := make([]byte, n)
	_, err = io.ReadFull(c, data)
	return string(data), err
}
func (l *Local) query(request string) (string, error) {
	c, err := l.dial()
	if err != nil {
		return "", err
	}
	defer c.Close()
	c.SetDeadline(time.Now().Add(10 * time.Second))
	if err := ask(c, request); err != nil {
		return "", err
	}
	return block(c)
}

// open starts a service on a device. After this the connection belongs to the service.
func (l *Local) open(transport, service string) (net.Conn, error) {
	c, err := l.dial()
	if err != nil {
		return nil, err
	}
	c.SetDeadline(time.Now().Add(15 * time.Second))
	if err = ask(c, "host:transport-id:"+transport); err == nil {
		err = ask(c, service)
	}
	if err != nil {
		c.Close()
		return nil, err
	}
	c.SetDeadline(time.Time{})
	return c, nil
}

// Booted tells whether Android has finished starting. adb answers long before that.
func (l *Local) Booted(serial string) bool { return l.says(serial, "getprop sys.boot_completed", "1") }

// Mirrored tells whether the part of scrcpy that runs on the device is still there.
func (l *Local) Mirrored(serial string) bool {
	return l.says(serial, "pgrep -f '[c]om.genymobile.scrcpy' >/dev/null 2>&1 && echo yes", "yes")
}
func (l *Local) says(serial, command, words string) bool {
	c, err := l.dial()
	if err != nil {
		return false
	}
	defer c.Close()
	c.SetDeadline(time.Now().Add(10 * time.Second))
	if ask(c, "host:transport:"+serial) != nil || ask(c, "shell:"+command) != nil {
		return false
	}
	data, _ := io.ReadAll(io.LimitReader(c, 1<<10))
	return strings.TrimSpace(string(data)) == words
}
func (l *Local) shell(transport, command string) (string, error) {
	c, err := l.open(transport, "shell:"+command)
	if err != nil {
		return "", err
	}
	defer c.Close()
	c.SetDeadline(time.Now().Add(15 * time.Second))
	data, err := io.ReadAll(io.LimitReader(c, 64<<10))
	return string(data), err
}

// State asks for one device: device, offline, unauthorized, or nothing when adb does not know it.
func (l *Local) State(serial string) string {
	state, err := l.query("host-serial:" + serial + ":get-state")
	if err != nil {
		if strings.Contains(err.Error(), "unauthorized") {
			return "unauthorized"
		}
		return ""
	}
	return state
}

func parseList(text string) []Found {
	var all []Found
	count := map[string]int{}
	usb := map[int]string{}
	for line := range strings.Lines(text) {
		parts := strings.Fields(line)
		if len(parts) < 2 {
			continue
		}
		f := Found{Address: parts[0], Serial: parts[0], State: parts[1]}
		if strings.Contains(line, "no permissions") {
			f.State = "no-permissions"
		}
		for _, part := range parts[2:] {
			if strings.HasPrefix(part, "usb:") {
				usb[len(all)] = part
			}
			if id, ok := strings.CutPrefix(part, "transport_id:"); ok {
				f.transport = id
			}
		}
		count[f.Serial]++
		all = append(all, f)
	}
	for i := range all {
		if count[all[i].Serial] > 1 && usb[i] != "" {
			all[i].Address = usb[i]
		}
	}
	return all
}

// List returns the devices of this machine, and ends the connections to those that are gone or came back new.
func (l *Local) List() ([]Found, error) {
	text, err := l.query("host:devices-l")
	if err != nil {
		if path := Find(l.Path); path != "" {
			_, port, _ := net.SplitHostPort(l.Server)
			Run(path, "-P", port, "start-server")
			text, err = l.query("host:devices-l")
		} else {
			err = ErrNoAdb
		}
	}
	if err != nil {
		return nil, err
	}
	all := parseList(text)
	l.mu.Lock()
	before := l.last
	l.mu.Unlock()
	var asking sync.WaitGroup
	for i := range all {
		f := &all[i]
		old := before[f.Address]
		if old.transport == f.transport && old.Model != "" {
			f.Model, f.Android, f.Build = old.Model, old.Android, old.Build
		} else if f.State == "device" {
			asking.Go(func() {
				out, err := l.shell(f.transport, "getprop ro.product.model; getprop ro.build.version.release; getprop ro.build.display.id")
				if lines := strings.Split(strings.ReplaceAll(out, "\r", ""), "\n"); err == nil && len(lines) >= 3 {
					f.Model, f.Android, f.Build = strings.TrimSpace(lines[0]), strings.TrimSpace(lines[1]), strings.TrimSpace(lines[2])
				}
			})
		}
	}
	asking.Wait()
	now, alive := map[string]Found{}, map[string]bool{}
	for _, f := range all {
		now[f.Address] = f
		alive[f.transport] = f.State == "device" || f.State == "recovery" || f.State == "sideload"
	}
	l.mu.Lock()
	defer l.mu.Unlock()
	l.last = now
	for b, transport := range l.bridges {
		if !alive[transport] {
			b.stop()
		}
	}
	return all, nil
}

// Connect gives a connection that behaves like the network port of the device.
func (l *Local) Connect(ctx context.Context, address string) (net.Conn, error) {
	l.mu.Lock()
	f, ok := l.last[address]
	l.mu.Unlock()
	if !ok || f.transport == "" {
		return nil, fmt.Errorf("%s is not plugged in", address)
	}
	features, err := l.query("host-transport-id:" + f.transport + ":features")
	if err != nil {
		return nil, err
	}
	near, far := net.Pipe()
	ctx, stop := context.WithCancel(ctx)
	b := &bridge{local: l, transport: f.transport, conn: far, ctx: ctx, stop: stop, streams: map[uint32]*stream{}, banner: banner(f, features)}
	l.mu.Lock()
	if l.bridges == nil {
		l.bridges = map[*bridge]string{}
	}
	l.bridges[b] = f.transport
	l.mu.Unlock()
	go func() {
		b.run()
		l.mu.Lock()
		delete(l.bridges, b)
		l.mu.Unlock()
	}()
	return near, nil
}
func banner(f Found, features string) string {
	var keep []string
	for name := range strings.SplitSeq(features, ",") {
		if name != "delayed_ack" { // it changes the packets, and the bridge does not speak that form
			keep = append(keep, name)
		}
	}
	model := strings.NewReplacer(";", " ", "=", " ").Replace(f.Model)
	return fmt.Sprintf("device::ro.product.name=%s;ro.product.model=%s;ro.product.device=%s;features=%s", model, model, model, strings.Join(keep, ","))
}
