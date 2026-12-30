package proxy

import (
	"context"
	"os"
	"os/exec"
	"strings"
	"time"

	adbtool "devicehub/internal/adb"
	"devicehub/internal/wire"
)

// localAdb is the adb server of this computer. Asking it directly is cheap enough to do all the time.
func localAdb() *adbtool.Local {
	port := os.Getenv("ANDROID_ADB_SERVER_PORT")
	if port == "" {
		port = "5037"
	}
	return &adbtool.Local{Server: "127.0.0.1:" + port}
}

// watchAdb follows the connection of each device that this computer has. A device that restarts is found again.
func (p *Proxy) watchAdb(ctx context.Context) {
	local := localAdb()
	for {
		select {
		case <-ctx.Done():
			return
		case <-time.After(300 * time.Millisecond):
		}
		p.mu.Lock()
		all := map[string]*session{}
		for id, s := range p.sessions {
			if s.listener != nil {
				all[id] = s
			}
		}
		p.mu.Unlock()
		for id, s := range all {
			state := local.State(s.mine.Address) // the address never changes in a session
			p.mu.Lock()
			if p.sessions[id] == s {
				p.follows(id, s, state)
			}
			p.mu.Unlock()
		}
	}
}

func (p *Proxy) follows(id string, s *session, state string) {
	name := p.nameOf(id)
	for _, d := range p.shot.Devices {
		if d.ID == id {
			if !d.Online { // adb of this computer can take a while to notice
				state = "offline"
			}
		}
	}
	tell := func(kind string) {
		p.tell(Event{At: time.Now().Add(p.offset).UnixMilli(), Device: name, Kind: kind})
	}
	before := s.mine.Adb
	switch {
	case state == "device":
		s.mine.Adb, s.mine.Note = "connected", ""
		if before == "connected" {
			break
		}
		if s.lost {
			tell("back")
		}
		s.lost = false
		if p.settings.AutoScreen && s.screen == nil {
			p.openScreen(s, name)
		}
	case state == "unauthorized":
		s.mine.Adb, s.mine.Note = "failed", "unauthorized"
	case before == "connected":
		s.mine.Adb, s.mine.Note = "waiting", ""
		s.lost = true
		tell("lost")
	}
	if s.mine.Adb != before {
		p.announce()
	}
}

// window is one scrcpy, from the wait for Android until it is closed.
type window struct {
	stop context.CancelFunc
	gone chan struct{} // closes when its program has ended
}

// Screen opens a window with the screen of the device. A window that is there already is replaced, because the user
// asks again only when it does not show or hangs.
func (p *Proxy) Screen(id string) error {
	p.mu.Lock()
	defer p.mu.Unlock()
	s := p.sessions[id]
	if s == nil || s.listener == nil {
		return &wire.Problem{Code: "not-yours", Message: "You do not have this device any more."}
	}
	if adbtool.FindTool(p.settings.Scrcpy, "scrcpy") == "" {
		return &wire.Problem{Code: "scrcpy", Message: "scrcpy was not found on this computer."}
	}
	p.openScreen(s, p.nameOf(id))
	return nil
}

// CloseScreen closes the window until the user opens it, or until the device connects again.
func (p *Proxy) CloseScreen(id string) error {
	p.mu.Lock()
	defer p.mu.Unlock()
	if s := p.sessions[id]; s != nil && s.screen != nil {
		s.screen.stop()
	}
	return nil
}
func (p *Proxy) nameOf(id string) string {
	for _, d := range p.shot.Devices {
		if d.ID == id {
			return d.Name
		}
	}
	return id
}

const (
	bootTime  = 5 * time.Minute // longest wait for Android
	quickFail = 15 * time.Second
	clearTime = 8 * time.Second // longest wait for the end of the last window on the device
	mostFails = 15              // a slow device is still busy for minutes after Android says it is ready
)

// openScreen starts scrcpy as soon as Android is ready. When its window is gone while the device is connected, and
// the user wants the screen to stay open, it starts again. After a lost connection, follows does that.
func (p *Proxy) openScreen(s *session, name string) {
	path := adbtool.FindTool(p.settings.Scrcpy, "scrcpy")
	if path == "" {
		s.mine.Screen, s.mine.ScreenNote = "missing", ""
		p.announce()
		return
	}
	before := s.screen
	ctx, stop := context.WithCancel(s.ctx)
	w := &window{stop: stop, gone: make(chan struct{})}
	s.screen = w
	closed := s.closed
	s.mine.Screen, s.mine.ScreenNote = "starting", ""
	p.announce()
	adb, address := adbtool.Find(p.settings.Adb), s.mine.Address
	// show sets the state, and tells whether the device is still connected.
	show := func(state string) bool {
		p.mu.Lock()
		defer p.mu.Unlock()
		if s.screen == w && s.mine.Screen != state {
			s.mine.Screen, s.mine.ScreenNote = state, ""
			p.announce()
		}
		return s.mine.Adb == "connected" && ctx.Err() == nil
	}
	go func() {
		defer close(w.gone)
		defer stop()
		if before != nil {
			before.stop()
			<-before.gone
			closed = time.Now()
		}
		fails := 0
		for {
			local, asked, note := localAdb(), time.Now(), ""
			for show("starting") && !local.Booted(address) && time.Since(asked) < bootTime {
				select {
				case <-ctx.Done():
				case <-time.After(time.Second):
				}
			}
			// The last window leaves a helper on the device, which removes a file of scrcpy when it ends. A new window
			// that starts before that finds no file and fails.
			for time.Since(closed) < clearTime && show("starting") && local.Mirrored(address) {
				select {
				case <-ctx.Done():
				case <-time.After(200 * time.Millisecond):
				}
			}
			var err error
			if show("open") {
				started, out := time.Now(), ""
				if out, err = scrcpy(ctx, path, adb, address, name); err != nil && time.Since(started) < quickFail {
					fails++
					note = lastError(out, err)
				} else {
					fails = 0
				}
				closed = time.Now()
			}
			if p.screenEnds(s, w, ctx, err, note, fails) {
				return
			}
			select {
			case <-ctx.Done():
			case <-time.After(max(time.Second, time.Duration(min(fails, 8))*2*time.Second)):
			}
		}
	}()
}

// scrcpy runs until its window is closed. It writes to a file and not to a pipe: the server of adb, which scrcpy may
// start, would keep a pipe open, and the end of scrcpy would be noticed late.
func scrcpy(ctx context.Context, path, adb, address, name string) (string, error) {
	out, err := os.CreateTemp("", "device-hub-scrcpy-*.log")
	if err != nil {
		return "", err
	}
	defer os.Remove(out.Name())
	defer out.Close()
	// The hub does not carry adb reverse, and scrcpy works the other way round too.
	command := exec.CommandContext(ctx, path, "-s", address, "--force-adb-forward", "--window-title", name)
	command.Env = append(os.Environ(), "ADB="+adb)
	command.Stdout, command.Stderr = out, out
	command.Cancel = func() error { return adbtool.Stop(command) }
	command.WaitDelay = 2 * time.Second
	adbtool.NoConsole(command)
	err = command.Run()
	text, _ := os.ReadFile(out.Name())
	return string(text), err
}

// screenEnds decides what happens after scrcpy has stopped.
func (p *Proxy) screenEnds(s *session, w *window, ctx context.Context, err error, note string, fails int) bool {
	p.mu.Lock()
	defer p.mu.Unlock()
	if s.screen != w { // another window took its place
		return true
	}
	connected := s.mine.Adb == "connected" && ctx.Err() == nil
	if connected && p.settings.AutoScreen && fails < mostFails {
		return false
	}
	s.screen, s.closed = nil, time.Now()
	s.mine.Screen, s.mine.ScreenNote = "", ""
	if note != "" && connected {
		s.mine.Screen, s.mine.ScreenNote = "failed", note
	}
	p.announce()
	return true
}

func lastError(out string, err error) string {
	lines := strings.Split(strings.TrimSpace(out), "\n")
	for i := len(lines) - 1; i >= 0; i-- {
		if strings.Contains(lines[i], "ERROR") {
			return strings.TrimSpace(lines[i])
		}
	}
	return err.Error()
}
