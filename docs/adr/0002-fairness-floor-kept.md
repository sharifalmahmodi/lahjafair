# ADR 0002: Keep the dialect fairness floor despite RMSE cost
Context: ablation shows removing the 10% dialect floor improves gap RMSE
(.0403 vs .0410 at 1,400). Decision: keep the floor — a gate that can starve
a dialect entirely fails its purpose even if a metric improves. Consequence:
small, declared RMSE cost for a hard fairness guarantee.
