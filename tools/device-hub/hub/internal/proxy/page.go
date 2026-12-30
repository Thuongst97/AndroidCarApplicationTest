package proxy

import (
	"embed"
	"io"
	"io/fs"
	"net"
	"net/http"
	"strings"

	"devicehub/internal/server"
	"devicehub/internal/wire"
)

//go:embed all:web
var files embed.FS

// Handler serves the window of the app. It listens on this computer only.
func (p *Proxy) Handler() http.Handler {
	web, _ := fs.Sub(files, "web")
	page := http.FileServerFS(web)
	mux := http.NewServeMux()
	mux.HandleFunc("GET /api/events", func(w http.ResponseWriter, r *http.Request) {
		server.Stream(w, r, func() (any, <-chan struct{}) { return p.State() })
	})
	mux.HandleFunc("GET /api/hello", func(w http.ResponseWriter, r *http.Request) { w.Write([]byte("device-hub-proxy")) })
	do := func(pattern string, action func(w http.ResponseWriter, r *http.Request) error) {
		mux.HandleFunc(pattern, func(w http.ResponseWriter, r *http.Request) { server.Reply(w, struct{}{}, action(w, r)) })
	}
	do("POST /api/settings", func(w http.ResponseWriter, r *http.Request) error {
		change, err := server.Body[Change](w, r)
		if err != nil {
			return err
		}
		return p.Change(change)
	})
	do("POST /api/devices/{id}/lease", func(w http.ResponseWriter, r *http.Request) error {
		request, err := server.Body[wire.TakeRequest](w, r)
		if err != nil {
			return err
		}
		return p.Take(r.PathValue("id"), request.Minutes, request.IdleMinutes)
	})
	do("DELETE /api/devices/{id}/lease", func(w http.ResponseWriter, r *http.Request) error { return p.Release(r.PathValue("id")) })
	do("POST /api/devices/{id}/lease/extend", func(w http.ResponseWriter, r *http.Request) error {
		request, err := server.Body[wire.ExtendRequest](w, r)
		if err != nil {
			return err
		}
		return p.Extend(r.PathValue("id"), request.Minutes)
	})
	do("POST /api/devices/{id}/lease/touch", func(w http.ResponseWriter, r *http.Request) error { return p.Touch(r.PathValue("id")) })
	do("POST /api/devices/{id}/borrow", func(w http.ResponseWriter, r *http.Request) error {
		request, err := server.Body[wire.TakeRequest](w, r)
		if err != nil {
			return err
		}
		return p.Ask(r.PathValue("id"), request.Minutes, request.IdleMinutes)
	})
	do("DELETE /api/devices/{id}/borrow", func(w http.ResponseWriter, r *http.Request) error { return p.Withdraw(r.PathValue("id")) })
	do("POST /api/devices/{id}/borrow/answer", func(w http.ResponseWriter, r *http.Request) error {
		request, err := server.Body[wire.AnswerRequest](w, r)
		if err != nil {
			return err
		}
		return p.Answer(r.PathValue("id"), request)
	})
	do("POST /api/devices/{id}/screen", func(w http.ResponseWriter, r *http.Request) error { return p.Screen(r.PathValue("id")) })
	do("DELETE /api/devices/{id}/screen", func(w http.ResponseWriter, r *http.Request) error { return p.CloseScreen(r.PathValue("id")) })
	do("POST /api/devices/{id}/adb", func(w http.ResponseWriter, r *http.Request) error { return p.Reconnect(r.PathValue("id")) })
	// Types that were added on the server show here too. Without the server, the ones from the build are used.
	mux.HandleFunc("GET /config/{file}", func(w http.ResponseWriter, r *http.Request) {
		p.mu.Lock()
		address := p.settings.Server
		p.mu.Unlock()
		if name := r.PathValue("file"); address != "" && name != "app.json" {
			if answer, err := p.http.Get(address + "/config/" + name); err == nil {
				defer answer.Body.Close()
				if answer.StatusCode == http.StatusOK {
					w.Header().Set("Content-Type", "application/json")
					io.Copy(w, io.LimitReader(answer.Body, 4<<20))
					return
				}
			}
		}
		page.ServeHTTP(w, r)
	})
	mux.Handle("GET /", page)
	return onlyHere(server.OnlyFromApp(mux))
}

// onlyHere refuses other names for this computer. Without it, a web site could point its own name at 127.0.0.1.
func onlyHere(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		host, _, err := net.SplitHostPort(r.Host)
		if err != nil || host != "127.0.0.1" && !strings.EqualFold(host, "localhost") {
			http.Error(w, "Open this page as http://127.0.0.1.", http.StatusForbidden)
			return
		}
		next.ServeHTTP(w, r)
	})
}
