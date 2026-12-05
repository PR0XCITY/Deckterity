# Security policy

## Reporting a vulnerability

Please report security issues privately through GitHub's **Report a vulnerability** button on the repository's Security tab. Do not open a public issue.

Include the affected version, steps to reproduce, and the impact you expect. You should get a reply within 7 days. Please allow up to 90 days for a fix before you disclose publicly.

## Supported versions

Only the latest release gets security fixes.

| Version | Supported |
|---|---|
| latest release | yes |
| older releases | no |

## Design guarantees

- **Mutual TLS on every session.** The phone pins the PC's public key, and the PC accepts only client certificates it issued itself, for devices that are not revoked.
- **Pairing needs a human.** Tokens are single use and valid for 120 s, failures are capped at 3, and the 6-digit SAS must be approved on the PC.
- **The phone cannot choose what runs.** It sends item ids and bounded values only. The PC resolves every action from its own `deck.toml` against a fixed allowlist.
- **Strict input handling.** Every inbound message is validated by a strict schema, with a 4 KB frame cap, rate limits, a session cap and handshake timeouts.
- **Remote input is off by default** and enforced on the server.
- **Revocation is fast.** A revoked device is disconnected within 2 seconds.
- **Keys stay protected.** The PC's private keys are sealed with Windows DPAPI. The phone's key never leaves the Android Keystore.
- **No secrets in logs or errors.** No tokens, keys, certificates or typed text appear in logs. Clients receive error codes only.
- **No dynamic execution.** No `shell=True`, `eval`, `exec`, `pickle` or string-built SQL.

See [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md) for threats, mitigations and residual risk.
