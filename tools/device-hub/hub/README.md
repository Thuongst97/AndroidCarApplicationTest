# Device Hub server and proxy

Share test devices in a team: each member sees which device is free, takes it for some time, and nobody else can connect to it until then. [Tiếng Việt](README.vi.md)

```
computer of a member                          lab machine                   devices
adb, Android Studio -> proxy (tray) --------> server (:8700) -------------> 192.168.1.20:5555
                       127.0.0.1:15555        who has which device          192.168.1.21:5555
```

![Proxy](../docs/images/hub-mine.webp)
![Tray](../docs/images/hub-tray.webp)

- **Server**: keeps the devices and the leases, carries the traffic of adb, serves the web page and the download of the proxy.
- **Proxy**: an app in the system tray. It gives adb a local address for each device that this member has.

## 1. Build once

Needs Node 22+ and Go 1.26+. In `tools/device-hub`:

```
npm install
npm run release        # makes release/: server for Linux and Windows, web page, proxies
```

## 2. Start the server on the lab machine

Copy `release/` there, then run `./device-hub-server` (Windows: `device-hub-server.exe`). Open `http://<lab machine>:8700`, press **Add device** and enter its ADB address. The device must listen on the network: `adb tcpip 5555` once for a USB device.

Let only the server reach port 5555 of the devices (own network or a firewall rule). Otherwise a member can still go around the hub with `adb connect` straight to the device, and the hub cannot stop or see that.

## 3. Each member

1. Open the page of the server and press **Get the proxy for Windows** (or Linux). Unzip, run `device-hub-proxy.exe`. The address of the server is already inside when the page was opened by that address.
2. Enter your name once.
3. Choose a free device, in the page or in the menu of the tray icon, and how long you need it. The proxy runs `adb connect` by itself, and the device shows in Android Studio.
4. Press **Release** when you are done. Quitting the proxy releases your devices too.

The exe is not signed, so Windows SmartScreen may warn at the first start: More info, Run anyway. Android asks to allow each new computer (its adb key) on user builds.

## When a device is released

Whatever comes first:

| Reason | Default | Setting in `server.json` |
|---|---|---|
| The chosen time is over | 60 minutes, up to 480 | `lease.default_minutes`, `lease.max_minutes` |
| No activity | 5 minutes | `lease.idle_minutes`. A member can choose another value up to `lease.max_idle_minutes` |
| The user releases it | | |

`max_idle_minutes: 0` removes the limit, and then `0` as idle time means never. Restart the server after a change.

The proxy warns 5 minutes before the end and 1 minute before an idle release. On release the server cuts the connection, also when a command is running.

**Activity** is what goes through the tunnel: commands, output, installs, files, touches of scrcpy. `activity.quiet` lists services that do not count, such as logcat of an open Android Studio. `activity.busy` lists work that keeps the device as long as it runs, even when it prints nothing, such as `am instrument`. Traffic that adb encrypts (wireless debugging with a pairing code) cannot be read: there only what the computer sends counts, so choose a longer idle time for long tests.

A restart of the server or of the proxy keeps the leases.

## Good to know

- There is no login. Names are what members type, so keep the server inside the company network.
- Only the tab Devices has a backend. Flash, images, tests and schedule still exist only as the demo of the frontend, so the server hides them (`tabs`).
- The local address of a device stays the same on each computer: 127.0.0.1:15555, 15557 and so on.
- Settings of the proxy: `%AppData%\device-hub\proxy.json`, log next to it. On Linux `~/.config/device-hub/`. `-no-tray` runs it without an icon.
- Linux desktops show the icon only with StatusNotifier support (GNOME needs the AppIndicator extension). The page works without it. There is no macOS build.

## Code

| Folder | What |
|---|---|
| `internal/lease` | all rules of who has a device, behind one lock |
| `internal/adb` | reads adb packets to find activity |
| `internal/server` | API, tunnel, web page, downloads |
| `internal/proxy` | connection to the server, local ports, adb, local page |
| `cmd/` | the two programs, and the tray menu |
| `../src/proxy` | the page of the proxy, made of the same pieces as the web page |

`go test -race ./...` runs the tests. Libraries: coder/websocket (ISC), fyne.io/systray (Apache-2.0), gen2brain/beeep (BSD-2-Clause) and what they need (MIT, BSD). All texts are in `release/LICENSES.txt`.
