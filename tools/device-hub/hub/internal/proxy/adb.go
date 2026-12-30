package proxy

import (
	"context"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strings"
	"time"
)

// findAdb looks where Android Studio puts adb, when it is not in PATH.
func findAdb(chosen string) string {
	if chosen != "" {
		return chosen
	}
	if path, err := exec.LookPath("adb"); err == nil {
		return path
	}
	name := "adb"
	if runtime.GOOS == "windows" {
		name = "adb.exe"
	}
	home, _ := os.UserHomeDir()
	for _, sdk := range []string{os.Getenv("ANDROID_HOME"), os.Getenv("ANDROID_SDK_ROOT"), filepath.Join(os.Getenv("LOCALAPPDATA"), "Android", "Sdk"), filepath.Join(home, "Android", "Sdk"), filepath.Join(home, "Library", "Android", "sdk")} {
		path := filepath.Join(sdk, "platform-tools", name)
		if info, err := os.Stat(path); sdk != "" && err == nil && !info.IsDir() {
			return path
		}
	}
	return ""
}

// runAdb returns the last line that adb prints. adb reports many problems with exit code 0, so the text matters.
func runAdb(adb string, args ...string) (string, error) {
	ctx, stop := context.WithTimeout(context.Background(), 30*time.Second)
	defer stop()
	command := exec.CommandContext(ctx, adb, args...)
	// adb leaves its own server running, which would keep the output open for ever.
	command.WaitDelay = 2 * time.Second
	hideWindow(command)
	out, err := command.CombinedOutput()
	lines := strings.Split(strings.TrimSpace(string(out)), "\n")
	return strings.TrimSpace(lines[len(lines)-1]), err
}
