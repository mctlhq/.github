import itertools
import json
import os
import re
import sys
import unittest
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import model as m  # noqa: E402

NOW = 1_000_000
P = "prov-a"
PARAMS = json.load(open(os.path.join(ROOT, "fixtures", "fee-params.json")))
ORACLE = json.load(open(os.path.join(ROOT, "fixtures", "oracle.json")))


def ev(eid, typ, order="o1", **kw):
    d = {"event_id": eid, "type": typ, "order_id": order}
    d.update(kw)
    return d


def paid(eid="e1", order="o1", amount="19.00", sku="sku1", cur="EUR"):
    return ev(eid, "paid", order, amount=amount, sku=sku, currency=cur)


def deliver(store, event, provider=P, secret=m.SYNTHETIC_SECRET, now=NOW, ts=NOW):
    raw = json.dumps(event, sort_keys=True).encode()
    return store.apply(provider, raw, ts, m.sign(secret, ts, raw), now, event)


def run(events):
    s = m.Store()
    for e in events:
        deliver(s, e)
    return s


class T(unittest.TestCase):
    def test_t1_fees(self):
        for name in ("paddle", "creem"):
            got = m.net_to_seller("19.00", "EUR", {**PARAMS[name], "payout_fee": "0"})
            self.assertEqual(str(got), ORACLE["net_to_seller_eur"][name])
        self.assertIsNone(m.net_to_seller("19.00", "EUR", PARAMS["invoice"]))
        self.assertIsNone(m.net_to_seller("19.00", "EUR", PARAMS["paddle"]))  # payout unknown
        self.assertIsNone(m.net_to_seller("19.00", "EUR", {**PARAMS["paddle"], "payout_fee": "0"}, fx=True))
        self.assertEqual(str(m.net_to_seller("1000", "JPY", {"pct": "0.05", "fixed": "0", "payout_fee": "0"})), "950")

    def test_t2_signature(self):
        s, e = m.Store(), paid()
        raw = json.dumps(e).encode()
        good = m.sign(m.SYNTHETIC_SECRET, NOW, raw)
        bad = [(raw + b" ", NOW, good), (raw, NOW, m.sign(b"other", NOW, raw)),
               (raw, NOW, "zz"), (raw, NOW, None), (raw, None, good), (raw, NOW - 10_000, good)]
        for r, ts, sig in bad:
            self.assertEqual(s.apply(P, r, ts, sig, NOW, e), "rejected")
        self.assertEqual(s.orders, {})
        self.assertEqual(s.seen, set())
        self.assertEqual(s.apply(P, raw, NOW, good, NOW, e), "applied")

    def test_t3_duplicate(self):
        s = m.Store()
        self.assertEqual(deliver(s, paid()), "applied")
        self.assertEqual(deliver(s, paid()), "duplicate")
        self.assertEqual(len(s.entitlements), 1)
        # event ids are per provider
        self.assertEqual(deliver(s, paid(), provider="prov-b"), "applied")

    def test_t4_permutations(self):
        sets = {
            "refund": [paid("e1"), ev("e2", "refunded", amount="19.00")],
            "dispute_lost": [paid("e1"), ev("e2", "dispute_opened", dispute_id="d1"),
                             ev("e3", "dispute_lost", dispute_id="d1")],
            "dispute_won": [paid("e1"), ev("e2", "dispute_opened", dispute_id="d1"),
                            ev("e3", "dispute_won", dispute_id="d1")],
            "partial": [paid("e1"), ev("e2", "refunded", amount="5.00")],
        }
        for name, evs in sets.items():
            want = run(evs).snapshot()
            for perm in itertools.permutations(evs):
                for replay in (list(perm), list(perm) + list(perm)):
                    got = run(replay).snapshot()
                    held = any(v[0] == m.HOLD for v in got.values())
                    self.assertTrue(held or got == want, (name, [e["event_id"] for e in perm], got, want))

    def test_t4_late_paid_not_regranted(self):
        s = run([paid(), ev("e2", "refunded", amount="19.00"), paid("e3")])
        self.assertEqual(s.orders[(P, "o1")]["state"], m.REFUNDED)
        self.assertFalse(s.entitlements[(P, "o1")]["active"])

    def test_t5_cancel(self):
        s = run([ev("e0", "paid", amount="19.00", sku="sku1", currency="EUR", period_end=100), ev("e1", "subscription_canceled")])
        k = (P, "o1")
        self.assertTrue(s.entitlement_active(k, now_period=100))
        self.assertFalse(s.entitlement_active(k, now_period=101))

    def test_t6_manual(self):
        s = m.Store()
        s.manual_grant(P, "o1", "sku1", "19.00", "EUR")
        exp = [{"provider": P, "order_id": "o1", "sku": "sku1", "amount": "19.00", "currency": "EUR"}]
        self.assertEqual(s.entitlements[(P, "o1")]["source"], "manual")
        self.assertEqual(m.reconcile(s, exp)[(P, "o1")], "matched")
        self.assertEqual(m.reconcile(s, [])[(P, "o1")], "orphan-entitlement")

    def test_t7_reconciler(self):
        s = run([paid()])
        base = {"provider": P, "order_id": "o1", "sku": "sku1", "amount": "19.00", "currency": "EUR"}
        cases = [({}, "matched"), ({"sku": "x"}, "sku-mismatch"), ({"currency": "USD"}, "currency-mismatch"),
                 ({"amount": "1.00"}, "amount-mismatch"), ({"ambiguous": True}, "owner-review"),
                 ({"order_id": "o9"}, "missing-entitlement")]
        for ch, want in cases:
            before = repr(sorted(s.entitlements.items()))
            self.assertEqual(m.reconcile(s, [{**base, **ch}])[(P, ch.get("order_id", "o1"))], want)
            self.assertEqual(before, repr(sorted(s.entitlements.items())))

    def test_t8_privacy(self):
        def iban_ok(c):
            c = c[4:] + c[:4]
            return int("".join(str(int(ch, 36)) for ch in c)) % 97 == 1
        for d, _, files in os.walk(ROOT):
            if "__pycache__" in d:
                continue
            for f in files:
                txt = open(os.path.join(d, f), encoding="utf-8").read()
                for c in re.findall(r"\b[A-Z]{2}\d{2}[A-Z0-9]{11,30}\b", txt):
                    self.assertFalse(iban_ok(c), (f, c))
                t = re.sub(r"<OWNER_PRIVATE:[a-z_]+>", "", txt)
                self.assertIsNone(re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", t), f)
                self.assertIsNone(re.search(r"\+\d[\d ()-]{8,}\d", t), f)

    def test_t9_separation(self):
        src = open(os.path.join(ROOT, "model.py")).read().lower()
        for w in ("agent_commerce", "agent commerce", "paymentauthorizer", "budget", "capability"):
            self.assertNotIn(w, src.replace("no budget", ""))

    def test_t10_partial_refund(self):
        s = run([paid(), ev("e2", "refunded", amount="5.00")])
        k = (P, "o1")
        self.assertEqual(s.orders[k]["state"], m.PARTIAL)
        self.assertEqual(s.orders[k]["refunded"], Decimal("5.00"))
        self.assertTrue(s.entitlements[k]["active"])
        self.assertIn(k, s.owner_review)
        deliver(s, ev("e3", "refunded", amount="14.00"))
        self.assertEqual(s.orders[k]["state"], m.REFUNDED)

    def test_t11_dispute_recurrence(self):
        d = [paid(), ev("e2", "dispute_opened", dispute_id="d1"), ev("e3", "dispute_won", dispute_id="d1")]
        s = run(d)
        k = (P, "o1")
        self.assertEqual(s.orders[k]["state"], m.PAID)
        for e in d[1:]:
            self.assertEqual(deliver(s, e), "duplicate")
        deliver(s, ev("e4", "dispute_opened", dispute_id="d2"))
        self.assertEqual(s.orders[k]["state"], m.DISPUTED)
        deliver(s, ev("e5", "dispute_lost", dispute_id="d2"))
        self.assertEqual(s.orders[k]["state"], m.REVOKED)
        self.assertFalse(s.entitlements[k]["active"])

    def test_t12_conflicts(self):
        s = m.Store()
        s.manual_grant(P, "o1", "sku1", "19.00", "EUR")
        deliver(s, paid())
        self.assertEqual(len(s.entitlements), 1)
        self.assertEqual(s.entitlements[(P, "o1")]["source"], "manual")
        s2 = m.Store()
        s2.manual_grant(P, "o1", "sku1", "19.00", "EUR")
        deliver(s2, paid(amount="29.00"))
        self.assertEqual(s2.orders[(P, "o1")]["state"], m.HOLD)
        self.assertEqual(len(s2.entitlements), 1)
        for kw in ({"sku": "other"}, {"amount": "1.00"}, {"cur": "USD"}):
            s3 = run([paid()])
            deliver(s3, paid("e9", **kw))
            self.assertEqual(s3.orders[(P, "o1")]["state"], m.HOLD)
            self.assertIn((P, "o1"), s3.owner_review)

    def test_t13_gate(self):
        opts = {"a": {"x": "confirmed", "y": "confirmed"}, "b": {"x": "confirmed", "y": "conditional"},
                "c": {"x": "ineligible"}, "d": {"x": "unknown"}}
        self.assertEqual(m.launch_gate(opts), {"a": "ok", "b": "blocked", "c": "blocked", "d": "blocked"})
        self.assertTrue(m.proposable(opts, "a"))
        for n in "bcd":
            self.assertFalse(m.proposable(opts, n))


if __name__ == "__main__":
    unittest.main()
