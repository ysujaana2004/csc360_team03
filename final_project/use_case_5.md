# Individual report: use case 5 — AI reports with fictional credits

- Student name: Sujana Yeasmin
- Group: 3
- Repository checkout commit: `288d483034b9897e85aae54a9855254b2939a715`
- Final exam choice: [fill in: individual presentation or 100-question multiple-choice quiz]

All times in this report are simulated seconds from the lab, not real measurements.

## 1. My use case and its required outcomes

A user uploads a resume and clicks "Review my resume", which costs one fictional credit. The page looks stuck, so they click again half a second later. Both clicks carry the same purchase ID. The user wants the report they already paid for, not a second purchase.

Here is what happens to one purchase in the lab. The request handler receives the click and sends it to an AI worker, which returns a fixed example report. The service then runs a two-record transaction across the storage nodes `n0`, `n1` and `n2`: one record for the report and one for the credit. After that it saves the result locally and publishes a completion notice. Two readers consume that notice: `archive` keeps a copy of the report, and `usage` records the fictional charge. The caller can get the report back before the readers finish, but the readers have their own deadline.

The lab runs all of this on one computer with fixed responses. It does not read a resume or take real payments. What it does measure is timing, worker attempts, the transaction result, and what ends up in the archive and usage tables, and those are exactly what this case is about.

The requirements come from `final_project/use_cases/use_case_5.md` and the shared rules in the course `README.md`. To check them I wrote a small script, [`check5.py`](submission_evidence/use_case_5/analysis/check5.py). For every run it reads `observations.jsonl`, `events.jsonl`, `summary.json` and `state.sqlite3`. It counts charges per request ID instead of trusting a total of 60, because one missing charge plus one double charge would still add up to 60. Its output for every run is in [`results.json`](submission_evidence/use_case_5/analysis/results.json), and [`run_index.md`](submission_evidence/use_case_5/analysis/run_index.md) maps every folder to its exact command.

**Short version:** my final design met every requirement in all 16 assessed schedules. The unprotected design failed all 16, including the healthy baseline, which charged six purchases twice.

| Required outcome | Schedule or probe | Verdict | Evidence and explanation |
| --- | --- | --- | --- |
| All 66 submissions get a fresh report within 8 s (normal service) | Healthy baseline | Met | [66/66, slowest 0.539 s](submission_evidence/use_case_5/matrix-20261217-180304-503d1f/00-baseline/observations.jsonl). No pending, degraded or failed responses. |
| All 66 submissions get a fresh report within 8 s (failure service) | All 15 fault schedules | Met | 990/990 across the [protected matrix](submission_evidence/use_case_5/matrix-20261217-180304-503d1f/matrix.json). The slowest was 1.261 s, in the lost-reply schedules. |
| The six repeated clicks refer to their existing purchases | Healthy and lost-reply | Met | Each repeat has the same request ID as its original. In the [baseline](submission_evidence/use_case_5/matrix-20261217-180304-503d1f/00-baseline/summary.json), one repeat joined the work in progress and five reused the finished result. |
| 60 AI worker starts in the healthy baseline | Healthy baseline | Met | [60 starts](submission_evidence/use_case_5/matrix-20261217-180304-503d1f/00-baseline/summary.json). Without idempotency it was [66](submission_evidence/use_case_5/matrix-20261217-180259-86276f/00-baseline/summary.json). |
| Extra attempts allowed under lost replies, but no repeated business effect | A and every schedule containing A | Met | [106 starts and 46 retries, but 60 transactions and 60 charges](submission_evidence/use_case_5/matrix-20261217-180304-503d1f/01-lost-reply/summary.json). No purchase needed more than 2 of its 3 allowed attempts. |
| Every successful report has both records saved together; no partial effect | All 16 | Met | 60 transactions committed in every protected schedule, with zero partial effects (`week06_transaction_result` events). |
| Exactly 60 distinct stored results by 60 s | All 16 | Met | 60 rows in the `requests` table of every protected run's `state.sqlite3`. |
| Exactly one usage charge per request ID, zero duplicates | All 16 | Met | Checked per ID in `state.sqlite3`: 0 missing and 0 double charges in every protected schedule. Unprotected, [duplicate delivery produced 48 double charges](submission_evidence/use_case_5/matrix-20261217-180259-86276f/03-duplicate-events/state.sqlite3). |
| One archive record per logical completion | All 16 | Met | 60 archive records, one per ID, in every protected schedule. |
| Usage and archive settle within 60 s of the original click and before the run stops | All 16 | Met | The latest reader update was at [28.52 s](submission_evidence/use_case_5/matrix-20261217-180304-503d1f/02-broker-outage/events.jsonl), after the broker came back at 25 s. Reader lag and pending outbox were both 0 at the stop. |
| Replay creates zero new purchases and zero extra charges | Replay probe | Met | [60 records replayed at 60 s](submission_evidence/use_case_5/run-20261217-180402-23b838/events.jsonl), still 60 starts, 60 stored results and 60 charges. |
| Essential check: Retries and Idempotency (`lost-reply`) | Single A | Met | [Matrix run 01](submission_evidence/use_case_5/matrix-20261217-180304-503d1f/01-lost-reply/summary.json). |
| Essential check: Transactional outbox (`broker-outage`) | Single B | Met | [Matrix run 02](submission_evidence/use_case_5/matrix-20261217-180304-503d1f/02-broker-outage/summary.json). Up to 46 notices waited in the outbox and all were delivered after recovery. |
| Essential check: Consumer-managed inbox (`duplicate-events`) | Single C | Met | [Matrix run 03](submission_evidence/use_case_5/matrix-20261217-180304-503d1f/03-duplicate-events/summary.json). |
| Every submission has an explained outcome at the stop | All 16 | Met | 0 pending requests in every protected run. |
| Two-record save while storage node `n2` is unreachable | Extra probe (not on my menu) | Not met with TWO_PC | [24 purchases failed](submission_evidence/use_case_5/run-20261217-180344-fe2000/summary.json) because the transaction blocked. No partial effect and no charge, but no report either. SAGA met it. See section 2. |

## 2. Storage and coordination decisions

Case 5 is one of the two cases that actually runs the two-key transaction, so `--atomic-commit` is the storage choice that matters most here. The case defaults are `TWO_PC`, `SINGLE_LEADER`, `RAFT_STYLE` election and `EXACTLY_ONCE` processing, with the shared defaults for everything else (`HASH_MOD`, `FORWARD`, `STATE`, `ACK_QUORUM`, `APP_RECONCILE`, `NO_SESSION`, resume `LOG`).

My three assessed problems never touch the storage nodes, so I added runs with `storage-loss` (n2 unreachable from 5 s to 25 s) and `network-split` to see differences. Each storage run used my full protected configuration and changed one setting. Neither fault is on the case 5 menu, so these runs are investigations, not assessed schedules.

| Topic | My choice | Alternative or relevance | Tradeoff and evidence |
| --- | --- | --- | --- |
| Atomic commit | `TWO_PC` | `SAGA`, `SINGLE_KEY_ONLY` | This was the biggest storage result. Healthy, both [TWO_PC](submission_evidence/use_case_5/run-20261217-180341-65a165/summary.json) and [SAGA](submission_evidence/use_case_5/run-20261217-180341-37d794/summary.json) committed all 60. [SINGLE_KEY_ONLY refused every two-record transaction](submission_evidence/use_case_5/run-20261217-180342-86ad83/events.jsonl): 0/66 fresh, and retries pushed worker starts to 137. With n2 unreachable, [TWO_PC blocked 63 times and 24 purchases failed](submission_evidence/use_case_5/run-20261217-180344-fe2000/summary.json). The coordinator could not get n2's vote, so it would not commit. [SAGA committed all 60](submission_evidence/use_case_5/run-20261217-180345-ef2132/events.jsonl) with two copies of each record and no partial effect. A [full SAGA matrix](submission_evidence/use_case_5/matrix-20261217-180511-cc2f41/matrix.json) also passed 16/16. |
| Write completion | `ACK_QUORUM` | `ACK_ONE`, `ACK_ALL` | Healthy, all three were the same. Under storage loss, [ACK_ONE](submission_evidence/use_case_5/run-20261217-180346-d75285/summary.json) gave the same 39/66 as the quorum, because the block happens in the transaction, not the write. [ACK_ALL](submission_evidence/use_case_5/run-20261217-180346-8ff634/observations.jsonl) also left 22 writes unacknowledged, since it needs n2 too. Quorum gives a real confirmation without depending on every node. |
| Leader replication | `SINGLE_LEADER` | `LEADERLESS`, `MULTI_LEADER` | No difference in my runs ([leaderless](submission_evidence/use_case_5/run-20261217-180347-88e3ee/summary.json), [multi-leader](submission_evidence/use_case_5/run-20261217-180347-abeb24/summary.json): 39/66 under storage loss, same as single leader). The transaction policy decided the outcome. I kept a single leader because there are no competing writes in this case. |
| Partitioning | `HASH_MOD` | `SLOTS`, `KEY_RANGE`, `DIRECTORY` | [SLOTS](submission_evidence/use_case_5/run-20261217-180348-000684/summary.json) and [DIRECTORY](submission_evidence/use_case_5/run-20261217-180349-04d96f/summary.json) behaved like HASH_MOD. [KEY_RANGE passed under storage loss](submission_evidence/use_case_5/run-20261217-180348-95bad5/summary.json), but only because all 60 purchase keys landed in the range owned by n1, so n2 owned nothing. That avoids the fault instead of tolerating it, and puts every purchase on one node. I did not count it as a fix. |
| Request routing | `FORWARD` | `CLIENT_AWARE`, `DIRECTORY_TIER` | Same purchase result in all three (39/66 under storage loss). [CLIENT_AWARE](submission_evidence/use_case_5/run-20261217-180349-cda91b/events.jsonl) failed faster: 33 transactions ended as "owner unavailable" instead of blocking. Routing changes how a request reaches the owner, not whether the owner can vote. |
| Replication | `STATE` | `LOG` | [LOG](submission_evidence/use_case_5/run-20261217-180350-a1a37b/summary.json) made no difference here. Each purchase writes its records once, so there is no long history to replay between copies. |
| Conflict resolution | `APP_RECONCILE` | `STATE_CRDT` | Under a network split, both gave 39/66. [STATE_CRDT](submission_evidence/use_case_5/run-20261217-180352-9b3631/observations.jsonl) added 36 reads that did not match the write. Purchases don't have competing updates to merge, so there is nothing for a CRDT to help with, and merging credit records automatically would be risky anyway. |
| Processing guarantees and resume | `EXACTLY_ONCE`, resume `LOG` | `AT_LEAST_ONCE`, `AT_MOST_ONCE` | Same results ([at least once](submission_evidence/use_case_5/run-20261217-180350-b006da/summary.json), [at most once](submission_evidence/use_case_5/run-20261217-180351-c2b2ff/summary.json)). This setting only covers the lab's one-step storage workflow after the transaction. It does not deduplicate clicks or charges; idempotency and the inbox do that. |
| Session models | `NO_SESSION` | `READ_OWN_WRITES` | [No difference](submission_evidence/use_case_5/run-20261217-180351-943b41/summary.json). The storage view check passed either way. The usage ledger is a separate reader, so a session promise on storage says nothing about charges. |
| Leader election | `RAFT_STYLE` | `BULLY` | [BULLY](submission_evidence/use_case_5/run-20261217-180353-d78e95/summary.json) gave the same 39/66 under a split. Election runs at setup and when storage connectivity changes, not per purchase, and a broker outage is not a storage leader failure. |

**Why I kept TWO_PC.** It met every assessed requirement, and when it fails, it fails cleanly. The 24 blocked purchases got a dependency error with no report, no credit record and no charge. The user would see an error and could try again. SAGA did better when n2 was down, and that is the alternative I would choose if storage outages were expected (see section 8). The risk with a saga is the window between the first step and a compensation, where a credit could exist without its report. My runs never showed that window, so I can't say from evidence how the lab's saga would handle it.

**A storage effect that is easy to miss.** In a [run with retry but no idempotency](submission_evidence/use_case_5/run-20261217-180402-7065ca/events.jsonl), the six repeat clicks each ran their own transaction: 66 commits for 60 purchases. Usage still showed 60 charges, because the inbox dropped the second notice. A correct usage table did not prove the storage side was correct. This is the "separate boundaries" point from the case file, and I only saw it because I counted transactions and charges separately.

## 3. Messaging and streaming

The messages are completion notices. Each says "purchase X finished, here is the report" and goes to two readers, `archive` and `usage`. I enabled both with `--event-use archive --event-use usage`. Requests go directly to the AI worker (`--messaging-use events`), and the notices go through a retained `STREAM`.

| Configuration | Purpose and activities | Result and evidence | Benefit / cost |
| --- | --- | --- | --- |
| **STREAM, events only (final)** | Notices to archive and usage through a retained stream; requests direct | [Healthy 66/66](submission_evidence/use_case_5/run-20261217-180354-c7a783/summary.json); all 16 protected schedules passed | Both readers keep their own position, the caller doesn't wait for bookkeeping, and the stream can be replayed. Cost: the broker becomes something that can fail. It needed the outbox for outages and the inbox for duplicates. |
| DIRECT for notices | Archive and usage called directly | [Healthy 66/66](submission_evidence/use_case_5/run-20261217-180416-98c31a/summary.json), [with duplicate-events](submission_evidence/use_case_5/run-20261217-180417-96269e/summary.json) and [with broker-outage](submission_evidence/use_case_5/run-20261217-180417-a555b9/summary.json) also 66/66 | Honestly, DIRECT met the requirements too. My broker faults don't touch a direct path. But the caller waited for both readers (slowest 0.559 s vs 0.539 s), there is no retained history to replay, and the lab [refuses the outbox or replay without a transport](submission_evidence/use_case_5/analysis/refused_commands.txt). |
| QUEUE for notices, both readers | A work queue shared by two activities | [Refused by the lab](submission_evidence/use_case_5/analysis/refused_commands.txt): a queue serves one activity | A queue hands each message to one consumer and removes it. Archive and usage both need every notice, so that is the wrong shape. |
| QUEUE for notices, usage only | Queue with one reader | [66/66 and 60 charges, but no archive](submission_evidence/use_case_5/run-20261217-180354-96ebda/summary.json) | Fails the case because the archive is required. Dropping a required reader to make a queue fit is not allowed. |

The case doesn't strictly require a stream, but I picked STREAM because it is the only transport here that serves two independent readers and supports replay. The replay check is a case requirement, and it needs retained records to run at all.

### Retained stream investigations

I looked at **retention and replay** and at **state recovery**. Both are covered in section 7 with their runs. Briefly: replay rebuilt a view from 60 retained notices without any new purchase or charge. Losing the readers' local state without a changelog left 14 purchases uncharged.

### Getting requests to the AI worker

I compared requests going directly to the worker (`--messaging-use events`) with requests going through the same stream (`--messaging-use both`). Everything else was identical: same protections, readers and storage.

| Path | Healthy | Broker outage 5–25 s |
| --- | --- | --- |
| Direct requests, stream notices | [66/66, p95 0.532 s](submission_evidence/use_case_5/run-20261217-180354-c7a783/summary.json) | [66/66, slowest 0.539 s](submission_evidence/use_case_5/run-20261217-180355-e80306/summary.json) |
| Requests and notices through the stream | [64/66, p95 7.73 s, 2 timed out at 8 s](submission_evidence/use_case_5/run-20261217-180355-bfabe3/observations.jsonl) | [14/66; 52 timed out, 50 expired jobs discarded](submission_evidence/use_case_5/run-20261217-180356-332f59/summary.json) |

Even with no fault, sending requests through the stream made them wait. Each consumer handles one request message at a time, and there are only two consumers across three partitions. The median wait went from about 0.4 s to 0.99 s, and two purchases ran out the full 8 s. During the outage it was much worse. Requests could not be handed to the broker, the 8 s deadline ran out while they waited, and the queued jobs were thrown away when they were finally read. The outbox saved the intent to send, but a request that reaches the worker after the user has given up is no use to anyone. Retry didn't help either, because in this lab retry starts only after the broker has delivered a request. So I kept requests direct.

### Surge

Surge is not on the case 5 menu, so this was an exploration. With the [surge from 5 s to 25 s and my protections](submission_evidence/use_case_5/run-20261217-180358-00a52a/summary.json), the service was offered 156 submissions (150 purchase IDs plus the 6 repeats). All 156 completed, with 150 worker starts, 150 charges, no doubles and a p95 of 0.532 s. Workers peaked at 6 active, which is the full 3 × 2 capacity. [Without protections](submission_evidence/use_case_5/run-20261217-180359-c8990e/summary.json), 4 submissions were turned away as overloaded, worker starts were 152, and usage had 5 double charges and 3 missing ones. That run also hit the fixed turn order from `REAL_AI_SERVICES.md`: a request is refused when its assigned worker is full, even if another worker is free.

## 4. My three problems and predictions

| Problem | What happens and why it matters | CLI name | My prediction |
| --- | --- | --- | --- |
| A | **Retries and Idempotency, "Is Retrying Safe?"** The worker finishes the report, but its reply never reaches the service. The service doesn't know the work happened. If it gives up, the user gets nothing; if it retries carelessly, it could create a second purchase. | `lost-reply` | Without retry, every purchase after 5 s fails. With retry inside idempotency, they succeed with extra worker starts but still one charge each. |
| B | **Temporal decoupling / Transactional outbox.** The broker is down, so completion notices can't be published. The user already has their report, but archive and usage never hear about it. | `broker-outage` | The caller is unaffected because requests are direct. Without the outbox, archive and usage end up missing the purchases from the outage window. With it, they catch up after 25 s. |
| C | **Delivery guarantees / Consumer-managed inbox.** The same notice is delivered twice with the same event ID. A naive usage reader charges twice. | `duplicate-events` | Without the inbox, many double charges. With it, exactly one per ID. Request idempotency won't help here because it is at a different boundary. |

All three are on the case 5 menu, and they are also the three essential checks, so the singles A, B and C in the matrix cover those checks.

## 5. Experiments and evidence

Both matrices use the same case, workload (60 purchases plus 6 repeats, three per second), duration (60 s), recovery time (25 s), storage settings, stream settings and 3 AI workers. Only the protections differ.

Unprotected matrix ([folder](submission_evidence/use_case_5/matrix-20261217-180259-86276f/)):

```bash
python final_project/distributed_ai_lab.py matrix --use-case 5 --duration 60s --recover-at 25s \
  --event-use archive --event-use usage --messaging-streaming STREAM --messaging-use events \
  --atomic-commit TWO_PC --runners 3 \
  --problems lost-reply broker-outage duplicate-events
```

Protected matrix ([folder](submission_evidence/use_case_5/matrix-20261217-180304-503d1f/)):

```bash
python final_project/distributed_ai_lab.py matrix --use-case 5 --duration 60s --recover-at 25s \
  --event-use archive --event-use usage --messaging-streaming STREAM --messaging-use events \
  --atomic-commit TWO_PC --runners 3 \
  --mitigation deadline --mitigation idempotency --mitigation retry --mitigation attempt-timeout \
  --deadline 8s --attempt-timeout 2s --max-attempts 3 --backoff exponential --jitter on \
  --outbox on --inbox on \
  --problems lost-reply broker-outage duplicate-events
```

A = lost-reply, B = broker-outage, C = duplicate-events. "Fresh" means completed within 8 s with a committed transaction. Charges were checked per ID.

| Schedule | Prediction | Without protections: outcome and evidence | With protections: outcome and evidence |
| --- | --- | --- | --- |
| No problem | Unprotected double-charges the repeats | **Fail.** 66/66 fresh, but 66 starts and 6 double charges, archive 66. [summary](submission_evidence/use_case_5/matrix-20261217-180259-86276f/00-baseline/summary.json) | **Pass.** 66/66, 60 starts, 60 charges, archive 60, slowest 0.539 s. [summary](submission_evidence/use_case_5/matrix-20261217-180304-503d1f/00-baseline/summary.json) |
| A | Unprotected fails after 5 s | **Fail.** 16/66, 50 dependency errors, 16 charges (46 missing, 2 double). [summary](submission_evidence/use_case_5/matrix-20261217-180259-86276f/01-lost-reply/summary.json) | **Pass.** 66/66, 106 starts, 46 retries, 60 charges, slowest 1.261 s. [summary](submission_evidence/use_case_5/matrix-20261217-180304-503d1f/01-lost-reply/summary.json) |
| B | Callers fine, readers miss notices | **Fail.** 66/66 fresh, but only 16 charges (46 missing, 2 double); no reader update after 4.82 s. [summary](submission_evidence/use_case_5/matrix-20261217-180259-86276f/02-broker-outage/summary.json) | **Pass.** 66/66, 60 charges; outbox peaked at 46 and drained by 28.52 s. [summary](submission_evidence/use_case_5/matrix-20261217-180304-503d1f/02-broker-outage/summary.json) |
| C | Unprotected double-charges | **Fail.** 116 charges with 48 double, archive 116. [summary](submission_evidence/use_case_5/matrix-20261217-180259-86276f/03-duplicate-events/summary.json) | **Pass.** 60 charges, archive 60. [summary](submission_evidence/use_case_5/matrix-20261217-180304-503d1f/03-duplicate-events/summary.json) |
| A→B | Both failures together | **Fail.** 16/66, 16 charges (46 missing, 2 double). [summary](submission_evidence/use_case_5/matrix-20261217-180259-86276f/04-lost-reply-then-broker-outage/summary.json) | **Pass.** 66/66, 46 retries, outbox peak 33, last reader 27.52 s. [summary](submission_evidence/use_case_5/matrix-20261217-180304-503d1f/04-lost-reply-then-broker-outage/summary.json) |
| B→A | Same, more successes before A | **Fail.** 32/66, 16 charges (46 missing, 2 double). [summary](submission_evidence/use_case_5/matrix-20261217-180259-86276f/06-broker-outage-then-lost-reply/summary.json) | **Pass.** 66/66, 31 retries, outbox peak 46, last reader 28.52 s. [summary](submission_evidence/use_case_5/matrix-20261217-180304-503d1f/06-broker-outage-then-lost-reply/summary.json) |
| A→C | Lost replies plus double charges | **Fail.** 16/66, 16 charges (46 missing, 2 double). [summary](submission_evidence/use_case_5/matrix-20261217-180259-86276f/05-lost-reply-then-duplicate-events/summary.json) | **Pass.** 66/66, 46 retries, 60 charges. [summary](submission_evidence/use_case_5/matrix-20261217-180304-503d1f/05-lost-reply-then-duplicate-events/summary.json) |
| C→A | Same, duplicates first | **Fail.** 32/66, 48 charges (31 missing, 17 double). [summary](submission_evidence/use_case_5/matrix-20261217-180259-86276f/08-duplicate-events-then-lost-reply/summary.json) | **Pass.** 66/66, 31 retries, 60 charges. [summary](submission_evidence/use_case_5/matrix-20261217-180304-503d1f/08-duplicate-events-then-lost-reply/summary.json) |
| B→C | Missing and doubled notices | **Fail.** 66/66 fresh, 16 charges (46 missing, 2 double). [summary](submission_evidence/use_case_5/matrix-20261217-180259-86276f/07-broker-outage-then-duplicate-events/summary.json) | **Pass.** 60 charges, outbox peak 46. [summary](submission_evidence/use_case_5/matrix-20261217-180304-503d1f/07-broker-outage-then-duplicate-events/summary.json) |
| C→B | Same, duplicates first | **Fail.** 66/66 fresh, 48 charges (31 missing, 17 double). [summary](submission_evidence/use_case_5/matrix-20261217-180259-86276f/09-duplicate-events-then-broker-outage/summary.json) | **Pass.** 60 charges, outbox peak 31. [summary](submission_evidence/use_case_5/matrix-20261217-180304-503d1f/09-duplicate-events-then-broker-outage/summary.json) |
| A→B→C | All three fail | **Fail.** 16/66, 16 charges. [summary](submission_evidence/use_case_5/matrix-20261217-180259-86276f/10-lost-reply-then-broker-outage-then-duplicate-events/summary.json) | **Pass.** 66/66, 46 retries, outbox peak 33. [summary](submission_evidence/use_case_5/matrix-20261217-180304-503d1f/10-lost-reply-then-broker-outage-then-duplicate-events/summary.json) |
| A→C→B | All three fail | **Fail.** 16/66, 16 charges. [summary](submission_evidence/use_case_5/matrix-20261217-180259-86276f/11-lost-reply-then-duplicate-events-then-broker-outage/summary.json) | **Pass.** 66/66, 46 retries, outbox peak 17. [summary](submission_evidence/use_case_5/matrix-20261217-180304-503d1f/11-lost-reply-then-duplicate-events-then-broker-outage/summary.json) |
| B→A→C | All three fail | **Fail.** 32/66, 16 charges. [summary](submission_evidence/use_case_5/matrix-20261217-180259-86276f/12-broker-outage-then-lost-reply-then-duplicate-events/summary.json) | **Pass.** 66/66, 31 retries, outbox peak 46. [summary](submission_evidence/use_case_5/matrix-20261217-180304-503d1f/12-broker-outage-then-lost-reply-then-duplicate-events/summary.json) |
| B→C→A | All three fail | **Fail.** 49/66, 16 charges. [summary](submission_evidence/use_case_5/matrix-20261217-180259-86276f/13-broker-outage-then-duplicate-events-then-lost-reply/summary.json) | **Pass.** 66/66, 16 retries, outbox peak 46. [summary](submission_evidence/use_case_5/matrix-20261217-180304-503d1f/13-broker-outage-then-duplicate-events-then-lost-reply/summary.json) |
| C→A→B | All three fail | **Fail.** 32/66, 48 charges (31 missing, 17 double). [summary](submission_evidence/use_case_5/matrix-20261217-180259-86276f/14-duplicate-events-then-lost-reply-then-broker-outage/summary.json) | **Pass.** 66/66, 31 retries, outbox peak 17. [summary](submission_evidence/use_case_5/matrix-20261217-180304-503d1f/14-duplicate-events-then-lost-reply-then-broker-outage/summary.json) |
| C→B→A | All three fail | **Fail.** 49/66, 48 charges (31 missing, 17 double). [summary](submission_evidence/use_case_5/matrix-20261217-180259-86276f/15-duplicate-events-then-broker-outage-then-lost-reply/summary.json) | **Pass.** 66/66, 16 retries, outbox peak 31. [summary](submission_evidence/use_case_5/matrix-20261217-180304-503d1f/15-duplicate-events-then-broker-outage-then-lost-reply/summary.json) |

Some things I noticed in these numbers:

- **The unprotected baseline already fails.** Nothing went wrong, and the service still charged six people twice. The second click started a new computation and a new notice, and usage charged for both. That is the case's core problem showing up with no fault at all.
- **Later starts for A help a little.** When lost-reply starts at 10 s or 15 s, more purchases finish before it begins: 32/66 or 49/66 instead of 16/66. But after 5 s the unprotected service lost every notice in B, and it never recovered, so the usage count stays at 16.
- **The "2 double" in many unprotected rows** comes from the repeat clicks at 0.5 s and 3.83 s. Both happened before any fault started.
- **Why 3 AI workers.** I first tried the protected chain with the default 2 workers. [Lost-reply then failed 2 of 66](submission_evidence/use_case_5/tuning/two-runners-lost-reply/observations.jsonl): the retry was sent to the next worker in turn, that worker was full, and the purchase ended as "overloaded". [Raising the attempt limit to 4 didn't help](submission_evidence/use_case_5/tuning/two-runners-four-attempts-lost-reply/summary.json): 63/66. [With 3 workers it passed](submission_evidence/use_case_5/tuning/three-runners-lost-reply/summary.json). Lost replies still hold capacity while the retry runs, so the service needs some headroom. I used 3 workers in both matrices so the comparison stays fair.

## 6. Protection order

My order is:

```text
deadline → idempotency → retry → attempt-timeout → AI worker
```

- **deadline** (8 s) is outermost, so one budget covers everything, including a repeat click waiting on the original and every retry.
- **idempotency** sits outside retry. A repeat click is matched to its purchase ID before any retry logic runs. It either joins the attempt in progress or gets the saved result back.
- **retry** (3 attempts, exponential backoff with jitter) is inside idempotency, so a lost reply is retried as part of the same logical purchase.
- **attempt-timeout** (2 s) is innermost, so each attempt gets its own limit and a stuck attempt can't use up the whole 8 s.

I ran two changed orders as full matrices with all other settings the same. That covers every pair and triple, more than the required one pair and two triples.

| Schedule | Final order | Retry outside idempotency (`deadline → retry → idempotency → attempt-timeout`) | Timeout outside retry (`deadline → idempotency → attempt-timeout → retry`) |
| --- | --- | --- | --- |
| No problem | 66/66, 60 starts, 0 retries | [66/66, 60 starts, 0 retries](submission_evidence/use_case_5/matrix-20261217-180318-925cf3/00-baseline/summary.json) | [66/66, 60 starts, 0 retries](submission_evidence/use_case_5/matrix-20261217-180327-23a99d/00-baseline/summary.json) |
| A | 66/66, 106 starts, 46 retries | [16/66, 60 starts, 100 retries](submission_evidence/use_case_5/matrix-20261217-180318-925cf3/01-lost-reply/summary.json) | [66/66, 106 starts, 46 retries](submission_evidence/use_case_5/matrix-20261217-180327-23a99d/01-lost-reply/summary.json) |
| A→B | 66/66, 106 starts, 46 retries | [16/66, 60 starts, 100 retries](submission_evidence/use_case_5/matrix-20261217-180318-925cf3/04-lost-reply-then-broker-outage/summary.json) | [66/66, 106 starts, 46 retries](submission_evidence/use_case_5/matrix-20261217-180327-23a99d/04-lost-reply-then-broker-outage/summary.json) |
| B→A | 66/66, 91 starts, 31 retries | [32/66, 60 starts, 68 retries](submission_evidence/use_case_5/matrix-20261217-180318-925cf3/06-broker-outage-then-lost-reply/summary.json) | [66/66, 91 starts, 31 retries](submission_evidence/use_case_5/matrix-20261217-180327-23a99d/06-broker-outage-then-lost-reply/summary.json) |
| A→B→C | 66/66, 106 starts, 46 retries | [16/66, 60 starts, 100 retries](submission_evidence/use_case_5/matrix-20261217-180318-925cf3/10-lost-reply-then-broker-outage-then-duplicate-events/summary.json) | [66/66, 106 starts, 46 retries](submission_evidence/use_case_5/matrix-20261217-180327-23a99d/10-lost-reply-then-broker-outage-then-duplicate-events/summary.json) |
| B→C→A | 66/66, 76 starts, 16 retries | [49/66, 60 starts, 34 retries](submission_evidence/use_case_5/matrix-20261217-180318-925cf3/13-broker-outage-then-duplicate-events-then-lost-reply/summary.json) | [66/66, 76 starts, 16 retries](submission_evidence/use_case_5/matrix-20261217-180327-23a99d/13-broker-outage-then-duplicate-events-then-lost-reply/summary.json) |
| C→B→A | 66/66, 76 starts, 16 retries | [49/66, 60 starts, 34 retries](submission_evidence/use_case_5/matrix-20261217-180318-925cf3/15-duplicate-events-then-broker-outage-then-lost-reply/summary.json) | [66/66, 76 starts, 16 retries](submission_evidence/use_case_5/matrix-20261217-180327-23a99d/15-duplicate-events-then-broker-outage-then-lost-reply/summary.json) |

The full results are in the two matrix folders ([retry outside](submission_evidence/use_case_5/matrix-20261217-180318-925cf3/matrix.json), [timeout outside](submission_evidence/use_case_5/matrix-20261217-180327-23a99d/matrix.json)).

**Retry outside idempotency broke lost-reply recovery.** This was the most interesting result. The retry count went up to 100, yet worker starts stayed at 60. I traced [`case-5-0014-0`](submission_evidence/use_case_5/matrix-20261217-180318-925cf3/01-lost-reply/events.jsonl): attempt 1 reached the worker and its reply was lost. Retry then scheduled attempts 2 and 3, but each one went into idempotency first. Idempotency had already saved "dependency error" as the outcome for that ID, so it handed back the same failure without calling the worker. Retry was retrying a cached failure. The first protection a retry hits decides whether a new attempt is even possible. With idempotency inside, it remembers the failure. With idempotency outside, it remembers the purchase and lets retry work underneath it.

**Timeout outside retry made no difference here, but that is luck, not design.** With the 2 s timeout wrapped around the whole retry sequence, results were identical. The slowest lost-reply purchase finished in 1.261 s, so the 2 s limit never fired. If the worker were slower (say each attempt took 1.5 s), the outer timeout would end the second attempt and the purchase would fail even though retries were left. In my final order the 8 s deadline covers the whole purchase and the 2 s timeout covers one attempt. I didn't test a slow worker, since `ai-worker-slow` is not on the case 5 menu, so this part is a prediction.

**Which budget runs out first, and what is held.** In my order, the attempt timeout (2 s per attempt) would fire before the 8 s deadline. In practice neither fired; the slowest purchase was 1.261 s. While retry waits out its backoff, the request still holds its place in idempotency. A repeat click arriving then joins and waits instead of starting new work. In the lost-reply run, the repeat of `case-5-0020-0` waited 0.638 s for the original's second attempt. The cost of retry is worker capacity: 106 starts for 60 purchases. Each lost reply used a worker slot for a computation that produced nothing usable, which is why I needed the third worker.

## 7. Recovery and streaming investigation

Each of these runs used my full protected configuration and changed only the setting being tested.

**Transactional outbox under a broker outage.** [Outbox off](submission_evidence/use_case_5/run-20261217-180359-00ace8/summary.json): every user still got their report (66/66), but only 14 purchases were archived and charged. The last reader update was at 4.82 s, just before the outage. The other 46 notices were simply lost, and recovery at 25 s did not bring them back. [Outbox on](submission_evidence/use_case_5/matrix-20261217-180304-503d1f/02-broker-outage/summary.json): the notice was saved in the same local transaction as the result. Up to 46 waited in the outbox, and all were published after 25 s, so the readers finished at 28.52 s. That is within the 60 s settlement allowance and well before the run stopped. This matches the study guide's point about delivery versus processing: the user getting an answer doesn't mean the bookkeeping happened.

**Consumer-managed inbox under duplicate delivery.** [Inbox off](submission_evidence/use_case_5/run-20261217-180400-a4a12a/state.sqlite3): 106 charges for 60 purchases, with 46 IDs charged twice, and 106 archive records. [Inbox on](submission_evidence/use_case_5/matrix-20261217-180304-503d1f/03-duplicate-events/summary.json): 60 and 60. I also tried [`--idempotent-consumers on` with the inbox off](submission_evidence/use_case_5/run-20261217-180401-55aab2/summary.json), which also gave exactly 60. Both record the event ID together with the effect, so a second delivery of the same ID is skipped. Request idempotency did nothing for this problem. The duplicates were created after the purchase finished, at a different boundary.

**Retry versus no retry under lost replies.** [Without retry](submission_evidence/use_case_5/run-20261217-180401-e59b9f/summary.json) (deadline, idempotency and attempt timeout only), 50 of 66 submissions failed with dependency errors and only 14 purchases were charged. Retrying was safe here because the lab loses the reply *before* the result is committed. The second computation replaces one that never counted. If the reply were lost after a charge was recorded, a retry without idempotency on the charge would be the double-billing bug the study guide warns about.

**Stream investigation 1: retention and replay.** [Replay on, retention 120 s](submission_evidence/use_case_5/run-20261217-180402-23b838/events.jsonl): at 60 s a new reader rebuilt a view from the 60 retained notices (60 `replay_record` events). Starts stayed at 60, stored results at 60 and charges at 60, so zero new purchases and zero extra charges. [With retention cut to 10 s](submission_evidence/use_case_5/run-20261217-180403-41b670/summary.json), the stream had already deleted all 60 records by then, so replay rebuilt nothing. It didn't break anything, but it couldn't recover anything either. Retention has to be longer than the furthest back you might need to rebuild. [Replay after duplicate delivery](submission_evidence/use_case_5/run-20261217-180403-03f235/summary.json) replayed 106 records, since the stream keeps duplicates too, and charges still stayed at 60. Replay feeds a view; it doesn't re-run billing.

**Stream investigation 2: state recovery after losing the readers.** `consumer-loss` stops the readers and wipes their local state at 5 s; their saved positions survive. With [`--state-recovery changelog`](submission_evidence/use_case_5/run-20261217-180404-07b623/summary.json), the readers rebuilt from the changelog and ended with 60 charges and 60 archive records. With [`--state-recovery none`](submission_evidence/use_case_5/run-20261217-180404-ed524c/state.sqlite3), they resumed from their saved positions with empty tables: 46 charges and 14 purchases missing. The cursor said "already processed", but the effect was gone. That is the stream–table duality point from the messaging outline: a position in the log is not the table it built. [Keeping the state external](submission_evidence/use_case_5/run-20261217-180405-5217f9/summary.json) also gave 60/60, because the state never lived only in the reader.

In a real system these ideas map to Kafka-style pieces the lab only simulates: partition leaders and in-sync replicas behind `--producer-acks`, a compacted changelog topic for reader state, and consumer offsets kept separately from the data. The lab's outbox is local to one process. It doesn't show what happens if the machine itself crashes.

## 8. Recommendation and limitations

My recommended configuration, which is exactly the one used in the protected matrix:

```bash
python final_project/distributed_ai_lab.py run --use-case 5 --duration 60s --recover-at 25s \
  --event-use archive --event-use usage --messaging-streaming STREAM --messaging-use events \
  --atomic-commit TWO_PC --runners 3 \
  --mitigation deadline --mitigation idempotency --mitigation retry --mitigation attempt-timeout \
  --deadline 8s --attempt-timeout 2s --max-attempts 3 --backoff exponential --jitter on \
  --outbox on --inbox on
```

Every fixed requirement is **met** in all 16 assessed schedules: 66/66 fresh responses within 8 s (slowest 1.261 s), 60 worker starts in the healthy run, 60 committed transactions with no partial effects, 60 stored results, 60 archive records, exactly one charge per ID, settlement by 28.52 s at the latest, and a clean replay.

What it costs and what is still weak:

- **Each protection covers one boundary, and I needed all of them.** Idempotency fixed repeat clicks, retry fixed lost replies, the outbox fixed the broker outage, and the inbox fixed duplicates. Removing any one brought back a specific failure (sections 5 and 7). None of them proves the others are working.
- **Retries cost capacity.** Lost replies raised worker starts from 60 to 106, and with 2 workers that wasn't enough. 3 of the allowed 4 workers is the smallest setting that passed.
- **TWO_PC blocks when a storage node is down.** It's off my menu, but with n2 unreachable, 24 purchases failed. It failed safely, with no charge and no partial record, but users still didn't get their report. [SAGA passed the same test](submission_evidence/use_case_5/run-20261217-180345-ef2132/summary.json), and it [also passed storage loss combined with lost replies](submission_evidence/use_case_5/run-20261217-180525-ad31e5/summary.json), where [TWO_PC got 39/66](submission_evidence/use_case_5/run-20261217-180525-9693a5/summary.json).
- **The stream adds failure modes that DIRECT doesn't have.** DIRECT notices met the requirements in my runs too. I chose the stream for independent readers and replay, and the price is having to run the outbox and inbox.
- **Order matters a lot.** Swapping retry and idempotency silently broke recovery from lost replies. A config review that only checks *which* protections are on would miss it.

**When I would choose differently.** If storage nodes were expected to go down, I would switch to `--atomic-commit SAGA`. In my runs it gave the same results on all 16 assessed schedules and kept serving during the storage outage. `REAL_AI_SERVICES.md` makes a similar point: when two records are in one database, a single transaction is enough, but when a step involves an outside service like a payment provider, a saga is the usual approach. I'd still want to see the compensation path tested before trusting it with real money, because a credit recorded without its report is exactly the partial effect this case forbids. If replay were never needed and the archive and usage services were reliable, DIRECT notices would be simpler, with no broker, outbox or inbox to run.

**Predictions about a real service (not measured).** A real AI model would usually return a *different* report on a retry. So in a real service, idempotency would need to return the first saved report rather than accept whichever finished last, and charge once for that one. A real load balancer would send a retry to a free worker. The two "overloaded" failures I saw with 2 workers come partly from the lab's fixed turn order, so real services might need less headroom. Real billing is based on tokens used, not one credit, but "record each charge exactly once per purchase ID" stays the same.

**Limits of the lab.** Times and capacities are simulated, responses are fixed, and the storage and messaging plugins are teaching versions. A flag name like `EXACTLY_ONCE` or `TWO_PC` is not a guarantee, so I checked outcomes in the saved data instead of trusting names. The outbox and inbox are local to the lab process, and I can't say anything from these runs about a machine crash.

## 9. Individual contribution and sources

Use case 5 was my part of the group project. The evidence is in [`submission_evidence/use_case_5/`](submission_evidence/use_case_5/): five 16-run matrices (unprotected, protected, two changed orders, and a SAGA version of the protected matrix), 49 single runs for storage, messaging, request path, surge, protection boundaries and stream recovery, and 3 runs from choosing the worker count (in `tuning/`). All of it was run from a clean checkout of the course repository at the commit above. [`run_index.md`](submission_evidence/use_case_5/analysis/run_index.md) lists every folder with its command, [`refused_commands.txt`](submission_evidence/use_case_5/analysis/refused_commands.txt) records the two commands the lab rejected, and [`check5.py`](submission_evidence/use_case_5/analysis/check5.py) re-checks any run folder with `python check5.py FOLDER`.

Sources: the course `final_project/README.md`, `use_cases/use_case_5.md`, `LAB_REFERENCE.md`, `TERMINOLOGY.md`, `REAL_AI_SERVICES.md` and `FINAL_EXAM.md`; the resilience study guide (Retries and Idempotency, Is Retrying Safe?, Temporal decoupling, Transactional outbox, Delivery guarantees, Consumer-managed inbox, Message replay, Timeouts); the messaging and streaming outline (State, Stream-Table Duality); and the Week 6 storage material on two-phase commit and sagas.

AI use: I used an AI assistant (Claude Code) to run the lab commands, write the `check5.py` analysis script, and draft this report from the saved results.
