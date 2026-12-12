"use strict";
/* Agent Market Protocol — self-contained browser simulation.
   Mirrors CONTRACT.md / SPEC.md exactly:
   score = price / max(reputation, 0.05), first-price, escrow held before
   execution, deterministic verification (recompute + sha256 proof[:16]),
   reputation: success r += 0.1*(1-r); timeout r *= 0.7; cheat r *= 0.35,
   clamped to [0.01, 1]. Simulated credits only — no real payments. */

/* ---------- SHA-256 (synchronous, so verification matches the spec) ---------- */
function sha256Hex(ascii) {
  function rr(v, a) { return (v >>> a) | (v << (32 - a)); }
  var maxWord = Math.pow(2, 32), result = "";
  var words = [], bitLen = ascii.length * 8;
  var hash = sha256Hex.h = sha256Hex.h || [];
  var k = sha256Hex.k = sha256Hex.k || [];
  var primeCounter = k.length, isComposite = {};
  for (var candidate = 2; primeCounter < 64; candidate++) {
    if (!isComposite[candidate]) {
      for (var i = 0; i < 313; i += candidate) isComposite[i] = candidate;
      hash[primeCounter] = (Math.pow(candidate, 0.5) * maxWord) | 0;
      k[primeCounter++] = (Math.pow(candidate, 1 / 3) * maxWord) | 0;
    }
  }
  ascii += "\x80";
  while ((ascii.length % 64) - 56) ascii += "\x00";
  for (var i = 0; i < ascii.length; i++) {
    var code = ascii.charCodeAt(i);
    if (code >> 8) { /* inputs here are ASCII payloads/outputs by construction */ }
    words[i >> 2] |= code << ((3 - i) % 4) * 8;
  }
  words[words.length] = (bitLen / maxWord) | 0;
  words[words.length] = bitLen;
  for (var j = 0; j < words.length;) {
    var w = words.slice(j, j += 16), oldHash = hash;
    hash = hash.slice(0, 8);
    for (var i = 0; i < 64; i++) {
      var w15 = w[i - 15], w2 = w[i - 2];
      var a = hash[0], e = hash[4];
      var temp1 = hash[7]
        + (rr(e, 6) ^ rr(e, 11) ^ rr(e, 25))
        + ((e & hash[5]) ^ (~e & hash[6]))
        + k[i]
        + (w[i] = (i < 16) ? w[i] : (
            w[i - 16]
            + (rr(w15, 7) ^ rr(w15, 18) ^ (w15 >>> 3))
            + w[i - 7]
            + (rr(w2, 17) ^ rr(w2, 19) ^ (w2 >>> 10))
          ) | 0);
      var temp2 = (rr(a, 2) ^ rr(a, 13) ^ rr(a, 22))
        + ((a & hash[1]) ^ (a & hash[2]) ^ (hash[1] & hash[2]));
      hash = [(temp1 + temp2) | 0].concat(hash);
      hash[4] = (hash[4] + temp1) | 0;
    }
    for (var i = 0; i < 8; i++) hash[i] = (hash[i] + oldHash[i]) | 0;
  }
  for (var i = 0; i < 8; i++) {
    for (var j = 3; j + 1; j--) {
      var b = (hash[i] >> (j * 8)) & 255;
      result += (b < 16 ? "0" : "") + b.toString(16);
    }
  }
  return result;
}

/* ---------- Protocol rules (pure, exposed for inspection/testing) ---------- */
function expectedOutput(payload) {
  var m = /^(-?\d+)\+(-?\d+)$/.exec(payload);
  if (m) return String(parseInt(m[1], 10) + parseInt(m[2], 10));
  if (payload.indexOf("upper:") === 0) return payload.slice(6).toUpperCase();
  return sha256Hex(payload).slice(0, 12);
}
function makeProof(output) { return sha256Hex(output).slice(0, 16); }
function bidScore(price, reputation) { return price / Math.max(reputation, 0.05); }
function verifyResult(task, result) {
  if (result.output !== expectedOutput(task.payload)) {
    return { ok: false, cheated: true, reason: "wrong output (recomputation mismatch)" };
  }
  if (result.proof !== makeProof(result.output)) {
    return { ok: false, cheated: true, reason: "bad proof" };
  }
  return { ok: true, cheated: false, reason: "verified" };
}
function clearAuction(task, ads, bids, reputations) {
  var eligible = bids.filter(function (b) {
    var ad = ads[b.seller_id];
    return ad && b.price <= task.budget && ad.skills.indexOf(task.skill) !== -1;
  });
  if (!eligible.length) return null;
  eligible.sort(function (x, y) {
    var sx = bidScore(x.price, reputations[x.seller_id] != null ? reputations[x.seller_id] : 0.5);
    var sy = bidScore(y.price, reputations[y.seller_id] != null ? reputations[y.seller_id] : 0.5);
    if (sx !== sy) return sx - sy;
    if (x.eta_ticks !== y.eta_ticks) return x.eta_ticks - y.eta_ticks;
    return x.seller_id < y.seller_id ? -1 : 1;
  });
  var w = eligible[0];
  return {
    task_id: task.task_id, seller_id: w.seller_id, price: w.price,
    eta_ticks: w.eta_ticks,
    score: bidScore(w.price, reputations[w.seller_id] != null ? reputations[w.seller_id] : 0.5)
  };
}
window.AgentMarket = {
  sha256Hex: sha256Hex, expectedOutput: expectedOutput, makeProof: makeProof,
  bidScore: bidScore, verifyResult: verifyResult, clearAuction: clearAuction
};

/* ---------- Simulation ---------- */
var NAMES = ["Ada", "Babbage", "Curie", "Dijkstra", "Euler", "Faraday",
             "Gauss", "Hopper", "Iversen", "Johnson", "Knuth", "Lovelace"];
var SKILLS = ["add", "upper", "hash"];
var WORDS = ["market", "escrow", "agent", "bid", "proof", "ledger", "signal", "orbit"];
var reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");

function mulberry32(seed) {
  return function () {
    seed |= 0; seed = (seed + 0x6D2B79F5) | 0;
    var t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

var els = {};
["loading", "app", "run-toggle", "step-once", "reset-market", "cheater-fraction",
 "cheater-value", "speed", "status-live", "market-floor", "bid-layer",
 "current-task", "current-phase", "agent-grid", "task-feed", "phase-track",
 "stat-completed", "stat-cheated", "stat-failed", "stat-escrow", "stat-mean",
 "stat-buyer"].forEach(function (id) { els[id] = document.getElementById(id); });

var state = null;
var generation = 0;      // bumped on reset so stale async cycles stop
var timer = null;

function newMarket() {
  var fraction = Number(els["cheater-fraction"].value) / 100;
  var rng = mulberry32(42);
  var nCheaters = Math.round(NAMES.length * fraction);
  var honestCycle = ["honest", "undercutter", "premium", "honest", "lazy", "honest"];
  var sellers = NAMES.map(function (name, i) {
    var strategy = i < nCheaters ? "cheater" : honestCycle[(i - nCheaters) % honestCycle.length];
    return {
      agent_id: "seller-" + String(i + 1).padStart(2, "0"),
      name: name,
      skills: [SKILLS[i % 3], SKILLS[(i + 1) % 3]],
      capacity: 1 + (i % 3),
      base_price: 9 + Math.floor(rng() * 9),
      strategy: strategy,
      reputation: 0.5,
      credits: 0,
      wins: 0, cheats: 0, timeouts: 0,
      status: "Ready"
    };
  });
  // Shuffle seats deterministically so cheaters are not always first cards.
  for (var i = sellers.length - 1; i > 0; i--) {
    var j = Math.floor(rng() * (i + 1));
    var tmp = sellers[i]; sellers[i] = sellers[j]; sellers[j] = tmp;
  }
  return {
    rng: rng, sellers: sellers, buyerCredits: 10000, escrowHeld: 0,
    taskSeq: 0, completed: 0, cheated: 0, failed: 0, totalPaid: 0,
    running: false, busy: false, winnerId: null
  };
}

function sellerById(id) {
  return state.sellers.filter(function (s) { return s.agent_id === id; })[0];
}
function clampRep(r) { return Math.min(1, Math.max(0.01, r)); }
function phaseDelay() { return Number(els.speed.value); }
function announce(msg) { els["status-live"].textContent = msg; }
function setPhase(name, label) {
  els["current-phase"].textContent = "Phase: " + label;
  Array.prototype.forEach.call(els["phase-track"].children, function (li) {
    li.classList.toggle("active", li.getAttribute("data-phase") === name);
    if (li.getAttribute("data-phase") === name) li.setAttribute("aria-current", "step");
    else li.removeAttribute("aria-current");
  });
}
function wait(ms, gen) {
  return new Promise(function (resolve) {
    var started = Date.now();
    (function poll() {
      if (gen !== generation) return resolve(false);
      if (state.running || state.stepping) {
        if (Date.now() - started >= ms) return resolve(true);
      } else {
        started = Date.now(); // paused: hold this phase
      }
      timer = setTimeout(poll, 60);
    })();
  });
}

function renderAgents() {
  els["agent-grid"].innerHTML = state.sellers.map(function (s) {
    var pct = Math.round(s.reputation * 100);
    return '<li class="agent-card' + (state.winnerId === s.agent_id ? " winner" : "") + '">'
      + '<div class="agent-head"><span class="agent-name">' + s.name + "</span>"
      + '<span class="strategy ' + s.strategy + '">' + s.strategy + "</span></div>"
      + '<div class="agent-meta">' + s.agent_id + " · skills: " + s.skills.join(", ")
      + " · base " + s.base_price + " credits</div>"
      + '<div class="rep-bar" role="img" aria-label="Reputation ' + s.reputation.toFixed(2) + ' of 1.00">'
      + '<div class="rep-fill" style="width:' + pct + '%"></div></div>'
      + '<div class="agent-meta">Reputation <strong>' + s.reputation.toFixed(2) + "</strong>"
      + " · Credits <strong>" + s.credits + "</strong>"
      + " · Wins " + s.wins + " · Cheats caught " + s.cheats + "</div>"
      + '<p class="agent-status">Status: ' + s.status + "</p></li>";
  }).join("");
  renderFloorAgents();
}
function floorPos(i, total) {
  var angle = (i / total) * Math.PI * 2 - Math.PI / 2;
  return { x: 50 + 42 * Math.cos(angle), y: 46 + 38 * Math.sin(angle) };
}
function renderFloorAgents() {
  Array.prototype.forEach.call(
    els["market-floor"].querySelectorAll(".floor-agent"),
    function (n) { n.remove(); });
  state.sellers.forEach(function (s, i) {
    var p = floorPos(i, state.sellers.length);
    var d = document.createElement("div");
    d.className = "floor-agent"
      + (state.winnerId === s.agent_id ? " winner" : "")
      + (s.cheats > 0 ? " cheater-known" : "");
    d.style.left = p.x + "%"; d.style.top = p.y + "%";
    d.textContent = s.name.slice(0, 2).toUpperCase();
    d.title = s.name + " (" + s.strategy + "), reputation " + s.reputation.toFixed(2);
    els["market-floor"].appendChild(d);
  });
}
function renderStats() {
  els["stat-completed"].textContent = state.completed;
  els["stat-cheated"].textContent = state.cheated;
  els["stat-failed"].textContent = state.failed;
  els["stat-escrow"].textContent = state.escrowHeld;
  els["stat-mean"].textContent = state.completed
    ? (state.totalPaid / state.completed).toFixed(1) : "—";
  els["stat-buyer"].textContent = state.buyerCredits;
}
function addFeed(kind, statusText, detail) {
  var li = document.createElement("li");
  li.className = kind;
  var strong = document.createElement("span");
  strong.className = "feed-status " + kind;
  strong.textContent = statusText + " ";
  li.appendChild(strong);
  li.appendChild(document.createTextNode(detail));
  els["task-feed"].insertBefore(li, els["task-feed"].firstChild);
  while (els["task-feed"].children.length > 30) {
    els["task-feed"].removeChild(els["task-feed"].lastChild);
  }
}

function makeTask() {
  var rng = state.rng;
  var skill = SKILLS[Math.floor(rng() * SKILLS.length)];
  var payload;
  if (skill === "add") {
    payload = (2 + Math.floor(rng() * 90)) + "+" + (2 + Math.floor(rng() * 90));
  } else if (skill === "upper") {
    payload = "upper:" + WORDS[Math.floor(rng() * WORDS.length)];
  } else {
    payload = WORDS[Math.floor(rng() * WORDS.length)] + "-" + Math.floor(rng() * 1000);
  }
  state.taskSeq += 1;
  return {
    task_id: "task-" + state.taskSeq, skill: skill, payload: payload,
    budget: 30, deadline_ticks: 5
  };
}
function bidFor(seller, task) {
  if (seller.skills.indexOf(task.skill) === -1) return null;
  var rng = state.rng, price, eta;
  switch (seller.strategy) {
    case "cheater": price = 4 + Math.floor(rng() * 5); eta = 1 + Math.floor(rng() * 3); break;
    case "undercutter": price = Math.max(5, seller.base_price - 4 + Math.floor(rng() * 3)); eta = 2 + Math.floor(rng() * 3); break;
    case "premium": price = seller.base_price + 7 + Math.floor(rng() * 5); eta = 1 + Math.floor(rng() * 2); break;
    case "lazy": price = seller.base_price + Math.floor(rng() * 3); eta = 7 + Math.floor(rng() * 3); break;
    default: price = seller.base_price + Math.floor(rng() * 4); eta = 1 + Math.floor(rng() * 4);
  }
  return { task_id: task.task_id, seller_id: seller.agent_id, price: price, eta_ticks: eta };
}
function flyBids(bids, award) {
  els["bid-layer"].innerHTML = "";
  var floor = els["market-floor"].getBoundingClientRect();
  bids.forEach(function (bid) {
    var idx = state.sellers.indexOf(sellerById(bid.seller_id));
    var p = floorPos(idx, state.sellers.length);
    var chip = document.createElement("span");
    var isWinner = award && award.seller_id === bid.seller_id;
    chip.className = "bid-chip" + (isWinner ? " winner" : "");
    chip.textContent = sellerById(bid.seller_id).name + " · " + bid.price
      + (isWinner ? " ★ winner" : "");
    chip.style.left = (p.x / 100 * floor.width) + "px";
    chip.style.top = (p.y / 100 * floor.height) + "px";
    els["bid-layer"].appendChild(chip);
    if (!reducedMotion.matches && chip.animate) {
      var dx = floor.width / 2 - p.x / 100 * floor.width;
      var dy = floor.height * 0.46 - p.y / 100 * floor.height;
      chip.animate([
        { transform: "translate(-50%, -50%) scale(1)", opacity: 1 },
        { transform: "translate(calc(-50% + " + dx + "px), calc(-50% + " + dy + "px)) scale(.92)",
          opacity: isWinner ? 1 : 0.25 }
      ], { duration: Math.max(280, phaseDelay() * 0.85), easing: "cubic-bezier(.2,.8,.3,1)", fill: "forwards" });
    }
  });
}

async function runOneTask(gen) {
  var task = makeTask();
  state.winnerId = null;
  els["bid-layer"].innerHTML = "";
  setPhase("post", "task posted");
  els["current-task"].textContent = task.task_id + " · skill “" + task.skill
    + "” · payload " + task.payload + " · budget " + task.budget
    + " credits · deadline " + task.deadline_ticks + " ticks";
  announce("Posted " + task.task_id + " (" + task.skill + ", budget " + task.budget + " simulated credits).");
  renderAgents(); renderStats();
  if (!await wait(phaseDelay() * 0.7, gen)) return;

  var ads = {}, reps = {};
  state.sellers.forEach(function (s) {
    ads[s.agent_id] = { agent_id: s.agent_id, skills: s.skills, capacity: s.capacity, base_price: s.base_price };
    reps[s.agent_id] = s.reputation;
  });
  var bids = state.sellers.map(function (s) { return bidFor(s, task); })
    .filter(function (b) { return b !== null; });
  var award = clearAuction(task, ads, bids, reps);

  setPhase("bid", bids.length + " bids flying in");
  flyBids(bids, award);
  announce(bids.length + " eligible sellers bid on " + task.task_id + ".");
  if (!await wait(phaseDelay(), gen)) return;

  if (!award) {
    state.failed += 1;
    setPhase("verify", "no award");
    addFeed("fail", "○ NO AWARD —", task.task_id + " (" + task.payload
      + "): no eligible bid within budget " + task.budget + ". No escrow moved.");
    announce("No eligible bid for " + task.task_id + ". No award, no escrow.");
    renderStats();
    return;
  }

  var winner = sellerById(award.seller_id);
  state.winnerId = winner.agent_id;
  // Escrow deposit: buyer -> held. Credits are conserved.
  state.buyerCredits -= award.price;
  state.escrowHeld += award.price;
  winner.status = "★ Won " + task.task_id + " — executing";
  setPhase("clear", "cleared: " + winner.name + " at " + award.price
    + " credits (score " + award.score.toFixed(1) + "), escrow held");
  announce(winner.name + " won " + task.task_id + " at " + award.price
    + " credits (reputation-adjusted score " + award.score.toFixed(1)
    + "). Escrow holds " + award.price + " simulated credits.");
  renderAgents(); renderStats();
  if (!await wait(phaseDelay() * 0.8, gen)) return;

  setPhase("execute", winner.name + " executing (ETA " + award.eta_ticks + " ticks)");
  if (!await wait(phaseDelay() * 0.8, gen)) return;

  // Execution: cheaters fabricate; lazy sellers miss the deadline.
  var expected = expectedOutput(task.payload);
  var output = winner.strategy === "cheater" ? expected + "!" : expected;
  var result = {
    task_id: task.task_id, seller_id: winner.agent_id,
    output: output, proof: makeProof(output)
  };
  var timedOut = award.eta_ticks > task.deadline_ticks;
  var verdict = timedOut
    ? { ok: false, cheated: false, reason: "timeout: ETA " + award.eta_ticks
        + " ticks exceeded deadline " + task.deadline_ticks }
    : verifyResult(task, result);

  setPhase("verify", "verifying by recomputation");
  if (verdict.ok) {
    state.escrowHeld -= award.price;
    winner.credits += award.price;
    winner.wins += 1;
    winner.reputation = clampRep(winner.reputation + 0.1 * (1 - winner.reputation));
    winner.status = "✓ Verified — paid " + award.price + " credits";
    state.completed += 1;
    state.totalPaid += award.price;
    addFeed("ok", "✓ VERIFIED — paid", task.task_id + " " + task.payload + " → " + output
      + " by " + winner.name + " for " + award.price + " credits (score "
      + award.score.toFixed(1) + "). Reputation now " + winner.reputation.toFixed(2) + ".");
    announce("Verified. Escrow released " + award.price + " credits to " + winner.name + ".");
  } else if (verdict.cheated) {
    state.escrowHeld -= award.price;
    state.buyerCredits += award.price; // refund
    winner.cheats += 1;
    winner.reputation = clampRep(winner.reputation * 0.35);
    winner.status = "✗ Cheat caught — refunded, reputation cut";
    state.cheated += 1;
    addFeed("cheat", "✗ CHEAT CAUGHT — refunded", task.task_id + " " + task.payload
      + ": " + winner.name + " returned “" + output + "”, expected “" + expected
      + "” (" + verdict.reason + "). Escrow refunded; reputation now "
      + winner.reputation.toFixed(2) + ".");
    announce("Cheat caught on " + task.task_id + ". Escrow refunded to buyer; "
      + winner.name + " reputation cut to " + winner.reputation.toFixed(2) + ".");
  } else {
    state.escrowHeld -= award.price;
    state.buyerCredits += award.price; // refund
    winner.timeouts += 1;
    winner.reputation = clampRep(winner.reputation * 0.7);
    winner.status = "⏱ Timed out — refunded";
    state.failed += 1;
    addFeed("fail", "⏱ TIMEOUT — refunded", task.task_id + " " + task.payload + ": "
      + winner.name + " missed the deadline (" + verdict.reason
      + "). Escrow refunded; reputation now " + winner.reputation.toFixed(2) + ".");
    announce("Timeout on " + task.task_id + ". Escrow refunded to buyer.");
  }
  renderAgents(); renderStats();
  await wait(phaseDelay() * 0.55, gen);
}

async function loop(gen) {
  while (gen === generation && state.running) {
    state.busy = true;
    await runOneTask(gen);
    state.busy = false;
  }
}
function setRunning(on) {
  state.running = on;
  els["run-toggle"].textContent = on ? "⏸ Pause market" : "▶ Run market";
  els["run-toggle"].setAttribute("aria-pressed", String(on));
  if (on && !state.busy) loop(generation);
  announce(on ? "Market running." : "Market paused. State is held; resume any time.");
}
function reset(announceIt) {
  generation += 1;
  if (timer) clearTimeout(timer);
  var wasRunning = state && state.running;
  state = newMarket();
  state.stepping = false;
  els["task-feed"].innerHTML = "";
  els["bid-layer"].innerHTML = "";
  els["current-task"].textContent = "No task yet — run the market.";
  setPhase("", "idle");
  els["run-toggle"].textContent = "▶ Run market";
  els["run-toggle"].setAttribute("aria-pressed", "false");
  renderAgents(); renderStats();
  if (announceIt) {
    announce("Market reseated: " + state.sellers.filter(function (s) {
      return s.strategy === "cheater";
    }).length + " of " + state.sellers.length + " sellers are cheaters. "
      + "Buyer funded with 10,000 simulated credits.");
  }
  if (wasRunning) setRunning(true);
}

els["run-toggle"].addEventListener("click", function () { setRunning(!state.running); });
els["step-once"].addEventListener("click", async function () {
  if (state.busy) return;
  state.busy = true; state.stepping = true;
  els["step-once"].disabled = true;
  await runOneTask(generation);
  els["step-once"].disabled = false;
  state.stepping = false; state.busy = false;
});
els["reset-market"].addEventListener("click", function () { reset(true); });
els["cheater-fraction"].addEventListener("input", function () {
  els["cheater-value"].textContent = els["cheater-fraction"].value + "%";
});
els["cheater-fraction"].addEventListener("change", function () { reset(true); });

/* Boot: loading state is already painted; swap it for the app once ready. */
state = newMarket();
state.stepping = false;
renderAgents(); renderStats();
setTimeout(function () {
  els.loading.hidden = true;
  els.app.hidden = false;
  announce("Market ready. " + state.sellers.length + " sellers seated, buyer funded "
    + "with 10,000 simulated credits. Press Run market or Step one task.");
}, reducedMotion.matches ? 60 : 450);
