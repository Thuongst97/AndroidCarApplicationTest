// device-hub-server runs in the lab, on a machine that can reach the devices.
package main

import (
	"context"
	"encoding/json"
	"errors"
	"flag"
	"io/fs"
	"log"
	"net/http"
	"os"
	"os/signal"
	"path/filepath"
	"syscall"
	"time"

	"devicehub/internal/lease"
	"devicehub/internal/server"
)

func main() {
	path := flag.String("config", "server.json", "config file; without it the defaults are used")
	flag.Parse()
	config := server.Defaults()
	given := false
	flag.Visit(func(f *flag.Flag) { given = given || f.Name == "config" })
	if exe, err := os.Executable(); err == nil && !given { // also right when a shortcut or a task starts it
		if err := os.Chdir(filepath.Dir(exe)); err != nil {
			log.Fatal(err)
		}
		if _, err := os.Stat(*path); errors.Is(err, fs.ErrNotExist) {
			if err := server.WriteConfig(*path); err != nil {
				log.Print(err)
			}
		}
	}
	file, err := os.Open(*path)
	if err == nil {
		reader := json.NewDecoder(file)
		reader.DisallowUnknownFields() // a typing mistake must not turn a rule off in silence
		err = reader.Decode(&config)
		file.Close()
	} else if errors.Is(err, fs.ErrNotExist) {
		log.Printf("%s does not exist, using the defaults", *path)
		err = nil
	}
	if err == nil {
		err = config.Check()
	}
	if err != nil {
		log.Fatalf("%s: %v", *path, err)
	}
	store, err := lease.Open(config.Data, config.Limits(), time.Now)
	if err != nil {
		log.Fatal(err)
	}
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	s := server.New(config, store)
	go s.Run(ctx)
	web := &http.Server{Addr: config.Listen, Handler: s.Handler(), ReadHeaderTimeout: 10 * time.Second}
	context.AfterFunc(ctx, func() { web.Close() })
	log.Printf("Device Hub listens on %s", config.Listen)
	if err := web.ListenAndServe(); !errors.Is(err, http.ErrServerClosed) {
		log.Fatal(err)
	}
}
