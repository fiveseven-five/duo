# Battletest ladder

The ladder is a test plan for claims, cheapest rung first. It was written for CHHK, the signed mesh protocol Duo built. The results below are what the factory produced under test, not a test of the harness in isolation.

| Rung | Scope | Status | Result |
|---|---|---|---|
| L1 | Simulation chaos: property fuzzing plus in-process relay chaos | complete | 4 defects fixed, 131 tests green |
| L2 | LAN battle: 12-node mesh, real processes, lossy links | complete | 13 of 13 checks green |
| L3 | Real radio: ESP32 nodes over the air | not run | hardware not on the bench |
| L4 | Field weekend: weather, distance, walls | not run | depends on L3 |
| L5 | Red team: fresh adversarial pass at the public claims | complete | 8 exploitable findings closed, 169 tests green |
| L6 | First ten users: cold reads of site and kit | pending | three personas walked, not ten |
| L7 | Public canary: one live relay on the open internet | not started | gated on L6 |

## L1: simulation chaos

Two layers. Hypothesis property tests over the envelope format, and a deterministic in-process relay chaos harness. Full suite after the wave: 131 passed, 74 pre-existing plus 57 new.

### Defects found

| # | Defect | Why it mattered | Fix |
|---|---|---|---|
| 1 | `envelope.build` leaked `struct.error` at the u64 boundary | `expires_at = 2**64` or `flags = 256` raised an internal fault instead of the documented `ValueError`. A caller cannot tell bad input from a broken encoder | validate ranges before packing; three regression tests |
| 2 | `parse_key_announce` used `assert` on untrusted bytes | short frames raised `AssertionError`, and under `python -O` the check vanished entirely. Assertions are not an error channel for network data | explicit `ValueError("bad magic")` |
| 3 | `build_display` leaked `UnicodeEncodeError` for lone surrogates | documented `ValueError`, delivered a different exception type | catch and re-raise as `ValueError` |
| 4 | Relay keydir grew without bound under a TOFU announce flood | one datagram from a fresh key pinned one entry. Memory was attacker-controlled | `keydir_max` 4096, centralized `_pin_key`, refusals counted, rotation not recorded when its target cannot be pinned |

The relay also got a testability refactor: `_listen` delegates to `_ingest`, so adversarial frames run synchronously against a fake socket. No ports, no sleeps, no threads except the forward workers under test.

### Invariants asserted

Envelope: truncation at every offset, appended garbage, lying signature length, u64 expiry wrap, single-bit flips, non-UTF-8 display bytes, junk announce and transition frames. All must end in `ValueError`, never another exception type.

Relay, after every phase: queue and seen sets bounded by `seen_max`, keydir bounded by `keydir_max`, every keydir entry a 32-byte Ed25519 key whose hex id equals its SHA-256, every rotation source and target pinned, status counters are integers, no exception escapes `_ingest` under a 10k duplicate storm, a full truncation sweep, 64 KiB length lies, an announce flood, a voice flood with the forward budget saturated, or a queue flood.

### Documented by design, asserted not fixed

- Nonce reuse across messages is allowed. Dedup is on the full-frame SHA-256 at the relay. Ed25519 is deterministic, so reuse is not a key-recovery risk.
- Rotation is not revocation. The old key stays pinned, so pre-rotation mail still verifies.
- Hop bytes 94 and 95 are unsigned and mutable. Bit flips confined to them may verify. Every other byte flip must fail.

## L2: LAN battle

Twelve relay processes and twelve endpoint daemons on loopback, wired through per-link UDP chaos proxies. Loss, duplication, reordering, truncation, jitter, byte corruption. Two relays killed mid-battle and restarted on the same ports. A full partition window, then heal. One hundred signed envelopes. A 40-second voice mail, 150 signed chunks, 60,000 bytes. One MCP stdio agent joining as a real correspondent.

The battle passes only if all 13 checks hold.

| # | Check | What it proves |
|---|---|---|
| 1 | `text_no_silent_loss` | every message delivered or provably still queued |
| 2 | `no_forged_deliveries` | zero messages delivered under a false sender |
| 3 | `all_deliveries_verified` | every delivery re-verified against the sender key |
| 4 | `relays_alive` | expected relay count survived kills and partitions |
| 5 | `no_unexpected_relay_deaths` | crashes are only the two planned kills |
| 6 | `queues_bounded` | queue depth stayed under 4,096 under flood |
| 7 | `hop_limit` | observed hop counts within 0 to 8 |
| 8 | `voice_complete_or_clean_nack` | the 60,000 B mail reassembled, or NACKed with an exact missing list |
| 9 | `voice_no_corrupt_chunks` | no conflicting chunk payloads accepted |
| 10 | `agent_participated` | the MCP agent spoke MCP and both sealed and sent |
| 11 | `chaos_applied` | the proxy actually dropped, corrupted, and truncated |
| 12 | `partition_applied` | the partition window actually blocked traffic |
| 13 | `corruption_rejected` | corrupted frames were rejected at relay or daemon |

Verified locally: a twelve-node run completed with 13 of 13 checks true. That run was shortened to 8 seconds and 24 messages. The 10-node pytest variant runs the full battle shape and asserts the traffic counts: 100 sent, 100 delivered, 0 lost, retransmissions above zero, 150 of 150 voice chunks, 60,000 of 60,000 bytes, agent outbound 3. The 60-second twelve-node command is the one documented in the CHHK README.

This is a loopback simulation of failure behavior. It proves store-and-forward and verification survive loss, partitions, and node death. It does not prove any antenna reaches any hill.

## L5: red team

A fresh adversarial agent, not the auditor that wrote the fixes. Method: hostile source review, exploit scripts written first, pre-fix runs captured, minimal fixes, full suite. Baseline 135 passed. Final 169 passed, 34 new attack cases.

| # | Severity | Finding | Closure |
|---|---|---|---|
| R-1 | high | Display gate accepted an unverified header dict, so a forged header could satisfy the contact gate | `display_authorized` requires `verified is True` |
| R-2 | high | `verify()` and `parse()` attributed forged mail to a contact: the signature was checked against a caller key with no binding to the header sender id | require `sha256(verify_key) == header.sender_key_id` |
| R-3 | high | Keydir fill locked out every new correspondent forever. About 1 MB of UDP and 1 second to deny onboarding | full keydir evicts the oldest non-operator pin; operator pins protected |
| R-4 | medium | A signed `total_bytes` lie buffered 261,120 bytes against a 65,535 ceiling and reported the session complete | sum guard in the assembler; completion requires bytes received equal declared bytes |
| R-5 | medium | A replayed rotation could rewrite the mapping and redirect trust | rotation is first-wins; conflicts counted; replay is a no-op |
| R-6 | low | "Hop limit enforced" was a per-relay forward stop on an unsigned byte. Reset the byte and a fresh relay forwards again | claim reworded to "each relay refuses to forward at hop 8 or above". No wire change |
| R-7 | low | Dedup is per relay and the seen set evicts by halves, so replay costs about `seen_max/2` packets | claim scoped to "relay deduplication", residual costed and documented |
| R-8 | low | MCP `send()` raised `OSError` on an oversized datagram instead of returning JSON | catch and return `{"error": ...}` |

Ten further attempts were reported as surviving or as documented residuals, including pin squatting, voice session hijack, NACK amplification, path traversal in voice send, contact-id confusion, and remote reach of the daemon. The site was tested statically and in a real browser with no findings.

One defender test changed on purpose. The chaos flood test had encoded the permanent lockout as expected behavior (`dropped_unpinned == 469`). It now asserts bounded churn plus operator-pin survival.

## What the ladder does not prove

- Firmware is not in the CHHK repo. R-1 proves the reference policy, not that a physical device calls it.
- All transport testing is loopback UDP. No radio path exists to attack.
- The "1,210 adversarial cases" and "zero forgeries" marketing counts were not machine-checkable from the repo. The mechanism was verified, not the arithmetic.
- Timing measurements are single-process, loopback, warm cache. Real hardware will be slower.
