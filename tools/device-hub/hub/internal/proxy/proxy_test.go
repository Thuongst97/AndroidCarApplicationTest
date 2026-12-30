package proxy

import (
	"context"
	"encoding/binary"
	"errors"
	"io"
	"net"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"devicehub/internal/lease"
	"devicehub/internal/server"
	"devicehub/internal/wire"
)

// These tests run the real server and two real proxies. The device is an echo, and adb does not run.

func greeting() []byte {
	b := make([]byte, 24)
	for i, v := range []uint32{0x4e584e43, 1, 2, 0, 0, 0x4e584e43 ^ 0xffffffff} {
		binary.LittleEndian.PutUint32(b[i*4:], v)
	}
	return b
}

type world struct {
	url string
	id  string
}

func start(t *testing.T) world {
	t.Helper()
	device, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { device.Close() })
	go func() {
		for {
			c, err := device.Accept()
			if err != nil {
				return
			}
			go func() { defer c.Close(); io.Copy(c, c) }()
		}
	}()
	config := server.Defaults()
	config.Web = ""
	store, err := lease.Open(filepath.Join(t.TempDir(), "devices.json"), config.Limits(), time.Now)
	if err != nil {
		t.Fatal(err)
	}
	id, err := store.Add(wire.Device{Name: "Device 1", Values: map[string]any{"address": device.Addr().String()}})
	if err != nil {
		t.Fatal(err)
	}
	store.SetOnline(id, true)
	web := httptest.NewServer(server.New(config, store).Handler())
	t.Cleanup(web.Close)
	return world{web.URL, id}
}
func member(t *testing.T, w world, name, path string) *Proxy {
	t.Helper()
	p, err := New(path)
	if err != nil {
		t.Fatal(err)
	}
	p.settings.Adb = filepath.Join(t.TempDir(), "no-adb")
	p.settings.Server, p.settings.Name = w.url, name
	ctx, stop := context.WithCancel(context.Background())
	done := make(chan struct{})
	go func() { p.Run(ctx); close(done) }()
	t.Cleanup(func() { stop(); <-done })
	until(t, p, "connected", func(s State) bool { return s.Proxy.Connected })
	return p
}
func until(t *testing.T, p *Proxy, what string, ok func(State) bool) State {
	t.Helper()
	end := time.After(5 * time.Second)
	for {
		s, changed := p.State()
		if ok(s) {
			return s
		}
		select {
		case <-changed:
		case <-end:
			t.Fatalf("never: %s. State: %+v", what, s)
		}
	}
}

func TestTwoMembers(t *testing.T) {
	w := start(t)
	a := member(t, w, "A", filepath.Join(t.TempDir(), "a.json"))
	b := member(t, w, "B", filepath.Join(t.TempDir(), "b.json"))
	if err := a.Take(w.id, 60, nil); err != nil {
		t.Fatal(err)
	}
	seen := until(t, b, "B sees A", func(s State) bool { return s.Devices[0].Lease != nil })
	if l := seen.Devices[0].Lease; l.User != "A" || l.EndsAt-seen.Now < 59*60_000 {
		t.Fatalf("%+v", l)
	}
	if err := b.Take(w.id, 60, nil); err == nil || !strings.Contains(err.Error(), "A uses") {
		t.Fatalf("B got it too: %v", err)
	}
	state, _ := a.State()
	c, err := net.Dial("tcp", state.Proxy.Mine[w.id].Address)
	if err != nil {
		t.Fatal(err)
	}
	defer c.Close()
	c.SetDeadline(time.Now().Add(5 * time.Second))
	c.Write(greeting())
	back := make([]byte, 24)
	if _, err := io.ReadFull(c, back); err != nil || string(back) != string(greeting()) {
		t.Fatal("the tunnel does not work: ", err)
	}
	if err := a.Release(w.id); err != nil {
		t.Fatal(err)
	}
	if _, err := c.Read(back); err != io.EOF && !strings.Contains(err.Error(), "reset") {
		t.Fatal("the tunnel is still open after the release: ", err)
	}
	until(t, b, "free for B", func(s State) bool { return s.Devices[0].Lease == nil })
	if err := b.Take(w.id, 60, nil); err != nil {
		t.Fatal(err)
	}
	until(t, a, "A sees B", func(s State) bool { return len(s.Proxy.Mine) == 0 && s.Devices[0].Lease != nil })
}

func TestBorrow(t *testing.T) {
	w := start(t)
	a := member(t, w, "A", filepath.Join(t.TempDir(), "a.json"))
	b := member(t, w, "B", filepath.Join(t.TempDir(), "b.json"))
	if err := a.Take(w.id, 60, nil); err != nil {
		t.Fatal(err)
	}
	until(t, b, "B sees A", func(s State) bool { return s.Devices[0].Lease != nil })
	last := func(kind, user string) func(State) bool {
		return func(s State) bool {
			return s.Proxy.Last != nil && s.Proxy.Last.Kind == kind && s.Proxy.Last.User == user
		}
	}
	for _, yes := range []bool{false, true} {
		if err := b.Ask(w.id, 30, nil); err != nil {
			t.Fatal(err)
		}
		s := until(t, a, "A is asked", func(s State) bool { return s.Devices[0].Borrow != nil && last("ask", "B")(s) })
		if state, _ := b.State(); len(state.Proxy.Asked) != 1 {
			t.Fatal("B does not wait")
		}
		if err := a.Answer(w.id, wire.AnswerRequest{ID: s.Devices[0].Borrow.ID, Yes: yes}); err != nil {
			t.Fatal(err)
		}
		until(t, b, "B knows", last(map[bool]string{false: "refused", true: "granted"}[yes], "A"))
		if state, _ := b.State(); len(state.Proxy.Asked) != 0 || (len(state.Proxy.Mine) == 1) != yes {
			t.Fatalf("%v: %+v", yes, state.Proxy)
		}
	}
	until(t, a, "A does not have it any more", func(s State) bool { return len(s.Proxy.Mine) == 0 })
	if err := b.Release(w.id); err != nil {
		t.Fatal(err)
	}
	until(t, a, "free", func(s State) bool { return s.Devices[0].Lease == nil })
}

func TestRestartOfTheProxyKeepsTheDevice(t *testing.T) {
	w := start(t)
	path := filepath.Join(t.TempDir(), "a.json")
	var before string
	t.Run("first", func(t *testing.T) {
		a := member(t, w, "A", path)
		if err := a.Take(w.id, 60, nil); err != nil {
			t.Fatal(err)
		}
		s, _ := a.State()
		before = s.Proxy.Mine[w.id].Address
	})
	a := member(t, w, "A", path)
	s := until(t, a, "has it again", func(s State) bool { return len(s.Proxy.Mine) == 1 })
	if s.Proxy.Mine[w.id].Address != before {
		t.Fatal("another local port: ", s.Proxy.Mine)
	}
	if err := a.Touch(w.id); err != nil {
		t.Fatal(err)
	}
}

func TestPageIsForThisComputerOnly(t *testing.T) {
	p, err := New(filepath.Join(t.TempDir(), "a.json"))
	if err != nil {
		t.Fatal(err)
	}
	ask := func(method, host, header string) int {
		r := httptest.NewRequest(method, "/api/devices/x/lease", strings.NewReader("{}"))
		r.Host = host
		if header != "" {
			r.Header.Set(wire.AppHeader, header)
		}
		w := httptest.NewRecorder()
		p.Handler().ServeHTTP(w, r)
		return w.Code
	}
	if got := ask("DELETE", "evil.example:8701", "page"); got != http.StatusForbidden {
		t.Error("another name for this computer: ", got)
	}
	if got := ask("DELETE", "127.0.0.1:8701", ""); got != http.StatusForbidden {
		t.Error("a form of another site: ", got)
	}
	if got := ask("DELETE", "127.0.0.1:8701", "page"); got == http.StatusForbidden {
		t.Error("the page itself: ", got)
	}
}

func TestFollowsTheDevice(t *testing.T) {
	p, err := New(filepath.Join(t.TempDir(), "a.json"))
	if err != nil {
		t.Fatal(err)
	}
	var kinds []string
	step := func(s *session, state string, online bool) {
		p.shot.Devices = []wire.Device{{ID: "d1", Name: "Pi", Online: online}}
		before := p.last
		p.follows("d1", s, state)
		if p.last != before {
			kinds = append(kinds, p.last.Kind)
		}
	}
	s := &session{ctx: context.Background(), mine: Mine{Adb: "waiting"}}
	step(s, "", true)
	step(s, "device", true) // the first connection is no news
	step(s, "device", false)
	step(s, "offline", false)
	step(s, "device", true)
	step(s, "device", true)
	if strings.Join(kinds, " ") != "lost back" || s.mine.Adb != "connected" {
		t.Fatal(kinds, s.mine)
	}
}

func TestScreenOpensAgain(t *testing.T) {
	p, err := New(filepath.Join(t.TempDir(), "a.json"))
	if err != nil {
		t.Fatal(err)
	}
	broken := errors.New("exit status 1")
	for _, c := range []struct {
		name  string
		auto  bool
		adb   string
		err   error
		fails int
		ends  bool
		shows string
	}{
		{"closed by mistake", true, "connected", nil, 0, false, "open"},
		{"closed, and not automatic", false, "connected", nil, 0, true, ""},
		{"Android was still starting", true, "connected", broken, 1, false, "open"},
		{"broke after a long time", true, "connected", broken, 0, false, "open"},
		{"never works", true, "connected", broken, mostFails, true, "failed"},
		{"not automatic", false, "connected", broken, 1, true, "failed"},
		{"device gone, follows opens it later", true, "waiting", broken, 1, true, ""},
	} {
		p.settings.AutoScreen = c.auto
		s := &session{ctx: context.Background(), mine: Mine{Adb: c.adb, Screen: "open"}, screen: &window{}}
		note := ""
		if c.fails > 0 {
			note = "ERROR"
		}
		if ends := p.screenEnds(s, s.screen, s.ctx, c.err, note, c.fails); ends != c.ends || s.mine.Screen != c.shows || (s.screen == nil) != ends {
			t.Error(c.name, ends, s.mine.Screen)
		}
	}
}

func TestServerComesWithTheDownload(t *testing.T) {
	folder := t.TempDir()
	path, exe := filepath.Join(folder, "user", "proxy.json"), filepath.Join(folder, "proxy.exe")
	os.WriteFile(exe, []byte("program"+wire.ServerMark+"http://10.0.0.5:8888"), 0o700)
	s, err := loadFor(path, exe)
	if err != nil || s.Server != "http://10.0.0.5:8888" {
		t.Fatal(s, err)
	}
	s.Server, s.Name = "http://lab:8888", "An" // changed by hand, stays
	s.save(path)
	if s, _ = loadFor(path, exe); s.Server != "http://lab:8888" || s.Name != "An" {
		t.Fatal(s)
	}
	os.WriteFile(exe, []byte("program"+wire.ServerMark+"http://10.0.0.6:8888"), 0o700) // a new download
	if s, _ = loadFor(path, exe); s.Server != "http://10.0.0.6:8888" || s.Name != "An" {
		t.Fatal(s)
	}
	os.WriteFile(exe, []byte("program"), 0o700)
	os.WriteFile(filepath.Join(folder, "proxy.json"), []byte(`{"server":"http://10.0.0.7:8888"}`), 0o600)
	if given := givenServer(exe); given != "http://10.0.0.7:8888" {
		t.Fatal(given)
	}
}
