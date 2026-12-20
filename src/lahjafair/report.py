"""Arabic release-gate report from a scoring report dict."""
from .domain import DIALECTS

def arabic_report(report, model_name=""):
    lines = [f"# تقرير بوابة الإصدار — LahjaFair", ""]
    if model_name: lines.append(f"النموذج: {model_name}")
    lines.append(f"عدد البنود: {report['n']} | الدقة الكلية: {report['overall_accuracy']:.1%}")
    lines.append("")
    lines.append("| اللهجة | الدقة | فترة الثقة ٩٥٪ | العدد |")
    lines.append("|---|---|---|---|")
    for d, v in report["by_dialect"].items():
        name = DIALECTS.get(d, {}).get("name_ar", d)
        lines.append(f"| {name} ({d}) | {v['accuracy']:.1%} | {v['ci95'][0]:.1%}–{v['ci95'][1]:.1%} | {v['n']} |")
    if "worst_dialect" in report:
        w = report["worst_dialect"]
        lines += ["", f"أضعف لهجة: {DIALECTS[w]['name_ar']} ({w})",
                  f"فجوة الفصحى عن أضعف لهجة: {report['msa_gap_points']} نقطة",
                  f"نسبة الإنصاف (الأدنى/الأعلى بين اللهجات): {report['fairness_minmax_ratio']}"]
    lines += ["", "ملاحظة: الرقم الكلي وحده لا يكفي لقرار الإصدار؛ القرار على أضعف لهجة وفجوتها."]
    return "\n".join(lines)
