# Deckterity Spec v1

## 1. Overview

Two parts on the same LAN:

- **Agent** (Windows PC): owns the PKI, the device registry, the deck layout and every action. Runs a mTLS WebSocket server.
- **Phone app** (Android, no root): shows the deck, sends presses, shows live state. Holds a non-exportable client key in Android Keystore.

Threat posture: the phone is untrusted-ish. A fully compromised paired phone must only be able to press buttons the PC owner configured, unless the owner explicitly granted `remote_input`.

## 2. Repo layout

```
README.md  SECURITY.md  LICENSE (MIT)  .env.example  .gitignore  .pre-commit-config.yaml
docs/SPEC.md  docs/THREAT_MODEL.md  docs/architecture.md
agent/pyproject.toml  agent/uv.lock  agent/config.example.toml
agent/src/deckterity/
  cli.py  settings.py  log.py  pki.py  store.py  pairing.py  protocol.py  server.py
  ratelimit.py  config.py  discovery.py  sas.py
  actions/registry.py  actions/backend.py  actions/fake.py  actions/windows.py  actions/obs.py
  state/hub.py  state/windows.py  state/obs.py
agent/tests/  agent/tests/fixtures/
android/  (single :app module; packages: pairing, net, deck, ui, store)
.github/workflows/ci.yml  .github/workflows/release.yml  .github/dependabot.yml
```

## 3. Settings, PKI, storage

Env vars (all optional, see `.env.example`): `DECKTERITY_HOME` (default `%APPDATA%\Deckterity`), `DECKTERITY_BIND` (default `0.0.0.0`), `DECKTERITY_PORT` (47821), `DECKTERITY_PAIR_PORT` (47822), `OBS_WS_URL` (default `ws://127.0.0.1:4455`), `OBS_WS_PASSWORD`, `DECKTERITY_LOG_LEVEL` (info).

PKI, created on first run in `DECKTERITY_HOME/pki/`, all ECDSA P-256:

- CA: self-signed, 10 years, CN `Deckterity CA <pc name>`, basicConstraints CA true, pathlen 0.
- Server cert: signed by CA, 2 years, SAN DNS `deckterity.local`, EKU serverAuth.
- Client certs: signed by CA, 1 year, CN = device uuid, EKU clientAuth, built from the phone's submitted public key.
- Private keys at rest: Windows DPAPI (CurrentUser) via pywin32. Non-Windows (tests, CI): raw PEM with file mode 0600 and a logged warning.

SQLite `DECKTERITY_HOME/deckterity.db`, WAL mode, parameterized queries only:

```
devices(id TEXT PK, name TEXT, cert_fp TEXT UNIQUE, created_at INT, last_seen INT,
        revoked INT DEFAULT 0, remote_input INT DEFAULT 0)
```

`cert_fp` = lowercase hex SHA-256 of the client cert DER.

## 4. Pairing protocol

Started by `deckterity pair`. Opens a TLS WebSocket listener on `DECKTERITY_PAIR_PORT` for 120 s (server auth only, client certs not requested), path `/pair`. Closes after one successful pairing, 3 failed attempts, or timeout.

QR shown in terminal (ASCII, scannable) and as a PNG window if a display is available:

```
deckterity://pair?v=1&h=<comma separated IPv4 addresses of the PC, preferred first, at most 8>&p=<pair port>&m=<main port>&fp=<b64url sha256(server SPKI DER)>&t=<b64url 16 random bytes>&n=<urlencoded pc name>
```

Flow:

1. Phone parses QR, rejects anything malformed. Generates EC P-256 key in Android Keystore (alias `deckterity_client`, SIGN, SHA-256, StrongBox if available with fallback).
2. Phone connects over TLS and accepts the server only if SHA-256 of the leaf SPKI equals `fp` (constant-time compare).
3. Phone sends `{"type":"pair","v":1,"token":<b64url>,"name":<1..40 chars [A-Za-z0-9 _-]>,"spki":<b64 DER>,"sig":<b64 DER ECDSA>}`.
   `sig` signs `b"deckterity-pair-v1" || token_bytes || sha256(server_spki_der)`.
4. Agent checks: token matches (hmac.compare_digest), unused, not expired; signature valid; key is P-256. Any failure: `{"type":"pair_denied"}`, close, count a failed attempt.
5. Agent computes SAS and sends `{"type":"pair_pending","sas":"123456"}`. Both screens show the SAS. Terminal asks `Approve <name> with code 123456? [y/N]` with a 60 s timeout.
6. On `y`: issue the client cert, insert the device, reply `{"type":"pair_ok","device_id":<uuid>,"cert":<b64 DER>}`. Otherwise `pair_denied`.
7. Phone stores host, ports, `fp`, PC name and client cert DER in DataStore. Nothing secret leaves the Keystore.

SAS (in `sas.py` and the Android equivalent):

```
h = SHA-256(b"deckterity-sas-v1" || server_spki_der || client_spki_der || token_bytes)
sas = str(int.from_bytes(h[0:4], "big") % 1_000_000).zfill(6)
```

Phase 1 generates a fixed cross-language test vector (fixed keys + token, expected SAS) into `agent/tests/fixtures/sas_vector.json`. The Android unit test uses the same values copied into its test resources.

## 5. Session protocol

`wss://<host>:<DECKTERITY_PORT>/v1`. Server TLS context: `CERT_REQUIRED`, trust = CA only, min TLS 1.2, ciphers `ECDHE+AESGCM:ECDHE+CHACHA20`, TLS 1.3 preferred. After handshake, the agent reads the peer cert (`ssl_object.getpeercert(binary_form=True)`), computes `cert_fp` and requires a non-revoked device row. Otherwise close with 1008.

Limits: `max_size` 4096 bytes, open timeout 5 s, ping interval 10 s, ping timeout 10 s, at most 4 live sessions total, one per device (a new session replaces the old one). Revocation closes that device's live session within 2 s (registry cache refresh every 1 s).

Client to agent (pydantic, `extra="forbid"`, strict types):

| type | fields | notes |
|---|---|---|
| hello | v:1, app:str<=20 | must be first, within 5 s |
| press | id:str<=32, seq:int>=0 | item must be a button |
| slider | id:str<=32, value:int 0..100, seq | item must be a slider |
| pointer | dx:int -200..200, dy:int -200..200 | needs remote_input |
| click | b:"left" or "right" | needs remote_input |
| scroll | dy:int -20..20 | needs remote_input |
| text | s:str 1..256 | needs remote_input; content never logged |
| ping | t:int | agent echoes as pong |

Agent to client: `welcome {device_id, caps:{remote_input}, layout}`, `layout {...}` (on hot reload), `state {key: value, ...}` (only changed keys), `ack {seq, ms}` (sent after the action finished; ms = agent-side processing time), `pong {t}`, `error {code, seq?}`.

Error codes: `bad_message`, `unknown_item`, `forbidden`, `rate_limited`, `action_failed`.

Rate limits (token bucket per session): press+slider 20/s burst 40; pointer+scroll 150/s; click 10/s; text 5/s. Over limit: `rate_limited`. Over limit continuously for 3 s: close 1008.

Layout sent to the phone contains no action names or args:

```
{"pages":[{"id","title","cols","rows","items":[{"id","kind":"button|slider|tile","label","icon","state","row","col","w","h"}]}]}
```

## 6. Deck config and actions

`DECKTERITY_HOME/deck.toml`, created from `agent/config.example.toml` on first run (3 items: play/pause, mic toggle, volume slider). Hot reloaded with watchdog: valid change pushes `layout` to all sessions; invalid change keeps the old config and logs the error.

```toml
[[page]]
id = "main"
title = "Main"
cols = 4
rows = 3

[[page.item]]
id = "pp"
kind = "button"
label = "Play/Pause"
icon = "play_pause"
action = "media.play_pause"
row = 0
col = 0

[[page.item]]
id = "vol"
kind = "slider"
label = "Volume"
action = "volume.set"
state = "audio.master"
row = 0
col = 3
h = 3
```

Validation: ids match `^[a-z0-9_]{1,32}$` and are unique; icon matches `^[a-z_]{1,32}$` (phone falls back to a generic icon); items inside the grid, no overlaps; w and h default 1; max 8 pages, max 48 items per page, cols and rows 1..8; action exists in the registry and `args` match its pydantic schema; `kind` fits the action (sliders only for slider actions).

Action registry (actions run through a `Backend` interface; `FakeBackend` records calls for tests; `WindowsBackend` is real):

| action | kind | args | implementation |
|---|---|---|---|
| media.play_pause, media.next, media.prev | button | none | SendInput VK_MEDIA_* |
| volume.up, volume.down, volume.mute | button | none | SendInput VK_VOLUME_* |
| volume.set | slider | none | pycaw master scalar |
| mic.toggle | button | none | pycaw default capture endpoint mute |
| app.mute_toggle | button | process:str | pycaw sessions matched by exe name |
| app.launch | button | path:str | absolute path that exists, checked at load; `subprocess.Popen([path], shell=False)` |
| keys.hotkey | button | combo:str | parsed to VK codes at load, e.g. `ctrl+shift+m`; unknown keys fail validation |
| url.open | button | url:str | https only, checked at load |
| obs.scene | button | name:str | obsws-python |
| obs.record_toggle, obs.stream_toggle | button | none | obsws-python |
| system.lock | button | none | LockWorkStation |

Remote input (pointer, click, scroll, text) uses SendInput and is allowed only when the device row has `remote_input = 1`, set with `deckterity grant <id> remote-input on`. Default off.

## 7. State providers

`StateHub` polls providers every 1 s and pushes only changed keys. Keys: `audio.master` (0..100), `audio.mic_muted` (bool), `media.now` ({title, artist}, GSMTC), `sys.cpu`, `sys.ram` (0..100, psutil), `obs.scene` (str), `obs.recording`, `obs.streaming` (bool). A provider that fails is disabled with one logged warning and retried every 30 s. OBS is optional: if it is unreachable, its keys are absent.

## 8. Discovery

The agent advertises `_deckterity._tcp.local.` via zeroconf on the main port with TXT `v=1`, `fp=<first 16 chars of fp>`. The phone tries its last known host first, then NSD discovery filtered by the `fp` prefix. Identity is still enforced by the full pin, so a spoofed advert only fails.

## 9. Android app

- Package `com.pr0xcity.deckterity`. Dark Material 3 theme. Single activity, Compose navigation: Pair, Deck, Trackpad, Settings.
- Network: OkHttp WebSocket with a custom `X509TrustManager` that accepts only a leaf whose SPKI SHA-256 equals the stored pin and whose validity dates are current, plus a hostname verifier that defers to the pin. A custom `X509KeyManager` returns the Keystore private key plus the stored client cert. TLS 1.2+ only.
- `network_security_config`: cleartext not permitted. `allowBackup=false`. Permissions: INTERNET, ACCESS_NETWORK_STATE, CAMERA, CHANGE_WIFI_MULTICAST_STATE.
- Deck screen: immersive full screen, `FLAG_KEEP_SCREEN_ON`, grid from layout, horizontal pager for pages, haptic on press, buttons show active state when their bool state key is true, `tile` items render text state (now playing, cpu), vertical sliders send at most 20 updates/s.
- Trackpad screen: shown only if `caps.remote_input`. One-finger drag = pointer, tap = left click, two-finger tap = right click, two-finger drag = scroll, text field sends on submit.
- Reconnect: exponential backoff 0.5 s to 10 s, last host then NSD.
- Settings: PC name, short fingerprint, connection status, latency p50 and p95 over the last 200 acked presses (RTT from send to ack), export latency CSV via the share sheet, re-pair, forget pairing (deletes the Keystore key).

## 10. Security checklist (final review must tick every line)

- [ ] mTLS on the main port; pin on the phone; no trust-all code anywhere
- [ ] pairing token single use, 120 s window, constant-time compare, 3 attempts max, SAS confirmed on the PC
- [ ] proof of possession verified before issuing a cert
- [ ] phone sends ids and bounded values only; no action names or args over the wire
- [ ] strict pydantic models, 4 KB frame cap, rate limits, session caps, handshake timeout
- [ ] revoked device dropped within 2 s
- [ ] remote_input off by default and enforced server side
- [ ] no shell=True, eval, exec, pickle, string SQL
- [ ] private keys DPAPI protected on Windows; Keystore key non-exportable on the phone
- [ ] logs: structured JSON, audit events (pair_started, pair_completed, pair_denied, session_open, session_closed, action, revoked, rate_limited), no secrets, no text content
- [ ] client errors are codes only

## 11. Tests

Agent unit: pki (chain verify, EKUs, expiry), store, sas (vector), pairing (happy path, expired token, reused token, bad sig, wrong curve, denied SAS, attempt cap), config validation (each rule), ratelimit, protocol models (reject extras, bounds), registry with FakeBackend. Agent integration (real TLS on 127.0.0.1, temp home): pair then connect then press gives ack and FakeBackend call; no client cert rejected; cert from another CA rejected; revoked mid-session closed within 2 s; remote_input denied by default and allowed after grant; hot reload pushes layout; oversize frame closes. Coverage of 80% or more on non-Windows modules.

Android unit: QR parser (valid, wrong scheme, missing field, bad fp length), pin trust manager (match, mismatch, expired), message codec round trip, SAS vector, latency percentile math.

## 12. CI and release

`ci.yml` on push and PR: agent job (ubuntu, the full agent check command), agent-windows job (install, import every module, registry builds with WindowsBackend constructed but not invoked), android job (JDK 17, gradle command), security job (gitleaks, `semgrep ci` with p/default p/python p/kotlin p/secrets, Trivy fs HIGH and CRITICAL failing the build, pip-audit). Dependabot for pip/uv, gradle and github-actions, weekly.

`release.yml` on tag `v*`: PyInstaller onefile `deckterity.exe` on windows-latest; signed release APK from secrets `ANDROID_KEYSTORE_B64`, `ANDROID_KEYSTORE_PASSWORD`, `ANDROID_KEY_ALIAS`, `ANDROID_KEY_PASSWORD`; `SHA256SUMS.txt`; upload all to the GitHub Release.

## 13. Metric

Resume metric: p50 and p95 press-to-ack latency over LAN from the Settings screen (200+ presses), plus agent-side processing ms from the audit log.
