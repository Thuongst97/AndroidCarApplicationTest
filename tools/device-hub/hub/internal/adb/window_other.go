//go:build !windows

package adb

import "os/exec"

func hideWindow(*exec.Cmd) {}

// NoConsole only matters on Windows.
func NoConsole(*exec.Cmd) {}

// Stop ends a program.
func Stop(c *exec.Cmd) error { return c.Process.Kill() }
