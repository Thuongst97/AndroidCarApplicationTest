package proxy

import (
	"bytes"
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
		case <-time.After(2 * time.Second):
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
	name := id
	for _, d := range p.shot.Devices {
		if d.ID == id {
			name = d.Name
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

// Screen opens a window with the screen of the device.
func (p *Proxy) Screen(id string) error {
	p.mu.Lock()
	defer p.mu.Unlock()
	s := p.sessions[id]
	if s == nil || s.listener == nil {
		return &wire.Problem{Code: "not-yours", Message: "You do not have this device any more."}
	}
	if s.screen != nil {
		return nil
	}
	if adbtool.FindTool(p.settings.Scrcpy, "scrcpy") == "" {
		return &wire.Problem{Code: "scrcpy", Message: "scrcpy was not found on this computer."}
	}
	name := id
	for _, d := range p.shot.Devices {
		if d.ID == id {
			name = d.Name
		}
	}
	p.openScreen(s, name)
	return nil
}

const (
	bootTime  = 5 * time.Minute // longest wait for Android
	quickFail = 15 * time.Second
	mostFails = 15 // a slow device is still busy for minutes after Android says it is ready
)

// openScreen starts scrcpy as soon as Android is ready. When it breaks while the device is connected, and the
// user wants the screen to open by itself, it starts again. After a lost connection, follows does that.
func (p *Proxy) openScreen(s *session, name string) {
	path := adbtool.FindTool(p.settings.Scrcpy, "scrcpy")
	if path == "" {
		s.mine.Screen, s.mine.ScreenNote = "missing", ""
		p.announce()
		return
	}
	ctx, stop := context.WithCancel(s.ctx)
	s.screen = stop
	s.mine.Screen, s.mine.ScreenNote = "starting", ""
	p.announce()
	adb, address := adbtool.Find(p.settings.Adb), s.mine.Address
	// show sets the state, and tells whether the device is still connected.
	show := func(state string) bool {
		p.mu.Lock()
		defer p.mu.Unlock()
		if s.mine.Screen != state {
			s.mine.Screen, s.mine.ScreenNote = state, ""
			p.announce()
		}
		return s.mine.Adb == "connected" && ctx.Err() == nil
	}
	go func() {
		defer stop()
		fails := 0
		for {
			local, asked, note := localAdb(), time.Now(), ""
			for show("starting") && !local.Booted(address) && time.Since(asked) < bootTime {
				select {
				case <-ctx.Done():
				case <-time.After(2 * time.Second):
				}
			}
			var err error
			if show("open") {
				// The hub does not carry adb reverse, and scrcpy works the other way round too.
				command := exec.CommandContext(ctx, path, "-s", address, "--force-adb-forward", "--window-title", name)
				command.Env = append(os.Environ(), "ADB="+adb)
				command.WaitDelay = 2 * time.Second
				adbtool.NoConsole(command)
				var out bytes.Buffer
				command.Stdout, command.Stderr = &out, &out
				started := time.Now()
				if err = command.Run(); err != nil && time.Since(started) < quickFail {
					fails++
					note = lastError(out.String(), err)
				} else {
					fails = 0
				}
			}
			if p.screenEnds(s, ctx, err, note, fails) {
				return
			}
			select {
			case <-ctx.Done():
			case <-time.After(time.Duration(min(fails, 4)+1) * 3 * time.Second):
			}
		}
	}()
}

// screenEnds decides what happens after scrcpy has stopped. Without an error, the user closed the window.
func (p *Proxy) screenEnds(s *session, ctx context.Context, err error, note string, fails int) bool {
	p.mu.Lock()
	defer p.mu.Unlock()
	connected := s.mine.Adb == "connected" && ctx.Err() == nil
	if err != nil && connected && p.settings.AutoScreen && fails < mostFails {
		return false
	}
	s.screen = nil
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
