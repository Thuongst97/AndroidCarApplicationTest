package adb

import (
	"bytes"
	"context"
	"encoding/binary"
	"fmt"
	"io"
	"net"
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"sync/atomic"
	"testing"
	"time"
)

// fake plays the adb server of the test machine, with one device that has an echo behind each service.
func fake(t *testing.T, list *atomic.Value) *Local {
	t.Helper()
	l, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { l.Close() })
	go func() {
		for {
			c, err := l.Accept()
			if err != nil {
				return
			}
			go func() {
				defer c.Close()
				request, _ := block(c)
				answer := func(text string) { fmt.Fprintf(c, "OKAY%04x%s", len(text), text) }
				switch {
				case request == "host:devices-l":
					answer(list.Load().(string))
				case strings.HasSuffix(request, ":features"):
					answer("shell_v2,delayed_ack,cmd")
				case request == "host:transport-id:7":
					io.WriteString(c, "OKAY")
					service, _ := block(c)
					switch {
					case strings.Contains(service, "getprop"):
						io.WriteString(c, "OKAYPi 4\n16\nlineage-23\n")
					case service == "bad:":
						io.WriteString(c, "FAIL0003no!")
					default:
						io.WriteString(c, "OKAY")
						io.Copy(c, c)
					}
				}
			}()
		}
	}()
	return &Local{Server: l.Addr().String(), Path: filepath.Join(t.TempDir(), "no-adb")}
}
func read(t *testing.T, c net.Conn) (command, arg0, arg1 uint32, data []byte) {
	t.Helper()
	c.SetReadDeadline(time.Now().Add(5 * time.Second))
	head := make([]byte, 24)
	if _, err := io.ReadFull(c, head); err != nil {
		t.Fatal(err)
	}
	word := func(i int) uint32 { return binary.LittleEndian.Uint32(head[i*4:]) }
	data = make([]byte, word(3))
	io.ReadFull(c, data)
	return word(0), word(1), word(2), data
}

func TestBridge(t *testing.T) {
	var list atomic.Value
	list.Store("SER1 device usb:1-2 product:x model:Pi_4 device:x transport_id:7\nSER2\tunauthorized usb:1-3 transport_id:8\n")
	local := fake(t, &list)
	found, err := local.List()
	if err != nil || len(found) != 2 || found[0].Model != "Pi 4" || found[0].Android != "16" || found[1].State != "unauthorized" {
		t.Fatal(found, err)
	}
	c, err := local.Connect(context.Background(), "SER1")
	if err != nil {
		t.Fatal(err)
	}
	c.Write(pack(cnxn, version, 1<<20, "host::"))
	command, _, _, data := read(t, c)
	if command != cnxn || !strings.Contains(string(data), "ro.product.model=Pi 4;") || strings.Contains(string(data), "delayed_ack") || !strings.HasSuffix(string(data), "shell_v2,cmd") {
		t.Fatalf("%q", data)
	}
	// Two streams at once, and a large packet.
	c.Write(pack(open, 11, 0, "shell:cat\x00"))
	_, first, to, _ := read(t, c)
	if to != 11 {
		t.Fatal(to)
	}
	c.Write(pack(open, 12, 0, "shell:cat\x00"))
	_, second, to, _ := read(t, c)
	if to != 12 || first == second {
		t.Fatal("mixed up")
	}
	big := bytes.Repeat([]byte("0123456789"), 20_000)
	c.Write(pack(wrte, 12, second, string(big)))
	var back []byte
	for len(back) < len(big) {
		command, mine, theirs, data := read(t, c)
		if mine != second || theirs != 12 {
			t.Fatal("wrong stream")
		}
		if command == wrte {
			back = append(back, data...)
			c.Write(pack(okay, 12, second, ""))
		}
	}
	if !bytes.Equal(back, big) {
		t.Fatal("changed on the way")
	}
	for _, service := range []string{"bad:", "tcpip:5555", "reverse:forward:tcp:1;tcp:1"} {
		c.Write(pack(open, 13, 0, service+"\x00"))
		command, mine, theirs, _ := read(t, c)
		if command == okay { // for the large packet from before
			command, mine, theirs, _ = read(t, c)
		}
		if command != clse || mine != 0 || theirs != 13 {
			t.Fatal(service, " was not refused")
		}
	}
	// Unplugged and plugged in again: adb gives it a new number, and the old connection must end.
	list.Store("SER1 device transport_id:9\n")
	local.List()
	c.SetReadDeadline(time.Now().Add(5 * time.Second))
	if _, err := io.ReadAll(c); err != nil {
		t.Fatal("still open: ", err)
	}
}

func TestSameSerialTwice(t *testing.T) {
	all := parseList("0123 device usb:1-1 transport_id:1\n0123 device usb:1-2 transport_id:2\n9 no permissions (udev); see [http://x] usb:1-3 transport_id:3\n")
	if all[0].Address != "usb:1-1" || all[1].Address != "usb:1-2" || all[2].Address != "9" || all[2].State != "no-permissions" {
		t.Fatal(all)
	}
	if IsNetwork("usb:1-1") || IsNetwork("emulator-5554") || !IsNetwork("lab-pi:5555") {
		t.Fatal("network")
	}
}

func TestFindByAnotherName(t *testing.T) {
	name := "adb1"
	if runtime.GOOS == "windows" {
		name += ".exe"
	}
	folder := t.TempDir()
	path := filepath.Join(folder, name)
	os.WriteFile(path, []byte("x"), 0o755)
	t.Setenv("PATH", folder)
	if Find("adb1") != path || Find(path) != path || Find("adb2") != "" || Find(filepath.Join(folder, "adb2")) != "" {
		t.Fatal(Find("adb1"), Find(path), Find("adb2"))
	}
}
