# Review of an earlier AI-written summary

Before this repo, another assistant gave an answer about "Atomicals on Dogecoin". It was checked against the sources listed in [feasibility.md](feasibility.md).

| Claim | Verdict | Correction |
| --- | --- | --- |
| Atomicals uses "a custom envelope, not relying on Ordinals" | Half right | Atomicals has its own `"atom"` tapscript envelope and does not use Ordinals' theory. On Dogecoin it has to be a P2SH scriptSig, which is the same mechanism Doginals uses, with a different marker and a content-binding lock. |
| Needs an ElectrumX-based indexer | True upstream, not required | atomicals-electrumx is the reference. Any indexer that follows the rules works, and the plan is dogex. |
| The AVM is "Bitcoin Script-inspired" | Roughly right, incomplete | It is a modified Script interpreter. It is also beta, on an unmerged branch, live only on testnet4 with a placeholder mainnet height. It is not what makes Atomicals work today. |
| Fungible tokens would be "DRC-20" | Wrong | DRC-20 is an existing Doginals JSON token standard. This spec names the coloured standard **DARC-20**. |
| Dust makes small amounts impossible | Misleading | The minimum unit count rises to 100,000 (0.001 DOGE hard dust). In fiat that is cheaper than Bitcoin's 546 sats. |
| No SegWit means larger, costlier transactions | Partly true | There is no witness discount, but Dogecoin fees are low. The real limits are the 1,650-byte scriptSig and the 520-byte push, handled by continuation inputs. |
| (Missed) Bitwork | Not mentioned | Legacy txids include the scriptSig, so every bitwork try needs a new signature. |
| (Missed) Content binding | Not mentioned | The classic Doginals `OP_DROP` lock does not bind content. Without the committed lock, first-is-first by commit can be front-run. |
| (Missed) Malleability | Not mentioned | `LOW_S` is standard, so relayers cannot change a txid, but a miner can. Name ordering by commit is unaffected. |
