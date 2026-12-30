//go:build !windows

package adb

import "os/exec"

func hideWindow(*exec.Cmd) {}

// NoConsole only matters on Windows.
func NoConsole(*exec.Cmd) {}
