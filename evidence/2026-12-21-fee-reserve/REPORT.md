# Postfiatd fee, reserve, and owner-count economics

Pinned commit: `0085a1ff885d6a446369cf73a4430f75af22be55`
(postfiatorg/postfiatd). Every line citation below was verified with
`grep -n` / direct reads on a local checkout at that pin
(`git rev-parse HEAD` equal to the pin). Labels: **verified** =
citation plus harness case; **modelled** = arithmetic reproduced in
`harness/model.py`; **documented-only** = cited in source, not
modelled; **unproven** = not established by this pack.

Limits, stated plainly: no live node was run, no transaction was
submitted, and live execution is **unproven**. The harness is a
synthetic Python-stdlib state machine over cited constants and
formulas; it does not execute postfiatd code. Live ledger fee values
are set by validator voting / fee-setting transactions and may differ
from the compiled defaults modelled here (**unproven** for any live
network).

## 1. Fee and reserve parameters

- The per-ledger fee schedule is `struct Fees { base; reserve;
  increment; }` — reference transaction cost, reserve base, and
  reserve increment, all in drops
  (`include/xrpl/protocol/Fees.h:32-36`). Fees are constant within a
  ledger and change only between ledgers (`Fees.h:27-31`).
  **verified** (structure), **documented-only** (voting mechanics).
- Account reserve is linear in owner count:
  `accountReserve(ownerCount) = reserve + ownerCount * increment`
  (`Fees.h:43-52`). **verified / modelled**
  (`reserve_owner0/1/5/100`).
- Compiled default fee setup (`FeeSetup`, "fee schedule for startup /
  standalone, and to vote for", `src/xrpld/core/Config.h:62-67`):
  `reference_fee{10}` drops (`Config.h:69`),
  `account_reserve{10 * DROPS_PER_XRP}` (`Config.h:72`),
  `owner_reserve{2 * DROPS_PER_XRP}` (`Config.h:75`), with
  `DROPS_PER_XRP{1'000'000}` (`include/xrpl/protocol/XRPAmount.h:259`).
  The harness therefore models base = 10 drops, reserve base =
  10,000,000 drops, increment = 2,000,000 drops. **verified /
  modelled**. Whether any live network uses these values:
  **unproven**.

## 2. Base fee, load fee, escalation

- `Transactor::calculateBaseFee` returns
  `baseFee + signerCount * baseFee` — each multisignature signer adds
  one full base fee (`src/xrpld/app/tx/detail/Transactor.cpp:331-346`).
  **verified / modelled** (`base_fee_no_signers/3_signers/8_signers`).
- `calculateOwnerReserveFee` returns one reserve increment, asserting
  `increment > base * 100` (`Transactor.cpp:350-368`).
  **documented-only**.
- Minimum fee is load-scaled: `minimumFee` calls `scaleFeeLoad`
  (`Transactor.cpp:370-378`). `scaleFeeLoad` computes
  `fee * feeFactor / loadBase`, returns 0 for a 0 fee, and gives
  unlimited (privileged) callers the remote factor while local load is
  below 4x remote (`src/xrpld/app/misc/detail/LoadFeeTrack.cpp:84-110`;
  scaling factors are max(local, remote) and max(remote, cluster),
  `src/xrpld/app/misc/LoadFeeTrack.h:103-110`). **verified / modelled**
  (`load_normal/double/remote_dominates/zero_fee/unlimited_*`).
- Load factor dynamics: normal factor `lftNormalFee = 256`, raise and
  lower steps of 1/4, cap `lftNormalFee * 1000000`
  (`LoadFeeTrack.h:141-147`). `raiseLocalFee` needs two raise calls
  before taking effect, first catches up to the remote factor, then
  adds 1/4 (`LoadFeeTrack.cpp:32-57`); `lowerLocalFee` subtracts 1/4
  floored at normal (`LoadFeeTrack.cpp:60-78`). **verified / modelled**
  (`raise_*`, `lower_*`).
- Queue fee escalation is separate from load scaling: `TxQ::baseLevel`
  is 256 (`src/xrpld/app/misc/TxQ.h:64`), the minimum escalation
  multiplier defaults to `baseLevel * 500` (`TxQ.h:100`), and
  `scaleFeeLevel` returns the base level until the open ledger exceeds
  the expected transaction count, then
  `multiplier * current^2 / target^2`
  (`src/xrpld/app/misc/detail/TxQ.cpp:175-195`). Fee level converts to
  drops as `level * baseFee / baseLevel` (`src/xrpld/app/misc/TxQ.h:863-865`).
  **verified / modelled** (`escalation_*`). Median-based multiplier
  updates (`TxQ.cpp:152-167`) are **documented-only**.

## 3. Fee checking and fee handling (destroyed, not claimed)

- `checkFee`: non-native or negative fee is `temBAD_FEE`; on an open
  ledger, paying below the load-scaled minimum is `telINSUF_FEE_P`;
  the due-check is skipped on a closed ledger; balance below the fee
  is `tecINSUFF_FEE` on a closed ledger with non-zero balance, else
  `terINSUF_FEE_B` (`Transactor.cpp:380-443`; codes at
  `include/xrpl/protocol/TER.h:57`, `TER.h:92`, `TER.h:216`,
  `TER.h:302`). **verified / modelled** (`fee_*`).
- `payFee` deducts the fee from the source (or delegate) balance
  before apply (`Transactor.cpp:445-478`). On apply in a closed
  ledger, a non-zero fee is destroyed via `ctx_.destroyXRP(fee)`
  (`Transactor.cpp:1413-1423`) — i.e. accounted in the ledger header
  as destroyed, not paid to any account. No fee-claiming-to-validator
  path was found in the cited code. **verified** (destruction call
  site), **documented-only** (header accounting downstream).

## 4. Owner count and reserve: create / delete paths

Owner count is mutated only through `adjustOwnerCount`, which asserts
a non-zero delta, confines the result, fires the view hook, and writes
`sfOwnerCount` (`src/libxrpl/ledger/View.cpp:1111-1126`). Reserve
checks use `accountReserve(ownerCount + added)` against the prior /
source balance, deliberately allowing the fee itself to dip into
reserve (e.g. `src/xrpld/app/tx/detail/CreateCheck.cpp:164-172`,
`src/xrpld/app/tx/detail/SetSignerList.cpp:372-376`). Reserve is not
scaled by load (`src/xrpld/app/tx/detail/SetTrust.cpp:680`, comment
at `SetTrust.cpp:709-710`). **verified / modelled**
(`reserve_not_load_scaled`).

Representative paths (all **verified / modelled** unless noted):

- Trust lines: reserve enforcement is waived while owner count < 2
  (`reserveCreate = 0`), otherwise `accountReserve(ownerCount + 1)`
  (`SetTrust.cpp:384-406`). Creating a line below that is
  `tecNO_LINE_INSUF_RESERVE` (`SetTrust.cpp:709-717`); modifying a
  line in a way that increases reserve below it is
  `tecINSUF_RESERVE_LINE` (`SetTrust.cpp:680-687`). Creation
  increments owner count (`View.cpp:1772`, in `trustCreate`);
  empty-holding removal decrements per reserve flag
  (`View.cpp:1823`, `View.cpp:1838`) before `trustDelete`
  (`View.cpp:1886-1925`, **documented-only** for the delete body).
- Offers: placing the uncrossed remainder requires
  `accountReserve(ownerCount + 1)`, else `tecINSUF_RESERVE_OFFER` —
  but if the offer crossed, the reserve failure is forgiven
  (`src/xrpld/app/tx/detail/CreateOffer.cpp:822-843`). Placement
  increments (`CreateOffer.cpp:859`); `offerDelete` decrements
  (`View.cpp:1975`).
- Escrows: creation requires `accountReserve(ownerCount + 1)` else
  `tecINSUFFICIENT_RESERVE`, and reserve plus amount else
  `tecUNFUNDED` (`src/xrpld/app/tx/detail/Escrow.cpp:499-510`);
  creation increments (`Escrow.cpp:610`), finish/cancel decrement
  (`Escrow.cpp:1218`, `Escrow.cpp:1440`). Destination-side reserve
  checks on finish (`Escrow.cpp:851-857`, `Escrow.cpp:977-991`) are
  **documented-only**.
- Checks: creation requires `accountReserve(ownerCount + 1)` else
  `tecINSUFFICIENT_RESERVE` (`CreateCheck.cpp:168-172`), increments
  (`CreateCheck.cpp:233`); cancel decrements
  (`src/xrpld/app/tx/detail/CancelCheck.cpp:116`). Cashing-side
  reserve checks are **documented-only**.
- Payment channels: creation requires reserve, then reserve plus
  amount (`src/xrpld/app/tx/detail/PayChan.cpp:211-218`), increments
  (`PayChan.cpp:324`); close decrements (`PayChan.cpp:162`).
  Funding an existing channel re-checks `accountReserve(ownerCount)`
  with no increment (`PayChan.cpp:402-405`, **documented-only**).
- Signer lists: with `featureMultiSignReserve`, a signer list costs
  exactly 1 owner count; without it, `2 + signerCount`
  (`SetSignerList.cpp:357-370`, delta function
  `SetSignerList.cpp:169-193`). Below `accountReserve(old + added)`
  is `tecINSUFFICIENT_RESERVE` (`SetSignerList.cpp:372-376`);
  creation applies the delta (`SetSignerList.cpp:398`), removal
  reverses it (`SetSignerList.cpp:235`, **documented-only** for the
  removal body).

Error-code spellings verified in `include/xrpl/protocol/TER.h`:
`tecINSUF_RESERVE_LINE = 122` (`TER.h:288`),
`tecINSUF_RESERVE_OFFER = 123` (`TER.h:289`),
`tecNO_LINE_INSUF_RESERVE = 126` (`TER.h:292`),
`tecINSUFFICIENT_RESERVE = 141` (`TER.h:307`). Note the mixed
`INSUF` / `INSUFFICIENT` spellings are as in source. **verified**.

Other owner-count consumers (tickets, credentials, DIDs, AMM, NFT,
MPT, oracles, vaults, loans) follow the same
`accountReserve(ownerCount + 1)` pattern in their transactors but are
**documented-only** here — not modelled, not individually cited.

## 5. Findings

- F1. Reserve is a pure linear function of owner count
  (`Fees.h:49-52`); there is no per-object-type reserve price except
  through the owner-count delta (signer lists being the one modelled
  exception, `SetSignerList.cpp:357-370`). **verified**
- F2. The first two owned items escape trust-line reserve
  enforcement (`SetTrust.cpp:404-406`), so an account at exactly the
  base reserve can still create two trust lines but no offer, check,
  escrow, channel, or signer list. **verified / modelled**
- F3. Load scaling and queue escalation are independent multipliers
  on different quantities (minimum fee vs fee level), with different
  normal points (both 256) and caps
  (`LoadFeeTrack.h:141-147`, `TxQ.h:64`, `TxQ.h:100`,
  `TxQ.cpp:175-195`). Reserve thresholds are scaled by neither.
  **verified**
- F4. Fees are destroyed on apply, not redistributed
  (`Transactor.cpp:1413-1423`); a `tec*` result can still claim the
  fee, which is why several reserve failures are `tec*` rather than
  retryable `ter*`/`tel*` codes (contrast `telINSUF_FEE_P`,
  `Transactor.cpp:410`). **verified** for the destruction call;
  fee-claim-on-`tec` semantics **documented-only**.
- F5. Insufficient-reserve error codes are path-specific and
  inconsistently spelled (`tecINSUF_RESERVE_LINE/OFFER` vs
  `tecINSUFFICIENT_RESERVE`, `TER.h:288-307`), and the crossed-offer
  exception (`CreateOffer.cpp:828-831`) means reserve failure does
  not always fail the transaction. **verified / modelled**

## 6. Negative cases (harness)

Trust line third-item rejection, trust-line modify rejection, offer
rejection and crossed-offer exception, escrow/check/channel/signer
rejections, escrow/channel `tecUNFUNDED` separation, legacy signer
delta rejection, fee below due (open vs closed ledger), negative fee,
fee exceeding balance (open vs closed), load-raise no-op and cap,
escalation at/below target. See `logs/harness.json` case list.

## 7. Unproven

Live-network fee/reserve values, validator fee voting outcomes,
amendment state (including `featureMultiSignReserve`) on any live
network, invariant-checker behaviour, and end-to-end execution on a
running node. No live node, no submitted transaction.
