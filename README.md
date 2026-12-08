# Deckterity

Turn an old Android phone (no root) into a secure, Stream Deck style control panel for your Windows PC.

<!-- Demo GIF: replace with docs/media/demo.gif -->
> **Demo GIF goes here**

| Deck | Trackpad | Settings | PC editor |
|---|---|---|---|
| <!-- docs/media/deck.png --> *screenshot* | <!-- docs/media/trackpad.png --> *screenshot* | <!-- docs/media/settings.png --> *screenshot* | <!-- docs/media/editor.png --> *screenshot* |

## How it works

```mermaid
flowchart LR
    P[Android phone<br/>Compose app, Keystore key] -- "mTLS WebSocket<br/>item ids and values only" --> A[Windows agent<br/>tray icon]
    P -. "QR + SAS pairing<br/>pinned TLS, 120 s" .-> Q[Pair a phone<br/>in the editor]
    E[deckterity editor] -- writes --> D[(deck.toml)]
    D -- hot reload --> A
    A --> W[Windows: media keys, volume, mic,<br/>apps, scripts, Wi-Fi, Bluetooth, OBS]
```

The phone never sends commands. It sends the id of the button you pressed, and the PC looks up what that button does in its own `deck.toml`. More detail in [docs/architecture.md](docs/architecture.md).

## Setup

Download `deckterity.exe` and `deckterity.apk` from the [latest release](https://github.com/PR0XCITY/Deckterity/releases/latest), install the APK on the phone, then on the PC:

```powershell
.\deckterity.exe             # opens the editor and starts Deckterity in the background
.\deckterity.exe shortcut    # adds "Deckterity" to the Start Menu and Desktop
```

Opening Deckterity is all you need. It starts the agent in the background, so the phone connects on its own, and opens the editor, where you can:

- **Pair a phone**: shows the QR code. Scan it with the app, check that both screens show the same code, then press Approve.
- Add buttons, apps and scripts. Saved changes show up on the phone right away.

Closing the editor leaves the agent running in the taskbar tray, so the phone stays connected. Right-click the tray icon for **Open editor**, **Start with Windows** and **Quit**.

Only one agent runs at a time. The terminal commands (`pair`, `run`, `editor`, `devices`, `revoke`) still work for headless use.

### No Wi-Fi? Use the hotspot or a cable

The phone and PC only need a direct link, not a router:

- **PC hotspot**: turn on Mobile Hotspot in Windows and join it from the phone.
- **USB cable**: turn on **USB debugging** on the phone (Developer options), plug it in and allow this PC once. Deckterity opens a private tunnel through the cable by itself, so there is nothing else to switch on. It needs `adb` from the Android platform tools; set `DECKTERITY_ADB` if it is not on `PATH` or in the Android SDK folder. If the phone shows as `offline` in `adb devices`, try another port or cable: some USB-C ports and cables do not carry a stable data link.
- **USB tethering** also works, without developer options: turn it on in the phone's Hotspot & tethering settings.

Pairing and reconnecting work the same on all of them. The app finds the PC on whichever link it shares with it, and checks the PC's pinned certificate before it trusts it.

From source: `cd agent; uv sync; uv run deckterity`, then build the app with `cd android; ./gradlew assembleDebug`.

## deck.toml guide

The deck lives in `%APPDATA%\Deckterity\deck.toml`. The editor writes it for you, but you can also edit it by hand. Every save is validated, and a broken file never replaces the last good deck.

```toml
[[page]]
id = "main"          # lowercase letters, digits, _
title = "Main"
cols = 4             # 1 to 8
rows = 3             # 1 to 8

[[page.item]]
id = "pp"            # unique across all pages
kind = "button"      # button, slider or tile
label = "Play/Pause"
icon = "play_pause"  # optional
action = "media.play_pause"
row = 0
col = 0              # w and h default to 1

[[page.item]]
id = "vol"
kind = "slider"
label = "Volume"
action = "volume.set"
state = "audio.master"
row = 0
col = 3
h = 3

[[page.item]]
id = "spotify"
kind = "button"
label = "Spotify"
action = "app.open_store"
row = 1
col = 0

[page.item.args]
app_id = "SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify"
```

| Action | Kind | Args |
|---|---|---|
| `media.play_pause`, `media.next`, `media.prev` | button | |
| `volume.up`, `volume.down`, `volume.mute` | button | |
| `volume.set` | slider | |
| `mic.toggle` | button | |
| `app.mute_toggle` | button | `process = "spotify.exe"` |
| `app.launch` | button | `path = "C:\\Program Files\\App\\app.exe"` |
| `app.open_store` | button | `app_id = "<PackageFamilyName>!<AppId>"` |
| `script.run` | button | `name = "backup.ps1"` (from `%APPDATA%\Deckterity\scripts`) |
| `url.open` | button | `url = "https://..."` (https only) |
| `keys.hotkey` | button | `combo = "ctrl+shift+m"` |
| `bluetooth.toggle`, `wifi.toggle` | button | |
| `obs.scene` | button | `name = "Gaming"` |
| `obs.record_toggle`, `obs.stream_toggle` | button | |
| `system.lock` | button | |

States show live values. Buttons take `bool` states (`audio.mic_muted`, `obs.recording`, `obs.streaming`, `radio.bluetooth`, `radio.wifi`) and light up when on. Sliders take `audio.master`. Tiles show any state: `media.now`, `sys.cpu`, `sys.ram`, `audio.master`, `obs.scene`.

Check a file by hand with `deckterity check-config`.

## Security

- Mutual TLS with a pinned server key, and pairing by QR plus a 6-digit code you approve on the PC.
- The phone sends ids and bounded values only, and actions come from an allowlist on the PC.
- Remote mouse and keyboard are off until you run `deckterity grant <id> remote-input on`.
- `deckterity devices` lists paired phones, and `deckterity revoke <id>` cuts one off within 2 seconds.

Read [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md) for the full STRIDE analysis, and [SECURITY.md](SECURITY.md) to report a vulnerability.

## Metric

Press-to-ack latency over LAN, measured on the phone's Settings screen (200+ presses, exported as CSV), plus agent-side processing time from the audit log (`action` events, `ms` field).

| Phone | PC | Network | Presses | p50 (ms) | p95 (ms) | Agent p50 (ms) |
|---|---|---|---|---|---|---|
| | | | | | | |

## License

MIT
