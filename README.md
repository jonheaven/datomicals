# Datomicals

**The Atomicals protocol, ported to Dogecoin.**

Datomicals (written Ðatomicals in some UIs) is a Dogecoin metaprotocol. It is a port of **Atomicals**, the Bitcoin protocol created by Arthur and the Atomicals contributors. Objects are minted with a commit/reveal, sit on ordinary outputs, and move when those outputs are spent. It covers NFTs; DARC-20 fungible tokens (direct, or public mints with optional proof of work); realms, subrealms, containers and container items; and state updates, events and seals. The port uses P2SH, because Dogecoin has no SegWit or Taproot. Mainnet activation is block **6,479,550**. dogex indexes it.

| | |
| --- | --- |
| Status | **Version 1.1.1.** Mainnet activation at block 6,479,550 (chosen 2026-11-30, tip 6,479,481 at 19:26 UTC). |
| Normative spec | [spec.md](spec.md) (processing order §18, pitfalls §19, design decisions §20) |
| Porting notes | [PORTING.md](PORTING.md): what changed from Bitcoin Atomicals and why |
| Envelope | P2SH scriptSig `"atom" <op> <CBOR chunks…> <sig> <redeem>`, with the content-binding committed lock |
| Id | `<commit txid>i<vout>` |
| Fungible tokens | **DARC-20**: 1 koinu = 1 unit, coloured onto outputs |
| Carrier byte | `0xD3`, used only by the subname payment marker (`OP_RETURN`) |
| License | [CC0 1.0](LICENSE) (public domain) |

## Prior art and credit

Datomicals is a port of **[Atomicals](https://docs.atomicals.xyz)**, created by Arthur and the Atomicals contributors. Their reference indexer [atomicals-electrumx](https://github.com/atomicals/atomicals-electrumx) (MIT, © 2023 The Atomicals Developers, building on ElectrumX) and CLI [atomicals-js](https://github.com/atomicals/atomicals-js) (MIT, © 2024 The Atomicals Developers) define the protocol this repo follows. The rules for ids, bitwork, perpetual mints, ARC-20-style colouring, realms, subrealm rules and payments, containers and their merkle items, `mod` state folding and seals are all theirs. This repo restates them for Dogecoin. Every place it differs is listed in [spec.md Appendix A](spec.md#appendix-a-differences-from-bitcoin-atomicals). No upstream code is copied here. `reference/` is original Python, and `reference/crosscheck_upstream.py` imports a local clone of atomicals-electrumx only to compare results.

The P2SH committed lock and bitwork grammar come from the Doginals committed-envelope and bitwork specs. dogex already uses them for ÐNS commit-first ordering.

This is not a new inscription standard. Datomicals is not Doginals. It uses the same scriptSig mechanism with a different marker, and the two never read each other's inputs.

## Can Atomicals work on Dogecoin?

Yes, except the virtual machine. The details are in [notes/feasibility.md](notes/feasibility.md):

- **Portable:** NFTs, DARC-20 (`ft`, `dft`/`dmt`, perpetual bitwork), realms, subrealms, containers and items, `mod`/`evt`/`sl`/`dat`, and the transfer rules. All the Bitcoin upgrade rules apply from day one.
- **Different on Dogecoin:**
  - **Envelope:** P2SH scriptSig instead of Taproot. It holds up to 1,441 payload bytes per input, and payloads continue over more inputs, up to about 85 KB per reveal.
  - **Bitwork grinding:** every try needs a re-signature (about 256 µs in a browser), because legacy txids include the scriptSig.
  - **Windows:** ×10 longer for 1-minute blocks.
  - **Minimum mint size:** at least 100,000 units, the hard dust limit.
- **Not ported:** the Atomicals Virtual Machine. Upstream, it is beta and only live on testnet4. Contracts on Dogecoin are Ðalkanes.

## How it works

1. **Commit.** Build the envelope pushes `"atom" <op> <payload chunks>`. Build the committed lock `<pubkey> OP_CHECKSIGVERIFY` with one equality check per push, then `OP_TRUE`. Pay to its P2SH address.
2. **Reveal.** Spend that output as input 0, with scriptSig `<pushes> <sig> <redeem>`. A big payload continues on inputs 1…k (op `+`), each spending another output of the same commit. The new atomical sits on output 0. Its id is the commit outpoint.
3. **Move.** Spend the output. NFTs go to output *k* for the *k*-th NFT input. DARC-20 units fill outputs in order, 1 unit per koinu. `x`, `y` and `z` give explicit routing. Leftover units are burned.
4. **Names.** Realms, containers and tickers need `bitworkc` (4+ hex digits). The **earliest commit** wins after 30 blocks. Subrealms and container items follow the parent's rules and may need a payment, marked with a `0xD3` `OP_RETURN`.
5. **State.** `mod` updates an NFT's state, `evt` logs an event, and `sl` seals an NFT for good.

## Repository layout

| Path | Contents |
| --- | --- |
| [spec.md](spec.md) | Normative specification (RFC 2119 keywords) |
| [PORTING.md](PORTING.md) | What it took to port Atomicals to Dogecoin, and why |
| [IMPLEMENTATION.md](IMPLEMENTATION.md) | How to build an indexer or wallet, and the reference implementations |
| [reference/](reference/) | Original Python reference helpers, vector generator, upstream cross-check, regtest check |
| [vectors/](vectors/) | Test vectors computed by `reference/` (and real regtest transactions) |
| [schemas/](schemas/) | JSON Schemas for payload args, rules, the API and the vector files |
| [notes/](notes/) | Feasibility study and review notes |
| [DEFAULTS.md](DEFAULTS.md) | The doginals.lol studio's default projects and the Bitcoin Atomicals projects they learn from *(informative)* |
| [CHANGELOG.md](CHANGELOG.md) | Spec revisions |

## Checks

```sh
cd reference
pip install -r requirements.txt
python check_vectors.py            # recompute every vector file and compare
python check_ledger.py             # replay vectors/ledger.json through reference/ledger.py
ATOMICALS_ELECTRUMX=/path/to/atomicals-electrumx python crosscheck_upstream.py
DOGECOIND=/path/to/dogecoind python regtest_check.py   # throwaway regtest node
```

At v1.0 the cross-check gives 88/88 cases equal to atomicals-electrumx `8df2374` on non-deviating cases, and `check_ledger.py` passes all 18 ledger scenarios. At 1.1.1 `check_ledger.py` passes all 24. These cover transfers and routing edge cases, `mod` folding, bitwork, perpetual bitwork, names, same-block name races, reorgs, payments and container proofs. The regtest check passed on Dogecoin Core 1.14.9 with standardness enforced.

Launching an indexer and the first mints: [LAUNCH.md](LAUNCH.md).

## Implementations

| Role | Project | Notes |
| --- | --- | --- |
| Indexer | dogex | `src/indexer/datomicals/`, API at `/api/datomicals/*`. Passes every vector |
| Wallet | wow | `packages/wowweb/src/lib/datomicals/`: commit/reveal builder, re-signing bitwork miner, NFT and DARC-20 mints, realm claims, sends, and a fail-closed atomical UTXO guard. Its tests run the vectors |
| dApp | doginals.lol | `/datomicals` (browse, mint, claim, deploy, send through wow) and `/datomicals/:id`. Docs at doginals.lol/docs/use/datomicals |
| Live feed | Watchdoge | Labels reveals and `0xD3` markers as Ðatomicals; a marker stays a Dogetag too |
| Explorer | Dogexplorer | Ðatomicals badge and panel on reveals; labels `0xD3` markers |
| Indexer and explorer | The Doginals Explorer | [thedoginalsexplorer.com/datomicals](https://thedoginalsexplorer.com/datomicals), API at `/v1/datomicals/*`. Passes every vector; its block fingerprints match dogex from activation |

## Protocol code

`0xD3` is allocated to Datomicals in the Doginals protocol-code registry. `0xD0` is Ðunes, `0xD1` Ðalkanes and `0xD2` DMP. It is used only by the subname payment marker. This is an allocation in that registry, not a Dogecoin consensus reservation.
