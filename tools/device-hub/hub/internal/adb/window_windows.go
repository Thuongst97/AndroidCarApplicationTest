package adb

import (
	"os/exec"
	"strconv"
	"syscall"
)

func hideWindow(c *exec.Cmd) { c.SysProcAttr = &syscall.SysProcAttr{HideWindow: true} }

// NoConsole is for a program with a window of its own: only its console stays away.
func NoConsole(c *exec.Cmd) { c.SysProcAttr = &syscall.SysProcAttr{CreationFlags: 0x08000000} }

// Stop ends a program and what it started. scoop and others put a small program in front of the real one.
func Stop(c *exec.Cmd) error {
	kill := exec.Command("taskkill", "/T", "/F", "/PID", strconv.Itoa(c.Process.Pid))
	hideWindow(kill)
	if kill.Run() == nil {
		return nil
	}
	return c.Process.Kill()
}
