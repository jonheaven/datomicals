# Default projects *(informative)*

The [doginals.lol](https://doginals.lol/datomicals/studio) studio ships six default Ðatomicals projects. They are ordinary mints with chosen parameters, not protocol changes. Each uses a mechanic that came from Atomicals (by Arthur and the Atomicals contributors) and is missing from DRC-20, Dunes and Ðalkanes, and each learns from a project on Bitcoin.

Nothing here is published by this repo. Names are first-is-first by commit (§10.2): whoever publishes a name first owns it. The builders are in wow (`packages/wowweb/src/lib/datomicals/defaults.ts`, tests in `defaults.test.ts`). dogex runs the exact payloads through its block pipeline in `studio_defaults_through_the_pipeline` (`src/indexer/datomicals/e2e_tests.rs`, payloads in `vectors/studio-defaults.json`).

Names and deploys mine on `d06e` ("doge"): 4 hex digits, about 65,000 tries. Bork mints need only `b0` on the reveal (about 256 tries).

Tickers are namespaced per protocol: a DRC-20 or Ðune with the same letters is a different token.

## The six

| Project | Kind | Key parameters | What DRC-20, Dunes and Ðalkanes lack |
| --- | --- | --- | --- |
| Such Work `suchwork` | DARC-20 fixed (§9.4) | deploy `bitworkc` `d06e`; `mint_amount` 1,000,000; `max_mints` 21,000; `mint_bitworkc` `d06e`; `mint_height` 0. Max supply 21,000,000,000 units. | Units are koinu (§11.3) and the mint work is in the txid (§8). DRC-20 and Dunes have no work rule. |
| Bork `bork` | DARC-20 fixed (§9.4), reveal bitwork | deploy `bitworkc` `d06e`; `mint_amount` 1,000,000; `max_mints` 1,000,000; `mint_bitworkr` `b0`; `mint_height` 0. Max supply 1,000,000,000,000 units. | Mint work on the reveal txid (§9.5 step 6), light enough for any PC; units are koinu. |
| Zoomies `zoomies` | DARC-20 perpetual (§8.4) | `md` 1; `bv` `d06ed06ed06ed06e`; `bci` 1; `bcs` 64; `max_mints` 10,000 per phase; no `maxg`; `mint_amount` 1,000,000. | A difficulty that rises with the mint count, checked against txids. |
| `+wow` | Realm (§10) | claim `bitworkc` `d06e`; state `subrealms.rules`: `^[a-z0-9]{1,3}$` → `d06e5`, `^.*$` → `d06e`. | Names resolved by the indexer, with rules in the realm's state (§10.3, §10.6). Claims are paid by bitwork, no `o` payments. |
| Shibe Pixels `#shibepixels` | Container with `dmint` (§10.7) | claim `bitworkc` `d06e`; state `dmint`: `v` "1", `mint_height` 0, `immutable` true, `merkle` over 1,000 generated SVGs (`image.svg`, leaves with `any`/`any`), `rules`: `^00[0-9]$` → `d06e55`, `^0[0-9]{2}$` → `d06e5`, `^[0-9]{3}$` → `d06e`. | Items fixed in advance by a merkle root and claimed by the minters, who do the work. |
| Walkies | NFT with `mod` / `evt` / `sl` (§12) | one mutable NFT; the holder sets `note` (`mod`), adds `{ "walk": … }` events (`evt`), or seals it (`sl`). | State and events that belong to the NFT and move with its coin; a protocol seal. |

The realm and the container carry their rules as starting state: an NFT's `init` is its payload minus `args` (§9.2), so no `mod` is needed before claims open. Claims read the rules after block `commit_height − 1` (§10.6), so a claim must be committed at least one block after the realm or container's reveal. The owner can still change the rules with `mod` until it seals the realm or container (§12.3).

An update (`mod`, `evt`, `sl`) must move the NFT. wow's `updateDatomical` builds a reveal whose inputs are the envelope parts and then the NFT's coin, with one output back to the wallet. By §11.1 the NFT lands on output 0; with `sl` it is sealed instead.

## What they learn from on Bitcoin

| Bitcoin project | What it showed | Source |
| --- | --- | --- |
| ATOM, the first ARC-20 (deployed 17 Sep 2023, block 808,081) | `mint_amount` 1,000, `max_mints` 21,000, deploy bitwork `56a8`, `mint_bitworkc` `1618`: a fair mint where every minter does work. | [Wizz API samples](https://docs.wizz.cash/wizz-wallet/dev/electrumx-guides/api-samples), [block.space](https://block.space/token/arc20/56a8702bab3d2405eb9a356fd0725ca112a93a8efd1ecca06c6085e7278f0341i0) |
| Bitwork mining | Prefixes like `21e8` or `7777`, about 65,000 hashes for 4 digits, `.N` for finer steps. | [atomicals-guide: bitwork mining](https://github.com/atomicals-community/atomicals-guide/blob/main/bitwork-mining.md) |
| Reveal bitwork (`mint_bitworkr`) | atomicals-js `init-dft --mintbitworkr`: "Whether to require any bitwork proof of work to mint. Applies to the reveal transaction." | [atomicals-js](https://github.com/atomicals/atomicals-js) |
| Perpetual DFTs such as INFINITY | `init-dft-perpetual`: bitwork vector plus increment, mints per phase, optional global cap. | [atomicals-guide: ARC-20](https://atomicals-community.github.io/atomicals-guide/arc20-tokens/), [perpetual DFT](https://bitcoinuniverseio.github.io/atomicals-and-arc-20/protocol/arc20/perpetual-dft/) |
| Electron, Neutron, Quark, Quantum, Photon, Proton | ARC-20 tickers named after physics; mints at bitwork difficulty 6 to 9. | [Gate Learn: Atomicals ecosystem](https://www.gate.com/learn/articles/one-article-guides-you-through-the-atomical-ecosystem/1354) |
| Realms (`+name`) and subrealms | The realm owner sets the rules for its subrealms; AtomMap tied bitwork to the name. | [Gate Learn](https://www.gate.com/learn/articles/one-article-guides-you-through-the-atomical-ecosystem/1354), [ChainCatcher](https://www.chaincatcher.com/en/article/2105538), [rules guide](https://atomicals-community.github.io/atomicals-guide/rules-subrealms-and-dmint.html) |
| DMINT containers: Magic Penguin `#penguin` (3,333 items: 3,234 at `abcd`, 72 at `abcde`, 27 at `abcdef`), TOOTHY, FISHFACEMAN | The owner publishes a merkle root and rules, then seals; minters claim items and pay the fees. Harder bitwork for rarer items. | [dmint guide](https://atomicals-community.github.io/atomicals-guide/collection-containers/dmint-guide.html), [MagicPenguinContainer](https://github.com/Pengo-Dev/MagicPenguinContainer), [Gate Learn](https://www.gate.com/learn/articles/one-article-guides-you-through-the-atomical-ecosystem/1354) |
| Dynamic NFTs | `set`, `emit`, `seal` in atomicals-js: state, events and a final seal on realms, containers and NFTs. | [atomicals-js](https://github.com/atomicals/atomicals-js) |
