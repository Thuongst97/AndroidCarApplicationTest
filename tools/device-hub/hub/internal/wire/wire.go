// Package wire holds the JSON that the server, the proxies and the web page send to each other. Times are in
// milliseconds since 1970, by the clock of the server.
package wire

// ServerMark stands before the address of the server at the end of a downloaded proxy.
const ServerMark = "\ndevice-hub-server="

// Lease says who has a device. There is at most one for each device.
type Lease struct {
	ID        string `json:"id"`
	User      string `json:"user"`
	Host      string `json:"host"`
	StartedAt int64  `json:"startedAt"`
	EndsAt    int64  `json:"endsAt"`
	// IdleMinutes is 0 when the device is never released for being idle.
	IdleMinutes int `json:"idleMinutes"`
	// IdleEndsAt moves forward with each activity. It is 0 while something runs or when IdleMinutes is 0.
	IdleEndsAt int64 `json:"idleEndsAt"`
}

// Ended tells a proxy why its lease is over.
type Ended struct {
	LeaseID string `json:"leaseId"`
	Reason  string `json:"reason"` // released, time, idle, lent
	At      int64  `json:"at"`
}

// Borrow is a question to the user who has the device: may I have it now?
type Borrow struct {
	ID      string `json:"id"` // also the ID of the lease, when the answer is yes
	User    string `json:"user"`
	Host    string `json:"host"`
	Minutes int    `json:"minutes"`
	EndsAt  int64  `json:"endsAt"` // no answer until then means no
}

// Answer tells the proxy that asked why it did not get the device.
type Answer struct {
	BorrowID string `json:"borrowId"`
	Reason   string `json:"reason"` // refused, silent, withdrawn
}

type Device struct {
	ID       string         `json:"id"`
	Name     string         `json:"name"`
	TypeID   string         `json:"typeId"`
	Site     string         `json:"site"`
	Tags     []string       `json:"tags"`
	Values   map[string]any `json:"values"`
	Online   bool           `json:"online"`
	LastSeen int64          `json:"lastSeen"`
	Model    string         `json:"model"`
	Android  string         `json:"android"`
	Build    string         `json:"build"`
	Serial   string         `json:"serial"`
	// State says why a plugged device is not online, such as unauthorized.
	State  string  `json:"state,omitempty"`
	Lease  *Lease  `json:"lease,omitempty"`
	Ended  *Ended  `json:"ended,omitempty"`
	Borrow *Borrow `json:"borrow,omitempty"`
	Answer *Answer `json:"answer,omitempty"`
}

// Limits are the rules of the server that the forms need.
type Limits struct {
	DefaultMinutes int `json:"defaultMinutes"`
	MaxMinutes     int `json:"maxMinutes"`
	IdleMinutes    int `json:"idleMinutes"`
	// MaxIdleMinutes is 0 when users may turn the idle release off.
	MaxIdleMinutes int `json:"maxIdleMinutes"`
}

// Link is another web page on the machine of the server. The address is the one of the server, with this port.
type Link struct {
	Name string `json:"name"`
	Port int    `json:"port"`
}

type Snapshot struct {
	Now     int64    `json:"now"`
	Limits  Limits   `json:"limits"`
	Devices []Device `json:"devices"`
	Links   []Link   `json:"links,omitempty"`
	// Adb says why devices on USB do not work: missing or silent.
	Adb string `json:"adb,omitempty"`
}

type TakeRequest struct {
	User        string `json:"user"`
	Host        string `json:"host"`
	Minutes     int    `json:"minutes"`
	IdleMinutes *int   `json:"idleMinutes"`
}
type TakeReply struct {
	Lease Lease  `json:"lease"`
	Token string `json:"token"`
}
type BorrowReply struct {
	Borrow Borrow `json:"borrow"`
	Token  string `json:"token"`
}
type AnswerRequest struct {
	ID  string `json:"id"`
	Yes bool   `json:"yes"`
}
type ExtendRequest struct {
	Minutes int `json:"minutes"`
}
type Problem struct {
	Code    string `json:"code"`
	Message string `json:"message"`
}

func (p *Problem) Error() string { return p.Message }

const (
	// TokenHeader proves that the caller has the lease.
	TokenHeader = "X-Lease-Token"
	// AppHeader must be on every request that changes something. A web page of another site cannot send it.
	AppHeader = "X-Device-Hub"
)
