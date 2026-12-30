package main

import (
	"cmp"
	"context"
	_ "embed"
	"fmt"
	"log"
	"runtime"
	"slices"
	"time"

	"fyne.io/systray"
	"github.com/gen2brain/beeep"

	"devicehub/internal/proxy"
	"devicehub/internal/wire"
)

//go:embed icon.ico
var iconICO []byte

//go:embed icon.png
var iconPNG []byte

// rows is how many devices the menu can show. The page shows all of them.
const rows = 40

var takeMinutes = []int{30, 60, 120, 240}

var text = map[string]map[string]string{
	"en": {
		"open": "Open Device Hub", "quit": "Release my devices and quit", "offline": "No connection to the server", "setup": "Open Device Hub to set the server and your name",
		"count": "%d of %d devices are free", "mine": "● %s: yours, %s left", "free": "○ %s: free", "busy": "%s: %s, %s left", "off": "%s: offline", "more": "%d more on the page",
		"screen": "Open the screen (scrcpy)", "auto": "Keep the screen open", "lost": "The connection is gone. The proxy keeps trying.", "back": "Connected again.",
		"take": "Use for %s", "extend": "Add 30 minutes", "touch": "I am still using it", "release": "Release now", "hours": "%d h %02d min", "hour": "%d h", "minutes": "%d min",
		"time": "Released, because the time you chose is over.", "idle": "Released, because nothing happened on it.",
		"soon-time": "Less than 1 minute left. Add time if you still need it.", "soon-idle": "Released in less than 1 minute, because nothing happens on it.", "keep": "Keep using it",
		"ask": "%s needs this device now and wants to borrow it.", "answer": "Reply", "granted": "%s handed this device over to you.", "refused": "%s declined your request.", "silent": "%s did not reply.",
	},
	"vi": {
		"open": "Mở Device Hub", "quit": "Trả device và thoát", "offline": "Chưa kết nối được server", "setup": "Mở Device Hub để nhập server và tên của bạn",
		"count": "Rảnh %d trên %d device", "mine": "● %s: của bạn, còn %s", "free": "○ %s: đang rảnh", "busy": "%s: %s, còn %s", "off": "%s: mất kết nối", "more": "Còn %d device nữa, xem trên trang",
		"screen": "Mở màn hình (scrcpy)", "auto": "Luôn mở màn hình", "lost": "Mất kết nối. Proxy đang tự kết nối lại.", "back": "Đã kết nối lại.",
		"take": "Dùng %s", "extend": "Thêm 30 phút", "touch": "Tôi vẫn đang dùng", "release": "Trả ngay", "hours": "%d giờ %02d phút", "hour": "%d giờ", "minutes": "%d phút",
		"time": "Đã trả vì hết thời gian bạn chọn.", "idle": "Đã trả vì không có hoạt động.",
		"soon-time": "Còn chưa đến 1 phút. Gia hạn nếu vẫn cần dùng.", "soon-idle": "Tự trả sau chưa đến 1 phút vì không có hoạt động.", "keep": "Dùng tiếp",
		"ask": "%s đang cần gấp và muốn mượn device này.", "answer": "Trả lời", "granted": "%s đã chuyển device này cho bạn.", "refused": "%s không đồng ý cho mượn.", "silent": "%s chưa trả lời.",
	},
}

func words(language string) map[string]string {
	if w, ok := text[language]; ok {
		return w
	}
	return text["en"]
}

// left rounds up, so that "1 min" does not turn into "0 min" while the device is still held.
func left(w map[string]string, milliseconds int64) string {
	minutes := max(0, (milliseconds+59_999)/60_000)
	switch {
	case minutes < 60:
		return fmt.Sprintf(w["minutes"], minutes)
	case minutes%60 == 0:
		return fmt.Sprintf(w["hour"], minutes/60)
	}
	return fmt.Sprintf(w["hours"], minutes/60, minutes%60)
}

// item changes the menu only when something is different: each change closes an open menu on some desktops.
type item struct {
	*systray.MenuItem
	title         string
	shown, active bool
}

func newItem(m *systray.MenuItem) *item { m.Hide(); return &item{MenuItem: m, active: true} }
func (i *item) set(title string, active bool) {
	if i.title != title {
		i.title = title
		i.SetTitle(title)
	}
	if i.active != active {
		i.active = active
		if active {
			i.Enable()
		} else {
			i.Disable()
		}
	}
	if !i.shown {
		i.shown = true
		i.Show()
	}
}
func (i *item) hide() {
	if i.shown {
		i.shown = false
		i.Hide()
	}
}

type row struct {
	*item
	take                           []*item
	screen, extend, touch, release *item
	device                         string // changed and read on the loop only
}
type click struct {
	row    int
	action func(id string) error
}

// showTray returns when the user quits, or when ctx ends.
func showTray(ctx context.Context, app *proxy.Proxy, page string) {
	ready := func() {
		if runtime.GOOS == "windows" {
			systray.SetIcon(iconICO)
		} else {
			systray.SetIcon(iconPNG)
		}
		systray.SetOnTapped(func() { open(page) })
		status := newItem(systray.AddMenuItem("Device Hub", ""))
		systray.AddSeparator()
		clicks := make(chan click)
		listen := func(at int, i *item, action func(string) error) {
			go func() {
				for range i.ClickedCh {
					clicks <- click{at, action}
				}
			}()
		}
		var menu []*row
		for at := range rows {
			// Hidden only when its own menu is ready: Windows cannot give a menu to an item that is not there.
			r := &row{item: &item{MenuItem: systray.AddMenuItem("-", ""), shown: true, active: true}}
			sub := func(action func(string) error) *item {
				i := newItem(r.AddSubMenuItem("-", ""))
				listen(at, i, action)
				return i
			}
			for _, minutes := range takeMinutes {
				r.take = append(r.take, sub(func(id string) error { return app.Take(id, minutes, nil) }))
			}
			r.screen = sub(app.Screen)
			r.extend = sub(func(id string) error { return app.Extend(id, 30) })
			r.touch = sub(app.Touch)
			r.release = sub(app.Release)
			r.hide()
			menu = append(menu, r)
		}
		more := newItem(systray.AddMenuItem("-", ""))
		systray.AddSeparator()
		auto := &item{MenuItem: systray.AddMenuItemCheckbox("-", "", false), shown: true, active: true}
		opener := newItem(systray.AddMenuItem("-", ""))
		quit := newItem(systray.AddMenuItem("-", ""))
		go func() {
			for {
				state, changed := app.State()
				auto.set(words(state.Proxy.Language)["auto"], true)
				if auto.Checked() != state.Proxy.AutoScreen {
					if state.Proxy.AutoScreen {
						auto.Check()
					} else {
						auto.Uncheck()
					}
				}
				draw(state, status, menu, more, opener, quit)
				select {
				case <-ctx.Done():
					systray.Quit()
					return
				case <-changed:
				case <-time.After(5 * time.Second):
				case <-opener.ClickedCh:
					open(page)
				case <-auto.ClickedCh:
					on := !state.Proxy.AutoScreen
					app.Change(proxy.Change{AutoScreen: &on})
				case <-more.ClickedCh:
					open(page)
				case <-quit.ClickedCh:
					systray.Quit()
					return
				case c := <-clicks:
					id := menu[c.row].device
					go func() {
						if err := c.action(id); err != nil {
							log.Print(err)
							beeep.Notify("Device Hub", err.Error(), iconPNG)
						}
					}()
				}
			}
		}()
	}
	systray.Run(ready, func() {})
}

func draw(state proxy.State, status *item, menu []*row, more, opener, quit *item) {
	w := words(state.Proxy.Language)
	usable := state.Proxy.Connected && state.Proxy.Name != ""
	rank := func(d wire.Device) int {
		_, mine := state.Proxy.Mine[d.ID]
		switch {
		case mine:
			return 0
		case !d.Online:
			return 3
		case d.Lease == nil:
			return 1
		}
		return 2
	}
	devices := slices.Clone(state.Devices)
	slices.SortStableFunc(devices, func(a, b wire.Device) int {
		return cmp.Or(rank(a)-rank(b), cmp.Compare(a.Name, b.Name))
	})
	free := 0
	for _, d := range devices {
		if rank(d) == 1 {
			free++
		}
	}
	title := fmt.Sprintf(w["count"], free, len(devices))
	if state.Proxy.Server == "" || state.Proxy.Name == "" {
		title = w["setup"]
	} else if !state.Proxy.Connected {
		title = w["offline"]
	}
	status.set(title, false)
	systray.SetTooltip("Device Hub: " + title)
	for i, r := range menu {
		if i >= len(devices) {
			r.device = ""
			r.hide()
			continue
		}
		d := devices[i]
		r.device = d.ID
		kind := rank(d)
		switch kind {
		case 0:
			remaining := ""
			if d.Lease != nil {
				remaining = left(w, d.Lease.EndsAt-state.Now)
			}
			r.set(fmt.Sprintf(w["mine"], d.Name, remaining), true)
		case 1:
			r.set(fmt.Sprintf(w["free"], d.Name), usable)
		case 2:
			r.set(fmt.Sprintf(w["busy"], d.Name, d.Lease.User, left(w, d.Lease.EndsAt-state.Now)), false)
		default:
			r.set(fmt.Sprintf(w["off"], d.Name), false)
		}
		for n, take := range r.take {
			if minutes := takeMinutes[n]; kind == 1 && minutes <= state.Limits.MaxMinutes {
				take.set(fmt.Sprintf(w["take"], left(w, int64(minutes)*60_000)), true)
			} else {
				take.hide()
			}
		}
		for i, key := range map[*item]string{r.screen: "screen", r.extend: "extend", r.touch: "touch", r.release: "release"} {
			if kind == 0 {
				i.set(w[key], state.Proxy.Connected)
			} else {
				i.hide()
			}
		}
	}
	if hidden := len(devices) - len(menu); hidden > 0 {
		more.set(fmt.Sprintf(w["more"], hidden), true)
	} else {
		more.hide()
	}
	opener.set(w["open"], true)
	quit.set(w["quit"], true)
}
