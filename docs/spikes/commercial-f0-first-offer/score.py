#!/usr/bin/env python3
"""Deterministic scoring model for spike mctlhq/.github#428 (stdlib only).

Unknown (null) inputs are never scored favorably: the lower bound counts them
as 0, the upper bound as the scale maximum. Candidates are ordered by lower
bound; the ranking is incomplete when an unknown could change the order.
An unresolved mandatory gate blocks launch regardless of score.
"""
import json
import sys

CRITERIA = ("readiness", "value", "time", "margin", "distribution", "legal")


def normalize(weights):
    total = float(sum(weights.values()))
    return {k: weights[k] / total for k in CRITERIA}


def score_range(cand, weights, scale_max):
    w = normalize(weights)
    lo = hi = 0.0
    unknown = []
    for c in CRITERIA:
        val = cand["scores"][c][0]
        if val is None:
            unknown.append(c)
            hi += w[c] * scale_max
        else:
            lo += w[c] * val
            hi += w[c] * val
    f = 100.0 / scale_max
    return round(lo * f, 2), round(hi * f, 2), unknown


def blockers(cand):
    return [g["id"] for g in cand["gates"] if not g["resolved"]]


def rank(fixture, weights=None):
    weights = weights or fixture["weights"]
    rows = []
    for cand in fixture["candidates"]:
        lo, hi, unknown = score_range(cand, weights, fixture["scale_max"])
        b = blockers(cand)
        rows.append({"id": cand["id"], "lower": lo, "upper": hi, "unknown": unknown,
                     "blockers": b, "launch_blocked": bool(b)})
    rows.sort(key=lambda r: (-r["lower"], -r["upper"], r["id"]))
    for i, r in enumerate(rows):
        r["rank"] = i + 1
    # incomplete: some unknown-bearing candidate's range overlaps another's in a way that could flip order
    incomplete = False
    for i, a in enumerate(rows):
        for b in rows[i + 1:]:
            if (a["unknown"] or b["unknown"]) and b["upper"] > a["lower"]:
                incomplete = True
    return rows, incomplete


def shifted(weights, key, delta):
    new = {k: float(v) for k, v in weights.items()}
    new[key] = max(0.0, new[key] + delta)
    rest = sum(v for k, v in new.items() if k != key)
    target = 100.0 - new[key]
    for k in new:
        if k != key:
            new[k] = new[k] * target / rest if rest else 0.0
    return new


def sensitivity(fixture):
    base_rows, _ = rank(fixture)
    base_top = base_rows[0]["id"]
    out = []
    for key in CRITERIA:
        for sign in (-1, 1):
            w = shifted(fixture["weights"], key, sign * fixture["sensitivity_shift"])
            rows, _ = rank(fixture, w)
            out.append({"weight": key, "delta": sign * fixture["sensitivity_shift"],
                        "top": rows[0]["id"], "top_changed": rows[0]["id"] != base_top})
    return base_top, out


def margins(fixture):
    out = []
    for cand in fixture["candidates"]:
        costs = cand["costs"]
        if cand["price"] is None or any(v is None for v in costs.values()):
            out.append({"id": cand["id"], "margin": "not computable"})
        else:
            out.append({"id": cand["id"], "margin": round(cand["price"] - sum(costs.values()), 2)})
    return out


def report(fixture):
    rows, incomplete = rank(fixture)
    base_top, sens = sensitivity(fixture)
    return {"weights": fixture["weights"], "ranking": rows, "ranking_incomplete": incomplete,
            "top_by_lower_bound": base_top, "sensitivity": sens,
            "top_stable": not any(s["top_changed"] for s in sens), "margins": margins(fixture)}


def main(argv):
    with open(argv[1], encoding="utf-8") as fh:
        fixture = json.load(fh)
    rep = report(fixture)
    print("weights:", json.dumps(rep["weights"], sort_keys=True))
    print("rank id lower upper unknown blocked-by")
    for r in rep["ranking"]:
        print(r["rank"], r["id"], r["lower"], r["upper"], ",".join(r["unknown"]) or "-",
              ",".join(r["blockers"]) or "-" , "BLOCKED" if r["launch_blocked"] else "launchable")
    print("ranking_incomplete:", rep["ranking_incomplete"])
    print("top_by_lower_bound:", rep["top_by_lower_bound"])
    for s in rep["sensitivity"]:
        print("sensitivity", s["weight"], "%+d" % s["delta"], "top", s["top"], "changed" if s["top_changed"] else "same")
    print("top_stable:", rep["top_stable"])
    for m in rep["margins"]:
        print("margin", m["id"], m["margin"])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
