package main

import (
	"os"
	"path/filepath"

	"git.sr.ht/~jackmordaunt/go-toast"
)

// remind shows a notification that stays longer than others and has a button. The button opens the page, which asks
// how much time to add.
func remind(title, body, button, page string) error {
	icon := filepath.Join(os.TempDir(), "device-hub.png")
	if err := os.WriteFile(icon, iconPNG, 0o600); err != nil {
		return err
	}
	n := toast.Notification{AppID: "Device Hub", Title: title, Body: body, Icon: icon, ActivationType: toast.Protocol, ActivationArguments: page, Duration: toast.Long, Audio: toast.Reminder, Actions: []toast.Action{{Type: toast.Protocol, Content: button, Arguments: page}}}
	return n.Push()
}
