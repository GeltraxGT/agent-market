# Agent Market Protocol — Build Contract (binding)

GeltraxGT only. Python stdlib only. No real payments; credits are simulated integers.
No backdating, no farming. Real PRs/issues only.

## Roles and flow
1. Seller publishes CapabilityAd(agent_id, skills tuple[str], capacity int, base_price int).
2. Buyer posts Task(task_id, skill, payload str, budget int, deadline_ticks int).
3. Sellers bid Bid(task_id, seller_id, price int, eta_ticks int).
4. Auction clears: eligible bids are price<=budget and seller advertises skill.
   Score = price / max(reputation,0.05)  (lower wins; reputation in [0,1], default 0.5).
   Tie-break: lower eta, then seller_id lexicographic. Winner pays its bid (first-price),
   held in escrow. No eligible bid -> no award.
5. Buyer deposits award price into EscrowLedger. Seller executes.
6. Result(task_id, seller_id, output str, proof str). Verification: deterministic checker
   recomputes expected output for task payload; proof must equal sha256(output) hex[:16]
   unless a custom checker is supplied. Cheating = wrong output or bad proof.
7. Verified -> escrow releases to seller, reputation up. Failed/timeout -> escrow refunds
   buyer, reputation down (cheating penalised harder than timeout).

## Module ownership
- Slice A (issue #1): market/protocol.py, market/auction.py, market/escrow.py,
  market/reputation.py, tests/test_protocol.py, tests/test_auction.py,
  tests/test_escrow_reputation.py
- Slice B (issue #2): market/agents.py, market/sim.py, benchmarks/bench.py,
  tests/test_sim.py. Depends only on Slice A public API below.
- Slice C (issue #3): SPEC.md, web/index.html, web/market.css, web/market.js,
  tests/test_web_contract.py. Demo is self-contained simulation in JS mirroring rules;
  no external resources; loading state; honest simulated-credits label.

## Slice A public API (exact)
protocol.py: dataclasses CapabilityAd, Task, Bid, Award(task_id,seller_id,price,score),
  Result, Verification(ok:bool, reason:str); expected_output(payload)->str
  (payload "a+b" ints -> str(a+b); "upper:<text>" -> text.upper(); else sha256(payload)[:12]);
  make_proof(output)->str; verify_result(task,result,checker=None)->Verification.
auction.py: clear_auction(task, ads:dict[str,CapabilityAd], bids:list[Bid],
  reputations:dict[str,float]) -> Award|None; bid_score(price,reputation)->float.
escrow.py: EscrowLedger with deposit(task_id,buyer,seller,amount), release(task_id)->int,
  refund(task_id)->int, balance(agent)->int, held(task_id)->int; ValueError on
  double-deposit/release/refund, unknown task, non-positive amount. Balances start 0;
  deposit may drive buyer negative? NO: caller funds via fund(agent,amount) first.
  fund(agent,amount), total_credits() conserved across fund/deposit/release/refund.
reputation.py: ReputationBook(default=0.5) get(agent), record_success(agent),
  record_failure(agent,cheated=False), scores dict copy. Update: success r+=0.1*(1-r);
  failure r*=0.7; cheated r*=0.35. Clamp [0.01,1.0].

## Slice B public API
agents.py: SellerAgent(agent_id,skills,strategy,cost) strategy in
  {honest,undercutter,premium,cheater,lazy}; bid_for(task)->Bid|None;
  execute(task)->Result (cheater returns wrong output with valid-looking proof of wrong
  output; lazy may exceed deadline -> sim treats as timeout).
  BuyerAgent(agent_id,budget_per_task).
sim.py: run_simulation(seed=42, n_tasks=200, n_sellers=12, cheater_fraction=0.25,
  mode="market"|"central") -> dict with keys: mode, tasks, completed, failed, cheated,
  detected, total_cost, mean_cost, mean_ticks, escrow_refunded, final_reputations.
  Central mode: assign cheapest advertised base_price seller round-robin ignoring
  reputation/bids, same execution/verification/escrow accounting, for comparison.
  Deterministic for a seed. CLI: python3 -m market.sim [--seed N] prints JSON.
benchmarks/bench.py: runs market vs central at cheater fractions 0,0.25,0.5,
  writes benchmarks/results.json, prints table.

## Verification bar
unittest discover green; CI Python 3.10+3.12; PRs merged only after green CI;
fresh-clone tests; Pages live 200; screenshots real captures.
