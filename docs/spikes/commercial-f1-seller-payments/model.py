"""Synthetic reference model for spike commercial-f1-seller-payments (mctlhq/.github#429).

Stdlib only. Synthetic secrets and ids. The HMAC verifier proves model invariants
only, not compatibility with Creem or Paddle webhook formats.
"""
import hashlib
import hmac
from decimal import Decimal, ROUND_HALF_EVEN

MINOR = {"EUR": Decimal("0.01"), "USD": Decimal("0.01"), "JPY": Decimal("1")}
SYNTHETIC_SECRET = b"synthetic-not-a-real-secret"
TOLERANCE_S = 300
UNKNOWN = "unknown"


# ---- fees -------------------------------------------------------------
def net_to_seller(price, currency, params, fx=False):
    """Return net Decimal, or None (not computable) if a needed input is unknown."""
    need = ["pct", "fixed", "payout_fee"] + (["fx_pct"] if fx else [])
    if any(params.get(k, UNKNOWN) == UNKNOWN for k in need):
        return None
    q = MINOR[currency]
    price = Decimal(price)
    fee = price * Decimal(params["pct"]) + Decimal(params["fixed"])
    if fx:
        fee += price * Decimal(params["fx_pct"])
    fee += Decimal(params["payout_fee"])
    return (price - fee).quantize(q, rounding=ROUND_HALF_EVEN)


# ---- webhook verification --------------------------------------------
def sign(secret, ts, raw):
    return hmac.new(secret, str(ts).encode() + b"." + raw, hashlib.sha256).hexdigest()


def verify(secret, raw, ts, sig, now, tolerance=TOLERANCE_S):
    if raw is None or ts is None or not sig:
        return False
    try:
        ts = int(ts)
    except (TypeError, ValueError):
        return False
    if abs(now - ts) > tolerance:
        return False
    return hmac.compare_digest(sign(secret, ts, raw), str(sig))


# ---- state machine ----------------------------------------------------
HOLD, PENDING, PAID, PARTIAL, REFUNDED, DISPUTED, REVOKED = (
    "hold", "pending", "paid", "partially_refunded", "refunded", "disputed", "revoked")
TERMINAL = {REFUNDED, REVOKED}


class Store:
    def __init__(self):
        self.seen = set()
        self.orders = {}        # (provider, order_id) -> dict
        self.entitlements = {}  # order key -> dict
        self.owner_review = set()

    def _order(self, key, ev=None):
        o = self.orders.get(key)
        if o is None:
            o = {"state": PENDING, "sku": None, "amount": None, "currency": None,
                 "refunded": Decimal(0), "disputes": {}, "paid_seen": False,
                 "prev": None, "hold_reason": None, "facts": {}}
            self.orders[key] = o
        return o

    def _hold(self, key, reason):
        o = self.orders[key]
        o["prev_state"] = o["state"] if o["state"] != HOLD else o.get("prev_state")
        o["state"], o["hold_reason"] = HOLD, reason
        self.owner_review.add(key)

    def manual_grant(self, provider, order_id, sku, amount, currency, subject="s"):
        key = (provider, order_id)
        o = self._order(key)
        a = Decimal(amount)
        if o["sku"] is not None and (o["sku"], o["amount"], o["currency"]) != (sku, a, currency):
            self._hold(key, "manual-webhook-conflict")
            return
        o.update(sku=sku, amount=a, currency=currency)
        o["manual"] = True
        if key not in self.entitlements:
            self.entitlements[key] = {"subject": subject, "sku": sku, "source": "manual",
                                      "valid_until": None, "active": True}
        if o["state"] == PENDING:
            o["state"] = PAID

    def apply(self, provider, raw, ts, sig, now, event, secret=SYNTHETIC_SECRET):
        """event: parsed dict of raw. Returns outcome string; state untouched on reject."""
        if not verify(secret, raw, ts, sig, now):
            return "rejected"
        eid = (provider, event["event_id"])
        if eid in self.seen:
            return "duplicate"
        self.seen.add(eid)
        key = (provider, event["order_id"])
        o = self._order(key)
        t = event["type"]
        if t in ("paid", "subscription_started"):
            sku, amt, cur = event["sku"], Decimal(event["amount"]), event["currency"]
            if o["sku"] is not None and (o["sku"], o["amount"], o["currency"]) != (sku, amt, cur):
                self._hold(key, "mismatch")
                return "hold"
            o.update(sku=sku, amount=amt, currency=cur)
            if o["state"] == HOLD:
                return "hold"
            if o["state"] in TERMINAL or o["paid_seen"]:
                o["paid_seen"] = True
                return "ignored"
            o["paid_seen"] = True
            if o["state"] == PENDING:
                o["state"] = PAID
            ent = self.entitlements.get(key)
            if ent is None:
                self.entitlements[key] = {"subject": event.get("subject", "s"), "sku": sku,
                                          "source": "webhook", "valid_until": event.get("period_end"),
                                          "active": True}
            if o.get("late_refund"):
                self._apply_refund(key, o.pop("late_refund"))
            return "applied"
        if o["state"] == HOLD:
            return "hold"
        if t == "refunded":
            if not o["paid_seen"] and not o.get("manual"):
                o["late_refund"] = Decimal(event["amount"])
                return "buffered"
            self._apply_refund(key, Decimal(event["amount"]))
            return "applied"
        if t == "dispute_opened":
            did = event["dispute_id"]
            if o["state"] in (PAID, PARTIAL):
                o["prev"] = o["state"]
                o["state"] = DISPUTED
            early = o["disputes"].get(did)
            if early in ("dispute_won", "dispute_lost"):
                # resolution arrived before the opening: apply the resolution now
                o["disputes"][did] = "open"
                self._resolve_dispute(key, did, early)
                return "applied"
            o["disputes"].setdefault(did, "open")
            if not o["paid_seen"] and not o.get("manual"):
                o["state"] = DISPUTED
            return "applied"
        if t in ("dispute_won", "dispute_lost"):
            did = event["dispute_id"]
            if o["disputes"].get(did) != "open":
                if did not in o["disputes"]:
                    o["disputes"][did] = t
                    o["early_" + t] = did
                return "buffered"
            self._resolve_dispute(key, did, t)
            return "applied"
        if t == "subscription_canceled":
            ent = self.entitlements.get(key)
            if ent:
                ent["canceled"] = True
            else:
                o["late_cancel"] = True
            return "applied"
        return "ignored"

    def _resolve_dispute(self, key, did, t):
        o = self.orders[key]
        o["disputes"][did] = "won" if t == "dispute_won" else "lost"
        if t == "dispute_won":
            if not any(v == "open" for v in o["disputes"].values()) and o["state"] == DISPUTED:
                o["state"] = o["prev"] or PAID
        else:
            o["state"] = REVOKED
            if key in self.entitlements:
                self.entitlements[key]["active"] = False

    def _apply_refund(self, key, amount):
        o = self.orders[key]
        o["refunded"] += amount
        if o["state"] in (REVOKED,):
            return
        if o["amount"] is not None and o["refunded"] >= o["amount"]:
            o["state"] = REFUNDED
            if key in self.entitlements:
                self.entitlements[key]["active"] = False
        elif o["state"] in (PAID, PENDING):
            o["state"] = PARTIAL
            self.owner_review.add(key)

    def entitlement_active(self, key, now_period=None):
        e = self.entitlements.get(key)
        if not e or not e["active"]:
            return False
        if e.get("canceled") and now_period is not None and e["valid_until"] is not None:
            return now_period <= e["valid_until"]
        return True

    def snapshot(self):
        out = {}
        for k, o in self.orders.items():
            e = self.entitlements.get(k)
            out[k] = (o["state"] if o["state"] != HOLD else HOLD, bool(e and e["active"]))
        return out


# ---- reconciler -------------------------------------------------------
def reconcile(store, export):
    """export: list of dicts provider, order_id, sku, amount, currency, ambiguous(bool)."""
    res, seen = {}, set()
    for row in export:
        key = (row["provider"], row["order_id"])
        seen.add(key)
        o, e = store.orders.get(key), store.entitlements.get(key)
        if row.get("ambiguous") or (o and o["state"] == HOLD):
            res[key] = "owner-review"
        elif e is None:
            res[key] = "missing-entitlement"
        elif o and o["sku"] != row["sku"]:
            res[key] = "sku-mismatch"
        elif o and o["currency"] != row["currency"]:
            res[key] = "currency-mismatch"
        elif o and o["amount"] != Decimal(row["amount"]):
            res[key] = "amount-mismatch"
        else:
            res[key] = "matched"
    for key in store.entitlements:
        if key not in seen:
            res[key] = "orphan-entitlement"
    return res  # classification only: never grants or revokes


# ---- launch gate ------------------------------------------------------
STATES = ("confirmed", "conditional", "ineligible", "unknown")


def launch_gate(options):
    """options: {name: {item: state}} with synthetic items. Returns {name: 'ok'|'blocked'}."""
    return {n: ("ok" if items and all(s == "confirmed" for s in items.values()) else "blocked")
            for n, items in options.items()}


def proposable(options, name):
    return launch_gate(options).get(name) == "ok"
