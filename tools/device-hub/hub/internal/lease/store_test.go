package lease

import (
	"path/filepath"
	"sync"
	"sync/atomic"
	"testing"
	"time"

	"devicehub/internal/adb"
	"devicehub/internal/wire"
)

type clock struct{ at atomic.Int64 }

func (c *clock) now() time.Time       { return time.UnixMilli(c.at.Load()) }
func (c *clock) pass(d time.Duration) { c.at.Add(d.Milliseconds()) }

func setup(t *testing.T) (*Store, *clock, string, string) {
	t.Helper()
	c := &clock{}
	c.at.Store(1_800_000_000_000)
	path := filepath.Join(t.TempDir(), "devices.json")
	s, err := Open(path, wire.Limits{DefaultMinutes: 60, MaxMinutes: 480, IdleMinutes: 5, MaxIdleMinutes: 60}, c.now)
	if err != nil {
		t.Fatal(err)
	}
	id, err := s.Add(wire.Device{Name: "Device 1", Values: map[string]any{"address": "10.0.0.1:5555"}})
	if err != nil {
		t.Fatal(err)
	}
	s.SetOnline(id, true)
	return s, c, id, path
}
func device(s *Store) wire.Device { shot, _ := s.Snapshot(); return shot.Devices[0] }
func code(err error) string {
	if p, ok := err.(*wire.Problem); ok {
		return p.Code
	}
	return ""
}
func take(t *testing.T, s *Store, id string, minutes int) wire.TakeReply {
	t.Helper()
	r, err := s.Take(id, wire.TakeRequest{User: "A", Host: "pc-a", Minutes: minutes})
	if err != nil {
		t.Fatal(err)
	}
	return r
}

func TestOnlyOneUserGetsTheDevice(t *testing.T) {
	s, _, id, _ := setup(t)
	var won, taken atomic.Int32
	var all sync.WaitGroup
	for range 50 {
		all.Go(func() {
			_, err := s.Take(id, wire.TakeRequest{User: "someone", Minutes: 60})
			if err == nil {
				won.Add(1)
			} else if code(err) == "taken" {
				taken.Add(1)
			}
		})
	}
	all.Wait()
	if won.Load() != 1 || taken.Load() != 49 {
		t.Fatalf("won %d, refused %d", won.Load(), taken.Load())
	}
}

func TestEndsWithTheChosenTime(t *testing.T) {
	s, c, id, _ := setup(t)
	r := take(t, s, id, 60)
	for range 59 {
		c.pass(time.Minute)
		s.Touch(id, r.Token)
		s.Sweep()
	}
	if device(s).Lease == nil {
		t.Fatal("released before the hour was over")
	}
	c.pass(time.Minute)
	s.Sweep()
	if d := device(s); d.Lease != nil || d.Ended.Reason != "time" {
		t.Fatalf("%+v", d)
	}
}

func TestIdle(t *testing.T) {
	s, c, id, _ := setup(t)
	r := take(t, s, id, 60)
	cut := false
	tunnel, err := s.Connect(id, r.Token, func() { cut = true })
	if err != nil {
		t.Fatal(err)
	}
	c.pass(4*time.Minute + 59*time.Second)
	tunnel.Active()
	c.pass(4*time.Minute + 59*time.Second)
	s.Sweep()
	if device(s).Lease == nil {
		t.Fatal("activity did not count")
	}
	tunnel.Busy(1)
	c.pass(40 * time.Minute)
	s.Sweep()
	if d := device(s); d.Lease == nil || d.Lease.IdleEndsAt != 0 {
		t.Fatal("a silent test run must keep the device")
	}
	tunnel.Busy(-1)
	c.pass(5 * time.Minute)
	s.Sweep()
	if d := device(s); d.Lease != nil || d.Ended.Reason != "idle" || !cut {
		t.Fatalf("%+v, tunnel cut: %v", d, cut)
	}
	// The end of an old tunnel must not touch the lease of the next user.
	next := take(t, s, id, 60)
	tunnel.Busy(1)
	tunnel.Close()
	c.pass(5 * time.Minute)
	s.Sweep()
	if d := device(s); d.Lease != nil || d.Ended.LeaseID != next.Lease.ID {
		t.Fatal("the old tunnel kept the new lease busy")
	}
}

func TestIdleOfOneLease(t *testing.T) {
	s, c, id, _ := setup(t)
	for _, bad := range []int{0, 61, -1} {
		if _, err := s.Take(id, wire.TakeRequest{User: "A", Minutes: 60, IdleMinutes: &bad}); code(err) != "idle" {
			t.Fatalf("%d minutes: %v", bad, err)
		}
	}
	twenty := 20
	if _, err := s.Take(id, wire.TakeRequest{User: "A", Minutes: 60, IdleMinutes: &twenty}); err != nil {
		t.Fatal(err)
	}
	c.pass(19 * time.Minute)
	s.Sweep()
	if device(s).Lease == nil {
		t.Fatal("too early")
	}
	c.pass(time.Minute)
	s.Sweep()
	if device(s).Lease != nil {
		t.Fatal("too late")
	}
}

func TestOnlyTheUserOfTheLeaseChangesIt(t *testing.T) {
	s, _, id, _ := setup(t)
	r := take(t, s, id, 60)
	_, connect := s.Connect(id, "wrong", func() {})
	for name, err := range map[string]error{"extend": s.Extend(id, "", 30), "touch": s.Touch(id, "wrong"), "release": s.Release(id, "wrong"), "connect": connect} {
		if code(err) != "not-yours" {
			t.Errorf("%s: %v", name, err)
		}
	}
	if code(s.Remove(id)) != "taken" {
		t.Error("a device in use was removed")
	}
	if err := s.Release(id, r.Token); err != nil || device(s).Lease != nil {
		t.Fatal(err)
	}
	if code(s.Release(id, r.Token)) != "not-yours" || code(s.Release(id, "")) != "not-yours" {
		t.Error("an old token still works")
	}
}

func TestExtendAddsTime(t *testing.T) {
	s, _, id, _ := setup(t)
	r := take(t, s, id, 60)
	s.Extend(id, r.Token, 30)
	if got := device(s).Lease.EndsAt - r.Lease.StartedAt; got != 90*60_000 {
		t.Fatalf("%d minutes", got/60_000)
	}
	s.Extend(id, r.Token, 480)
	if got := device(s).Lease.EndsAt - r.Lease.StartedAt; got != 480*60_000 {
		t.Fatalf("%d minutes, more than allowed", got/60_000)
	}
}

func TestRestartKeepsTheLease(t *testing.T) {
	s, c, id, path := setup(t)
	r := take(t, s, id, 60)
	c.pass(10 * time.Minute) // the server was off
	again, err := Open(path, s.limits, c.now)
	if err != nil {
		t.Fatal(err)
	}
	again.Sweep()
	if d := device(again); d.Lease == nil || d.Lease.EndsAt != r.Lease.EndsAt {
		t.Fatal("lost")
	}
	if err := again.Touch(id, r.Token); err != nil {
		t.Fatal(err)
	}
}

func TestPluggedDevices(t *testing.T) {
	s, c, _, path := setup(t)
	see := func(all ...adb.Found) {
		if err := s.Plugged(all, true); err != nil {
			t.Fatal(err)
		}
	}
	names := func() (all []string) {
		shot, _ := s.Snapshot()
		for _, d := range shot.Devices[1:] {
			all = append(all, d.Name)
		}
		return
	}
	last := func() wire.Device { shot, _ := s.Snapshot(); return shot.Devices[len(shot.Devices)-1] }
	see(adb.Found{Address: "SER1234", Serial: "SER1234", State: "unauthorized"}, adb.Found{Address: "10.0.0.9:5555", Serial: "10.0.0.9:5555", State: "device", Model: "X"})
	if d := last(); len(names()) != 1 || d.Name != "Device 1234" || d.Online || d.State != "unauthorized" {
		t.Fatalf("%v %+v", names(), last())
	}
	ready := adb.Found{Address: "SER1234", Serial: "SER1234", State: "device", Model: "Pi 4", Android: "16"}
	see(ready)
	if d := last(); d.Name != "Pi 4 1234" || !d.Online || d.State != "" {
		t.Fatalf("%+v", d)
	}
	d := last()
	d.Name = "Bench"
	if err := s.Update(d.ID, d); err != nil {
		t.Fatal(err)
	}
	take(t, s, d.ID, 60)
	moved := d
	moved.Values = map[string]any{"address": "OTHER"}
	if code(s.Update(d.ID, moved)) != "taken" {
		t.Fatal("moved to another device while in use")
	}
	see()
	if d := last(); d.Name != "Bench" || d.Online || d.Lease == nil {
		t.Fatalf("a restart of the device must not end the lease: %+v", d)
	}
	c.pass(time.Hour)
	s.Sweep()
	if err := s.Remove(d.ID); err != nil {
		t.Fatal(err)
	}
	see(ready)
	s, _ = Open(path, s.limits, c.now)
	see(ready)
	if len(names()) != 0 {
		t.Fatal("a removed device came back: ", names())
	}
	if _, err := s.Add(wire.Device{Name: "Again", Values: map[string]any{"address": "SER1234"}}); err != nil || len(names()) != 1 {
		t.Fatal(err, names())
	}
}

func TestBorrow(t *testing.T) {
	s, c, id, path := setup(t)
	want := wire.TakeRequest{User: "B", Host: "pc-b", Minutes: 30}
	if _, err := s.Ask(id, want); code(err) != "free" {
		t.Fatal(err)
	}
	a := take(t, s, id, 60)
	ask := func() wire.BorrowReply {
		t.Helper()
		r, err := s.Ask(id, want)
		if err != nil {
			t.Fatal(err)
		}
		return r
	}
	b := ask()
	if _, err := s.Ask(id, wire.TakeRequest{User: "C", Minutes: 30}); code(err) != "asked" {
		t.Fatal(err)
	}
	// Only the user who has the device can answer, and only the one who asked can take the question back.
	if err := s.Answer(id, b.Token, wire.AnswerRequest{ID: b.Borrow.ID, Yes: true}); code(err) != "not-yours" {
		t.Fatal(err)
	}
	if err := s.Withdraw(id, a.Token); code(err) != "no-question" {
		t.Fatal(err)
	}
	if err := s.Answer(id, a.Token, wire.AnswerRequest{ID: b.Borrow.ID}); err != nil || device(s).Lease.User != "A" || device(s).Answer.Reason != "refused" {
		t.Fatal(err, device(s))
	}
	b = ask()
	c.pass(answerTime)
	s.Touch(id, a.Token)
	s.Sweep()
	if d := device(s); d.Lease.User != "A" || d.Borrow != nil || d.Answer.Reason != "silent" {
		t.Fatalf("no answer: %+v", d)
	}
	old := b
	b = ask()
	if err := s.Answer(id, a.Token, wire.AnswerRequest{ID: old.Borrow.ID, Yes: true}); code(err) != "no-question" {
		t.Fatal("an answer to an old question: ", err)
	}
	cut := false
	if _, err := s.Connect(id, a.Token, func() { cut = true }); err != nil {
		t.Fatal(err)
	}
	if err := s.Answer(id, a.Token, wire.AnswerRequest{ID: b.Borrow.ID, Yes: true}); err != nil {
		t.Fatal(err)
	}
	d := device(s)
	if d.Lease.ID != b.Borrow.ID || d.Lease.User != "B" || d.Lease.EndsAt-d.Lease.StartedAt != 30*60_000 || d.Borrow != nil || d.Ended.LeaseID != a.Lease.ID || d.Ended.Reason != "lent" || !cut {
		t.Fatalf("%+v, cut %v", d, cut)
	}
	if code(s.Touch(id, a.Token)) != "not-yours" || s.Touch(id, b.Token) != nil {
		t.Fatal("the wrong one has it")
	}
	// When the device is released while somebody waits, that person gets it.
	want.User = "C"
	next := ask()
	if err := s.Release(id, b.Token); err != nil || device(s).Lease == nil || device(s).Lease.ID != next.Borrow.ID {
		t.Fatal(err, device(s))
	}
	if err := s.Touch(id, next.Token); err != nil {
		t.Fatal(err)
	}
	// A question does not survive a restart of the server, because its key is not in the file.
	ask()
	s.Release("x", "")
	s.Extend(id, next.Token, 1)
	again, err := Open(path, s.limits, c.now)
	if err != nil || device(again).Borrow != nil || device(again).Lease.User != "C" {
		t.Fatal(err, device(again))
	}
}
