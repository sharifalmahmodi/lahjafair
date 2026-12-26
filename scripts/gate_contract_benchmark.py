"""Sequential-gate contract benchmark (0.5.0).

Pre-registered in the release notes: legacy (0.4.0) SequentialGate used the
alpha=0.01 boundary (2.576) for every alpha != 0.05 at interim looks but
hardcoded the alpha=0.05 value (1.959964) at the final look, validated no
inputs, never terminated on drop_se=0, and let a terminal decision flip on
an extra look. The legacy column below is a labelled reproduction of the
0.4.0 logic, verified row-for-row against a live probe of the unmodified
0.4.0 code before the fix. The fixed column imports the shipped gate.
Writes docs/gate-contract.json.
"""
import json, pathlib, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
from lahjafair.dhabt import SequentialGate, GateContractError


class LegacyGate:
    """Labelled reproduction of the pre-0.5.0 SequentialGate logic."""
    def __init__(self, max_items, alpha=0.05, min_drop=0.02):
        self.max_items = max_items; self.alpha = alpha; self.min_drop = min_drop
        self.spent = 0; self.looks = 0
    def boundary_z(self, info_fraction):
        t = min(max(info_fraction, 0.01), 1.0)
        base = 1.959964 if self.alpha == 0.05 else 2.576
        return base / (t ** 0.25)
    def decide(self, drop_estimate, drop_se, items_used):
        self.looks += 1; self.spent = items_used
        if drop_se <= 0: return "CONTINUE"
        z = drop_estimate / drop_se
        bound = self.boundary_z(items_used / self.max_items)
        if z > bound and drop_estimate > self.min_drop: return "DROP"
        if items_used >= self.max_items:
            return "DROP" if (z > 1.959964 and drop_estimate > self.min_drop) else "NO_DROP"
        if drop_estimate + 1.0 * drop_se < self.min_drop and items_used > 0.3 * self.max_items:
            return "NO_DROP"
        return "CONTINUE"


def outcome(fn):
    try:
        return {"result": fn()}
    except Exception as e:
        return {"refused": f"{type(e).__name__}: {e}"}


INVALID = [
    ("alpha_0", lambda G: G(2800, alpha=0).decide(0.10, 0.01, 2800)),
    ("alpha_1p5", lambda G: G(2800, alpha=1.5).decide(0.10, 0.01, 2800)),
    ("alpha_neg", lambda G: G(2800, alpha=-0.05).decide(0.10, 0.01, 2800)),
    ("max_items_0", lambda G: G(0).decide(0.10, 0.01, 0)),
    ("max_items_neg", lambda G: G(-100).decide(0.10, 0.01, 50)),
    ("min_drop_neg", lambda G: G(2800, min_drop=-0.5).decide(0.001, 0.0001, 2800)),
    ("min_drop_2", lambda G: G(2800, min_drop=2).decide(0.5, 0.01, 2800)),
    ("drop_nan", lambda G: G(2800).decide(float("nan"), 0.01, 2800)),
    ("se_inf", lambda G: G(2800).decide(0.10, float("inf"), 2800)),
    ("se_nan", lambda G: G(2800).decide(0.10, float("nan"), 2800)),
    ("se_zero_at_max", lambda G: G(2800).decide(0.10, 0.0, 2800)),
    ("items_neg", lambda G: G(2800).decide(0.10, 0.01, -500)),
    ("items_over_max", lambda G: G(2800).decide(0.0, 0.01, 999999)),
    ("drop_over_1", lambda G: G(2800).decide(5.0, 0.01, 2800)),
]


def main():
    report = {"release": "0.5.0", "bars": {}}
    # B1: alpha handling
    report["alpha"] = {
        "legacy": {
            "alpha001_boundary_final": LegacyGate(2800, alpha=0.01).boundary_z(1.0),
            "alpha001_z22_final": LegacyGate(2800, alpha=0.01).decide(0.022, 0.01, 2800),
            "alpha010_boundary_half": LegacyGate(2800, alpha=0.10).boundary_z(0.5),
            "alpha001_boundary_half": LegacyGate(2800, alpha=0.01).boundary_z(0.5),
            "alpha0001_boundary_final": LegacyGate(2800, alpha=0.001).boundary_z(1.0),
        },
        "fixed": {
            "alpha001_boundary_final": SequentialGate(2800, alpha=0.01).boundary_z(1.0),
            "alpha001_z22_final": SequentialGate(2800, alpha=0.01).decide(0.022, 0.01, 2800),
            "alpha010_boundary_half": SequentialGate(2800, alpha=0.10).boundary_z(0.5),
            "alpha001_boundary_half": SequentialGate(2800, alpha=0.01).boundary_z(0.5),
            "alpha0001_boundary_final": SequentialGate(2800, alpha=0.001).boundary_z(1.0),
            "alpha005_boundary_final": SequentialGate(2800).boundary_z(1.0),
        },
    }
    report["bars"]["B1_alpha001_final_drop_at_z22"] = (
        report["alpha"]["legacy"]["alpha001_z22_final"] == "DROP"
        and report["alpha"]["fixed"]["alpha001_z22_final"] == "NO_DROP")
    # B2: invalid inputs
    report["invalid"] = {name: {"legacy": outcome(lambda f=fn: f(LegacyGate)),
                                "fixed": outcome(lambda f=fn: f(SequentialGate))}
                         for name, fn in INVALID}
    legacy_bad = sum(1 for v in report["invalid"].values()
                     if "result" in v["legacy"] or "GateContractError" not in v["legacy"].get("refused", ""))
    fixed_refused = sum(1 for v in report["invalid"].values()
                        if "GateContractError" in v["fixed"].get("refused", ""))
    report["invalid_summary"] = {"cases": len(INVALID),
                                 "legacy_silently_decided_or_unnamed_crash": legacy_bad,
                                 "fixed_refused_by_name": fixed_refused}
    report["bars"]["B2_invalid_inputs"] = legacy_bad >= 5 and fixed_refused == len(INVALID)
    # B3: latch + backwards items
    def flip(G):
        g = G(2800)
        return [g.decide(0.10, 0.01, 350), g.decide(0.0, 0.01, 2800)]
    def backwards(G):
        g = G(2800); g.decide(0.01, 0.02, 2000)
        return outcome(lambda: g.decide(0.01, 0.02, 100))
    report["latch"] = {"legacy_flip": flip(LegacyGate), "fixed_flip": flip(SequentialGate),
                       "legacy_backwards": backwards(LegacyGate),
                       "fixed_backwards": backwards(SequentialGate)}
    report["bars"]["B3_terminal_flip"] = (
        report["latch"]["legacy_flip"] == ["DROP", "NO_DROP"]
        and report["latch"]["fixed_flip"] == ["DROP", "DROP"])
    # Default alpha=0.05 equivalence sweep vs legacy (single look per gate)
    mismatches = []
    total = 0
    for items in (0, 100, 350, 700, 1400, 2100, 2800):
        for drop in (-0.05, -0.01, 0.0, 0.01, 0.021, 0.03, 0.05, 0.10):
            for se in (0.005, 0.01, 0.02, 0.04):
                total += 1
                legacy = LegacyGate(2800).decide(drop, se, items)
                fixed = SequentialGate(2800).decide(drop, se, items)
                if legacy != fixed:
                    mismatches.append({"items": items, "drop": drop, "se": se,
                                       "legacy": legacy, "fixed": fixed})
    report["default_alpha_equivalence"] = {"cases": total, "mismatches": mismatches}
    out = pathlib.Path(__file__).resolve().parents[1] / "docs" / "gate-contract.json"
    out.write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps({"bars": report["bars"],
                      "invalid_summary": report["invalid_summary"],
                      "equivalence": {"cases": total, "mismatches": len(mismatches)},
                      "alpha_fixed": report["alpha"]["fixed"]}, indent=1))


if __name__ == "__main__":
    main()
