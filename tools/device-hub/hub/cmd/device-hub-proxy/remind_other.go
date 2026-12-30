//go:build !windows

package main

import "errors"

func remind(title, body, button, page string) error { return errors.ErrUnsupported }
