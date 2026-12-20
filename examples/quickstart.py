import collections
from lahjafair.domain import Item, PUBLISHED_AVERAGE
from lahjafair.scoring import score_predictions
from lahjafair.models import LongestChoice
from lahjafair.dhabt import allocate
from lahjafair.report import arabic_report

items = [Item(d, str(i), f"سؤال تجريبي {i}", ["أ", "ب ب ب", "ج", "د"], i % 4, "demo")
         for d in ("MSA", "EGY", "MAG") for i in range(40)]
report = score_predictions(items, LongestChoice().predict(items))
print(arabic_report(report, "longest-choice"))
strata = [{"dialect": d, "domain": f"dom{j}", "n_pop": 98,
           "pilot_p": PUBLISHED_AVERAGE[d]/100, "pilot_n": 30}
          for d in ("MSA","EGY","KSA","MAG","SYR","UAE") for j in range(32)]
alloc = allocate(strata, 1400, method="dhabt")
by_d = collections.Counter()
for s, a in zip(strata, alloc): by_d[s["dialect"]] += a
print("DHABT allocation of 1400:", dict(by_d))
