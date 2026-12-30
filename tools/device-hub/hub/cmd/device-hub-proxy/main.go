// device-hub-proxy sits in the tray of each member. It shows which device is free, takes one, and gives adb a
// local address for it.
package main

import (
	"context"
	"flag"
	"fmt"
	"io"
	"log"
	"net"
	"net/http"
	"os"
	"os/exec"
	"os/signal"
	"path/filepath"
	"runtime"
	"strings"
	"syscall"
	"time"

	"github.com/gen2brain/beeep"

	"devicehub/internal/proxy"
)

func main() {
	path := flag.String("config", proxy.SettingsPath(), "file with the settings of this user")
	listen := flag.String("listen", "127.0.0.1:8701", "address of the local page")
	noTray := flag.Bool("no-tray", false, "run without the tray icon and without opening the page")
	flag.Parse()
	if runtime.GOOS == "windows" { // the app has no console there
		os.MkdirAll(filepath.Dir(*path), 0o700)
		if file, err := os.Create(filepath.Join(filepath.Dir(*path), "proxy.log")); err == nil {
			log.SetOutput(file)
		}
	}
	page := "http://" + *listen + "/"
	fail := func(err error) {
		log.Print(err)
		beeep.Alert("Device Hub", err.Error(), "")
		os.Exit(1)
	}
	if host, _, err := net.SplitHostPort(*listen); err != nil || host != "127.0.0.1" {
		log.Fatal("-listen must be on 127.0.0.1, because the page has no login.")
	}
	listener, err := net.Listen("tcp", *listen)
	if err != nil {
		if running(page) { // a second start shows the app that runs already
			open(page)
			return
		}
		fail(err)
	}
	app, err := proxy.New(*path)
	if err != nil {
		fail(err)
	}
	beeep.AppName = "Device Hub"
	app.Notify = func(e proxy.Event) {
		state, _ := app.State()
		w := words(state.Proxy.Language)
		body, button := w[e.Kind], ""
		switch {
		case e.User != "":
			body = fmt.Sprintf(body, e.User)
			if e.Kind == "ask" {
				button = w["answer"]
			}
		case strings.HasPrefix(e.Kind, "soon-"):
			button = w["keep"]
		}
		if button != "" && remind(e.Device, body, button, page) == nil {
			return
		}
		if err := beeep.Notify(e.Device, body, iconPNG); err != nil {
			log.Print("notification: ", err)
		}
	}
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	go http.Serve(listener, app.Handler())
	done := make(chan struct{})
	go func() { app.Run(ctx); close(done) }()
	log.Print("Device Hub Proxy: ", page)
	if *noTray {
		<-ctx.Done()
	} else {
		open(page)
		showTray(ctx, app, page)
	}
	app.ReleaseAll()
	stop()
	<-done
	time.Sleep(300 * time.Millisecond) // lets adb disconnect start
}

func running(page string) bool {
	client := http.Client{Timeout: 2 * time.Second}
	answer, err := client.Get(page + "api/hello")
	if err != nil {
		return false
	}
	defer answer.Body.Close()
	text, _ := io.ReadAll(io.LimitReader(answer.Body, 100))
	return string(text) == "device-hub-proxy"
}

func open(page string) {
	var command *exec.Cmd
	switch runtime.GOOS {
	case "windows":
		command = exec.Command("rundll32", "url.dll,FileProtocolHandler", page)
	case "darwin":
		command = exec.Command("open", page)
	default:
		command = exec.Command("xdg-open", page)
	}
	if err := command.Start(); err != nil {
		log.Print("open the page yourself: ", page)
		return
	}
	go command.Wait()
}
