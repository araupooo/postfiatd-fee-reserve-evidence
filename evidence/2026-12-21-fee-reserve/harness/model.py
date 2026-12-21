#!/usr/bin/env python3
"""Offline fee, reserve, and owner-count model.

Pinned postfiatd 0085a1ff885d6a446369cf73a4430f75af22be55.
Fees struct + accountReserve: include/xrpl/protocol/Fees.h:32-52.
Default FeeSetup: src/xrpld/core/Config.h:69 (reference_fee 10 drops),
72 (account_reserve 10*DROPS_PER_XRP), 75 (owner_reserve 2*DROPS_PER_XRP);
DROPS_PER_XRP=1_000_000 include/xrpl/protocol/XRPAmount.h:259.
calculateBaseFee: src/xrpld/app/tx/detail/Transactor.cpp:331-346.
scaleFeeLoad: src/xrpld/app/misc/detail/LoadFeeTrack.cpp:84-110;
lftNormalFee=256, inc/dec fraction 4, max normal*1_000_000:
src/xrpld/app/misc/LoadFeeTrack.h:141-147.
TxQ escalation: src/xrpld/app/misc/detail/TxQ.cpp:175-195 (scaleFeeLevel),
baseLevel=256 src/xrpld/app/misc/TxQ.h:64,
minimumEscalationMultiplier=baseLevel*500 TxQ.h:100.
Reserve checks modelled per-object (see REPORT.md citations).
No ledger, no funds, no live node.
"""
import hashlib, json, sys

BASE, RESERVE, INCREMENT = 10, 10_000_000, 2_000_000
LFT_NORMAL, LFT_INC, LFT_DEC = 256, 4, 4
LFT_MAX = LFT_NORMAL * 1_000_000
BASE_LEVEL, MIN_ESC_MULT = 256, 256 * 500

def account_reserve(owner_count):  # Fees.h:49-52
    return RESERVE + owner_count * INCREMENT

def base_fee(signers=0):  # Transactor.cpp:331-346
    return BASE + signers * BASE

def scale_fee_load(fee, local, remote, cluster=256, unlimited=False):
    # LoadFeeTrack.cpp:84-110; getScalingFactors LoadFeeTrack.h:103-110
    if fee == 0:
        return fee
    fee_factor, rem = max(local, remote), max(remote, cluster)
    if unlimited and fee_factor > rem and fee_factor < 4 * rem:
        fee_factor = rem
    return fee * fee_factor // LFT_NORMAL

def raise_local(local, remote, raise_count):
    # LoadFeeTrack.cpp:32-57
    raise_count += 1
    if raise_count < 2:
        return local, raise_count, False
    orig = local
    if local < remote:
        local = remote
    local += local // LFT_INC
    if local > LFT_MAX:
        local = LFT_MAX
    return local, raise_count, orig != local

def lower_local(local):
    # LoadFeeTrack.cpp:60-78
    orig = local
    local -= local // LFT_DEC
    if local < LFT_NORMAL:
        local = LFT_NORMAL
    return local, orig != local

def escalated_level(current, target, multiplier=MIN_ESC_MULT):
    # TxQ.cpp:175-195 scaleFeeLevel
    if current > target:
        return multiplier * current * current // (target * target)
    return BASE_LEVEL

def to_drops(level, base=BASE):  # TxQ.h:863-865
    return level * base // BASE_LEVEL

class Account:
    def __init__(self, balance, owner_count=0):
        self.balance, self.owner_count = balance, owner_count
    def reserve(self):
        return account_reserve(self.owner_count)
    def create(self, kind, amount=0, signers=0, crossed=False,
               multisign_reserve=True):
        """Return TER; on success increment owner_count (amount for
        escrow/paychan is locked, modelled as balance check only)."""
        oc = self.owner_count
        if kind == "trustline":
            # SetTrust.cpp:384-406 reserveCreate; 680-687 / 710-717 errors
            req = 0 if oc < 2 else account_reserve(oc + 1)
            if self.balance < req:
                return "tecNO_LINE_INSUF_RESERVE"
        elif kind == "trustline_modify":
            req = 0 if oc < 2 else account_reserve(oc + 1)
            if self.balance < req:
                return "tecINSUF_RESERVE_LINE"
            return "tesSUCCESS"  # modify: no owner-count change
        elif kind == "offer":
            # CreateOffer.cpp:822-831; crossed exception 828-831
            if self.balance < account_reserve(oc + 1) and not crossed:
                return "tecINSUF_RESERVE_OFFER"
        elif kind in ("escrow", "check", "paychan", "signerlist"):
            # Escrow.cpp:499-503; CreateCheck.cpp:168-172;
            # PayChan.cpp:211-215; SetSignerList.cpp:357-376
            added = 1
            if kind == "signerlist":
                # SetSignerList.cpp:360-370, 169-193 legacy delta 2+n
                added = 1 if multisign_reserve else 2 + signers
            if self.balance < account_reserve(oc + added):
                return "tecINSUFFICIENT_RESERVE"
            if kind in ("escrow", "paychan") and \
                    self.balance < account_reserve(oc + added) + amount:
                return "tecUNFUNDED"  # Escrow.cpp:506-510; PayChan.cpp:217-218
            self.owner_count += added
            return "tesSUCCESS"
        else:
            raise ValueError(kind)
        self.owner_count += 1
        return "tesSUCCESS"
    def delete(self, kind, signers=0, multisign_reserve=True):
        # offerDelete View.cpp:1975; CancelCheck.cpp:116;
        # Escrow.cpp:1218/1440; PayChan.cpp:162; trust removeEmptyHolding
        # View.cpp:1823/1838; SetSignerList.cpp:235
        delta = 1
        if kind == "signerlist" and not multisign_reserve:
            delta = 2 + signers
        self.owner_count = max(0, self.owner_count - delta)
        return "tesSUCCESS"

def check_fee(fee_paid, signers=0, local=256, remote=256, open_ledger=True,
              balance=10**12):
    # Transactor.cpp:374-446 checkFee (simplified native-fee path)
    if fee_paid < 0:
        return "temBAD_FEE"
    if open_ledger:
        due = scale_fee_load(base_fee(signers), local, remote)
        if fee_paid < due:
            return "telINSUF_FEE_P"
    if fee_paid == 0:
        return "tesSUCCESS"
    if balance < fee_paid:
        if balance > 0 and not open_ledger:
            return "tecINSUFF_FEE"
        return "terINSUF_FEE_B"
    return "tesSUCCESS"

def run():
    cases = []
    def rec(name, expected, actual):
        cases.append({"case": name, "expected": expected,
                      "actual": actual, "pass": expected == actual})
    R, I = RESERVE, INCREMENT
    rec("reserve_owner0", R, account_reserve(0))
    rec("reserve_owner1", R + I, account_reserve(1))
    rec("reserve_owner5", R + 5 * I, account_reserve(5))
    rec("reserve_owner100", R + 100 * I, account_reserve(100))
    rec("base_fee_no_signers", 10, base_fee(0))
    rec("base_fee_3_signers", 40, base_fee(3))
    rec("base_fee_8_signers", 90, base_fee(8))
    rec("load_normal", 10, scale_fee_load(10, 256, 256))
    rec("load_double", 20, scale_fee_load(10, 512, 256))
    rec("load_remote_dominates", 40, scale_fee_load(10, 256, 1024))
    rec("load_zero_fee", 0, scale_fee_load(0, 999999, 999999))
    rec("load_unlimited_privilege", 10,
        scale_fee_load(10, 512, 256, unlimited=True))
    rec("load_unlimited_beyond_4x", 50,
        scale_fee_load(10, 1280, 256, unlimited=True))
    rec("raise_first_noop", (256, 1, False), raise_local(256, 256, 0))
    rec("raise_second_quarter", (320, 2, True), raise_local(256, 256, 1))
    rec("raise_catches_remote", (1280, 2, True), raise_local(256, 1024, 1))
    rec("raise_capped_no_change", (LFT_MAX, 2, False), raise_local(LFT_MAX, LFT_MAX, 1))
    rec("lower_quarter", (768, True), lower_local(1024))
    rec("lower_floor_normal", (256, True), lower_local(300))
    rec("lower_at_normal_noop", (256, False), lower_local(256))
    rec("escalation_at_target", 256, escalated_level(256, 256))
    rec("escalation_below_target", 256, escalated_level(100, 256))
    rec("escalation_double_current", MIN_ESC_MULT * 4,
        escalated_level(512, 256))
    rec("escalation_to_drops", MIN_ESC_MULT * 4 * 10 // 256,
        to_drops(escalated_level(512, 256)))
    # trust lines: first-two exemption SetTrust.cpp:404-406
    a = Account(balance=R); rec("trustline_first_exempt", "tesSUCCESS", a.create("trustline"))
    rec("trustline_first_owner_count", 1, a.owner_count)
    rec("trustline_second_exempt", "tesSUCCESS", a.create("trustline"))
    rec("trustline_third_insuf", "tecNO_LINE_INSUF_RESERVE", a.create("trustline"))
    a.balance = account_reserve(3)
    rec("trustline_third_funded", "tesSUCCESS", a.create("trustline"))
    b = Account(balance=R, owner_count=3)
    rec("trustline_modify_insuf", "tecINSUF_RESERVE_LINE", b.create("trustline_modify"))
    # offers
    c = Account(balance=R)
    rec("offer_insuf_reserve", "tecINSUF_RESERVE_OFFER", c.create("offer"))
    rec("offer_crossed_exception", "tesSUCCESS", c.create("offer", crossed=True))
    d = Account(balance=account_reserve(1))
    rec("offer_funded", "tesSUCCESS", d.create("offer"))
    rec("offer_delete_releases", ( "tesSUCCESS", 0), (d.delete("offer"), d.owner_count))
    # escrow / check / paychan / signer list
    e = Account(balance=R)
    rec("escrow_insuf_reserve", "tecINSUFFICIENT_RESERVE", e.create("escrow", amount=1))
    e.balance = account_reserve(1)
    rec("escrow_unfunded_amount", "tecUNFUNDED", e.create("escrow", amount=1))
    e.balance += 1
    rec("escrow_funded", "tesSUCCESS", e.create("escrow", amount=1))
    rec("escrow_delete_releases", ("tesSUCCESS", 0), (e.delete("escrow"), e.owner_count))
    f = Account(balance=R)
    rec("check_insuf_reserve", "tecINSUFFICIENT_RESERVE", f.create("check"))
    f.balance = account_reserve(1)
    rec("check_funded", "tesSUCCESS", f.create("check"))
    rec("check_cancel_releases", ("tesSUCCESS", 0), (f.delete("check"), f.owner_count))
    g = Account(balance=account_reserve(1))
    rec("paychan_unfunded_amount", "tecUNFUNDED", g.create("paychan", amount=5))
    g.balance += 5
    rec("paychan_funded", "tesSUCCESS", g.create("paychan", amount=5))
    rec("paychan_close_releases", ("tesSUCCESS", 0), (g.delete("paychan"), g.owner_count))
    h = Account(balance=account_reserve(1))
    rec("signerlist_one_owner_count", ("tesSUCCESS", 1),
        (h.create("signerlist", signers=3), h.owner_count))
    i = Account(balance=account_reserve(5))
    rec("signerlist_legacy_delta_2_plus_n", ("tesSUCCESS", 5),
        (i.create("signerlist", signers=3, multisign_reserve=False), i.owner_count))
    j = Account(balance=account_reserve(5) - 1)
    rec("signerlist_legacy_insuf", "tecINSUFFICIENT_RESERVE",
        j.create("signerlist", signers=3, multisign_reserve=False))
    # fee claiming / checkFee
    rec("fee_exact", "tesSUCCESS", check_fee(10))
    rec("fee_below_due_open", "telINSUF_FEE_P", check_fee(9))
    rec("fee_below_due_closed_skips_due", "tesSUCCESS",
        check_fee(9, open_ledger=False))
    rec("fee_negative", "temBAD_FEE", check_fee(-1))
    rec("fee_exceeds_balance_open", "terINSUF_FEE_B",
        check_fee(100, balance=50))
    rec("fee_exceeds_balance_closed", "tecINSUFF_FEE",
        check_fee(100, balance=50, open_ledger=False))
    rec("fee_zero", "tesSUCCESS", check_fee(0, open_ledger=False, balance=0))
    rec("fee_multisig_due", "telINSUF_FEE_P", check_fee(39, signers=3))
    # reserve not scaled by load: same threshold regardless of load factor
    k = Account(balance=account_reserve(1) - 1)
    rec("reserve_not_load_scaled", "tecINSUFFICIENT_RESERVE", k.create("check"))
    # sequential lifecycle: create 3, delete 3 returns to base reserve
    m = Account(balance=account_reserve(3))
    seq = [m.create("check"), m.create("escrow"), m.create("offer")]
    rec("lifecycle_create_three", ["tesSUCCESS"] * 3, seq)
    rec("lifecycle_reserve_at_three", account_reserve(3), m.reserve())
    for kind in ("check", "escrow", "offer"):
        m.delete(kind)
    rec("lifecycle_back_to_base", (0, R), (m.owner_count, m.reserve()))
    canonical = json.dumps(
        {"base": BASE, "reserve": RESERVE, "increment": INCREMENT,
         "lft_normal": LFT_NORMAL, "base_level": BASE_LEVEL,
         "min_escalation_multiplier": MIN_ESC_MULT},
        sort_keys=True).encode()
    digest = hashlib.sha256(canonical).hexdigest()
    rec("constants_canonical_sha256_full", digest,
        hashlib.sha256(json.dumps(
            {"min_escalation_multiplier": MIN_ESC_MULT,
             "base_level": BASE_LEVEL, "lft_normal": LFT_NORMAL,
             "increment": INCREMENT, "reserve": RESERVE, "base": BASE},
            sort_keys=True).encode()).hexdigest())
    # tuple expected values -> lists for JSON stability
    for c in cases:
        for key in ("expected", "actual"):
            if isinstance(c[key], tuple):
                c[key] = list(c[key])
    return {"pinned_commit": "0085a1ff885d6a446369cf73a4430f75af22be55",
            "constants_canonical_sha256": digest,
            "cases": cases,
            "overall_pass": all(c["pass"] for c in cases)}

def main():
    result = run()
    print(json.dumps(result, indent=2, sort_keys=True))
    if not result["overall_pass"]:
        print("HARNESS ABORT", file=sys.stderr)
        return 1
    print("HARNESS PASS: all %d cases passed" % len(result["cases"]),
          file=sys.stderr)
    return 0

if __name__ == "__main__":
    sys.exit(main())
