package server

import (
	"io/fs"
	"os"
	"path/filepath"
	"testing"
	"testing/fstest"
)

func TestFolderReplacesFilesInside(t *testing.T) {
	folder := t.TempDir()
	os.MkdirAll(filepath.Join(folder, "config"), 0o755)
	os.WriteFile(filepath.Join(folder, "config", "a.json"), []byte("mine"), 0o644)
	os.WriteFile(filepath.Join(folder, "index.html"), []byte("from an older version"), 0o644)
	files := over{folder, fstest.MapFS{"config/a.json": {Data: []byte("usual")}, "config/b.json": {Data: []byte("b")}, "index.html": {Data: []byte("page")}}}
	for name, want := range map[string]string{"config/a.json": "mine", "config/b.json": "b", "index.html": "page"} {
		if got, err := fs.ReadFile(files, name); err != nil || string(got) != want {
			t.Error(name, string(got), err)
		}
	}
	if _, err := fs.ReadFile(files, "../secret"); err == nil {
		t.Error("left the folder")
	}
}

func TestAddressInTheDownload(t *testing.T) {
	s := &Server{config: Config{Listen: ":8888"}}
	for host, same := range map[string]bool{"10.0.0.5:8888": true, "lab-pc:8888": true, "[fe80::1]:8888": true} {
		if got := s.reachable(host); (got == host) != same {
			t.Error(host, got)
		}
	}
	if s.config.Listen = "127.0.0.1:8888"; s.reachable("127.0.0.1:8888") != "127.0.0.1:8888" {
		t.Error("a server for this computer only has no other address")
	}
}
