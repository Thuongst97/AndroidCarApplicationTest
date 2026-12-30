package server

import (
	"compress/gzip"
	"embed"
	"errors"
	"io"
	"io/fs"
	"os"
	"path"
	"strings"
)

// Everything the server needs is inside its program, so one file is enough. npm run release fills the folder.
//
//go:embed all:assets
var assets embed.FS

// over looks for a config file, such as config/device-types.json, in a folder first. The rest is always the one inside,
// because a page left there by an older version would not fit this server.
type over struct {
	folder string
	inside fs.FS
}

func (o over) Open(name string) (fs.File, error) {
	if o.folder != "" && strings.HasPrefix(name, "config/") {
		if file, err := os.DirFS(o.folder).Open(name); err == nil {
			info, err := file.Stat()
			if err == nil && !info.IsDir() {
				return file, nil
			}
			file.Close()
		}
	}
	return o.inside.Open(name)
}
func (s *Server) web() fs.FS {
	inside, _ := fs.Sub(assets, "assets/web")
	return over{s.config.Web, inside}
}

// proxies are the programs that members download, by system.
var proxies = map[string]string{"windows": "device-hub-proxy.exe", "linux": "device-hub-proxy"}

// openProxy opens the program for a system.
func (s *Server) openProxy(system string) (io.ReadCloser, error) {
	name, known := proxies[system]
	if !known {
		return nil, fs.ErrNotExist
	}
	packed, err := assets.Open(path.Join("assets", "proxy", name+".gz"))
	if err != nil {
		return nil, err
	}
	return gzip.NewReader(packed) // the packed file is in memory, so there is nothing to close
}

// WriteConfig puts the usual server.json next to a server that has none, so that there is something to edit.
func WriteConfig(file string) error {
	data, err := assets.ReadFile("assets/server.json")
	if errors.Is(err, fs.ErrNotExist) {
		return nil
	}
	if err == nil {
		err = os.WriteFile(file, data, 0o644)
	}
	return err
}
