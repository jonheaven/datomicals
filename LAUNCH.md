# Mainnet launch checklist (dogestack)

Ðatomicals activates at mainnet block **6,479,550** (spec §2). It was picked on 2026-11-30 at a tip of 6,479,481 (19:26 UTC, 12:26 MST), so it is due around **13:35 MST (20:35 UTC)**. These steps are for the dogestack operator, but the checks work against any dogex.

## 1. Rebuild and relaunch before the activation block

```bat
dogestack kill
dogestack compile
dogestack launch
```

- dogex has to be **running the new build before it indexes block 6,479,550**, or it will miss the commit index and the first mints. No reindex is needed when it gets there in time.
- If it was relaunched late (`/api/datomicals/status` shows a `tip` above 6,479,550 and you started the new build after that block), rewind once: set `DOGEX_REWIND_INDEX_TO=6479549` for one launch, then unset it.
- `dogex-protocol-env.ps1` adds `datomicals` to `DOGEX_ONLY_PROTOCOLS` by default. When launching by hand with a custom allowlist, include `datomicals`.

## 2. Check that it is live

| Check | URL | Expect |
| --- | --- | --- |
| Status | `https://dogex.command.dog/api/datomicals/status` (local: `http://127.0.0.1:8080/api/datomicals/status`) | `"activation_height": 6479550`; `"live": true` once `tip ≥ 6479550` |
| Through the site | `https://doginals.lol/api/indexer/api/datomicals/status` | Same JSON (same-origin proxy) |
| Capabilities | `https://dogex.command.dog/api/doginals/capabilities` | a `datomicals` entry with `"supported": true` |
| List | `https://dogex.command.dog/api/datomicals/atomicals?limit=20` | empty until the first reveal confirms |
| Page | `https://doginals.lol/datomicals` | status cards show activation 6,479,550 and "live" |

Dig refuses to send a mint while dogex's tip + 1 is below 6,479,550, because a commit mined earlier never counts.

## 3. First NFT

1. Open `https://doginals.lol/datomicals` (or Dig → Assets → **Ðatomicals**) and connect Dig with at least about 0.5 DOGE.
2. **NFT** tab: pick a small image (under about 1.4 KB fits one input; larger files use continuation inputs) and a name.
3. Bitwork: leave it empty, or use a short prefix like `77` (about 256 tries, a second or two). Every 4 hex digits is about 65,000 tries.
4. Approve. Dig sends the commit and the reveal back to back. The id is `<commit txid>i0`.
5. When the reveal confirms: `/api/datomicals/<id>` returns the record, `https://doginals.lol/datomicals/<id>` shows it, Watchdoge shows a Ðatomicals line, and Dogexplorer shows the Ðatomicals panel on the reveal tx.

## 4. First DARC-20 deploy and mint

1. **Deploy** tab: ticker (lowercase a–z, 0–9; for example `wow`), `mint_amount` 1,000,000 (0.01 DOGE per mint, so no dust fee), `max_mints` 21,000 (or fewer for a test), `mint_height` 6,479,550 (the default).
2. A ticker claim needs `bitworkc` of **at least 4 hex digits**. `7777` is the default and takes tens of seconds in the browser.
3. The ticker is **verified 30 blocks after the deploy's commit** (`NAME_WINDOW`). `dmt` mints before then are invalid.
4. After about 30 blocks: **Mint** tab, enter the ticker, approve. Output 0 must equal `mint_amount` exactly; Dig sets that.
5. Check `/api/datomicals/ticker/<ticker>` and the item page.

A realm claim (`+name`) works the same way: 4+ hex digits of bitwork, final after 30 blocks.

## 5. If something looks wrong

- A mint that dogex does not list is invalid or not yet confirmed. `/api/datomicals/tx/<reveal txid>` shows what dogex recorded for that transaction.
- If Dig closed between the commit and the reveal, it re-sends the stored reveal when it reopens.
- Watchdoge and Dogexplorer labels read the envelope by shape only. dogex decides validity.
