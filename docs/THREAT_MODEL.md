# Threat model

Deckterity lets a paired Android phone trigger a fixed set of actions on a Windows PC over the local network. The assets worth protecting are the PC (input injection, app and script launch), the agent's CA and server keys, the phone's client key, and the pairing token.

**Trust boundaries:** the LAN between phone and PC, the pairing window, the session socket, and `deck.toml` (written only by the PC user, directly or through the editor).

## STRIDE

| # | Threat | Asset | Mitigation | Residual risk |
|---|---|---|---|---|
| S1 | Attacker on the LAN impersonates the PC to the phone | Phone session, typed text | Phone pins SHA-256 of the server SPKI from the QR and accepts nothing else. No trust-all code, no cleartext. | Someone who reads the QR off screen during the 120 s window can learn the pin. They still need the token and SAS approval. |
| S2 | Attacker pairs a rogue phone | PC control | Single-use 16-byte token, 120 s window, constant-time compare, 3 failed attempts close pairing, 6-digit SAS confirmed by the user on the PC. | A user who approves without comparing the SAS. |
| S3 | Attacker connects to the session port without a cert | PC control | mTLS with `CERT_REQUIRED` and trust limited to the agent CA. Cert fingerprint and CN must match a non-revoked device row. | None known. |
| T1 | Tampering with messages in transit | Actions, text | TLS 1.2+ with ECDHE AEAD ciphers on both ports. | None known. |
| T2 | Phone sends crafted actions or arguments | PC (arbitrary execution) | The phone sends only item ids and bounded values. Actions and args are resolved on the PC from `deck.toml` and validated against an allowlist with strict pydantic models. No `shell=True`, `eval`, `exec` or `pickle`. Scripts must sit in the agent's `scripts` folder and match a strict name pattern. Store apps launch only by a validated app id. | Whatever the PC user puts in `deck.toml` or the scripts folder runs as that user. That is intended. |
| T3 | Tampering with keys or the device DB at rest | CA key, server key, device list | Private keys sealed with DPAPI (CurrentUser). Phone key lives in Android Keystore (StrongBox when available) and is non-exportable. | Malware running as the same Windows user (out of scope). |
| R1 | Disputed actions | Accountability | Structured JSON audit log: pair_started, pair_completed, pair_denied, session_open, session_closed, action (with agent ms), revoked, rate_limited. | Logs are local and writable by the same user. |
| I1 | Secrets or typed text leak into logs or errors | Tokens, keys, typed text | A log processor redacts secret fields. Typed text is logged as length only. Clients get error codes only, never stack traces. The OBS library logger is silenced. | A future code change could log a new secret under a new key name. Code review must catch it. |
| I2 | Layout reveals local paths or commands | App paths, script names | The layout sent to the phone contains no action names or args. | Labels and icons chosen by the user are visible on the phone. |
| I3 | Discovery reveals the PC on the LAN | Presence | mDNS advertises only the service name, port and public key fingerprint. | Anyone on the LAN can see that Deckterity is running. |
| D1 | Flooding the agent | Availability | 4 KB frame cap, 5 s open and hello timeouts, at most 4 sessions, per-session token buckets, close after 3 s of sustained flooding. Rate-limit events are audited once per episode. | A LAN attacker can still flood TCP below the TLS layer. |
| D2 | Large or broken `deck.toml` | Availability | 256 KB cap, full validation, and the last good deck stays live when a reload fails. | None known. |
| E1 | Paired phone uses remote input (mouse, keyboard) without consent | PC control | `remote_input` is off by default, enforced on the server, and toggled only from the PC CLI. Changes apply within 1 s. | Once granted, a phone can type anything the user could. |
| E2 | Lost or stolen phone keeps access | PC control | `deckterity revoke <id>` drops the live session within 2 s and refuses reconnects. | The window between loss and revoke (out of scope below). |

## Out of scope

- **Compromised PC.** Malware running as the Windows user can read DPAPI-sealed keys, edit `deck.toml`, and drive input directly.
- **Stolen unlocked phone before revoke.** Whoever holds an unlocked, paired phone can press its buttons until the device is revoked on the PC.
- Physical attacks on the phone's secure hardware, and supply-chain compromise of the OS or toolchain.
