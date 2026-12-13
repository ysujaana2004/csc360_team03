# Individual report: use case 1 — AI lecture captions

**Report due: December 16, 2026, at 6:30 p.m.**

- Student name: Patience Divine Aimee IZERE
- Group: Group 3
- Repository checkout commit: `288d483034b9897e85aae54a9855254b2939a715` (the `csc36000_fall2026` checkout; each run's `config.json` records the commit seen at run time)
- Final exam choice: **individual presentation**

All times below are **simulated seconds**, not real measurements. The lab supplies fixed example captions; it does not process audio or evaluate caption quality.

## 1. My use case and its required outcomes

A lecture application sends one short request per piece of speech to a distributed captioning service. Students watch captions live, so a caption that arrives after ~350 ms is useless even if it is eventually delivered, but the service must still *say so promptly* rather than stay silent. Afterward, students review a saved record, so every caption the service actually generated must be archived exactly once, and an activity counter must total those completions correctly in five-second event-time windows, including completions whose notification arrives late.

The moving parts: the lecture app submits requests; an **AI worker** (simulated response generator, not a real model) produces a fixed example caption in ~0.12 simulated seconds; a **request handler / result path** returns the caption to the caller; three **storage nodes** (`n0`, `n1`, `n2`) hold the saved completion record under a partitioning/routing/replication policy; and two **message readers**, `archive` and `metrics`, consume completion notices from a retained stream so the caller does not have to wait for them.

The core tension I investigated: keeping the live caption path fast and honest under slow workers, request surges, and late-arriving completion notices, while the archive and metrics readers still account for every generated completion by the 50-second stopping time.

My case description and exact requirements are in `final_project/use_cases/use_case_1.md`; shared rules are in `final_project/README.md`.

| Required outcome | Schedule or probe | Met / not met / not demonstrated | Evidence and explanation |
| --- | --- | --- | --- |
| Normal service: all 60 submissions receive fresh captions within 350 ms | Baseline, no faults, final configuration | **Met** | `submission_evidence/use_case_1/matrix-20261212-184607-c6bd7e/00-baseline/` — 60/60 `completed`, max elapsed 0.144 s, p95 0.142 s (`requests.jsonl`, `summary.json`). |
| During failure: every submission finishes within 350 ms with a fresh caption or an explicit timeout/rejection; no late caption returned as success | All 15 fault schedules (3 singles, 6 pairs, 6 triples) | **Met** | Same matrix, runs `01`–`15`: max elapsed 0.350 s in every run, statuses only `completed`/`timed-out`, `pending_requests: 0`. Example: `…/01-ai-worker-slow/` shows 15 completed + 45 `timed-out`, none over 0.35 s. The unprotected comparison matrix shows what failure looks like without this: `submission_evidence/use_case_1/matrix-20261212-184420-dfa489/01-ai-worker-slow/` has 45 completions at up to 1.149 s, late captions delivered as successes. |
| During failure: ≥95% of submissions arriving while the AI worker is *not* slow still get fresh captions ≤350 ms (denominator includes surges) | All 15 fault schedules | **Met** | Worst margins in the protected matrix: `06-surge-then-ai-worker-slow` and `12-…` have 90 non-slow arrivals, 89 fresh (need 86); `08/14` have 30/30 (need 29); slow-first schedules have 15/15 (need 15, exactly at the boundary). `02-surge`/`07`/`09`: 240→236, 180→177 fresh. I computed per-arrival eligibility from `arrived` vs. the fault start time in each `requests.jsonl`. |
| Data: archive holds exactly one record per unique generated completion event by 50 s | Baseline + every fault schedule | **Met** | In every assessed run, `state.sqlite3` `state` rows for `reader='archive'` equal the number of unique `event_id`s in `events` (e.g. 236 = 236 in `02-surge`). Timed-out/abandoned computations (`late_ai_worker_completions`) produce no completion event and no archive record, consistent with "an abandoned request is not a completed-caption event" (see `06-surge-then-ai-worker-slow/summary.json`: 109 worker completions, 20 late/abandoned, 89 events = 89 archive records). |
| Data: metrics counts events once in non-overlapping 5-second event-time windows using the event's recorded occurrence time; late messages land in their original window; window totals equal unique events | Baseline + every fault schedule, essential probe `03-late-events` | **Met** | `--window-size 5 --window-advance 5 --time-basis event --late-policy revise --allowed-lateness 10`. I recomputed expected per-window counts from each event's `occurred` timestamp and tenant and compared them to the `metrics` rows in `state.sqlite3`: zero mismatches in all 32 assessed runs. In `03-late-events`, `summary.json` shows `delayed_publications: 15` and `window_revisions: 10`, delayed notices revised their original windows rather than being dropped. |
| Essential check: Timeouts with a slow AI worker | Single `ai-worker-slow` in the matrix | **Met (as failure handling)** | `…/01-ai-worker-slow/`: the deadline protection converts the 8× slowdown into explicit `timed-out` outcomes at exactly 0.35 s for requests caught in the slow window; the 15 requests that arrived before the slowdown all completed fresh. A fast explicit failure is acceptable; it is not a delivered caption. |
| Essential check: Time Windows; Out-of-Sequence Events with delayed messages | Single `late-events` in the matrix | **Met** | `…/03-late-events/`: every third publication delayed ~8 s; `window_revisions: 10`, all window totals reconcile to the 60 unique events. This check is what exposed the `allowed_lateness` tuning problem described in §7. |

## 2. Storage and coordination decisions

The case executes a one-step storage operation plus a separate write/read of the completion record on the three storage nodes. I kept the instructor defaults for most plugins and tested the ones that could plausibly matter here, one change at a time.

| Topic | My choice | Alternative or relevance | Tradeoff and evidence |
| --- | --- | --- | --- |
| Partitioning | `HASH_MOD` (default) | `KEY_RANGE`, `SLOTS`, `DIRECTORY`, `ITEM` | Hash placement spreads the 60 records roughly evenly (owners n0/n1/n2 ≈ 23/18/19 in the baseline `summary.json` counts). Alternative schemes would matter for range scans or rebalancing; caption records are point lookups, so I saw no benefit worth the added coordination. |
| Request routing | `FORWARD` (default) | `DIRECTORY_TIER`, `CLIENT_AWARE` | Non-owner requests are forwarded to the owning node. I did not isolate a routing-caused failure in my fault menu, so I kept the default rather than claim an untested benefit. |
| Leader replication | default (unset) | `SINGLE_LEADER`, `LEADERLESS`, `MULTI_LEADER`, `OWNER` | My tested faults never deposed a storage leader, so no failover behavior was exercised; I did not claim a benefit from this setting. |
| Replication | `STATE` (default) | `LOG`, `LOG_WITH_SNAPSHOT` | Baseline probe `run-20261212-185746-12b7d3` (`--replication LOG`) completed 60/60 with identical timing; log replication would pay off for catch-up after `consumer-loss`-style faults, which are not in my assessed menu, so I kept `STATE`. |
| Write completion | `ACK_ONE` (default) | `ACK_ALL`, `ACK_QUORUM` | Under `--fault storage-loss@5s` (node n2 unreachable): `ACK_ONE` → 11 `week06_write_failures`, 11 `week06_view_mismatches`; `ACK_QUORUM` → identical 11/11 (`run-20261212-190135-e7a462` vs `run-20261212-190141-d00845`); `ACK_ALL` → **45** write failures (`run-20261212-190148-186816`). Requiring every node to acknowledge turns one unreachable node into many failed writes; one ack keeps the caption record writable but gives weaker confirmation. I kept `ACK_ONE` because the live-caption deadline dominates and the mismatches were equal across all three. |
| Conflict resolution | `APP_RECONCILE` (default) | `OP_CRDT`, `STATE_CRDT` | No competing writes to the same key occurred in my schedules, so no conflict was generated; I cannot claim this choice changed anything. |
| Processing guarantees and resume | `AT_MOST_ONCE` + `resume LOG` (defaults) | `AT_LEAST_ONCE`, `EXACTLY_ONCE` | Baseline probe `run-20261212-185759-cfba99` (`--processing-guarantees AT_LEAST_ONCE`) also completed 60/60. For caption records a duplicate write is mostly harmless but `AT_MOST_ONCE` avoids re-executing the storage step; the caller-visible exactly-once question lives in the messaging layer, not here. |
| Session models | `NO_SESSION` (default) | `READ_OWN_WRITES`, `MONOTONIC_READS` | Baseline probe `run-20261212-185752-724b61` (`READ_OWN_WRITES`) completed 60/60 with no visible difference; the review-afterward read is a fresh session, so stronger session promises bought nothing in this case. |
| Leader election | `RAFT_STYLE` (default) | `BULLY`, `RING` | Election happens at setup and on storage-condition changes, not per caption; my faults never changed the coordinator, so the choice was not exercised. |
| Atomic commit | `SINGLE_KEY_ONLY` (default) | `TWO_PC`, `SAGA` | This case performs only single-key writes, the archive record and the counter live behind separate message readers, not a two-record transaction. `TWO_PC`/`SAGA` would add coordination cost with nothing to coordinate; I did not claim its setting protected anything. |

## 3. Messaging and streaming

**What the messages carry:** completion notices ("caption for request X finished at time T") from the result path to the `archive` and `metrics` readers. Requests themselves do **not** need the broker, sending them straight to an AI worker keeps the live path short.

**My choice:** `--messaging-streaming STREAM --messaging-use events --event-use archive --event-use metrics`. A retained stream is required because QUEUE supports only one event activity and I need two independent readers; STREAM also retains records for replay/inspection (`peak_retained` reached 60 in the baseline).

| Configuration | Purpose and activities | Result and evidence | Benefit / cost |
| --- | --- | --- | --- |
| STREAM, events only (chosen) | Requests direct to workers; completion notices to archive + metrics | Surge probe `matrix-20261212-184607-c6bd7e/02-surge`: 236 completed, 4 timed-out, all ≤0.35 s; callers finish before readers drain (`peak_retained` 60→0). | Live captions stay fast; readers catch up asynchronously. Cost: a published notice is not proof a reader finished — I verified reader state separately in `state.sqlite3`. |
| STREAM, `messaging-use both` | Requests *and* events through the broker | `run-20261212-185535-6b5462` (same surge fault): only 102 completed, 138 timed-out; `published` jumped to 342 and `deliveries` to 1026 — broker traffic for requests added latency and contention inside the 350 ms budget. | Temporal decoupling for requests is the wrong trade here: queueing a live caption request spends the deadline. |
| QUEUE, `messaging-use both`, one event reader | Same idea with a non-retained queue | `run-20261212-185843-2c059b`: 105 completed, 135 timed-out — same story as STREAM-both. The lab also rejected `--event-use archive --event-use metrics` with QUEUE: "QUEUE shares work for one event activity… use STREAM for independent readers." | A queue cannot feed both required readers, and it deletes events after processing (`DELETE FROM events` in the implementation), so there is nothing to replay. |
| DIRECT (no broker) | Everything synchronous | `run-20261212-185902-c8bf80` (surge): 217 completed, 23 timed-out; the 95% non-slow rule fails (217 < 228 needed). The caller waits for the saving/counting activities inline, so backlog converts directly into late captions. | Simplest mental model, but the live path is only as fast as the slowest downstream activity — exactly what this case must avoid. |

**Getting requests to the AI worker:** direct delivery won clearly (236 vs ~102–105 fresh captions under identical surge + protection settings). If a request message cannot be handed off, arrives twice, or waits past the deadline, the caller pays for it inside the 350 ms budget — evidence: `run-20261212-185535-6b5462` and `run-20261212-185843-2c059b`.

**Surge comparison:** normal baseline offers 60 requests → 60 fresh captions. Single `surge@5s` offers 240 (60 base + 180 surge extras) → 236 completed, 4 explicit timeouts; the queue (limit 60) plus retry absorbed the burst because AI capacity (2 workers × 2 = 4 concurrent × ~0.12 s service ≈ 33 completions/s) far exceeds the ~12/s arrival rate. An earlier configuration with `--workers 4 --queue-limit 20 --rate-limit 5` rejected 111 of 240 (`matrix-20261212-183949-d972f4/02-surge`) — admission settings, not raw worker capacity, were the bottleneck, which is why I raised them to the allowed maximums (8 workers, 60 queued).

**Stream investigation (required ≥2 options):**

- **Late/out-of-order events + `allowed_lateness`:** default lateness 5 s silently dropped 3 of 60 events in `matrix-20261212-183254-838cf9/03-late-events` (metrics total 57 vs 60 unique events) because the processing watermark had already moved ≥5 s past the window end. Raising `--allowed-lateness` to 10 s let the `revise` policy count them in their original windows — final matrix shows `window_revisions: 10` and zero mismatches.
- **Duplicate delivery + `inbox`:** `run-20261212-185732-58c399` (`--inbox on`, `duplicate-events@5s`) published 105 copies of 60 events; `duplicates_suppressed: 90` and archive stayed at 60 records. The control `run-20261212-190128-f2dac9` (same fault, no inbox) produced **105 archive records and a metrics total of 105** — duplicates became real double-counts. I enabled inbox deduplication only in that probe; it is cheap insurance but was not needed for my assessed menu.
- **Replay + retention:** `run-20261212-185725-164f63` (`--replay on`, `late-events`) showed identical outcomes to the non-replay run (`peak_retained` 60 either way); replay did not change correctness here but preserves the retained stream for re-reads, which QUEUE cannot offer.
- **Outbox vs broker outage:** `run-20261212-190353-ea4296` (broker down 5–25 s, no outbox) published only 15 of 60 events — `unpublished_events: 45`, archive incomplete. `run-20261212-190409-ec4fac` (same fault, `--outbox on`) shows `peak_outbox: 45` and all 60 eventually published and archived. The outbox converts a broker outage from data loss into delay.

## 4. My three problems and predictions

| Problem | What happens and why it matters | CLI name | My prediction |
| --- | --- | --- | --- |
| A — Timeouts | AI-worker computations take 8× as long (~0.96 s), so every in-flight caption would miss the 350 ms live deadline; without a deadline the service returns uselessly late captions as successes. | `ai-worker-slow` | Without protections: many >350 ms "successes". With an outermost deadline: requests caught in the slow window get explicit timeouts; arrivals before/after stay fresh. |
| B — Too much work / thundering herd | Each scheduled arrival adds 4 extra submissions (240 total); admission capacity, not worker compute, is what runs out first. | `surge` | With default admission (4 workers/20 queue/rate-limit 5), most surge submissions are rejected — failing the 95% rule. With maximum allowed admission, nearly all are served fresh. |
| C — Out-of-sequence events | Every third completion notice is delayed ~8 s, so readers see events after their window has nominally closed; naive windowing either drops them or files them in the wrong window. | `late-events` | With `revise` + sufficient `allowed_lateness`, delayed notices revise their original 5 s windows; with the default 5 s lateness, the last few are silently dropped (confirmed). |

Essential single-problem checks (`ai-worker-slow` for Timeouts, `late-events` for Time Windows/Out-of-Sequence Events) are already singles A and C in my matrix.

## 5. Experiments and evidence

Common configuration for both matrices (only mitigations differ):

```
python final_project/distributed_ai_lab.py matrix --use-case 1 \
  --problems ai-worker-slow surge late-events \
  --requests 60 --duration 50s --workers 8 --queue-limit 60 \
  --messaging-streaming STREAM --messaging-use events \
  --event-use archive --event-use metrics \
  --window-size 5 --window-advance 5 --time-basis event \
  --late-policy revise --allowed-lateness 10 \
  [--mitigation ... ]   # only in the second matrix
```

- Without protections: `submission_evidence/use_case_1/matrix-20261212-184420-dfa489/`
- With protections (`deadline 0.35s → rate-limit 20 → queue → retry(3) → circuit-breaker → attempt-timeout 0.2s`): `submission_evidence/use_case_1/matrix-20261212-184607-c6bd7e/`

Each subfolder (`00-baseline` … `15-…`) contains `config.json`, `requests.jsonl`, `events.jsonl`, `state.sqlite3`, `summary.json/.md`. "Fresh" = `completed` with elapsed ≤0.350 s; "95%" = fresh among submissions arriving while the worker was not slow (computed from `arrived` vs. fault start; slow window ends at recovery, 25 s).

| Schedule | Prediction | Without protections | With protections |
| --- | --- | --- | --- |
| No problem | All 60 fresh; archive/metrics exact | Met: 60/60, max 0.144 s [`00-baseline/`](submission_evidence/use_case_1/matrix-20261212-184420-dfa489/00-baseline/) | Met: identical [`00-baseline/`](submission_evidence/use_case_1/matrix-20261212-184607-c6bd7e/00-baseline/) |
| A: ai-worker-slow | Late captions as fake successes | **Not met**: 45 completions up to 1.149 s [`01-ai-worker-slow/`](submission_evidence/use_case_1/matrix-20261212-184420-dfa489/01-ai-worker-slow/) | Met: 15 fresh + 45 explicit timeouts @0.35 s [`01-ai-worker-slow/`](submission_evidence/use_case_1/matrix-20261212-184607-c6bd7e/01-ai-worker-slow/) |
| B: surge | Admission rejects excess | **Not met**: 195 fresh of 240 offered (need 228) [`02-surge/`](submission_evidence/use_case_1/matrix-20261212-184420-dfa489/02-surge/) | Met: 236 fresh + 4 timeouts [`02-surge/`](submission_evidence/use_case_1/matrix-20261212-184607-c6bd7e/02-surge/) |
| C: late-events | Windows must still reconcile | Timing met; data OK only after lateness tuning — earlier run dropped 3 events (see §7) [`03-late-events/`](submission_evidence/use_case_1/matrix-20261212-184420-dfa489/03-late-events/) | Met: 60/60 fresh, `window_revisions: 10` [`03-late-events/`](submission_evidence/use_case_1/matrix-20261212-184607-c6bd7e/03-late-events/) |
| A→B | Slow then flood: worst case | **Not met**: 51 responses >0.35 s [`04-…`](submission_evidence/use_case_1/matrix-20261212-184420-dfa489/04-ai-worker-slow-then-surge/) | Met: 15 fresh + 165 timeouts [`04-…`](submission_evidence/use_case_1/matrix-20261212-184607-c6bd7e/04-ai-worker-slow-then-surge/) |
| A→C | Slow + late notices | **Not met**: 45 late "successes" [`05-…`](submission_evidence/use_case_1/matrix-20261212-184420-dfa489/05-ai-worker-slow-then-late-events/) | Met: 15 fresh + 45 timeouts [`05-…`](submission_evidence/use_case_1/matrix-20261212-184607-c6bd7e/05-ai-worker-slow-then-late-events/) |
| B→A | Surge first, then slow | **Not met**: 36 late + 95% fails (75/90) [`06-…`](submission_evidence/use_case_1/matrix-20261212-184420-dfa489/06-surge-then-ai-worker-slow/) | Met: 89 fresh of 90 non-slow (need 86) + 151 timeouts [`06-…`](submission_evidence/use_case_1/matrix-20261212-184607-c6bd7e/06-surge-then-ai-worker-slow/) |
| B→C | Surge + late notices | **Not met**: 95% fails (195/240) [`07-…`](submission_evidence/use_case_1/matrix-20261212-184420-dfa489/07-surge-then-late-events/) | Met: 236 fresh + 4 timeouts [`07-…`](submission_evidence/use_case_1/matrix-20261212-184607-c6bd7e/07-surge-then-late-events/) |
| C→A | Late notices, then slow | **Not met**: 30 late "successes" [`08-…`](submission_evidence/use_case_1/matrix-20261212-184420-dfa489/08-late-events-then-ai-worker-slow/) | Met: 30 fresh + 30 timeouts [`08-…`](submission_evidence/use_case_1/matrix-20261212-184607-c6bd7e/08-late-events-then-ai-worker-slow/) |
| C→B | Late notices + surge | **Not met**: 95% fails (150/180) [`09-…`](submission_evidence/use_case_1/matrix-20261212-184420-dfa489/09-late-events-then-surge/) | Met: 177 fresh + 3 timeouts [`09-…`](submission_evidence/use_case_1/matrix-20261212-184607-c6bd7e/09-late-events-then-surge/) |
| A→B→C | All three, slow first | **Not met**: 51 late [`10-…`](submission_evidence/use_case_1/matrix-20261212-184420-dfa489/10-ai-worker-slow-then-surge-then-late-events/) | Met: 15 fresh + 165 timeouts [`10-…`](submission_evidence/use_case_1/matrix-20261212-184607-c6bd7e/10-ai-worker-slow-then-surge-then-late-events/) |
| A→C→B | Slow, late, surge | **Not met**: 49 late [`11-…`](submission_evidence/use_case_1/matrix-20261212-184420-dfa489/11-ai-worker-slow-then-late-events-then-surge/) | Met: 15 fresh + 105 timeouts [`11-…`](submission_evidence/use_case_1/matrix-20261212-184607-c6bd7e/11-ai-worker-slow-then-late-events-then-surge/) |
| B→A→C | Surge, slow, late | **Not met**: 36 late + 95% fails [`12-…`](submission_evidence/use_case_1/matrix-20261212-184420-dfa489/12-surge-then-ai-worker-slow-then-late-events/) | Met: 89 fresh + 151 timeouts [`12-…`](submission_evidence/use_case_1/matrix-20261212-184607-c6bd7e/12-surge-then-ai-worker-slow-then-late-events/) |
| B→C→A | Surge, late, slow | **Not met**: 20 late + 95% fails (135/165) [`13-…`](submission_evidence/use_case_1/matrix-20261212-184420-dfa489/13-surge-then-late-events-then-ai-worker-slow/) | Met: 163 fresh + 77 timeouts [`13-…`](submission_evidence/use_case_1/matrix-20261212-184607-c6bd7e/13-surge-then-late-events-then-ai-worker-slow/) |
| C→A→B | Late, slow, surge | **Not met**: 34 late [`14-…`](submission_evidence/use_case_1/matrix-20261212-184420-dfa489/14-late-events-then-ai-worker-slow-then-surge/) | Met: 30 fresh + 90 timeouts [`14-…`](submission_evidence/use_case_1/matrix-20261212-184607-c6bd7e/14-late-events-then-ai-worker-slow-then-surge/) |
| C→B→A | Late, surge, slow | **Not met**: 20 late + 95% fails (90/105) [`15-…`](submission_evidence/use_case_1/matrix-20261212-184420-dfa489/15-late-events-then-surge-then-ai-worker-slow/) | Met: 104 fresh + 76 timeouts [`15-…`](submission_evidence/use_case_1/matrix-20261212-184607-c6bd7e/15-late-events-then-surge-then-ai-worker-slow/) |

Data correctness (archive = unique events; metrics windows reconcile) held in **all 32 runs**, protected or not — the messaging/storage configuration carries it, not the request protections. Failures were confined to response timing and the 95% rule, exactly the dimensions the protection chain addresses.

Supporting single-problem and tuning runs: `run-20261212-183949-d972f4/02-surge` (first protection attempt, admission too tight), `matrix-20261212-183254-838cf9` and `matrix-20261212-183410-408632` (earlier matrices before `allowed-lateness`/admission tuning — kept as evidence of the tuning process).

## 6. Protection order

My chain, outermost → innermost:

```
--mitigation deadline --deadline 0.35s
--mitigation rate-limit --rate-limit 20
--mitigation queue
--mitigation retry --max-attempts 3
--mitigation circuit-breaker --breaker-threshold 2 --breaker-cooldown 2s
--mitigation attempt-timeout --attempt-timeout 0.2s
```

Rationale: the 350 ms live deadline must bound *everything*, queue waiting, retries, breaker cooldown, so `deadline` is outermost with the budget set to the case requirement. `rate-limit` sheds excess demand next (load shedding is explicitly allowed), `queue` absorbs short bursts within the remaining budget, `retry` re-attempts transient failures inside the same deadline, `circuit-breaker` stops hammering a failing worker, and `attempt-timeout` (0.2 s > normal 0.12 s service, < 0.96 s slow service) bounds each individual attempt.

**Order experiments** (same faults, same other settings):

- **Variant 1 — deadline moved inside queue** (`rate-limit → queue → deadline → retry → breaker → attempt-timeout`): pair `run-20261212-185701-23be8d` (surge→slow) and triples `run-20261212-185710-52b36d`, `run-20261212-185716-804b4e` produced *identical* outcomes to my order (89/15/104 completed, all ≤0.35 s). The deadline's budget still appeared to be measured from original arrival, so this particular move changed nothing measurable — honest negative result.
- **Variant 2 — deadline innermost** (`rate-limit → queue → retry → breaker → attempt-timeout → deadline`): same three schedules (`run-20261212-190103-f163f8`, `run-20261212-190112-c76f57`, `run-20261212-190119-50b072`) broke the 350 ms rule: 151, 165, and 76 responses exceeded it (max elapsed 2.067 s / 1.533 s), mostly `circuit-open` refusals that waited out the 2 s breaker cooldown *outside* any deadline. Which timeout expires first matters: with deadline outermost, the 0.35 s budget fires before the 2 s cooldown wait becomes caller-visible; with deadline innermost, the cooldown wait is unbounded from the caller's perspective.

Conclusion: deadline must be outermost (or at least outside the breaker/retry waits). Rate-limit before queue means excess demand is refused cheaply instead of consuming queue slots; I did not test every permutation — the report's claim is limited to what these runs show.

## 7. Recovery and streaming investigation

- **Fault recovery:** all faults are removed together at 25 s (`--recover-at`); I verified `pending_requests: 0` and terminal statuses for every submission in all assessed runs. Queues and stream backlogs drained after recovery (e.g. `02-surge` peak queue 8, final pending outbox 0).
- **Late events vs. window correctness:** this was the subtlest requirement. The metrics reader keeps a per-reader watermark of event-time; a window is "closed" once the watermark passes its end, and "too late" once the watermark is `allowed_lateness` past it. With the default `allowed_lateness 5`, an ~8 s publication delay lands after the watermark has moved on, and the `revise` policy still drops the update — `matrix-20261212-183254-838cf9/03-late-events` lost 3 of 60 events (metrics total 57). Setting `--allowed-lateness 10` keeps the revision window open long enough; the final matrix shows `window_revisions: 10` in `03-late-events` and zero window mismatches everywhere. Delivery vs. processing: a notice accepted by the broker (`published`) is not proof the reader applied it — I checked `state.sqlite3`, not just `summary.json` counters.
- **Duplicate handling:** see §3 — `inbox` suppresses duplicate effects (90 suppressed, archive stayed exact); without it, duplicates double-counted (105 records).
- **Broker outage:** see §3 — outbox retained 45 intentions and all 60 events were delivered after recovery; without it, 45 events were never published.
- **Reader failure/replay:** `--replay on` preserved the retained stream (`peak_retained` 60) but produced identical outcomes on my single `late-events` probe; I did not run a `consumer-loss` schedule (not in my permitted menu), so I do not claim replay recovers lost reader state, only that retention makes re-reads possible.

## 8. Recommendation and limitations

**Final configuration** (all assessed evidence):

```
python final_project/distributed_ai_lab.py run --use-case 1 \
  --requests 60 --duration 50s --workers 8 --queue-limit 60 \
  --messaging-streaming STREAM --messaging-use events \
  --event-use archive --event-use metrics \
  --window-size 5 --window-advance 5 --time-basis event \
  --late-policy revise --allowed-lateness 10 \
  --mitigation deadline --deadline 0.35s \
  --mitigation rate-limit --rate-limit 20 \
  --mitigation queue \
  --mitigation retry --max-attempts 3 \
  --mitigation circuit-breaker \
  --mitigation attempt-timeout --attempt-timeout 0.2s
```

Fault schedules are added with repeated `--fault NAME@TIME` (or the `matrix` command used for the 16-schedule comparison).

**Requirement status:** every fixed requirement is **met** in the assessed evidence — normal-service timing, the 350 ms finish-or-fail rule on all 15 fault schedules, the 95% non-slow-arrival rule on all 15, and archive/metrics data correctness on all 32 runs. The unprotected matrix documents what the same workload does without the protection chain (late captions reported as successes; surge rejections breaching 95%).

**Tradeoffs and costs:** the deadline intentionally converts slow-window captions into timeouts — during `ai-worker-slow`, only ~15 of 60 submissions get fresh captions because the worker genuinely cannot answer in 350 ms; that is the honest failure the case allows. `rate-limit 20`/`queue 60`/`workers 8` sit at the resource ceiling; raising them further would need `--exploratory` and is not assessed. The tightest margin is `15/15` non-slow arrivals on slow-first schedules — one additional early-arrival failure would break 95%, so the design has little slack exactly at the fault boundary.

**Limitations:** all times are simulated; the caption text is fixed; the lab does not evaluate caption quality, real audio, or real broker/storage behavior. `late_ai_worker_completions` (computations finishing after the caller timed out) are abandoned work, not caption events — I verified they produce no archive/metrics records, matching the case's definition. Storage-write mismatches under `storage-loss` were equal across ack levels and did not feed back into caller outcomes, so I could not fully isolate replication-policy effects within my permitted fault menu.

## 9. Individual contribution and sources

I personally selected use case 1, chose the fault menu (`ai-worker-slow`, `surge`, `late-events`), designed the messaging/storage/protection configuration, ran all assessed and probe experiments reported here (2 matrices × 16 runs plus ~20 single runs), wrote the analysis that produced every verdict above, and diagnosed the `allowed_lateness` and admission-capacity problems from the evidence.

Sources: `final_project/README.md` (shared rules), `final_project/use_cases/use_case_1.md` (requirements), `final_project/FINAL_EXAM.md`, `final_project/TERMINOLOGY.md`, `final_project/REAL_AI_SERVICES.md`, the lab's `--help` output, and course readings on timeouts, retries/idempotency, load shedding, circuit breakers, temporal decoupling, delivery-vs-processing, and time-window/out-of-sequence event handling as named in the CLI fault menu.

Evidence: `Final_Project_Case1/submission_evidence/use_case_1/` — assessed matrices `matrix-20261212-184420-dfa489` (no protections) and `matrix-20261212-184607-c6bd7e` (with protections), plus the single-run folders cited in §§3, 6, and 7. (Optional telemetry/observability files were omitted from this upload to keep the repo small; all files cited above are included.)
