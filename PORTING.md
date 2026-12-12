# Porting notes: Atomicals on Dogecoin

This note explains what it took to make Atomicals work on Dogecoin and why each change was made. It is informative: [spec.md](spec.md) is the rule. It is written for people and AI agents who implement Ðatomicals in another indexer or wallet, or who want to check that the port is faithful.

Atomicals was created by Arthur and the Atomicals contributors. The reference is atomicals-electrumx at commit `8df2374` (2025-03-27) and atomicals-js (both MIT). The port reuses two Doginals pieces: the committed-envelope lock and the bitwork grammar.

## 1. What Dogecoin lacks, and what replaces it

| Bitcoin feature Atomicals uses | Dogecoin | Replacement | Spec |
| --- | --- | --- | --- |
| Taproot script-path spend (`OP_IF "atom" … OP_ENDIF` in a tapscript) | No SegWit, no Taproot | P2SH scriptSig `"atom" <op> <chunks> <sig> <redeem>`, with the committed lock as the redeem | §4.1, §4.2 |
| Taproot commits to the script, so the content is fixed at commit time | A P2SH redeem can be anything that hashes right | The committed lock checks every push by equality or HASH160, so the redeem hash fixes the content | §4.1 |
| The spent output is a taproot output, which proves a commit happened | A bound-looking scriptSig could sit on a bare output | The spent output must be P2SH of the redeem, checked through a commit index of recent P2SH outputs | §4.3 rules 4, 5 |
| A tapscript can hold about 400 KB | Standard scriptSig is at most 1,650 bytes | Continuation inputs with op `+`, all spending outputs of the same commit tx, up to 63 | §4.4, §4.5 |
| Witness data is outside the txid, so bitwork grinds a nonce in a signed tx | Legacy txids include the scriptSig | Wallets re-sign on every try; reveals use `ALL|ANYONECANPAY` continuations and vary input 0's `nSequence` | §8.3 |
| 10-minute blocks | 1-minute blocks | All windows ×10: reveal 1000, names 30, payments 150 | §3 |
| Dust is 546 sats | Hard dust 0.001 DOGE, soft dust 0.01 DOGE | `mint_amount ≥ 100,000`; wallets keep atomicals on ≥ 0.01 DOGE outputs | §3, §15 |
| ASCII `atom` payment marker in `OP_RETURN` | ASCII `OP_RETURN` text is very common (Dogetags) | Binary `0xD3 0x01 kind id36`, allocated in the protocol-code registry | §10.5 |
| Upgrade heights added over time (`DMINT`, `COMMITZ`, `DENSITY`, …) | Greenfield | One activation height (6,479,550) with every upgrade on | §2 |

## 2. What Python quirks were pinned down

Upstream is a Python indexer. Some behaviour comes from Python itself, and a second implementation in another language would get it wrong by accident. The port writes each one down.

| Quirk | Upstream | Ðatomicals | Spec |
| --- | --- | --- | --- |
| CBOR decoding | `cbor2` defaults accept tags, non-shortest forms, non-text keys, duplicates, trailing bytes | Strict profile C1–C11 | §5.1 |
| `True == 1` | A boolean passes integer checks | Booleans are never integers | §5.1 |
| `if not value` | Falsy values mean "not set" | Kept, and listed: `null`, `false`, `0`, `0.0`, `""`, empty bytes/array/map | §5.1 |
| Regex rules | Any Python regex without parentheses, matched with `re.match` (prefix) | A small pattern language with full match | §10.6 |
| `$` before a trailing newline | Name regexes accept `"doge\n"` | Full match; invalid | Appendix A13 |
| `int()` on bitwork extensions | Accepts `+1`, ` 1`, `1_0` | 1–2 ASCII digits | Appendix A14 |
| Dict writes | A `dmt` mint overwrites same-token units transferred to output 0 | Kept on purpose (the mint replaces them) | §9.5 |

## 3. What was kept exactly

These are the same as upstream, and the reference cross-check (`reference/crosscheck_upstream.py`, 88/88 cases at v0.2.4) compares them with atomicals-electrumx directly:

- ids (`<commit txid>i<vout>`) and numbering;
- bitwork matching, perpetual bitwork with roll-over;
- `dft`/`dmt` rules, including mint ordering and caps;
- name ordering by commit and the 30-block window, with `commit_vout = 0` for names;
- the subname status walk, including the "pending previous candidate payment" case;
- one payment per transaction: only the first payment marker is read (fixed in v0.2.4);
- rule bitwork as a string match, and refusal of a rule with neither outputs nor bitwork;
- NFT routing (default, `x`, `y`, `z`, `sl`) and FT colouring (default fill, the restart rule, `y` skip, `z` custom);
- `mod` folding (set, delete with `$a`, scalars do not replace maps) and events;
- container `dmint` items with Merkle proofs, including the four leaf forms.

## 4. What was left out

The Atomicals Virtual Machine is not ported. It lives on an unmerged beta branch upstream and is only active on testnet4. An envelope with an AVM op is ignored. Contracts on Dogecoin are Ðalkanes.

## 5. How to check an implementation

1. Load every file in [vectors/](vectors/). Each case has inputs and an expected result.
2. Replay [vectors/ledger.json](vectors/ledger.json): 24 multi-block scenarios with real scriptSigs, reorgs (up to three blocks deep), and the canonical state after each step (`reference/ledger.py` `Ledger.snapshot` defines the shape). This is the most complete check.
3. Compare block fingerprints (§13) with another indexer on mainnet after activation.

dogex runs all of these in `cargo test --lib -- datomicals` (`src/indexer/datomicals/tests.rs`), plus end-to-end tests through its real block pipeline.

## 6. Problems found while porting, and their fixes

- **Copied reveals.** With only rules 1–3 of §4.3, a miner could put a bound-looking scriptSig on a bare-script output and have it count without a commit. Rule 4 (prevout must be P2SH of the redeem) closes this. dogex had the same gap in its ÐNS commit priority, and that was fixed too.
- **Uncompressed keys.** Upstream uses x-only keys. The committed lock now requires 33-byte compressed keys, so one lock has one encoding.
- **Unbounded state.** Checking the prevout needs the prevout script. The commit index keeps only the last 1000 blocks of P2SH outputs, because older outputs could not be valid commits anyway (§4.3 rule 5).
- **Unbounded payloads.** A mined non-standard reveal could carry hundreds of continuation inputs. The cap of 63 bounds indexer work while staying above what relays.
- **Missing upstream rules in the first draft.** v0.1 did not say that names need `commit_vout = 0`, that rule bitwork is a string match, that a rule needs outputs or bitwork, or that container items need `commit_height ≥ mint_height`. v0.2 adds all of these, with vectors.

## 7. Wallet notes for Dogecoin

- Build the commit as transaction version 1 with one input, and grind `bitworkc` by changing `nLockTime` and re-signing.
- Sign continuation inputs `SIGHASH_ALL|SIGHASH_ANYONECANPAY` once, then grind `bitworkr` by changing input 0's `nSequence` and re-signing input 0.
- Run the grinding loop in a Web Worker.
- Refuse to spend any UTXO that holds an atomical unless the user is moving that atomical, and never as a fee input. Ask the indexer (`GET /api/datomicals/utxo/:txid/:vout`), and fail closed if it cannot answer.
- Keep atomicals on outputs of at least 0.01 DOGE to avoid the soft-dust fee.
