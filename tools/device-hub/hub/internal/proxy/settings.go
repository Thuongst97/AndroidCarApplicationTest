// Package proxy is the app on the computer of each member. It shows the devices of the hub and gives adb a local
// address for each device that this member has.
package proxy

import (
	"bytes"
	"encoding/json"
	"errors"
	"io/fs"
	"net/url"
	"os"
	"path/filepath"
	"strings"

	"devicehub/internal/wire"
)

// Settings is the file proxy.json in the config folder of the user.
type Settings struct {
	Server string `json:"server"`
	// Given is the address that came with the download. A new download from another address replaces Server.
	Given string `json:"given,omitempty"`
	Name  string `json:"name"`
	// Adb is another name for adb, such as adb1, or its path. Empty means adb.
	Adb      string `json:"adb"`
	Language string `json:"language"`
	// Scrcpy is its name or path, in the same way.
	Scrcpy string `json:"scrcpy"`
	// AutoScreen opens the screen each time a device connects, also after it was gone.
	AutoScreen bool `json:"autoScreen"`
	// Ports keeps the local port of each device, so Android Studio sees the same device each time.
	Ports map[string]int `json:"ports"`
	// Leases are the devices that this computer has, so they go on after a restart of the proxy.
	Leases map[string]Held `json:"leases"`
}
type Held struct {
	ID    string `json:"id"`
	Token string `json:"token"`
	Since int64  `json:"since"`
}

func SettingsPath() string {
	folder, err := os.UserConfigDir()
	if err != nil {
		folder = "."
	}
	return filepath.Join(folder, "device-hub", "proxy.json")
}

// load reads the settings. The address of the server comes with the download, so nobody has to type it.
func load(path string) (Settings, error) {
	exe, _ := os.Executable()
	return loadFor(path, exe)
}
func loadFor(path, exe string) (Settings, error) {
	s := Settings{Language: "vi"}
	data, err := os.ReadFile(path)
	if err == nil {
		err = json.Unmarshal(data, &s)
	} else if errors.Is(err, fs.ErrNotExist) {
		err = nil
	}
	if given := givenServer(exe); given != "" && given != s.Given {
		s.Server, s.Given = given, given
	}
	if s.Ports == nil {
		s.Ports = map[string]int{}
	}
	if s.Leases == nil {
		s.Leases = map[string]Held{}
	}
	return s, err
}

// givenServer finds the address that the server wrote at the end of this program, or in proxy.json next to it.
// The end of the program also works when somebody starts it inside the zip, without unpacking.
func givenServer(exe string) string {
	if file, err := os.Open(exe); err == nil {
		defer file.Close()
		if info, err := file.Stat(); err == nil {
			end := make([]byte, min(info.Size(), 1<<10))
			file.ReadAt(end, info.Size()-int64(len(end)))
			if at := bytes.LastIndex(end, []byte(wire.ServerMark)); at >= 0 {
				if address, err := cleanServer(string(end[at+len(wire.ServerMark):])); err == nil && address != "" {
					return address
				}
			}
		}
	}
	var next Settings
	if data, err := os.ReadFile(filepath.Join(filepath.Dir(exe), "proxy.json")); err == nil && json.Unmarshal(data, &next) == nil {
		if address, err := cleanServer(next.Server); err == nil {
			return address
		}
	}
	return ""
}
func (s Settings) save(path string) error {
	data, _ := json.MarshalIndent(s, "", "  ")
	if err := os.MkdirAll(filepath.Dir(path), 0o700); err != nil {
		return err
	}
	if err := os.WriteFile(path+".new", data, 0o600); err != nil {
		return err
	}
	return os.Rename(path+".new", path)
}

func cleanServer(text string) (string, error) {
	text = strings.TrimRight(strings.TrimSpace(text), "/")
	if text == "" {
		return "", nil
	}
	if !strings.Contains(text, "://") {
		text = "http://" + text
	}
	u, err := url.Parse(text)
	if err != nil || u.Host == "" || u.Scheme != "http" && u.Scheme != "https" {
		return "", &wire.Problem{Code: "server", Message: "The address of the server must look like http://10.0.0.5:8888."}
	}
	return u.Scheme + "://" + u.Host + u.Path, nil
}
