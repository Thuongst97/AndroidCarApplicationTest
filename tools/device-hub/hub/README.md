# Device Hub server and proxy

Share test devices in a team: each member sees which device is free, takes it for some time, and nobody else can connect to it until then. [Tiếng Việt](README.vi.md)

```
member's PC                                    test machine
adb, Android Studio -> proxy (tray) ---------> server (:8888) -> adb -> USB -> device 1
scrcpy                 127.0.0.1:15555         who holds what           USB -> device 2
```

![Proxy](../docs/images/hub-mine.webp)
![Tray](../docs/images/hub-tray.webp)

- **Server**: keeps the devices and the leases, carries the traffic of adb, serves the web page and the download of the proxy.
- **Proxy**: an app in the system tray. It gives adb a local address for each device that this member has.

## 1. Build once

Skip this when you use the ready build in `tools/device-hub/release/` of the repository.

Needs Node 22+ and Go 1.26+. In `tools/device-hub`:

```
npm install
npm run release        # makes release/: server for Linux and Windows, web page, proxies
```

## 2. Run the server on the test machine

Plug the devices into the test machine by USB and allow USB debugging. Copy `device-hub-server.exe` (Linux: `device-hub-server`) from `release/` there and start it. This one file is enough, the page and the proxies are inside. It writes `server.json` and `data/` next to itself. Open `http://<test machine>:8888`.

**Devices appear by themselves.** The server asks the adb of the test machine every 2 seconds. Use **Edit** to give a device a better name, type, place and groups. A device that still waits for permission shows "USB debugging not allowed". A device you delete stays away until you add its serial by hand. Turn this off with `adb.auto_add`.

The members' PCs never reach the devices: the server opens every connection through its own adb. `adb tcpip` and an open port on the device are not needed. A device on the network works too: choose **Add device** and type `IP:port`.

| `server.json` | Meaning |
|---|---|
| `adb.name` | name or full path of adb on the test machine, for example `adb1` or `D:\tools\adbd.exe`. The server only runs it to start adb when it is not running. |
| `links` | buttons in the top row for other web pages on the machine of the server, such as `{ "name": "Robo_System", "port": 8386 }`. The address is the one of the server. The proxy shows them too. `[]` shows none. |
| `adb.server` | address of the adb server, normally `127.0.0.1:5037` |

The name is only in this file and not on the web page, because the page has no login and a name there would let anyone start a program on the test machine.

## 3. Each member

1. Open the page of the server and press **Get the proxy for Windows** . Run the downloaded `device-hub-proxy.exe`, there is nothing to unzip. On Linux it is a zip, because a plain file would lose the right to run. The proxy already knows the address of the server.
2. Enter your name once.
3. Choose a free device, in the page or in the menu of the tray icon, and how long you need it. The proxy runs `adb connect` by itself, and the device shows in Android Studio.
4. Press **Release** when you are done. Quitting the proxy releases your devices too.

The exe is not signed, so Windows SmartScreen may warn at the first start: More info, Run anyway. Android asks to allow each new computer (its adb key) on user builds.

### Borrow a device that is in use

![A question on the page of the user who has the device](../docs/images/hub-borrow.webp)

1. Press **Borrow** on the device and choose a time. Only one person at a time can ask for a device.
2. The user of the device gets a notification and presses **Accept** or **Decline**.
3. After an accept the device is yours at once, and the old connections are cut. After a decline, or without a reply for 2 minutes, the other person keeps it and you are told.

When the device is released while you wait, you are the next one.

### If adb has another name

Some PCs block a program called `adb`. Open **Settings** in the proxy and type the name that works there, such as `adbd` or `adb1`, or a full path. The proxy uses it for everything, scrcpy included, and the commands it shows use that name. If your IT department blocks adb on purpose, ask them first.

### Screen with scrcpy

- **Open screen** on the page or in the tray menu opens the device in [scrcpy](https://github.com/Genymobile/scrcpy).
- **Keep the screen open** (page, settings and tray menu) opens scrcpy when you take the device, after a restart or a loose cable, and also when you close the window by mistake. To close it for good, press **Close screen** on the page.
- **Open again** replaces the window with a new one, for when it hangs.
- After a restart the proxy waits until Android has started, up to 5 minutes, and then opens the screen.
- The proxy checks the connection all the time, shows it, and tells you when the device is gone and when it is back.
- Watching does not count as activity, touching does. Choose **I am still using it** when you only watch.

scrcpy is free (Apache 2.0) and not part of this package. When it is in the PATH, the proxy finds it. Otherwise set its path in **Settings**. Or do it once for all: unpack the Windows release into `downloads/scrcpy-windows/` next to the server (Linux: `downloads/scrcpy-linux/`), and every proxy download contains it.

## When a device is released

Whatever comes first:

| Reason | Default | Setting in `server.json` |
|---|---|---|
| The chosen time is over | 60 minutes, up to 480 | `lease.default_minutes`, `lease.max_minutes` |
| No activity | 5 minutes | `lease.idle_minutes`. A member can choose another value up to `lease.max_idle_minutes` |
| The user releases it | | |

`max_idle_minutes: 0` removes the limit, and then `0` as idle time means never. Restart the server after a change.

One minute before the end, or before an idle release, the proxy shows a notification of the system. Its button opens the page of the proxy, where the user adds time or keeps the device. On release the server cuts the connection, also when a command is running.

**Activity** is what goes through the tunnel: commands, output, installs, files, touches of scrcpy. `activity.quiet` lists services that do not count, such as logcat of an open Android Studio. `activity.busy` lists work that keeps the device as long as it runs, even when it prints nothing, such as `am instrument`. Traffic that adb encrypts (wireless debugging with a pairing code) cannot be read: there only what the computer sends counts, so choose a longer idle time for long tests.

A restart of the server or of the proxy keeps the leases.

## Good to know

- Programs on the test machine, such as UI Match, use its devices directly. The hub does not see or stop them.
- `adb reverse` and `adb tcpip` are refused for USB devices, because they would act on the test machine or cut the device off. `adb forward` works.
- There is no login. Names are what members type, so keep the server inside the company network.
- Only the tab Devices has a backend. Flash, images, tests and schedule still exist only as the demo of the frontend, so the server hides them (`tabs`).
- The local address of a device stays the same on each computer: 127.0.0.1:15555, 15557 and so on.
- Settings of the proxy: `%AppData%\device-hub\proxy.json`, log next to it. On Linux `~/.config/device-hub/`. `-no-tray` runs it without an icon.
- Linux desktops show the icon only with StatusNotifier support (GNOME needs the AppIndicator extension). The page works without it. There is no macOS build.

## Code

| Folder | What |
|---|---|
| `internal/lease` | all rules of who has a device, behind one lock |
| `internal/adb` | talks to the adb of the test machine, answers a member's adb for a USB device, reads adb packets to find activity |
| `internal/server` | API, tunnel, web page, downloads |
| `internal/proxy` | connection to the server, local ports, adb, scrcpy, local page |
| `cmd/` | the two programs, and the tray menu |
| `../src/proxy` | the page of the proxy, made of the same pieces as the web page |

`go test -race ./...` runs the tests. Libraries: coder/websocket (ISC), fyne.io/systray (Apache-2.0), gen2brain/beeep (BSD-2-Clause) and what they need (MIT, BSD). All texts are in `release/LICENSES.txt`.
