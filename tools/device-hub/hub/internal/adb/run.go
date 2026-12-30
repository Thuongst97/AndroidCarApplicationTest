package adb

import (
	"context"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strings"
	"time"
)

// Find returns the full path of adb, or nothing. The choice is a path, or only another name such as adb1. A name is
// looked for in PATH, next to this program, and where Android Studio puts adb.
func Find(chosen string) string { return FindTool(chosen, "adb") }

// FindTool does the same for another program, such as scrcpy.
func FindTool(chosen, usual string) string {
	name := strings.TrimSpace(chosen)
	if name == "" {
		name = usual
	}
	if runtime.GOOS == "windows" && !strings.HasSuffix(strings.ToLower(name), ".exe") {
		name += ".exe"
	}
	file := func(path string) bool { info, err := os.Stat(path); return err == nil && !info.IsDir() }
	if strings.ContainsAny(name, `/\`) {
		if file(name) {
			return name
		}
		return ""
	}
	if path, err := exec.LookPath(name); err == nil {
		return path
	}
	if self, err := os.Executable(); err == nil {
		for _, folder := range []string{"", "scrcpy"} { // scrcpy comes with an adb of its own
			if path := filepath.Join(filepath.Dir(self), folder, name); file(path) {
				return path
			}
		}
	}
	home, _ := os.UserHomeDir()
	for _, sdk := range []string{os.Getenv("ANDROID_HOME"), os.Getenv("ANDROID_SDK_ROOT"), filepath.Join(os.Getenv("LOCALAPPDATA"), "Android", "Sdk"), filepath.Join(home, "Android", "Sdk"), filepath.Join(home, "Library", "Android", "sdk")} {
		path := filepath.Join(sdk, "platform-tools", name)
		if sdk != "" && file(path) {
			return path
		}
	}
	return ""
}

// Run returns the last line that adb prints. adb reports many problems with exit code 0, so the text matters.
func Run(adb string, args ...string) (string, error) {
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
