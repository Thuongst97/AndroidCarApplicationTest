// Package lease keeps the devices and decides who has them. All rules are here, behind one lock.
package lease

import (
	"cmp"
	"crypto/rand"
	"crypto/subtle"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io/fs"
	"os"
	"path/filepath"
	"regexp"
	"slices"
	"strings"
	"sync"
	"time"

	"devicehub/internal/adb"
	"devicehub/internal/wire"
)

type entry struct {
	Device wire.Device `json:"device"`
	Token  string      `json:"token,omitempty"`
	// Hidden is a plugged device that somebody removed. Without the note it would come back at once.
	Hidden bool `json:"hidden,omitempty"`

	active time.Time // last activity
	shown  time.Time // the last activity that the proxies know about
	busy   int       // open streams of work, such as a test run
	open   map[int]func()
	next   int

	asked wire.TakeRequest // what the user of Device.Borrow wants
	key   string           // proves that the caller asked, and is the token of the lease later
}

type Store struct {
	mu      sync.Mutex
	path    string
	limits  wire.Limits
	now     func() time.Time
	list    []*entry
	changed chan struct{}
	adb     string
}

var address = regexp.MustCompile(`^[\w.:-]+$`)

func problem(code, format string, args ...any) *wire.Problem {
	return &wire.Problem{Code: code, Message: fmt.Sprintf(format, args...)}
}

// Open reads the data file. Leases go on after a restart of the server, with a fresh idle time.
func Open(path string, limits wire.Limits, now func() time.Time) (*Store, error) {
	s := &Store{path: path, limits: limits, now: now, changed: make(chan struct{})}
	data, err := os.ReadFile(path)
	if errors.Is(err, fs.ErrNotExist) {
		return s, nil
	}
	if err != nil {
		return nil, err
	}
	if err := json.Unmarshal(data, &s.list); err != nil {
		return nil, fmt.Errorf("%s: %w", path, err)
	}
	for _, e := range s.list {
		e.active, e.Device.Online, e.Device.Borrow = now(), false, nil
	}
	return s, nil
}

// save writes a new file and then replaces the old one, so that a crash never leaves half a file.
func (s *Store) save() error {
	data, err := json.MarshalIndent(s.list, "", "  ")
	if err != nil {
		return err
	}
	if err := os.MkdirAll(filepath.Dir(s.path), 0o755); err != nil {
		return err
	}
	if err := os.WriteFile(s.path+".new", data, 0o600); err != nil {
		return err
	}
	return os.Rename(s.path+".new", s.path)
}
func (s *Store) announce() {
	close(s.changed)
	s.changed = make(chan struct{})
}
func (s *Store) find(id string) (*entry, error) {
	for _, e := range s.list {
		if e.Device.ID == id && !e.Hidden {
			return e, nil
		}
	}
	return nil, problem("missing", "This device does not exist.")
}
func (s *Store) held(id, token string) (*entry, error) {
	e, err := s.find(id)
	if err != nil {
		return nil, err
	}
	if e.Device.Lease == nil || subtle.ConstantTimeCompare([]byte(e.Token), []byte(token)) != 1 {
		return nil, problem("not-yours", "You do not have this device any more.")
	}
	return e, nil
}
func newID(bytes int) string {
	b := make([]byte, bytes)
	rand.Read(b)
	return hex.EncodeToString(b)
}

// Snapshot returns a copy of everything, and a channel that closes at the next change.
func (s *Store) Snapshot() (wire.Snapshot, <-chan struct{}) {
	s.mu.Lock()
	defer s.mu.Unlock()
	shot := wire.Snapshot{Now: s.now().UnixMilli(), Limits: s.limits, Adb: s.adb, Devices: []wire.Device{}}
	for _, e := range s.list {
		if e.Hidden {
			continue
		}
		d := e.Device
		if d.Lease != nil {
			l := *d.Lease
			l.IdleEndsAt = 0
			if l.IdleMinutes > 0 && e.busy == 0 {
				l.IdleEndsAt = e.active.Add(time.Duration(l.IdleMinutes) * time.Minute).UnixMilli()
			}
			d.Lease = &l
		}
		shot.Devices = append(shot.Devices, d)
	}
	return shot, s.changed
}

func (s *Store) Add(d wire.Device) (string, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	if err := s.check(&d, nil); err != nil {
		return "", err
	}
	s.list = slices.DeleteFunc(s.list, func(e *entry) bool { return e.Hidden && e.Device.Values["address"] == d.Values["address"] })
	d = wire.Device{ID: "d" + newID(4), Name: d.Name, TypeID: d.TypeID, Site: d.Site, Tags: d.Tags, Values: d.Values, LastSeen: s.now().UnixMilli()}
	if d.Tags == nil {
		d.Tags = []string{}
	}
	s.list = append(s.list, &entry{Device: d})
	s.announce()
	return d.ID, s.save()
}
func (s *Store) check(d *wire.Device, self *entry) error {
	d.Name = strings.TrimSpace(d.Name)
	at, _ := d.Values["address"].(string)
	if d.Name == "" {
		return problem("name", "The device needs a name.")
	}
	if !address.MatchString(at) {
		return problem("address", "The device needs a serial from adb devices, or an address such as 192.168.1.20:5555.")
	}
	for _, e := range s.list {
		if e != self && !e.Hidden && e.Device.Values["address"] == at {
			return problem("double", "%s already has the address %s.", e.Device.Name, at)
		}
	}
	return nil
}

// Update changes what people wrote about a device.
func (s *Store) Update(id string, d wire.Device) error {
	s.mu.Lock()
	defer s.mu.Unlock()
	e, err := s.find(id)
	if err != nil {
		return err
	}
	if err := s.check(&d, e); err != nil {
		return err
	}
	if d.Values["address"] != e.Device.Values["address"] {
		if l := e.Device.Lease; l != nil {
			return problem("taken", "%s uses %s now.", l.User, e.Device.Name)
		}
		e.Device.Online = false
	}
	if d.Tags == nil {
		d.Tags = []string{}
	}
	e.Device.Name, e.Device.TypeID, e.Device.Site, e.Device.Tags, e.Device.Values = d.Name, d.TypeID, d.Site, d.Tags, d.Values
	s.announce()
	return s.save()
}

// SetAdb notes why the adb of this machine does not work. Empty means that it does.
func (s *Store) SetAdb(problem string) {
	s.mu.Lock()
	defer s.mu.Unlock()
	if s.adb != problem {
		s.adb = problem
		s.announce()
	}
}
func plugName(f adb.Found) string {
	return cmp.Or(f.Model, "Device") + " " + f.Serial[max(0, len(f.Serial)-4):]
}

// Plugged takes over what the adb of this machine sees. With add, new devices come into the list by themselves.
func (s *Store) Plugged(found []adb.Found, add bool) error {
	s.mu.Lock()
	defer s.mu.Unlock()
	at := map[string]adb.Found{}
	for _, f := range found {
		at[f.Address] = f
	}
	some, grown := false, false
	for _, e := range s.list {
		where, _ := e.Device.Values["address"].(string)
		f, here := at[where]
		delete(at, where)
		if adb.IsNetwork(where) || e.Hidden {
			continue
		}
		d := e.Device
		d.Online, d.State = f.State == "device", ""
		if here && !d.Online {
			d.State = f.State
		}
		if f.Model != "" {
			if d.Model == "" && d.Name == plugName(adb.Found{Serial: f.Serial}) { // nobody gave it a name yet
				d.Name, grown = plugName(f), true
			}
			d.Model, d.Android, d.Build, d.Serial = f.Model, f.Android, f.Build, f.Serial
		}
		if d.Online {
			d.LastSeen = s.now().UnixMilli()
		}
		if d.Online != e.Device.Online || d.State != e.Device.State || d.Model != e.Device.Model || d.Build != e.Device.Build {
			some = true
		}
		e.Device = d
	}
	for _, f := range found {
		// One that is starting says who it is in a moment. One that is not allowed shows, so that somebody can fix it.
		waits := f.State == "unauthorized" || f.State == "no-permissions"
		if _, unknown := at[f.Address]; !unknown || !add || adb.IsNetwork(f.Address) || f.Model == "" && !waits {
			continue
		}
		s.list = append(s.list, &entry{Device: wire.Device{ID: "d" + newID(4), Name: plugName(f), TypeID: "android", Tags: []string{}, Values: map[string]any{"address": f.Address},
			Online: f.State == "device", State: map[bool]string{true: f.State}[waits], LastSeen: s.now().UnixMilli(), Model: f.Model, Android: f.Android, Build: f.Build, Serial: f.Serial}})
		some, grown = true, true
	}
	if some {
		s.announce()
	}
	if grown {
		return s.save()
	}
	return nil
}
func (s *Store) Remove(id string) error {
	s.mu.Lock()
	defer s.mu.Unlock()
	e, err := s.find(id)
	if err != nil {
		return err
	}
	if l := e.Device.Lease; l != nil {
		return problem("taken", "%s uses %s now.", l.User, e.Device.Name)
	}
	if at, _ := e.Device.Values["address"].(string); adb.IsNetwork(at) {
		s.list = slices.DeleteFunc(s.list, func(other *entry) bool { return other == e })
	} else {
		e.Hidden = true
	}
	s.announce()
	return s.save()
}

// Take gives the device to one user. The lock makes sure that of two users at the same moment only one gets it.
func (s *Store) Take(id string, r wire.TakeRequest) (wire.TakeReply, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	e, err := s.find(id)
	if err != nil {
		return wire.TakeReply{}, err
	}
	if l := e.Device.Lease; l != nil {
		return wire.TakeReply{}, problem("taken", "%s uses %s now.", l.User, e.Device.Name)
	}
	if err := s.checkTake(e, &r); err != nil {
		return wire.TakeReply{}, err
	}
	e.Device.Ended = nil
	s.give(e, r, newID(6), newID(24))
	if err := s.save(); err != nil {
		e.Device.Lease, e.Token = nil, ""
		return wire.TakeReply{}, err
	}
	return wire.TakeReply{Lease: *e.Device.Lease, Token: e.Token}, nil
}
func (s *Store) checkTake(e *entry, r *wire.TakeRequest) error {
	r.User = strings.TrimSpace(r.User)
	if r.User == "" || len(r.User) > 80 || len(r.Host) > 80 {
		return problem("user", "Enter your name first.")
	}
	if !e.Device.Online {
		return problem("offline", "%s is offline.", e.Device.Name)
	}
	if err := s.checkMinutes(r.Minutes); err != nil {
		return err
	}
	if r.IdleMinutes == nil {
		r.IdleMinutes = &s.limits.IdleMinutes
	}
	if limit, idle := s.limits.MaxIdleMinutes, *r.IdleMinutes; idle < 0 || limit > 0 && (idle == 0 || idle > limit) {
		return problem("idle", "The idle time must be from 1 to %d minutes.", limit)
	}
	return nil
}
func (s *Store) give(e *entry, r wire.TakeRequest, id, token string) {
	now := s.now()
	e.Device.Lease = &wire.Lease{ID: id, User: r.User, Host: r.Host, StartedAt: now.UnixMilli(), EndsAt: now.Add(time.Duration(r.Minutes) * time.Minute).UnixMilli(), IdleMinutes: *r.IdleMinutes}
	e.Device.Borrow, e.Device.Answer, e.key = nil, nil, ""
	e.Token, e.active, e.busy, e.open = token, now, 0, nil
	s.announce()
}

// answerTime is how long the user of a device can think about a question.
const answerTime = 2 * time.Minute

// Ask puts a question to the user who has the device. Only one person at a time can ask.
func (s *Store) Ask(id string, r wire.TakeRequest) (wire.BorrowReply, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	e, err := s.find(id)
	if err != nil {
		return wire.BorrowReply{}, err
	}
	if e.Device.Lease == nil {
		return wire.BorrowReply{}, problem("free", "%s is free now. You can take it.", e.Device.Name)
	}
	if b := e.Device.Borrow; b != nil {
		return wire.BorrowReply{}, problem("asked", "%s has already asked for %s.", b.User, e.Device.Name)
	}
	if err := s.checkTake(e, &r); err != nil {
		return wire.BorrowReply{}, err
	}
	b := wire.Borrow{ID: newID(6), User: r.User, Host: r.Host, Minutes: r.Minutes, EndsAt: s.now().Add(answerTime).UnixMilli()}
	e.Device.Borrow, e.Device.Answer, e.asked, e.key = &b, nil, r, newID(24)
	s.announce()
	return wire.BorrowReply{Borrow: b, Token: e.key}, nil
}

// Answer is for the user who has the device. Yes gives the device to the other one at once.
func (s *Store) Answer(id, token string, r wire.AnswerRequest) error {
	s.mu.Lock()
	defer s.mu.Unlock()
	e, err := s.held(id, token)
	if err != nil {
		return err
	}
	if b := e.Device.Borrow; b == nil || b.ID != r.ID {
		return problem("no-question", "Nobody is asking for this device any more.")
	}
	if !r.Yes {
		s.noBorrow(e, "refused")
		return nil
	}
	s.end(e, "lent")
	return s.save()
}

// Withdraw takes a question back.
func (s *Store) Withdraw(id, key string) error {
	s.mu.Lock()
	defer s.mu.Unlock()
	e, err := s.find(id)
	if err != nil {
		return err
	}
	if e.Device.Borrow == nil || subtle.ConstantTimeCompare([]byte(e.key), []byte(key)) != 1 {
		return problem("no-question", "Nobody is asking for this device any more.")
	}
	s.noBorrow(e, "withdrawn")
	return nil
}
func (s *Store) noBorrow(e *entry, reason string) {
	e.Device.Answer = &wire.Answer{BorrowID: e.Device.Borrow.ID, Reason: reason}
	e.Device.Borrow, e.key = nil, ""
	s.announce()
}
func (s *Store) checkMinutes(minutes int) error {
	if minutes < 1 || minutes > s.limits.MaxMinutes {
		return problem("minutes", "The time must be from 1 to %d minutes.", s.limits.MaxMinutes)
	}
	return nil
}

// Extend adds time. What is left can never be more than the longest time that is allowed.
func (s *Store) Extend(id, token string, minutes int) error {
	s.mu.Lock()
	defer s.mu.Unlock()
	e, err := s.held(id, token)
	if err != nil {
		return err
	}
	if err := s.checkMinutes(minutes); err != nil {
		return err
	}
	longest := s.now().Add(time.Duration(s.limits.MaxMinutes) * time.Minute).UnixMilli()
	e.Device.Lease.EndsAt = min(longest, e.Device.Lease.EndsAt+int64(minutes)*60_000)
	e.active = s.now()
	s.announce()
	return s.save()
}

// Touch is the "I still use it" button.
func (s *Store) Touch(id, token string) error {
	s.mu.Lock()
	defer s.mu.Unlock()
	e, err := s.held(id, token)
	if err != nil {
		return err
	}
	e.active = s.now()
	s.announce()
	return nil
}
func (s *Store) Release(id, token string) error {
	s.mu.Lock()
	defer s.mu.Unlock()
	e, err := s.held(id, token)
	if err != nil {
		return err
	}
	s.end(e, "released")
	return s.save()
}
func (s *Store) end(e *entry, reason string) {
	for _, stop := range e.open {
		stop()
	}
	e.Device.Ended = &wire.Ended{LeaseID: e.Device.Lease.ID, Reason: reason, At: s.now().UnixMilli()}
	e.Device.Lease, e.Token, e.busy, e.open = nil, "", 0, nil
	if b := e.Device.Borrow; b != nil { // whoever waits for the device is the next
		s.give(e, e.asked, b.ID, e.key)
	}
	s.announce()
}

// Sweep ends the leases whose time is over or that were idle for too long.
func (s *Store) Sweep() error {
	s.mu.Lock()
	defer s.mu.Unlock()
	now, some := s.now(), false
	for _, e := range s.list {
		if b := e.Device.Borrow; b != nil && now.UnixMilli() >= b.EndsAt {
			s.noBorrow(e, "silent")
		}
		l := e.Device.Lease
		switch {
		case l == nil:
			continue
		case now.UnixMilli() >= l.EndsAt:
			s.end(e, "time")
		case l.IdleMinutes > 0 && e.busy == 0 && now.Sub(e.active) >= time.Duration(l.IdleMinutes)*time.Minute:
			s.end(e, "idle")
		default:
			continue
		}
		some = true
	}
	if some {
		return s.save()
	}
	return nil
}

// Addresses lists where each network device is, for the check if it is online.
func (s *Store) Addresses() map[string]string {
	s.mu.Lock()
	defer s.mu.Unlock()
	all := map[string]string{}
	for _, e := range s.list {
		at, _ := e.Device.Values["address"].(string)
		if len(e.open) == 0 && adb.IsNetwork(at) { // an open tunnel already shows that it is online
			all[e.Device.ID] = at
		}
	}
	return all
}
func (s *Store) SetOnline(id string, online bool) {
	s.mu.Lock()
	defer s.mu.Unlock()
	e, err := s.find(id)
	if err != nil {
		return
	}
	if online {
		e.Device.LastSeen = s.now().UnixMilli()
	}
	if e.Device.Online != online {
		e.Device.Online = online
		s.announce()
	}
}

// Tunnel is one open connection of the user who has the device.
type Tunnel struct {
	Address string
	s       *Store
	e       *entry
	lease   string
	number  int
	busy    int
}

// Connect checks the lease and remembers how to cut the connection when the lease ends.
func (s *Store) Connect(id, token string, stop func()) (*Tunnel, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	e, err := s.held(id, token)
	if err != nil {
		return nil, err
	}
	if e.open == nil {
		e.open = map[int]func(){}
	}
	e.next++
	e.open[e.next] = stop
	at, _ := e.Device.Values["address"].(string)
	return &Tunnel{Address: at, s: s, e: e, lease: e.Device.Lease.ID, number: e.next}, nil
}
func (t *Tunnel) current() bool { return t.e.Device.Lease != nil && t.e.Device.Lease.ID == t.lease }

// Active is called for each use of the device, often many times in a second.
func (t *Tunnel) Active() {
	t.s.mu.Lock()
	defer t.s.mu.Unlock()
	if !t.current() {
		return
	}
	t.e.active = t.s.now()
	if t.e.active.Sub(t.e.shown) >= 5*time.Second {
		t.e.shown = t.e.active
		t.s.announce()
	}
}

// Busy counts streams that are work as long as they are open, also when they are silent.
func (t *Tunnel) Busy(change int) {
	t.s.mu.Lock()
	defer t.s.mu.Unlock()
	if !t.current() {
		return
	}
	t.busy += change
	t.e.busy += change
	t.e.active = t.s.now()
	t.s.announce()
}
func (t *Tunnel) Model(model string) {
	t.s.mu.Lock()
	defer t.s.mu.Unlock()
	if model != "" && t.e.Device.Model != model {
		t.e.Device.Model = model
		t.s.announce()
	}
}
func (t *Tunnel) Close() {
	t.Busy(-t.busy)
	t.s.mu.Lock()
	defer t.s.mu.Unlock()
	if t.current() {
		delete(t.e.open, t.number)
	}
}
