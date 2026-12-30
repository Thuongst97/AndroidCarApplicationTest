package proxy

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"maps"
	"net"
	"net/http"
	"os"
	"strings"
	"sync"
	"time"

	"github.com/coder/websocket"

	adbtool "devicehub/internal/adb"
	"devicehub/internal/wire"
)

const firstPort = 15555 // adb looks for emulators on 5554 to 5585, so stay away from there

// Mine is what the page and the tray show about a device that this computer has.
type Mine struct {
	Address string `json:"address"`
	// Adb is connected, waiting, failed or missing. Note is the text of adb.
	Adb  string `json:"adb"`
	Note string `json:"note"`
	// Screen is starting (waits for Android), open, failed, missing or empty.
	Screen     string `json:"screen"`
	ScreenNote string `json:"screenNote"`
}
type State struct {
	wire.Snapshot
	Proxy ProxyState `json:"proxy"`
}
type ProxyState struct {
	Server      string          `json:"server"`
	Name        string          `json:"name"`
	Adb         string          `json:"adb"`
	AdbFound    string          `json:"adbFound"`
	Language    string          `json:"language"`
	Scrcpy      string          `json:"scrcpy"`
	ScrcpyFound string          `json:"scrcpyFound"`
	AutoScreen  bool            `json:"autoScreen"`
	Connected   bool            `json:"connected"`
	Mine        map[string]Mine `json:"mine"`
	// Asked are the devices that this computer has asked for, with the time when it asked.
	Asked map[string]int64 `json:"asked"`
	// Last is the latest event, such as a device that was released. The page shows it.
	Last *Event `json:"last,omitempty"`
}
type Event struct {
	At     int64  `json:"at"`
	Device string `json:"device"`
	Kind   string `json:"kind"`           // time, idle, soon-time, soon-idle, lost, back, ask, granted, refused, silent
	User   string `json:"user,omitempty"` // the other one, for a device that somebody borrows
}

type session struct {
	mine     Mine
	lease    string
	listener net.Listener
	stop     context.CancelFunc
	warned   map[string]int64
	tunnels  int       // open connections of adb
	tried    time.Time // the last adb connect
	ctx      context.Context
	lost     bool      // it was connected before
	asked    string    // the last question about this device that the user was told of
	closed   time.Time // the last time a window ended
	screen   *window   // while scrcpy is starting or open
}

// ask is a question of this computer that has no answer yet.
type ask struct {
	Held
	user string // who has the device
}

type Proxy struct {
	// Notify shows a message of the system. It can be nil.
	Notify func(Event)

	path     string
	http     *http.Client
	mu       sync.Mutex
	settings Settings
	shot     wire.Snapshot
	offset   time.Duration // clock of the server minus the clock here
	online   bool
	sessions map[string]*session
	last     *Event
	asks     map[string]ask
	changed  chan struct{}
	redial   chan struct{}
}

func New(path string) (*Proxy, error) {
	settings, err := load(path)
	if err != nil {
		return nil, fmt.Errorf("%s: %w", path, err)
	}
	return &Proxy{path: path, settings: settings, http: &http.Client{Timeout: 20 * time.Second}, sessions: map[string]*session{}, asks: map[string]ask{}, changed: make(chan struct{}), redial: make(chan struct{}, 1), shot: wire.Snapshot{Devices: []wire.Device{}}}, nil
}
func (p *Proxy) announce() {
	close(p.changed)
	p.changed = make(chan struct{})
}

// State returns a copy of everything, and a channel that closes at the next change.
func (p *Proxy) State() (State, <-chan struct{}) {
	p.mu.Lock()
	defer p.mu.Unlock()
	mine := map[string]Mine{}
	for id, s := range p.sessions {
		mine[id] = s.mine
	}
	asked := map[string]int64{}
	for id, a := range p.asks {
		asked[id] = a.Since
	}
	shot := p.shot
	shot.Now = time.Now().Add(p.offset).UnixMilli()
	return State{shot, ProxyState{Server: p.settings.Server, Name: p.settings.Name, Adb: p.settings.Adb, AdbFound: adbtool.Find(p.settings.Adb), Language: p.settings.Language, Scrcpy: p.settings.Scrcpy, ScrcpyFound: adbtool.FindTool(p.settings.Scrcpy, "scrcpy"), AutoScreen: p.settings.AutoScreen, Connected: p.online, Mine: mine, Asked: asked, Last: p.last}}, p.changed
}

// Run follows the server until ctx ends. A lost connection is tried again, also after hours.
func (p *Proxy) Run(ctx context.Context) {
	go p.watchTime(ctx)
	p.mu.Lock()
	adb := adbtool.Find(p.settings.Adb)
	p.mu.Unlock()
	if adb != "" { // the first device should not wait until adb has started
		go adbtool.Run(adb, "start-server")
	}
	go p.watchAdb(ctx)
	wait := time.Second
	for ctx.Err() == nil {
		p.mu.Lock()
		server := p.settings.Server
		p.mu.Unlock()
		if server != "" {
			started := time.Now()
			p.follow(ctx, server)
			if time.Since(started) > time.Minute {
				wait = time.Second
			}
		}
		p.mu.Lock()
		p.online = false
		p.announce()
		p.mu.Unlock()
		select {
		case <-ctx.Done():
		case <-p.redial:
			wait = time.Second
		case <-time.After(wait):
			wait = min(wait*2, 15*time.Second)
		}
	}
	p.mu.Lock()
	defer p.mu.Unlock()
	for id := range p.sessions {
		p.closeSession(id)
	}
}
func (p *Proxy) follow(ctx context.Context, server string) {
	ctx, stop := context.WithCancel(ctx)
	defer stop()
	dialing, done := context.WithTimeout(ctx, 10*time.Second)
	c, _, err := websocket.Dial(dialing, server+"/api/events", nil)
	done()
	if err != nil {
		return
	}
	defer c.CloseNow()
	c.SetReadLimit(8 << 20)
	for {
		reading, done := context.WithTimeout(ctx, 45*time.Second) // the server writes at least each 20 seconds
		_, data, err := c.Read(reading)
		done()
		var shot wire.Snapshot
		if err != nil || json.Unmarshal(data, &shot) != nil {
			return
		}
		p.mu.Lock()
		if p.settings.Server != server {
			p.mu.Unlock()
			return
		}
		p.shot, p.online, p.offset = shot, true, time.Until(time.UnixMilli(shot.Now))
		p.match()
		p.announce()
		p.mu.Unlock()
	}
}

// match makes the open local addresses follow what the server says.
func (p *Proxy) match() {
	changed := p.matchAsks()
	seen := map[string]bool{}
	for _, d := range p.shot.Devices {
		held, have := p.settings.Leases[d.ID]
		if !have {
			continue
		}
		seen[d.ID] = true
		if d.Lease != nil && d.Lease.ID == held.ID {
			if p.sessions[d.ID] == nil {
				p.openSession(d.ID, held)
			}
			if s := p.sessions[d.ID]; d.Borrow != nil && s.asked != d.Borrow.ID {
				s.asked = d.Borrow.ID
				p.tell(Event{At: p.shot.Now, Device: d.Name, Kind: "ask", User: d.Borrow.User})
			}
			continue
		}
		if p.shot.Now <= held.Since { // this message left the server before the device was taken
			continue
		}
		p.closeSession(d.ID)
		delete(p.settings.Leases, d.ID)
		changed = true
		if d.Ended != nil && d.Ended.LeaseID == held.ID && d.Ended.Reason != "released" && d.Ended.Reason != "lent" {
			p.tell(Event{At: d.Ended.At, Device: d.Name, Kind: d.Ended.Reason})
		}
	}
	for id := range p.settings.Leases {
		if !seen[id] {
			p.closeSession(id)
			delete(p.settings.Leases, id)
			changed = true
		}
	}
	if changed {
		p.settings.save(p.path)
	}
}

// matchAsks looks for answers. A device that was given to this computer becomes a lease like any other.
func (p *Proxy) matchAsks() bool {
	given := false
	for _, d := range p.shot.Devices {
		a, have := p.asks[d.ID]
		if !have || d.Borrow != nil && d.Borrow.ID == a.ID || p.shot.Now <= a.Since {
			continue
		}
		delete(p.asks, d.ID)
		e := Event{At: p.shot.Now, Device: d.Name, Kind: "silent", User: a.user}
		if d.Lease != nil && d.Lease.ID == a.ID {
			p.settings.Leases[d.ID] = Held{ID: a.ID, Token: a.Token, Since: d.Lease.StartedAt - 1}
			e.Kind, given = "granted", true
		} else if d.Answer != nil && d.Answer.BorrowID == a.ID {
			e.Kind = d.Answer.Reason
		}
		if e.Kind != "withdrawn" {
			p.tell(e)
		}
	}
	return given
}
func (p *Proxy) tell(e Event) {
	p.last = &e
	if p.Notify != nil {
		go p.Notify(e)
	}
}

// watchTime warns before a device is released.
func (p *Proxy) watchTime(ctx context.Context) {
	for {
		select {
		case <-ctx.Done():
			return
		case <-time.After(time.Second):
		}
		p.mu.Lock()
		now := time.Now().Add(p.offset).UnixMilli()
		for _, d := range p.shot.Devices {
			s := p.sessions[d.ID]
			if s == nil || d.Lease == nil {
				continue
			}
			// After a restart of the device or of the server, adb needs a new connect.
			if s.listener != nil && s.tunnels == 0 && p.online && d.Online && time.Since(s.tried) > 15*time.Second {
				s.tried = time.Now()
				go p.connectAdb(d.ID, s)
			}
			warn := func(kind string, end int64, before time.Duration, whole int64) {
				left := end - now
				// A short time would warn at once, so it warns at half of it.
				if end > 0 && left > 0 && left < min(before.Milliseconds(), whole/2) && s.warned[kind] != end {
					s.warned[kind] = end
					p.tell(Event{At: now, Device: d.Name, Kind: kind})
					p.announce()
				}
			}
			warn("soon-time", d.Lease.EndsAt, time.Minute, d.Lease.EndsAt-d.Lease.StartedAt)
			warn("soon-idle", d.Lease.IdleEndsAt, time.Minute, int64(d.Lease.IdleMinutes)*60_000)
		}
		p.mu.Unlock()
	}
}

func (p *Proxy) openSession(id string, held Held) {
	ctx, stop := context.WithCancel(context.Background())
	s := &session{lease: held.ID, stop: stop, ctx: ctx, tried: time.Now(), warned: map[string]int64{}, mine: Mine{Adb: "waiting"}}
	p.sessions[id] = s
	listener, err := p.listen(id)
	if err != nil {
		s.mine = Mine{Adb: "failed", Note: err.Error()}
		return
	}
	s.listener, s.mine.Address = listener, listener.Addr().String()
	go p.accept(ctx, s, p.settings.Server, id, held.Token)
	go p.connectAdb(id, s)
}

// listen uses the port that the device had before, or the next free one.
func (p *Proxy) listen(id string) (net.Listener, error) {
	if port := p.settings.Ports[id]; port > 0 {
		if l, err := net.Listen("tcp", fmt.Sprintf("127.0.0.1:%d", port)); err == nil {
			return l, nil
		}
	}
	used := map[int]bool{}
	for _, port := range p.settings.Ports {
		used[port] = true
	}
	for port := firstPort; port < firstPort+400; port += 2 {
		if used[port] {
			continue
		}
		if l, err := net.Listen("tcp", fmt.Sprintf("127.0.0.1:%d", port)); err == nil {
			p.settings.Ports[id] = port
			p.settings.save(p.path)
			return l, nil
		}
	}
	return nil, errors.New("no free port on this computer")
}
func (p *Proxy) closeSession(id string) {
	s := p.sessions[id]
	if s == nil {
		return
	}
	delete(p.sessions, id)
	s.stop()
	if s.listener != nil {
		s.listener.Close()
		if adb := adbtool.Find(p.settings.Adb); adb != "" {
			go adbtool.Run(adb, "disconnect", s.mine.Address)
		}
	}
}
func (p *Proxy) accept(ctx context.Context, s *session, server, id, token string) {
	for {
		c, err := s.listener.Accept()
		if err != nil {
			return
		}
		go func() {
			defer c.Close()
			ctx, stop := context.WithCancel(ctx)
			defer stop()
			dialing, done := context.WithTimeout(ctx, 15*time.Second)
			ws, _, err := websocket.Dial(dialing, server+"/api/devices/"+id+"/tunnel", &websocket.DialOptions{HTTPHeader: http.Header{wire.TokenHeader: {token}}, CompressionMode: websocket.CompressionDisabled})
			done()
			if err != nil {
				return
			}
			defer ws.CloseNow()
			count := func(change int) { p.mu.Lock(); s.tunnels += change; p.mu.Unlock() }
			count(1)
			defer count(-1)
			ws.SetReadLimit(4 << 20)
			far := websocket.NetConn(ctx, ws, websocket.MessageBinary)
			context.AfterFunc(ctx, func() { c.Close(); ws.CloseNow() })
			go func() { defer stop(); io.Copy(far, c) }()
			io.Copy(c, far)
		}()
	}
}

func (p *Proxy) connectAdb(id string, s *session) {
	p.mu.Lock()
	adb, address := adbtool.Find(p.settings.Adb), s.mine.Address
	p.mu.Unlock()
	state, note := "missing", ""
	if adb != "" {
		text, err := adbtool.Run(adb, "connect", address)
		state, note = "failed", text
		if err != nil && text == "" {
			note = err.Error()
		}
		if strings.HasPrefix(text, "connected") || strings.HasPrefix(text, "already connected") {
			state, note = "waiting", "" // watchAdb says when the device really answers
		}
	}
	p.mu.Lock()
	defer p.mu.Unlock()
	if s.mine.Adb != "connected" {
		s.mine.Adb, s.mine.Note = state, note
	}
	p.announce()
	if p.sessions[id] != s && adb != "" { // released while adb was still connecting
		go adbtool.Run(adb, "disconnect", address)
	}
}

// Reconnect runs adb connect again, for example after the user allowed this computer on the device.
func (p *Proxy) Reconnect(id string) error {
	p.mu.Lock()
	s := p.sessions[id]
	adb := adbtool.Find(p.settings.Adb)
	if s == nil || s.listener == nil {
		p.mu.Unlock()
		return &wire.Problem{Code: "not-yours", Message: "You do not have this device any more."}
	}
	s.mine.Adb, s.mine.Note = "waiting", ""
	p.announce()
	p.mu.Unlock()
	if adb != "" {
		adbtool.Run(adb, "disconnect", s.mine.Address)
	}
	p.connectAdb(id, s)
	return nil
}

// call sends a request to the server. Its own words come back when it refuses.
func (p *Proxy) call(method, path, token string, body, reply any) error {
	p.mu.Lock()
	server := p.settings.Server
	p.mu.Unlock()
	data, _ := json.Marshal(body)
	request, err := http.NewRequest(method, server+path, bytes.NewReader(data))
	if err != nil {
		return err
	}
	request.Header.Set(wire.AppHeader, "proxy")
	request.Header.Set(wire.TokenHeader, token)
	response, err := p.http.Do(request)
	if err != nil {
		return &wire.Problem{Code: "server", Message: "The server does not answer."}
	}
	defer response.Body.Close()
	answer, _ := io.ReadAll(io.LimitReader(response.Body, 1<<20))
	if response.StatusCode >= 300 {
		var problem wire.Problem
		if json.Unmarshal(answer, &problem) != nil || problem.Message == "" {
			problem = wire.Problem{Code: "server", Message: "The server answers with " + response.Status + "."}
		}
		return &problem
	}
	if reply != nil {
		return json.Unmarshal(answer, reply)
	}
	return nil
}

func (p *Proxy) Take(id string, minutes int, idle *int) error {
	p.mu.Lock()
	name := p.settings.Name
	p.mu.Unlock()
	host, _ := os.Hostname()
	var reply wire.TakeReply
	if err := p.call("POST", "/api/devices/"+id+"/lease", "", wire.TakeRequest{User: name, Host: host, Minutes: minutes, IdleMinutes: idle}, &reply); err != nil {
		return err
	}
	p.mu.Lock()
	defer p.mu.Unlock()
	p.settings.Leases[id] = Held{ID: reply.Lease.ID, Token: reply.Token, Since: reply.Lease.StartedAt}
	err := p.settings.save(p.path)
	// Do not wait for the next message of the server, so that the page changes at once.
	for i, d := range p.shot.Devices {
		if d.ID == id {
			p.shot.Devices[i].Lease = &reply.Lease
		}
	}
	p.closeSession(id)
	p.openSession(id, p.settings.Leases[id])
	p.announce()
	return err
}

// Ask puts a question to the user who has the device.
func (p *Proxy) Ask(id string, minutes int, idle *int) error {
	p.mu.Lock()
	name, asker := "", p.settings.Name
	for _, d := range p.shot.Devices {
		if d.ID == id && d.Lease != nil {
			name = d.Lease.User
		}
	}
	since := p.shot.Now
	p.mu.Unlock()
	host, _ := os.Hostname()
	var reply wire.BorrowReply
	if err := p.call("POST", "/api/devices/"+id+"/borrow", "", wire.TakeRequest{User: asker, Host: host, Minutes: minutes, IdleMinutes: idle}, &reply); err != nil {
		return err
	}
	p.mu.Lock()
	defer p.mu.Unlock()
	p.asks[id] = ask{Held{ID: reply.Borrow.ID, Token: reply.Token, Since: since}, name}
	for i, d := range p.shot.Devices {
		if d.ID == id && p.shot.Now <= since {
			p.shot.Devices[i].Borrow = &reply.Borrow
		}
	}
	p.match() // the answer can be there already
	p.announce()
	return nil
}
func (p *Proxy) Withdraw(id string) error {
	p.mu.Lock()
	token := p.asks[id].Token
	p.mu.Unlock()
	return p.call("DELETE", "/api/devices/"+id+"/borrow", token, nil, nil)
}

// Answer tells the one who asks for a device of this computer yes or no.
func (p *Proxy) Answer(id string, r wire.AnswerRequest) error {
	return p.call("POST", "/api/devices/"+id+"/borrow/answer", p.token(id), r, nil)
}
func (p *Proxy) token(id string) string {
	p.mu.Lock()
	defer p.mu.Unlock()
	return p.settings.Leases[id].Token
}
func (p *Proxy) Extend(id string, minutes int) error {
	return p.call("POST", "/api/devices/"+id+"/lease/extend", p.token(id), wire.ExtendRequest{Minutes: minutes}, nil)
}
func (p *Proxy) Touch(id string) error {
	return p.call("POST", "/api/devices/"+id+"/lease/touch", p.token(id), nil, nil)
}
func (p *Proxy) Release(id string) error {
	return p.call("DELETE", "/api/devices/"+id+"/lease", p.token(id), nil, nil)
}

// ReleaseAll is for the end of the app: a device must not wait for the idle time when its user is gone.
func (p *Proxy) ReleaseAll() {
	p.mu.Lock()
	held, asks := maps.Clone(p.settings.Leases), maps.Clone(p.asks)
	p.http.Timeout = 5 * time.Second
	p.mu.Unlock()
	var all sync.WaitGroup
	for id := range held {
		all.Go(func() { p.Release(id) })
	}
	for id := range asks {
		all.Go(func() { p.Withdraw(id) })
	}
	all.Wait()
}

type Change struct {
	Server     *string `json:"server"`
	Name       *string `json:"name"`
	Adb        *string `json:"adb"`
	Language   *string `json:"language"`
	Scrcpy     *string `json:"scrcpy"`
	AutoScreen *bool   `json:"autoScreen"`
}

func (p *Proxy) Change(c Change) error {
	p.mu.Lock()
	defer p.mu.Unlock()
	next := p.settings
	if c.Server != nil {
		server, err := cleanServer(*c.Server)
		if err != nil {
			return err
		}
		if server != next.Server && len(next.Leases) > 0 {
			return &wire.Problem{Code: "held", Message: "Release your devices before you change the server."}
		}
		next.Server = server
	}
	if c.Name != nil {
		next.Name = strings.TrimSpace(*c.Name)
	}
	if c.Adb != nil {
		next.Adb = strings.TrimSpace(*c.Adb)
		if next.Adb != "" && adbtool.Find(next.Adb) == "" {
			return &wire.Problem{Code: "adb", Message: "There is no adb with this name or path."}
		}
	}
	if c.Language != nil {
		next.Language = *c.Language
	}
	if c.Scrcpy != nil {
		next.Scrcpy = strings.TrimSpace(*c.Scrcpy)
		if next.Scrcpy != "" && adbtool.FindTool(next.Scrcpy, "") == "" {
			return &wire.Problem{Code: "scrcpy", Message: "There is no scrcpy with this name or path."}
		}
	}
	if c.AutoScreen != nil {
		next.AutoScreen = *c.AutoScreen
	}
	moved, opens := next.Server != p.settings.Server, next.AutoScreen && !p.settings.AutoScreen
	p.settings = next
	for id, held := range p.sessions {
		if opens && held.mine.Adb == "connected" && held.screen == nil {
			p.openScreen(held, p.nameOf(id))
		}
	}
	if moved {
		clear(p.asks)
		p.shot, p.online = wire.Snapshot{Devices: []wire.Device{}}, false
	}
	if moved || !p.online {
		select {
		case p.redial <- struct{}{}:
		default:
		}
	}
	p.announce()
	return next.save(p.path)
}
