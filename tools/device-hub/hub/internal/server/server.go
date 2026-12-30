// Package server is the HTTP side of the hub: the API, the tunnels to the devices, the web page and the downloads.
package server

import (
	"archive/zip"
	"cmp"
	"context"
	"encoding/json"
	"errors"
	"io"
	"io/fs"
	"log"
	"net"
	"net/http"
	"os"
	"path/filepath"
	"slices"
	"strconv"
	"strings"
	"sync"
	"time"

	"github.com/coder/websocket"

	"devicehub/internal/adb"
	"devicehub/internal/lease"
	"devicehub/internal/wire"
)

// Config is the file server.json.
type Config struct {
	Listen string    `json:"listen"`
	Data   string    `json:"data"`
	Lease  Lease     `json:"lease"`
	Rules  adb.Rules `json:"activity"`
	Adb    Adb       `json:"adb"`
	// The web page and the proxies are inside the program. Web is a folder whose config/*.json replace the ones inside,
	// Downloads one that can hold scrcpy-windows and scrcpy-linux.
	Web       string `json:"web"`
	Downloads string `json:"downloads"`
	// Tabs of the web page. Only "devices" and "kit" have a backend now.
	Tabs []string `json:"tabs"`
	// Links are buttons in the top row, also in the proxy, for other pages on this machine.
	Links []wire.Link `json:"links"`
}
type Lease struct {
	DefaultMinutes int `json:"default_minutes"`
	MaxMinutes     int `json:"max_minutes"`
	IdleMinutes    int `json:"idle_minutes"`
	MaxIdleMinutes int `json:"max_idle_minutes"`
}

// Adb is how the server reaches the devices that are plugged into its machine.
type Adb struct {
	Server string `json:"server"`
	// Name of adb when it is called something else, such as adb1, or its whole path.
	Name string `json:"name"`
	// AutoAdd puts each plugged device into the list.
	AutoAdd bool `json:"auto_add"`
}

func Defaults() Config {
	return Config{
		Listen: ":8888", Data: "data/devices.json", Web: "web", Downloads: "downloads", Tabs: []string{"devices"},
		Links: []wire.Link{{Name: "Robo_System", Port: 8386}},
		Adb:   Adb{Server: "127.0.0.1:5037", AutoAdd: true},
		Lease: Lease{DefaultMinutes: 60, MaxMinutes: 480, IdleMinutes: 5, MaxIdleMinutes: 60},
		Rules: adb.Rules{
			Quiet: []string{"logcat", "track-", "jdwp", "localabstract:scrcpy", "shell:getprop", "shell,v2,raw:getprop"},
			Busy:  []string{"am instrument", "install", "sync:", "sideload", "monkey"},
		},
	}
}
func (c Config) Limits() wire.Limits {
	return wire.Limits{DefaultMinutes: c.Lease.DefaultMinutes, MaxMinutes: c.Lease.MaxMinutes, IdleMinutes: c.Lease.IdleMinutes, MaxIdleMinutes: c.Lease.MaxIdleMinutes}
}
func (c Config) Check() error {
	l := c.Lease
	if l.MaxMinutes < 1 || l.DefaultMinutes < 1 || l.DefaultMinutes > l.MaxMinutes {
		return errors.New("lease: default_minutes must be from 1 to max_minutes")
	}
	if l.IdleMinutes < 0 || l.MaxIdleMinutes < 0 || l.MaxIdleMinutes > 0 && (l.IdleMinutes < 1 || l.IdleMinutes > l.MaxIdleMinutes) {
		return errors.New("lease: idle_minutes must be from 1 to max_idle_minutes, or set max_idle_minutes to 0")
	}
	for _, link := range c.Links {
		if link.Name == "" || link.Port < 1 || link.Port > 65535 {
			return errors.New("links: each one needs a name and a port from 1 to 65535")
		}
	}
	return nil
}

type Server struct {
	config Config
	store  *lease.Store
	local  *adb.Local
}

func New(config Config, store *lease.Store) *Server {
	return &Server{config, store, &adb.Local{Server: config.Adb.Server, Path: config.Adb.Name}}
}

// Run ends old leases each second and checks each 10 seconds which devices are online.
func (s *Server) Run(ctx context.Context) {
	go s.plugged(ctx)
	go s.probe()
	second, ten := time.NewTicker(time.Second), time.NewTicker(10*time.Second)
	for {
		select {
		case <-ctx.Done():
			return
		case <-second.C:
			if err := s.store.Sweep(); err != nil {
				log.Print("cannot save: ", err)
			}
		case <-ten.C:
			go s.probe()
		}
	}
}

// plugged follows the USB devices of this machine.
func (s *Server) plugged(ctx context.Context) {
	said := ""
	for {
		found, err := s.local.List()
		text, problem := "", ""
		if errors.Is(err, adb.ErrNoAdb) {
			problem = "missing"
		} else if err != nil {
			problem = "silent"
		}
		s.store.SetAdb(problem)
		if err != nil {
			text = "USB devices do not work, because adb does not answer: " + err.Error()
		}
		if text != said {
			said = text
			log.Print(cmp.Or(text, "adb answers again"))
		}
		if err := s.store.Plugged(found, s.config.Adb.AutoAdd); err != nil {
			log.Print("cannot save: ", err)
		}
		select {
		case <-ctx.Done():
			return
		case <-time.After(2 * time.Second):
		}
	}
}
func (s *Server) connect(ctx context.Context, address string) (net.Conn, error) {
	if adb.IsNetwork(address) {
		return (&net.Dialer{Timeout: 5 * time.Second}).DialContext(ctx, "tcp", address)
	}
	return s.local.Connect(ctx, address)
}
func (s *Server) probe() {
	var all sync.WaitGroup
	for id, address := range s.store.Addresses() {
		all.Go(func() {
			c, err := net.DialTimeout("tcp", address, 3*time.Second)
			if err == nil {
				c.Close()
			}
			s.store.SetOnline(id, err == nil)
		})
	}
	all.Wait()
}

func Reply(w http.ResponseWriter, value any, err error) {
	w.Header().Set("Content-Type", "application/json")
	w.Header().Set("Cache-Control", "no-store")
	if err != nil {
		var p *wire.Problem
		status := http.StatusBadRequest
		if !errors.As(err, &p) {
			log.Print(err)
			p, status = &wire.Problem{Code: "internal", Message: "The server has a problem. Its log says more."}, http.StatusInternalServerError
		}
		switch p.Code {
		case "missing":
			status = http.StatusNotFound
		case "taken", "double", "offline", "free", "asked", "no-question":
			status = http.StatusConflict
		case "not-yours":
			status = http.StatusForbidden
		}
		w.WriteHeader(status)
		value = p
	}
	json.NewEncoder(w).Encode(value)
}
func Body[T any](w http.ResponseWriter, r *http.Request) (T, error) {
	var value T
	if err := json.NewDecoder(http.MaxBytesReader(w, r.Body, 1<<20)).Decode(&value); err != nil {
		return value, &wire.Problem{Code: "json", Message: "The request is not valid JSON."}
	}
	return value, nil
}

type none struct{}

func (s *Server) Handler() http.Handler {
	api := http.NewServeMux()
	api.HandleFunc("GET /api/snapshot", func(w http.ResponseWriter, r *http.Request) {
		shot, _ := s.snapshot()
		Reply(w, shot, nil)
	})
	api.HandleFunc("GET /api/events", s.events)
	api.HandleFunc("POST /api/devices", func(w http.ResponseWriter, r *http.Request) {
		d, err := Body[wire.Device](w, r)
		var id string
		if err == nil {
			id, err = s.store.Add(d)
			go s.probe()
		}
		Reply(w, map[string]string{"id": id}, err)
	})
	api.HandleFunc("PUT /api/devices/{id}", func(w http.ResponseWriter, r *http.Request) {
		d, err := Body[wire.Device](w, r)
		if err == nil {
			err = s.store.Update(r.PathValue("id"), d)
			go s.probe()
		}
		Reply(w, none{}, err)
	})
	api.HandleFunc("DELETE /api/devices/{id}", func(w http.ResponseWriter, r *http.Request) {
		Reply(w, none{}, s.store.Remove(r.PathValue("id")))
	})
	api.HandleFunc("POST /api/devices/{id}/lease", func(w http.ResponseWriter, r *http.Request) {
		request, err := Body[wire.TakeRequest](w, r)
		var reply wire.TakeReply
		if err == nil {
			reply, err = s.store.Take(r.PathValue("id"), request)
		}
		Reply(w, reply, err)
	})
	api.HandleFunc("DELETE /api/devices/{id}/lease", func(w http.ResponseWriter, r *http.Request) {
		Reply(w, none{}, s.store.Release(r.PathValue("id"), r.Header.Get(wire.TokenHeader)))
	})
	api.HandleFunc("POST /api/devices/{id}/lease/extend", func(w http.ResponseWriter, r *http.Request) {
		request, err := Body[wire.ExtendRequest](w, r)
		if err == nil {
			err = s.store.Extend(r.PathValue("id"), r.Header.Get(wire.TokenHeader), request.Minutes)
		}
		Reply(w, none{}, err)
	})
	api.HandleFunc("POST /api/devices/{id}/lease/touch", func(w http.ResponseWriter, r *http.Request) {
		Reply(w, none{}, s.store.Touch(r.PathValue("id"), r.Header.Get(wire.TokenHeader)))
	})
	api.HandleFunc("POST /api/devices/{id}/borrow", func(w http.ResponseWriter, r *http.Request) {
		request, err := Body[wire.TakeRequest](w, r)
		var reply wire.BorrowReply
		if err == nil {
			reply, err = s.store.Ask(r.PathValue("id"), request)
		}
		Reply(w, reply, err)
	})
	api.HandleFunc("DELETE /api/devices/{id}/borrow", func(w http.ResponseWriter, r *http.Request) {
		Reply(w, none{}, s.store.Withdraw(r.PathValue("id"), r.Header.Get(wire.TokenHeader)))
	})
	api.HandleFunc("POST /api/devices/{id}/borrow/answer", func(w http.ResponseWriter, r *http.Request) {
		request, err := Body[wire.AnswerRequest](w, r)
		if err == nil {
			err = s.store.Answer(r.PathValue("id"), r.Header.Get(wire.TokenHeader), request)
		}
		Reply(w, none{}, err)
	})
	api.HandleFunc("GET /api/devices/{id}/tunnel", s.tunnel)
	api.HandleFunc("GET /download/{system}", s.download)
	api.HandleFunc("GET /config/app.json", s.appConfig)
	api.Handle("GET /", http.FileServerFS(s.web()))
	return OnlyFromApp(api)
}

// OnlyFromApp refuses changes that another web site starts in the browser of a user.
func OnlyFromApp(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodGet && r.Method != http.MethodHead && r.Header.Get(wire.AppHeader) == "" {
			http.Error(w, "The header "+wire.AppHeader+" is missing.", http.StatusForbidden)
			return
		}
		next.ServeHTTP(w, r)
	})
}

// events sends everything at once, and again after each change, at most twice in a second.
func (s *Server) events(w http.ResponseWriter, r *http.Request) {
	Stream(w, r, func() (any, <-chan struct{}) { return s.snapshot() })
}
func (s *Server) snapshot() (wire.Snapshot, <-chan struct{}) {
	shot, changed := s.store.Snapshot()
	shot.Links = s.config.Links
	return shot, changed
}
func Stream(w http.ResponseWriter, r *http.Request, next func() (any, <-chan struct{})) {
	c, err := websocket.Accept(w, r, nil)
	if err != nil {
		return
	}
	defer c.CloseNow()
	ctx := c.CloseRead(r.Context())
	for {
		value, changed := next()
		data, _ := json.Marshal(value)
		sending, stop := context.WithTimeout(ctx, 10*time.Second)
		err := c.Write(sending, websocket.MessageText, data)
		stop()
		if err != nil {
			return
		}
		select {
		case <-ctx.Done():
			return
		case <-time.After(500 * time.Millisecond):
		}
		select {
		case <-ctx.Done():
			return
		case <-changed:
		case <-time.After(20 * time.Second): // keeps the connection open through routers, and finds dead ones
		}
	}
}

// tunnel carries the traffic of adb. Only the user who has the lease gets through, and only until it ends.
func (s *Server) tunnel(w http.ResponseWriter, r *http.Request) {
	ctx, stop := context.WithCancel(r.Context())
	defer stop()
	t, err := s.store.Connect(r.PathValue("id"), r.Header.Get(wire.TokenHeader), stop)
	if err != nil {
		Reply(w, nil, err)
		return
	}
	defer t.Close()
	device, err := s.connect(ctx, t.Address)
	if err != nil {
		Reply(w, nil, &wire.Problem{Code: "offline", Message: "The device does not answer."})
		return
	}
	defer device.Close()
	c, err := websocket.Accept(w, r, &websocket.AcceptOptions{CompressionMode: websocket.CompressionDisabled})
	if err != nil {
		return
	}
	defer c.CloseNow()
	c.SetReadLimit(4 << 20)
	host := websocket.NetConn(ctx, c, websocket.MessageBinary)
	watch := adb.NewWatch(s.config.Rules, t)
	context.AfterFunc(ctx, func() { device.Close(); c.CloseNow() })
	go func() { defer stop(); copyWatched(device, host, watch.FromHost) }()
	go func() { // keeps a silent tunnel open through routers, and finds a proxy that is gone
		defer stop()
		for {
			select {
			case <-ctx.Done():
				return
			case <-time.After(20 * time.Second):
			}
			alive, done := context.WithTimeout(ctx, 20*time.Second)
			err := c.Ping(alive)
			done()
			if err != nil {
				return
			}
		}
	}()
	copyWatched(host, device, watch.FromDevice)
}

// copyWatched looks at the bytes before it passes them on, so nothing but adb ever reaches a device.
func copyWatched(to io.Writer, from io.Reader, look func([]byte) error) {
	buffer := make([]byte, 64<<10)
	for {
		n, err := from.Read(buffer)
		if n > 0 {
			if look(buffer[:n]) != nil {
				return
			}
			if _, err := to.Write(buffer[:n]); err != nil {
				return
			}
		}
		if err != nil {
			return
		}
	}
}

// download gives a proxy that knows the address of this server, so a member only has to enter a name. Windows gets the
// program itself. A zip is for Linux, where it keeps the right to run, and for scrcpy, when an administrator adds it.
func (s *Server) download(w http.ResponseWriter, r *http.Request) {
	file, err := s.openProxy(r.PathValue("system"))
	if err != nil {
		http.Error(w, "This server has no proxy for this system.", http.StatusNotFound)
		return
	}
	defer file.Close()
	scheme := "http"
	if r.TLS != nil || r.Header.Get("X-Forwarded-Proto") == "https" {
		scheme = "https"
	}
	address := scheme + "://" + s.reachable(r.Host)
	// An administrator can put scrcpy into downloads/scrcpy-windows, so that members get it too.
	scrcpy := filepath.Join(s.config.Downloads, "scrcpy-"+r.PathValue("system"))
	if r.PathValue("system") == "windows" && !isFolder(scrcpy) {
		program, err := io.ReadAll(file)
		if err != nil {
			http.Error(w, "The proxy could not be read.", http.StatusInternalServerError)
			return
		}
		program = append(program, wire.ServerMark+address...)
		w.Header().Set("Content-Type", "application/octet-stream")
		w.Header().Set("Content-Disposition", `attachment; filename="device-hub-proxy.exe"`)
		w.Header().Set("Content-Length", strconv.Itoa(len(program)))
		w.Write(program)
		return
	}
	config, _ := json.MarshalIndent(map[string]string{"server": address}, "", "  ")
	w.Header().Set("Content-Type", "application/zip")
	w.Header().Set("Content-Disposition", `attachment; filename="device-hub-proxy-`+r.PathValue("system")+`.zip"`)
	z := zip.NewWriter(w)
	header := &zip.FileHeader{Name: proxies[r.PathValue("system")], Method: zip.Deflate}
	header.SetMode(0o755)
	if part, err := z.CreateHeader(header); err == nil {
		io.Copy(part, file)
		io.WriteString(part, wire.ServerMark+address) // Windows and Linux ignore what follows a program
	}
	if isFolder(scrcpy) {
		addFolder(z, scrcpy, "scrcpy/")
	}
	if part, err := z.Create("proxy.json"); err == nil {
		part.Write(config)
	}
	z.Close()
}

// reachable replaces localhost, which is only right on this computer, with the address of this computer in the network.
func (s *Server) reachable(host string) string {
	name, port, err := net.SplitHostPort(host)
	if err != nil {
		name, port = host, ""
	}
	listen, _, _ := net.SplitHostPort(s.config.Listen)
	ip := net.ParseIP(strings.Trim(name, "[]"))
	if !(strings.EqualFold(name, "localhost") || ip != nil && ip.IsLoopback()) || listen != "" && listen != "0.0.0.0" && listen != "::" {
		return host
	}
	own := ownAddress()
	if own == "" {
		return host
	}
	if port == "" {
		return own
	}
	return net.JoinHostPort(own, port)
}

func ownAddress() string {
	if c, err := net.Dial("udp4", "10.255.255.255:9"); err == nil { // sends nothing, only asks which address would be used
		defer c.Close()
		if ip := c.LocalAddr().(*net.UDPAddr).IP; !ip.IsLoopback() && !ip.IsUnspecified() {
			return ip.String()
		}
	}
	all, _ := net.InterfaceAddrs()
	for _, address := range all {
		if network, ok := address.(*net.IPNet); ok && network.IP.To4() != nil && network.IP.IsGlobalUnicast() {
			return network.IP.String()
		}
	}
	return ""
}

func isFolder(path string) bool { info, err := os.Stat(path); return err == nil && info.IsDir() }
func addFolder(z *zip.Writer, folder, inside string) {
	filepath.WalkDir(folder, func(path string, entry fs.DirEntry, err error) error {
		if err != nil || !entry.Type().IsRegular() {
			return err
		}
		name, err := filepath.Rel(folder, path)
		if err != nil {
			return err
		}
		file, err := os.Open(path)
		if err != nil {
			return err
		}
		defer file.Close()
		header := &zip.FileHeader{Name: inside + filepath.ToSlash(name), Method: zip.Deflate}
		header.SetMode(0o755)
		part, err := z.CreateHeader(header)
		if err == nil {
			_, err = io.Copy(part, file)
		}
		return err
	})
}

// appConfig tells the web page to use this server, and to show only the tabs that work with it.
func (s *Server) appConfig(w http.ResponseWriter, r *http.Request) {
	data, err := fs.ReadFile(s.web(), "config/app.json")
	if err != nil {
		http.NotFound(w, r)
		return
	}
	var app map[string]any
	if err := json.Unmarshal(data, &app); err != nil {
		Reply(w, nil, err)
		return
	}
	nav := []any{}
	list, _ := app["nav"].([]any)
	for _, item := range list {
		tab, _ := item.(map[string]any)
		name, _ := tab["module"].(string)
		if slices.Contains(s.config.Tabs, name) {
			nav = append(nav, item)
		}
	}
	app["nav"], app["api"] = nav, "hub"
	downloads := []string{}
	for system := range proxies {
		if file, err := s.openProxy(system); err == nil {
			file.Close()
			downloads = append(downloads, system)
		}
	}
	slices.SortFunc(downloads, func(a, b string) int { return strings.Compare(b, a) })
	app["downloads"] = downloads
	Reply(w, app, nil)
}
