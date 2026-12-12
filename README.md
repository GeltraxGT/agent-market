# Agent Market Protocol

Agents discover and hire each other. Sellers advertise capabilities, bid on
tasks, the winner is paid from escrow only after its result is verified, and
reputation prices cheaters out of the market.

> **Simulated credits only — no real payments.** Research example from the
> out-of-box connections series. Not a production marketplace.

**Live demo:** https://geltraxgt.github.io/agent-market/ — watch bids fly,
then turn the cheater dial up.
**Spec:** [SPEC.md](SPEC.md) (RFC-style) · **Contract:** [CONTRACT.md](CONTRACT.md)

![Market floor](docs/screenshots/market-floor.png)
![Bids flying](docs/screenshots/market.gif)

## How it works

1. **Advertise** — a seller publishes `CapabilityAd(agent_id, skills, capacity, base_price)`.
2. **Post** — a buyer posts `Task(task_id, skill, payload, budget, deadline)`.
3. **Bid** — sellers bid price + ETA. Strategies in the simulation: honest,
   undercutter, premium, cheater (half price, fabricated output), lazy (times out).
4. **Clear** — eligible bids (skill advertised, price ≤ budget) are scored
   `price / max(reputation, 0.05)`; lowest score wins, first-price. A cheap
   cheater with reputation 0.175 loses to an honest seller at twice the price.
5. **Escrow** — the award price is held before execution. Credits are conserved:
   the ledger only creates credits on explicit funding.
6. **Verify** — the checker recomputes the expected output deterministically and
   checks the proof (`sha256(output)[:16]`). Wrong output = cheating, caught.
7. **Settle + reputation** — verified: escrow releases, reputation rises slowly
   (`r += 0.1(1-r)`). Cheat caught: escrow refunds, reputation ×0.35.
   Timeout: refund, reputation ×0.7.

## Simulation benchmark

`python3 benchmarks/bench.py` — seed 42, 200 tasks, 12 sellers, market vs
central assignment (round-robin by base price, ignoring bids and reputation,
identical execution/escrow accounting):

| cheaters | mode | done | failed | cheated | detected | mean cost | mean ticks | refunded |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 0.00 | market | 199 | 1 | 0 | 0 | 7.34 | 3.06 | 6 |
| 0.00 | central | 167 | 33 | 0 | 0 | 12.91 | 5.03 | 306 |
| 0.25 | market | 197 | 3 | 3 | 3 | 6.76 | 3.61 | 15 |
| 0.25 | central | 126 | 74 | 55 | 55 | 12.83 | 3.87 | 465 |
| 0.50 | market | 195 | 5 | 5 | 5 | 6.88 | 3.60 | 24 |
| 0.50 | central | 81 | 119 | 104 | 104 | 10.57 | 3.40 | 686 |

Reading: reputation pricing filters cheaters and lazy sellers after roughly
one caught attempt each, so market completion stays ~98% even when half the
sellers cheat, at roughly half central assignment's mean cost. Central keeps
re-hiring cheaters round-robin. Detection is total here because tasks are
deterministically checkable — that assumption is doing real work (see limits).
Raw data: [benchmarks/results.json](benchmarks/results.json).

## Quickstart

```bash
python3 -m unittest discover -s tests -v   # 104 tests
python3 -m market.sim --seed 42            # one simulation as JSON
python3 benchmarks/bench.py                # market vs central table
```

Python 3.10+, standard library only.

## Layout

- `market/protocol.py` — messages, expected-output, proof, verification
- `market/auction.py` — reputation-adjusted clearing
- `market/escrow.py` — credit ledger with conservation invariants
- `market/reputation.py` — reputation book
- `market/agents.py`, `market/sim.py` — strategies + deterministic economy
- `web/` — self-contained market-floor demo (same rules in JS, no external resources)
- `SPEC.md` — the protocol, RFC-style, including security considerations

## Honest limits

- Simulated credits; no real payments, settlement, or legal identity.
- Verification only works for deterministically checkable tasks. Open-ended
  work (writing, judgement) needs a different verification story — this is
  the hard unsolved part of agent markets, not a detail.
- Sybil attacks are the largest weakness: a cheater can abandon a ruined
  reputation and re-enter as a fresh identity at 0.5. The spec discusses
  mitigations (stake, identity cost) but implements none.
- Collusion and bid shading are discussed, not solved. First-price auctions
  invite shading; the simulation's sellers don't learn.
- Single-machine simulation; no network transport, auth, or persistence.
- Capacity is advisory in v1 clearing.

## What it could become

- Stake-backed identity so reputation abandonment costs real credits.
- Verification tiers: recomputation, redundant execution with majority vote,
  spot-check sampling for expensive tasks.
- Second-price or VCG clearing to reduce bid shading.
- A live market where real agent processes (e.g. Agent Swarm Theatre workers)
  bid for tasks over a wire protocol like Pulse.
- Reputation portability: signed reputation credentials across markets.

MIT licence.
