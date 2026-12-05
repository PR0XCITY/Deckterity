# Architecture

## Components

```mermaid
flowchart LR
    subgraph Phone[Android phone]
        UI[Compose UI<br/>deck, trackpad, settings]
        KS[(Android Keystore<br/>client key)]
        DS[(DataStore<br/>pin, cert, host)]
    end
    subgraph PC[Windows PC]
        AG[Agent session server<br/>tray, or deckterity run]
        PR[Pairing server<br/>editor, or deckterity pair]
        ED[deckterity editor]
        DK[(deck.toml)]
        DB[(deckterity.db)]
        PK[(pki/ DPAPI sealed)]
        BE[Windows backend<br/>keys, audio, apps, radios, OBS]
    end
    UI -- "wss :47821 /v1 mTLS<br/>ids and values only" --> AG
    UI -- "wss :47822 /pair<br/>pinned TLS, 120 s" --> PR
    ED -- writes --> DK
    DK -- hot reload --> AG
    AG --> BE
    AG --- DB
    PR --- DB
    AG --- PK
    PR --- PK
    UI --- KS
    UI --- DS
```

## Pairing

```mermaid
sequenceDiagram
    actor U as User
    participant P as Phone
    participant A as Agent (deckterity pair)
    A->>A: create token (16 bytes), open :47822 for 120 s
    A-->>U: QR with host, ports, SPKI pin, token
    U->>P: scan QR
    P->>P: generate P-256 key in Keystore
    P->>A: TLS connect, check leaf SPKI against pin
    P->>A: pair {token, name, spki, sig over label, token and pin}
    A->>A: check token (constant time, unused, not expired), signature, curve
    A->>P: pair_pending {sas}
    P-->>U: show SAS
    A-->>U: Approve name with code SAS? [y/N]
    U->>A: y
    A->>A: issue client cert (CN = device id), store fingerprint
    A->>P: pair_ok {device_id, cert}
    P->>P: save pin, cert, host
```

Any failed check returns `pair_denied` and counts an attempt. Pairing closes after one success, 3 failures, or 120 s.

## Session

```mermaid
sequenceDiagram
    participant P as Phone
    participant A as Agent (deckterity run)
    participant B as Windows backend
    P->>A: mTLS connect :47821 /v1 (client cert, pinned server)
    A->>A: cert fingerprint and CN match a non-revoked device
    P->>A: hello {v: 1} within 5 s
    A->>P: welcome {device_id, caps, layout}
    A->>P: state {changed keys}
    P->>A: press {id, seq}
    A->>A: rate limit, look up id in deck.toml
    A->>B: run the bound action
    B-->>A: done
    A->>P: ack {seq, ms}
    Note over A,P: deck.toml edited, then layout {...} pushed
    Note over A,P: device revoked, then close 1008 within 2 s
```
