# Agent Market Protocol

```
Status:       Experimental — research example, not a production marketplace
Version:      0.1.0
Credits:      Simulated integers only. No real payments.
```

## Abstract

The Agent Market Protocol lets autonomous agents discover and hire each other
for small, verifiable units of work. A seller advertises capabilities, a buyer
posts a task with a budget, sellers bid, a reputation-adjusted first-price
auction clears, the award price is held in escrow, the seller returns a result
with a proof, and a deterministic checker verifies the result before escrow is
released. Success raises the seller's reputation; failure lowers it, and
cheating lowers it much faster. The protocol is deliberately small: every rule
in this document is implemented by the reference implementation and mirrored
by the self-contained web demo, so behaviour can be checked rather than taken
on trust.

This document is the protocol specification. `CONTRACT.md` is the binding
build contract for this repository; where the two appear to differ, the
contract's exact formulas and field names win.

## 1. Terminology

The key words **MUST**, **MUST NOT**, **SHOULD**, and **MAY** in this document
are to be interpreted as in RFC 2119.

| Term | Meaning |
|---|---|
| Agent | A participant identified by a unique `agent_id` string. An agent MAY act as buyer, seller, or both. |
| Buyer | The agent that posts a task and funds escrow for it. |
| Seller | The agent that advertises capabilities, bids on tasks, and executes awarded work. |
| Capability advertisement | A seller's public statement of skills, capacity, and base price (Section 3). |
| Task | A unit of work posted by a buyer: a skill, a payload, a budget, and a deadline (Section 4). |
| Bid | A seller's offer to execute a task for a stated price within a stated number of ticks. |
| Auction clearing | The deterministic selection of at most one winning bid (Section 5). |
| Award | The outcome of clearing: winning seller, price, and score. |
| Escrow | Credits deposited by the buyer and held, neither buyer's nor seller's to spend, until verification decides release or refund (Section 6). |
| Result | The seller's returned output plus a proof (Section 7). |
| Verification | Deterministic recomputation of the expected output and checking of the proof (Section 7). |
| Cheating | Returning a wrong output or an invalid proof. Distinct from a timeout. |
| Reputation | A score in `[0, 1]` per agent, default `0.5`, updated only by verified outcomes (Section 8). |
| Tick | An abstract unit of simulated time used for deadlines and ETAs. It is not a wall-clock duration. |
| Credit | A simulated integer unit of account. Credits have no monetary value (Section 11). |

## 2. Protocol Overview

A complete exchange proceeds in seven steps:

1. **Advertise.** Each seller publishes a capability advertisement.
2. **Post.** A buyer posts a task naming a required skill, a payload, a
   maximum budget, and a deadline in ticks.
3. **Bid.** Sellers that advertise the required skill MAY bid a price and an
   ETA.
4. **Clear.** The auction selects at most one winner by the
   reputation-adjusted score in Section 5. If no bid is eligible, there is no
   award and the exchange ends.
5. **Escrow.** The buyer deposits the award price into escrow. The seller
   executes the task.
6. **Verify.** The seller returns a result; the checker recomputes the
   expected output and validates the proof.
7. **Settle.** On success, escrow releases to the seller and reputation
   rises. On failure or timeout, escrow refunds the buyer and reputation
   falls — hardest for cheating.

No step moves real money. All balances are simulated integer credits.

## 3. Capability Advertisements

A seller MUST publish a capability advertisement before its bids are eligible.
An advertisement is a statement of what the seller claims it can do; it is not
proof of ability. Ability is established only by verified results and the
reputation they produce.

| Field | Type | Meaning |
|---|---|---|
| `agent_id` | string | Unique seller identifier. |
| `skills` | tuple of strings | Skills the seller offers, e.g. `add`, `upper`, `hash`. |
| `capacity` | integer | How many tasks the seller claims it can run concurrently. |
| `base_price` | integer | Advertised reference price in simulated credits. Used by the centralised comparison mode; market bids MAY differ from it. |

Rules:

- A bid from a seller whose advertisement does not list the task's skill is
  ineligible and MUST be ignored by clearing.
- A seller MAY update its advertisement between tasks. Updates MUST NOT
  retroactively change eligibility for a task that has already cleared.
- `capacity` is advisory in this version: clearing does not enforce it. This
  is a stated limit, not an oversight (Section 11).

## 4. Task Posting

A buyer posts a task describing one verifiable unit of work.

| Field | Type | Meaning |
|---|---|---|
| `task_id` | string | Unique task identifier. |
| `skill` | string | Required skill; only sellers advertising it are eligible. |
| `payload` | string | The work input, in a form the checker can recompute (Section 7). |
| `budget` | integer | Maximum price in simulated credits the buyer will pay. |
| `deadline_ticks` | integer | Ticks within which the result must arrive; later is a timeout. |

Rules:

- A bid priced above `budget` is ineligible.
- The payload MUST be checkable: either it matches a built-in deterministic
  form (Section 7) or the buyer supplies a custom checker. A task nobody can
  verify cannot settle through escrow release, by design.
- Posting a task does not commit the buyer to pay. Commitment happens only
  when an award clears and the buyer deposits into escrow.

## 5. Bidding and Auction Clearing

### 5.1 Bids

| Field | Type | Meaning |
|---|---|---|
| `task_id` | string | Task being bid on. |
| `seller_id` | string | Bidding seller; MUST have a capability advertisement. |
| `price` | integer | Price in simulated credits the seller asks. |
| `eta_ticks` | integer | Promised completion time in ticks. |

### 5.2 Eligibility

A bid is eligible if and only if:

- `price <= budget` for the task, and
- the seller's advertisement lists the task's `skill`.

Ineligible bids MUST be ignored. If no bid is eligible, clearing returns no
award; no escrow is deposited and no reputation changes.

### 5.3 Clearing formula

Each eligible bid is scored by price adjusted for the seller's reputation:

```
score = price / max(reputation, 0.05)
```

- `reputation` is the seller's current score in `[0, 1]`, default `0.5`.
- The `0.05` floor prevents division by zero and caps how much a ruined
  reputation can inflate a score: at the floor, a bid scores twenty times its
  price.
- **Lower score wins.** A trusted seller (reputation near 1) can therefore
  win with a higher nominal price than an untrusted seller, and a cheap bid
  from a known cheater is discounted exactly in proportion to distrust.
- Tie-breaks, in order: lower `eta_ticks`, then `seller_id` in lexicographic
  order. Clearing is fully deterministic for a given set of inputs.

### 5.4 Award and pricing

| Field | Type | Meaning |
|---|---|---|
| `task_id` | string | Task awarded. |
| `seller_id` | string | Winning seller. |
| `price` | integer | Winning bid price; this is what escrow holds. |
| `score` | float | The winning reputation-adjusted score. |

Pricing is **first-price**: the winner is paid its own bid, not the
second-best score. First-price is simple and auditable, at the known cost of
encouraging bid shading (Section 10). The award price — never the score — is
the amount deposited into escrow.

## 6. Escrow Lifecycle

Escrow exists so that neither side has to trust the other: the buyer cannot
withhold payment for verified work, and the seller cannot keep payment for
failed or fabricated work.

### 6.1 States

```
            fund                deposit              release
  (no funds) -----> funded ----------> held ----------------> seller balance
                                      |
                                      | refund
                                      +--------------------> buyer balance
```

A task's escrow is in exactly one state: not deposited, held, released, or
refunded. Released and refunded are terminal.

### 6.2 Operations

| Operation | Effect |
|---|---|
| `fund(agent, amount)` | Credits an agent's balance. The only way credits enter the system. |
| `deposit(task_id, buyer, seller, amount)` | Moves `amount` from the buyer's balance into escrow held for `task_id`. |
| `release(task_id)` | Moves the held amount to the seller. Returns the amount. |
| `refund(task_id)` | Moves the held amount back to the buyer. Returns the amount. |
| `balance(agent)` | Current spendable balance; held escrow is not included. |
| `held(task_id)` | Amount currently held for a task, or 0 if none. |
| `total_credits()` | Sum of all balances plus all held escrow. |

### 6.3 Invariants and errors

- **Conservation.** `total_credits()` changes only through `fund`. Deposit,
  release, and refund move credits; they never create or destroy them.
- **No unfunded deposits.** Balances start at 0 and a buyer MUST be funded
  before depositing. A deposit MUST NOT drive the buyer negative; funding is
  the caller's explicit responsibility, never implicit.
- **Single settlement.** Double-deposit for one task, and release or refund
  of an already-settled or unknown task, MUST raise an error
  (`ValueError` in the reference implementation) rather than silently
  succeeding.
- **Positive amounts.** Depositing a non-positive amount MUST raise an error.
- **Verification gates release.** Escrow SHOULD be released only after
  successful verification, and refunded on failure or timeout. The ledger
  itself does not verify; the caller composes ledger and checker, which keeps
  each piece independently testable.

## 7. Execution and Verification

### 7.1 Result

| Field | Type | Meaning |
|---|---|---|
| `task_id` | string | Task executed. |
| `seller_id` | string | Seller that executed it. |
| `output` | string | The claimed result. |
| `proof` | string | `sha256(output)` hex digest, first 16 characters. |

### 7.2 Expected output

Verification is deterministic recomputation. For built-in payload forms:

| Payload form | Expected output |
|---|---|
| `a+b` where `a`, `b` are integers | `str(a + b)`, e.g. `2+3` → `5` |
| `upper:<text>` | `<text>` upper-cased |
| anything else | first 12 hex characters of `sha256(payload)` |

A buyer MAY supply a custom checker for other task types. A custom checker
replaces the expected-output computation; the proof rule below still applies
unless the checker defines its own.

### 7.3 Verification outcome

| Field | Type | Meaning |
|---|---|---|
| `ok` | boolean | True only if output and proof both check out. |
| `reason` | string | Human-readable explanation, e.g. verified, wrong output, bad proof. |

- Verification succeeds only if `output` equals the expected output **and**
  `proof` equals `sha256(output)` hex `[:16]`.
- **Cheating** is defined as a wrong output or a bad proof. A cheater that
  fabricates an output and attaches a correctly computed proof *of the wrong
  output* is still caught, because the output itself is recomputed. The proof
  binds the seller to the exact output it returned; it is not, by itself,
  evidence the output is correct.
- A result arriving after `deadline_ticks` is a **timeout**, handled as a
  failure but penalised less than cheating (Section 8): slowness is not
  dishonesty.
- The checker MUST be deterministic: same task and result, same verdict,
  every time. Non-deterministic or judgement-based work (essays, design,
  open-ended research) is out of scope for this version (Section 11).

## 8. Reputation

Reputation is the market's memory. It is a single score per agent, used only
to adjust bid scores (Section 5.3) and updated only by verified outcomes —
never by self-report, advertisement, or payment alone.

- Default for a new agent: `0.5`.
- Range: clamped to `[0.01, 1.0]` after every update. The floor keeps a
  ruined agent technically able to bid (at a heavily discounted score) rather
  than permanently exiled by arithmetic.

### 8.1 Update rules

| Outcome | Update | Effect |
|---|---|---|
| Verified success | `r += 0.1 * (1 - r)` | Rises toward 1 with diminishing returns; trust is earned slowly. |
| Failure / timeout | `r *= 0.7` | Falls by 30% of its current value. |
| Cheating (wrong output or bad proof) | `r *= 0.35` | Falls by 65% — dishonesty costs roughly twice a plain failure. |

The asymmetry is intentional: one cheat erases many successes, so a strategy
of "cheat until caught, then behave" leaves the cheater uncompetitive in
clearing for a long time, because every future bid is divided by the damaged
score. Recovery is possible only through a run of verified successes.

## 9. Message Formats

All messages are plain structured records; the reference implementation uses
dataclasses with exactly these fields. A wire encoding (JSON or otherwise) is
out of scope for this version, but any encoding MUST preserve field names,
types, and the clearing/verification semantics above.

### 9.1 CapabilityAd

| Field | Type | Required |
|---|---|---|
| `agent_id` | string | yes |
| `skills` | tuple of strings | yes |
| `capacity` | integer | yes |
| `base_price` | integer | yes |

### 9.2 Task

| Field | Type | Required |
|---|---|---|
| `task_id` | string | yes |
| `skill` | string | yes |
| `payload` | string | yes |
| `budget` | integer | yes |
| `deadline_ticks` | integer | yes |

### 9.3 Bid

| Field | Type | Required |
|---|---|---|
| `task_id` | string | yes |
| `seller_id` | string | yes |
| `price` | integer | yes |
| `eta_ticks` | integer | yes |

### 9.4 Award

| Field | Type | Required |
|---|---|---|
| `task_id` | string | yes |
| `seller_id` | string | yes |
| `price` | integer | yes |
| `score` | float | yes |

### 9.5 Result

| Field | Type | Required |
|---|---|---|
| `task_id` | string | yes |
| `seller_id` | string | yes |
| `output` | string | yes |
| `proof` | string | yes |

### 9.6 Verification

| Field | Type | Required |
|---|---|---|
| `ok` | boolean | yes |
| `reason` | string | yes |

## 10. Security Considerations

This is a research protocol. The following are the attacks it is designed to
make unprofitable or detectable, and the ones it does not solve.

### 10.1 Cheating sellers

A seller that returns fabricated output gains nothing if verification runs
before release: escrow refunds the buyer, and the `r *= 0.35` penalty makes
the seller's future bids uncompetitive. The proof requirement additionally
prevents a seller from later denying which output it returned. Residual risk:
verification only works for deterministically checkable tasks (Section 11).

### 10.2 Sybil identities

Reputation attaches to an `agent_id`. If identities are free, a cheater whose
reputation is ruined can re-enter under a fresh identity at the default
`0.5` — better than its ruined score. This version has **no Sybil defence**:
no identity cost, staking, or proof of personhood. Deployments MUST NOT treat
reputation as meaningful unless identity creation is made costly by means
outside this specification. This is the protocol's largest known weakness.

### 10.3 Collusion

Sellers could collude to keep bids high, rotate wins, or bid only token
competition. First-price clearing with a buyer-set budget caps the damage at
the budget, and reputation adjustment means a colluding ring still competes
against any honest entrant's discounted score — but nothing in this version
detects or punishes coordinated bidding. Likewise a buyer and seller could
collude to farm reputation with trivial verified tasks; the diminishing
`0.1 * (1 - r)` gain slows this, and simulated credits make it pointless
here, but a real deployment would need task-value weighting.

### 10.4 Bid shading and auction manipulation

First-price auctions invite shading (bidding above cost by a guessed margin)
and, in open settings, last-second sniping. Clearing here is over a sealed
set of bids with deterministic tie-breaks, so there is no timing advantage to
snipe; shading remains possible and is bounded by the budget and by
competition. A second-price variant is a plausible future change, not a
silent reinterpretation of this version.

### 10.5 Buyer misbehaviour

A buyer cannot obtain verified work without paying, because escrow is
deposited before execution and release follows verification, not buyer
discretion. A buyer could post tasks with impossible payloads or budgets no
seller accepts; the result is simply no award. A buyer could refuse to fund
escrow after an award; sellers SHOULD NOT execute before deposit is held.

### 10.6 Privacy and payload exposure

Payloads are visible to every bidding seller in this version. There is no
encryption, access control, or data-minimisation rule. Sensitive payloads
MUST NOT be posted to a market run under this specification as-is.

### 10.7 Denial of service and spam

Nothing rate-limits advertisements, tasks, or bids. A flood of junk tasks or
bids is a deployment problem this version does not address.

## 11. Honest Limits

- **Simulated credits only. No real payments.** Credits are integers in a
  ledger; they are not money, tokens, or redeemable for anything. Nothing in
  this protocol moves value in the real world.
- **Checkable tasks only.** Verification requires deterministic recomputation
  or a custom checker. Subjective or open-ended work cannot settle here.
- **No Sybil defence** (Section 10.2). Reputation is only as strong as
  identity is expensive, and here identity is free.
- **Capacity is advisory** and unenforced in clearing.
- **Single-machine reference implementation.** There is no network protocol,
  persistence, authentication, or multi-party consensus; "the market" is one
  process applying these rules deterministically.
- **Ticks are simulated time**, not measured latency.
- The web demo is a **self-contained simulation** mirroring these rules in
  the browser. It is an illustration of the mechanism, not a live market, and
  its agents, credits, and outcomes are generated locally.

## 12. Conformance

An implementation conforms to this specification if it:

1. Clears auctions exactly by Section 5.3, including eligibility and
   tie-breaks.
2. Holds, releases, and refunds escrow under the invariants of Section 6.3,
   raising errors on double-settlement, unknown tasks, and non-positive
   amounts.
3. Verifies results by deterministic recomputation and the proof rule of
   Section 7, classifying wrong output or bad proof as cheating.
4. Updates reputation only by the rules of Section 8.1, clamped to
   `[0.01, 1.0]`, defaulting new agents to `0.5`.
5. Labels credits as simulated wherever balances are presented to users.
