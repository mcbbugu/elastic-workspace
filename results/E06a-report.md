# EW-010 / E06a

Executed bounded four-object finite-state scheduling simulation in JavaScript. No actual memory pressure, disk mutation, Codex or user data. Exact oracle is only for modeled graph and costs. See e06a-model.json for every path and cost. Memory and disk use abstract slots; costs are explicitly chosen illustrative units, not calibrated milliseconds or energy. EW-009 motivated heterogeneous recovery costs; no fitting to prior timings. Each policy receives same initial state, budgets, and trace, protected U never G. Offline sees complete trace; online sees prefix and current request. Biased B cost estimate 15 vs actual 150. All transitions checked on true graph, all 40 runs >= offline optimum; two independent endpoint-pair enumerations match DP and impossible U request refused. The DP and enumeration share graph, so not independent validation of graph. No real workload or durability claim.

Aggregate costs across five traces per budget:

- normal/offline: 2502
- normal/myopic: 3385
- normal/history: 2816
- normal/biased: 3239
- tight/offline: 3397
- tight/myopic: 3397
- tight/history: 3463
- tight/biased: 3463

KA: Berger, Beckmann, Harchol-Balter (2018), Practical Bounds on Optimal Caching with Variable Object Sizes, https://pdl.cmu.edu/PDL-FTP/associated/pomacs32-berger_abs.shtml (abstract read; heterogeneous caching optimality difficult; no transfer of theoretical bound). Prior EW-009 GreedyDual-Size retained. CYM: next test measured transition costs, persistence with protected data and crash/failure; no new architecture. PTS baseline a5e3984d79bd9a4dae17ef8105a48efce163a6f6.
