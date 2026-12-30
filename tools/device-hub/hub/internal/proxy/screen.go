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
			p.openScreen(id, s, name, 6)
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
	p.openScreen(id, s, name, 1)
	return nil
}

// openScreen starts scrcpy. Right after a restart the device is not ready for it, so an automatic start tries again.
func (p *Proxy) openScreen(id string, s *session, name string, tries int) {
	path := adbtool.FindTool(p.settings.Scrcpy, "scrcpy")
	if path == "" {
		s.mine.Screen, s.mine.ScreenNote = "missing", ""
		p.announce()
		return
	}
	ctx, stop := context.WithCancel(s.ctx)
	s.screen = stop
	s.mine.Screen, s.mine.ScreenNote = "open", ""
	p.announce()
	adb, address := adbtool.Find(p.settings.Adb), s.mine.Address
	go func() {
		defer stop()
		note := ""
		for try := range tries {
			if try > 0 {
				select {
				case <-ctx.Done():
				case <-time.After(5 * time.Second):
				}
			}
			if ctx.Err() != nil {
				break
			}
			// The hub does not carry adb reverse, and scrcpy works the other way round too.
			command := exec.CommandContext(ctx, path, "-s", address, "--force-adb-forward", "--window-title", name)
			command.Env = append(os.Environ(), "ADB="+adb)
			command.WaitDelay = 2 * time.Second
			adbtool.NoConsole(command)
			var out bytes.Buffer
			command.Stdout, command.Stderr = &out, &out
			started := time.Now()
			err := command.Run()
			note = ""
			if err == nil || ctx.Err() != nil || time.Since(started) > 15*time.Second {
				break // closed by the user, or by the end of the connection
			}
			note = lastError(out.String(), err)
		}
		p.mu.Lock()
		defer p.mu.Unlock()
		s.screen = nil
		s.mine.Screen, s.mine.ScreenNote = "", note
		if note != "" {
			s.mine.Screen = "failed"
		}
		p.announce()
	}()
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
