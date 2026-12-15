# Individual report: use case 4 — AI document analysis

**Report due: December 16, 2026, at 6:30 p.m.** Submit it on the main branch of your group's repository.

- Student name: Marina Morcos
- Group: team3
- Repository checkout commit: `288d483034b9897e85aae54a9855254b2939a715` (clean checkout of the supplied course repo; every `config.json` records this as `repository_commit`)
- Final exam choice: Quiz

Presentations will be recorded for later evaluation.

All times below are **simulated seconds** from the lab, not real measurements. Every evidence link is relative to `final_project/`. A full table of every run I saved, with a pass/fail check against my case requirements, is in [analysis/check_results.md](submission_evidence/use_case_4/analysis/check_results.md). The command behind every label is in [analysis/run_index.md](submission_evidence/use_case_4/analysis/run_index.md).

## 1. My use case and its required outcomes

A librarian sends 60 documents and wants a short summary of each one. She doesn't need them instantly, but she needs every document accounted for. A screen that says "done" while some summaries are missing from the saved collection is useless to her.

How a request moves through the service:

1. **Request handler.** Accepts each document submission (60 base requests, 3 per second, so they all arrive in about 20 s). In my design requests go straight to the AI workers. I tried sending them through the stream too (section 3).
2. **AI worker.** The lab has 2 simulated AI workers with 2 slots each. Each one returns the same fixed summary text after about 0.55 s. Nothing real is summarized.
3. **Storage computers n0, n1, n2.** The lab writes and reads a record for the result through the week 6 storage plugins (placement, routing, replication and so on). A failed storage write gets recorded but doesn't stop the summary from being reported as done.
4. **Result store + completion notice.** The lab saves the result in a local SQLite table and creates a completion event `<request>:completed`.
5. **Two message readers.** The **archive** reader keeps a copy of every completion. The **metrics** reader counts completions in 10 s event-time windows. These are the two required activities, and they each have their own position in the stream.

What the simulation doesn't do: there's no real model, no real Kafka (the broker is SQLite tables with simulated delays), and the faults are flags that turn on at set times, not real crashes. A "reader crash" deletes the reader's local view, but the lab's journal and cursor table survive.

My case description is in `final_project/use_cases/use_case_4.md`. The shared rules are in the project README.

### Acceptance checklist

"Protected matrix" is my final configuration with the request protection chain ([matrix folder](submission_evidence/use_case_4/matrix-20261215-210737-fa23d2/matrix.json)). "Unprotected matrix" is the same messaging design without request protections ([matrix folder](submission_evidence/use_case_4/matrix-20261215-210722-b64af5/matrix.json)). Both gave the same results on every schedule (section 5 explains why).

| Required outcome | Schedule or probe | Verdict | Evidence and explanation |
| --- | --- | --- | --- |
| All 60 documents have fresh results within 60 s of original submission (normal service) | Baseline | **Met** | [baseline](submission_evidence/use_case_4/run-20261215-210721-619bca/summary.json): 60/60 completed, slowest 0.66 s, p95 0.65 s. |
| By 80 s all 60 completion records are in the archive and counted once in metrics (normal service) | Baseline | **Met** | Same run: archive has 60 unique IDs with no repeats, metric windows add up to 60. |
| All 60 have generated results within 60 s during failures | All 15 fault schedules, both matrices | **Met** | Every child run shows 60/60 completed and max elapsed 0.66 s. None of my three faults touch the request path because requests don't use the broker. |
| No pending caller work at 80 s | All 16 schedules, both matrices | **Met** | `pending_requests = 0` in every `summary.json`. |
| No document disappears because a reader stopped, the broker was down, or a cursor advanced | consumer-loss, broker-outage, all pairs/triples | **Met** (with outbox + changelog + lateness 40 s) | Archive missing = 0 and metrics total = valid count in every protected/unprotected child. Without these settings it is **not met**: see the [naive matrix](submission_evidence/use_case_4/matrix-20261215-210752-fb99cc/matrix.json), where 15 of 16 schedules lose records. |
| Both readers process every unique valid event by 80 s | All 16 schedules | **Met** | [check_results.md](submission_evidence/use_case_4/analysis/check_results.md). Archive unique valid IDs = metrics total = 60 minus invalid IDs in every run. |
| Metrics use non-overlapping 10 s event-time windows | All runs | **Met** | `--window-size 10s --window-advance 10s --time-basis event` in every `config.json`. Window keys look like `alpha:10.000:20.000`. |
| Unsupported-schema completion goes to DLQ after at most 5 delivery attempts, keeping identity, reader and reason, and later events continue | poison-event singles, pairs, triples | **Met** | `dead_letters` table: each row has reader, event ID, reason `unsupported schema`, attempts = 5. Later events kept flowing (no blocked partitions). See [reader_accounting.md](submission_evidence/use_case_4/analysis/reader_accounting.md). |
| Per reader, "successfully processed" and "quarantined" are disjoint and their union is all 60 IDs | Every poison-event schedule | **Met** | E.g. [03-poison-event](submission_evidence/use_case_4/matrix-20261215-210737-fa23d2/03-poison-event/summary.json): archive 51 processed + 9 quarantined, metrics 51 + 9, overlap 0, union 60/60. |
| Invalid events don't add to metric counts | Every poison-event schedule | **Met** | Metrics total = 51 when 9 are quarantined (and 57 with 3, 54 with 6). |
| Quarantined doc counted once as affected even if both readers quarantine it | Every poison-event schedule | **Met** | 9 affected documents in `03-poison-event`, even though `dead_letters` has 18 rows (9 IDs × 2 readers). |
| Exercise Message replay / Delivery vs processing / DLQ with reader failure, broker unavailability and invalid messages; show restored state and saved positions | The three singles + investigations in section 7 | **Met** | Section 7. The key one is [state_none_consumer_loss](submission_evidence/use_case_4/run-20261215-210811-f23d55/summary.json): reader backlog 0 and cursors at the end of every partition, but only 47/60 in the archive. That's failed recovery, which is why I keep the changelog. |
| Surge (not in my menu, exploration only) | surge single | Explored, not assessed | Section 3. My chain completes 150/150. Without protections only 106/150 complete. |

## 2. Storage and coordination decisions

Honest summary first: in my case the storage plugins don't decide whether a document gets summarized, saved in the archive, or counted. The case description says a failed storage write "does not by itself prevent the simulator from reporting a successful summary". I confirmed that: even with storage node n2 unreachable, all 60 summaries completed and the archive and metrics were complete. None of my three matrix problems touch storage, so for the storage comparisons I added an exploratory `storage-loss@5s` fault (n2 unreachable 5–25 s), so the settings actually had something to react to. That fault isn't in my case 4 menu, so these runs are investigations, not assessed evidence.

| Topic | My choice | Alternative or relevance | Tradeoff and evidence |
| --- | --- | --- | --- |
| Partitioning | `HASH_MOD` (default) | `SLOTS` | HASH_MOD put 23/14/23 keys on n0/n1/n2. SLOTS put 18/24/18. Under storage-loss, SLOTS had 14 write failures vs 18 ([SLOTS](submission_evidence/use_case_4/run-20261215-210820-7a8de1/summary.json) vs [default](submission_evidence/use_case_4/run-20261215-210817-5a6953/summary.json)), only because fewer keys happened to live on n2. That's luck of placement, not a real advantage, so I didn't switch. |
| Request routing | `CLIENT_AWARE` (case default) | `FORWARD` | Same 18 failures either way, but FORWARD used 1032 RPCs vs 778 for client-aware ([FORWARD](submission_evidence/use_case_4/run-20261215-210949-e1465a/summary.json)), because the extra hop costs messages. Client-aware is cheaper when the client knows the layout. |
| Leader replication | owner routing (default, blank) | `SINGLE_LEADER` | Same 18 failures, 834 RPCs vs 778 ([single leader](submission_evidence/use_case_4/run-20261215-210949-d42f46/summary.json)). Documents have separate keys and only one writer, so there's no reason to funnel everything through one leader. |
| Replication | `LOG_WITH_SNAPSHOT` (case default) | `STATE` | In a healthy run STATE used 1042 RPCs vs 586 ([STATE](submission_evidence/use_case_4/run-20261215-210819-c2de1d/summary.json) vs [baseline](submission_evidence/use_case_4/run-20261215-210721-619bca/summary.json)). Copying the whole value each time is noisier. The log + snapshot mode also fits the "resume" story. |
| Write completion | `ACK_QUORUM` | `ACK_ALL`, `ACK_ONE` | Under storage-loss: quorum 18 failed writes, **ACK_ALL 46**, ACK_ONE 18 ([ACK_ALL](submission_evidence/use_case_4/run-20261215-210818-0e06f7/summary.json), [ACK_ONE](submission_evidence/use_case_4/run-20261215-210819-d23614/summary.json)). Waiting for all three copies means one dead node fails almost every save. ACK_ONE didn't help here because the 18 failures are keys owned by n2. Quorum is the middle ground: two copies confirm and one node can be down. |
| Conflict resolution | `APP_RECONCILE` (default) | CRDT modes | Not exercised. Every document has its own key (`tenant:...:request:<id>`) and is written once, so nothing competes. I didn't change it because I'd have no evidence either way. |
| Processing guarantees + resume | `AT_LEAST_ONCE` + `SNAPSHOT` | `EXACTLY_ONCE` | [EXACTLY_ONCE under consumer-loss](submission_evidence/use_case_4/run-20261215-210821-8c74f0/summary.json) gave the same result as my design. This setting only covers the one-step storage workflow, not the message readers. My "count once" guarantee comes from the reader side (inbox + transactional cursor), so at-least-once storage is fine and simpler. |
| Session models | `NO_SESSION` (default) | `READ_OWN_WRITES` | Under storage-loss both had 18 read-after-write mismatches ([RYW](submission_evidence/use_case_4/run-20261215-210950-ea74b7/summary.json)). The librarian never re-reads a document's storage record in the same session, so this isn't central. |
| Leader election | `BULLY` (case default) | `RAFT_STYLE` | BULLY picks the highest ID, so n2 is leader. During storage-loss the events show it re-elected n1, then went back to n2 after recovery. RAFT_STYLE picked n0 ([raft](submission_evidence/use_case_4/run-20261215-210820-cbe5e7/summary.json)) with the same 18 failures. A stopped message reader is not a failed storage leader, so election never mattered for my readers. |
| Atomic commit | `SINGLE_KEY_ONLY` (default) | `TWO_PC`, `SAGA` | Not executed. Only cases 5 and 6 run the two-key transaction, so changing it here would prove nothing. |

So I kept the case defaults. The three comparisons I'd actually defend are write completion, replication mode and request routing. In all of them the cost difference was real (failures or RPC count), but none changed the librarian's outcome.

## 3. Messaging and streaming

**What the messages carry.** Each completion event is `<request_id>:completed` with tenant, conversation, sequence and occurrence time. Two independent readers consume it: **archive** (keeps the full envelope) and **metrics** (adds 1 to the 10 s event-time window of the event's tenant). Requests themselves go directly to the AI workers (`--messaging-use events`).

**Final choice:** `STREAM`, events only, archive + metrics, with outbox, inbox, dead letter (5 attempts), changelog state recovery, allowed lateness 40 s, retention 120 s, producer acks `all`.

| Configuration | Purpose and activities | Result and evidence | Benefit / cost |
| --- | --- | --- | --- |
| **STREAM**, events, archive + metrics, outbox/inbox/DLQ (final) | Retained completion log, two independent readers | Passes all 16 schedules in both matrices. | Each reader has its own cursor, so the archive and metrics can lag separately and catch up. Costs: storing every event (peak 60 retained), the outbox table, and extra delivery attempts for bad messages. |
| **DIRECT**, archive + metrics | Readers called inline | Baseline passes ([direct baseline](submission_evidence/use_case_4/run-20261215-210806-5c889c/summary.json)). Consumer-loss: **46 updates lost**, archive 14/60 ([direct CL](submission_evidence/use_case_4/run-20261215-210806-152110/summary.json)). Poison: 9 invalid but **0 quarantined**, nothing saved for review ([direct poison](submission_evidence/use_case_4/run-20261215-210806-66395b/summary.json)). | Simplest and fastest, with no broker. But there's no retained log to replay after a reader dies, and the dead-letter option can't work without a broker. Fails my case. |
| **QUEUE**, events, archive only | Work distribution | Archive is fine, but **metrics doesn't exist**: 0/60 counted ([queue](submission_evidence/use_case_4/run-20261215-210807-d9428d/summary.json)). | A queue deletes a message once one reader takes it, so the lab only allows one activity for QUEUE events. My case needs two independent readers, so QUEUE leaves out a required feature. |
| **STREAM**, `both` (requests also on the stream) | Requests + events on the stream | Passes, but p95 latency goes from 0.65 s to **11.5 s** in a healthy run ([both baseline](submission_evidence/use_case_4/run-20261215-210811-1f449b/summary.json)) | Discussed below. |

The required stream investigations are in section 7. I did state recovery, late data, producer acknowledgments, and duplicates with the inbox.

### Getting requests to the AI worker

Comparison, with the same protections, activities and fault (`broker-outage@5s`, recover at 25 s), changing only `--messaging-use`:

- **Direct requests** ([stream_events_broker_outage](submission_evidence/use_case_4/run-20261215-210807-97625b/summary.json)): 60/60 completed, p95 0.65 s. The broker outage only delayed completion events. The outbox held up to 46 of them and sent them after 25 s.
- **Requests on the stream** ([stream_both_broker_outage](submission_evidence/use_case_4/run-20261215-210809-b877b0/summary.json)): still 60/60, but p50 19.7 s and p95 31.4 s, slowest 31.7 s. During the outage the work messages couldn't be handed to the broker. The outbox saved them (peak 46), so nothing was lost, but nothing reached a worker until the broker came back.

Even with no fault, requests on the stream had p95 11.5 s, because each consumer handles one request message at a time per partition (2 consumers, 3 partitions). So later documents waited behind earlier ones even though AI workers were free.

What can go wrong on the request path:

- **Message can't be handed off.** Without an outbox it's refused and lost. With one, the request waits until recovery.
- **Message arrives twice.** That would mean duplicate worker effort unless the handler is idempotent.
- **Message waits past the deadline.** It gets discarded as expired. In an earlier scratch run with a 6 s deadline on the `both` path, 49 of 60 documents timed out this way (not saved as evidence; I just used it to pick a deadline). That's why my deadline is 45 s.

**I recommend direct requests.** The librarian's documents can't be lost while sitting in a queue, because the request handler is the one calling the worker. In a real service, though, big document batches usually do go through a job queue (see section 8).

### Surge (exploration; surge isn't in my case 4 menu)

`--fault surge@5s` adds 2 extra submissions per arrival from 5 to 25 s, so **150 submissions** are offered instead of 60.

| Run | Completed | Refused (overloaded) | Worker attempts | Retries | Peak waiting | p95 |
| --- | --- | --- | --- | --- | --- | --- |
| [No protections](submission_evidence/use_case_4/run-20261215-210804-34bc73/summary.json) | 106 | 44 | 150 | 0 | 0 | 0.64 s |
| [My chain](submission_evidence/use_case_4/run-20261215-210801-222fd8/summary.json) | **150** | 0 | 203 | 53 | 37 | 5.8 s |
| [My chain with `--workers 8`](submission_evidence/use_case_4/run-20261215-210804-1d9053/summary.json) | 123 | 27 | 343 | 193 | 7 | 2.5 s |

Without protections, any submission that arrives while all 4 AI slots are busy is turned away immediately (44 of them). With my chain, the bounded queue holds them (up to 37 waiting) and retry catches the 53 times the lab's fixed turn order sent a job to a full worker. Everything finishes, just slower.

The third row was a surprise. Raising application admission to 8 while there are still only 4 AI slots made things worse: twice as many requests got in at once, hit full workers, and burned through retries (193 retries, 343 attempts). 27 ran out of attempts and failed. That's basically a small thundering herd made by my own retries. Lesson: admission capacity should match real worker capacity, so I left `--workers` at 4.

## 4. My three problems and predictions

My case menu: reader failure with local state loss, unavailable broker, invalid message format, duplicate delivery, late messages, slow reader. I picked the three the case calls essential, so the matrix covers the essential checks by itself.

| Problem | What happens and why it matters | CLI name | My prediction |
| --- | --- | --- | --- |
| A | **Reader failure with local state loss** (Delivery vs processing / Message replay). The part saving summaries crashes and loses its local collection. Its saved cursor still says "I'm at position X", but the data before X is gone. Saved positions alone don't restore the view. | `consumer-loss` | Without state recovery, the archive will be missing whatever it had before the crash, even though the backlog shows 0. With the changelog it should restore. Metrics may drop "late" updates when the readers catch up, because the watermark jumps ahead. |
| B | **Unavailable broker** (Temporal decoupling / Transactional outbox). For 20 s the broker can't accept or deliver. Completion notices made in that time have nowhere to go. | `broker-outage` | Without an outbox, the notices made during the outage are just lost (archive and metrics missing roughly 2/3 of the documents). With the outbox, they're held and sent after recovery. |
| C | **Invalid message format** (Dead letter queue). Some completion notices have an unsupported schema, so a reader can't process them. | `poison-event` | Without DLQ, the bad message gets retried forever and blocks its partition, so everything behind it gets stuck. With DLQ, it's set aside after 5 tries and the rest keep going. |

## 5. Experiments and evidence

Commands (full list with arguments in [run_index.md](submission_evidence/use_case_4/analysis/run_index.md); [commands.sh](submission_evidence/use_case_4/analysis/commands.sh) reruns everything):

```bash
# shared parts
CASE="--use-case 4 --duration 80s --recover-at 25s"
VIEW="--event-use archive --event-use metrics --window-size 10s --window-advance 10s --time-basis event"
FINAL="--messaging-streaming STREAM --messaging-use events $VIEW \
  --outbox on --inbox on --dead-letter on --max-attempts 5 --allowed-lateness 40s"
CHAIN="--mitigation deadline --mitigation queue --mitigation retry --mitigation attempt-timeout \
  --deadline 45s --attempt-timeout 3s --queue-limit 60 --backoff exponential --jitter on"

# matrix without request protections
python final_project/distributed_ai_lab.py matrix $CASE $FINAL \
  --problems consumer-loss broker-outage poison-event
# same matrix with my protection chain
python final_project/distributed_ai_lab.py matrix $CASE $FINAL $CHAIN \
  --problems consumer-loss broker-outage poison-event
# extra: plain stream with no outbox/inbox/DLQ and default lateness, no protections
python final_project/distributed_ai_lab.py matrix $CASE \
  --messaging-streaming STREAM --messaging-use events $VIEW \
  --problems consumer-loss broker-outage poison-event
```

Resources in every assessed run: 2 AI workers × 2 slots, 4 application workers, queue limit 60, 3 partitions, 2 consumers per reader group, outbox pending limit 200, max 5 attempts. All are within the budget.

Folders: unprotected = `matrix-20261215-210722-b64af5`, protected = `matrix-20261215-210737-fa23d2`, naive = `matrix-20261215-210752-fb99cc`. "Arch" = unique valid IDs in the archive, "DLQ" = quarantined per reader.

| Schedule | Prediction | Without protections: outcome and evidence | With protections: outcome and evidence |
| --- | --- | --- | --- |
| No problem | All pass | PASS. 60/60, arch 60, metrics 60 ([00](submission_evidence/use_case_4/matrix-20261215-210722-b64af5/00-baseline/summary.json)) | PASS, same ([00](submission_evidence/use_case_4/matrix-20261215-210737-fa23d2/00-baseline/summary.json)) |
| A (CL) | Changelog restores state | PASS. Arch 60, metrics 60, 1 state restoration ([01](submission_evidence/use_case_4/matrix-20261215-210722-b64af5/01-consumer-loss/summary.json)) | PASS ([01](submission_evidence/use_case_4/matrix-20261215-210737-fa23d2/01-consumer-loss/summary.json)) |
| B (BO) | Outbox holds notices | PASS. 0 lost, outbox drained ([02](submission_evidence/use_case_4/matrix-20261215-210722-b64af5/02-broker-outage/summary.json)) | PASS ([02](submission_evidence/use_case_4/matrix-20261215-210737-fa23d2/02-broker-outage/summary.json)) |
| C (PE) | 9 quarantined, rest continue | PASS. Arch 51 + 9 DLQ, metrics 51 ([03](submission_evidence/use_case_4/matrix-20261215-210722-b64af5/03-poison-event/summary.json)) | PASS ([03](submission_evidence/use_case_4/matrix-20261215-210737-fa23d2/03-poison-event/summary.json)) |
| A→B | Both covered | PASS. Arch 60 ([04](submission_evidence/use_case_4/matrix-20261215-210722-b64af5/04-consumer-loss-then-broker-outage/summary.json)) | PASS ([04](submission_evidence/use_case_4/matrix-20261215-210737-fa23d2/04-consumer-loss-then-broker-outage/summary.json)) |
| B→A | Both covered | PASS. Arch 60 ([06](submission_evidence/use_case_4/matrix-20261215-210722-b64af5/06-broker-outage-then-consumer-loss/summary.json)) | PASS ([06](submission_evidence/use_case_4/matrix-20261215-210737-fa23d2/06-broker-outage-then-consumer-loss/summary.json)) |
| A→C | Fewer poison IDs (starts at 10 s) | PASS. 54 + 6 DLQ ([05](submission_evidence/use_case_4/matrix-20261215-210722-b64af5/05-consumer-loss-then-poison-event/summary.json)) | PASS ([05](submission_evidence/use_case_4/matrix-20261215-210737-fa23d2/05-consumer-loss-then-poison-event/summary.json)) |
| C→A | 9 poison, restore after | PASS. 51 + 9 ([08](submission_evidence/use_case_4/matrix-20261215-210722-b64af5/08-poison-event-then-consumer-loss/summary.json)) | PASS ([08](submission_evidence/use_case_4/matrix-20261215-210737-fa23d2/08-poison-event-then-consumer-loss/summary.json)) |
| B→C | Poison arrives through outbox | PASS. 54 + 6 ([07](submission_evidence/use_case_4/matrix-20261215-210722-b64af5/07-broker-outage-then-poison-event/summary.json)) | PASS ([07](submission_evidence/use_case_4/matrix-20261215-210737-fa23d2/07-broker-outage-then-poison-event/summary.json)) |
| C→B | Same | PASS. 51 + 9 ([09](submission_evidence/use_case_4/matrix-20261215-210722-b64af5/09-poison-event-then-broker-outage/summary.json)) | PASS ([09](submission_evidence/use_case_4/matrix-20261215-210737-fa23d2/09-poison-event-then-broker-outage/summary.json)) |
| A→B→C | Pass, 3 poison | PASS. 57 + 3 ([10](submission_evidence/use_case_4/matrix-20261215-210722-b64af5/10-consumer-loss-then-broker-outage-then-poison-event/summary.json)) | PASS ([10](submission_evidence/use_case_4/matrix-20261215-210737-fa23d2/10-consumer-loss-then-broker-outage-then-poison-event/summary.json)) |
| A→C→B | Pass | PASS. 54 + 6 ([11](submission_evidence/use_case_4/matrix-20261215-210722-b64af5/11-consumer-loss-then-poison-event-then-broker-outage/summary.json)) | PASS ([11](submission_evidence/use_case_4/matrix-20261215-210737-fa23d2/11-consumer-loss-then-poison-event-then-broker-outage/summary.json)) |
| B→A→C | Pass | PASS. 57 + 3 ([12](submission_evidence/use_case_4/matrix-20261215-210722-b64af5/12-broker-outage-then-consumer-loss-then-poison-event/summary.json)) | PASS ([12](submission_evidence/use_case_4/matrix-20261215-210737-fa23d2/12-broker-outage-then-consumer-loss-then-poison-event/summary.json)) |
| B→C→A | Pass | PASS. 54 + 6 ([13](submission_evidence/use_case_4/matrix-20261215-210722-b64af5/13-broker-outage-then-poison-event-then-consumer-loss/summary.json)) | PASS ([13](submission_evidence/use_case_4/matrix-20261215-210737-fa23d2/13-broker-outage-then-poison-event-then-consumer-loss/summary.json)) |
| C→A→B | Pass | PASS. 51 + 9 ([14](submission_evidence/use_case_4/matrix-20261215-210722-b64af5/14-poison-event-then-consumer-loss-then-broker-outage/summary.json)) | PASS ([14](submission_evidence/use_case_4/matrix-20261215-210737-fa23d2/14-poison-event-then-consumer-loss-then-broker-outage/summary.json)) |
| C→B→A | Pass | PASS. 51 + 9 ([15](submission_evidence/use_case_4/matrix-20261215-210722-b64af5/15-poison-event-then-broker-outage-then-consumer-loss/summary.json)) | PASS ([15](submission_evidence/use_case_4/matrix-20261215-210737-fa23d2/15-poison-event-then-broker-outage-then-consumer-loss/summary.json)) |

Every row also had 60/60 summaries completed (max 0.66 s) and 0 pending at 80 s.

**Why both matrices look the same.** My three problems all hit the *event* path (readers, broker, message format). In my design requests go straight to the workers and never touch the broker, so the request protections had nothing to protect against in these schedules. I checked every child of both matrices and the latency and completion numbers are identical. What actually made these schedules pass is the boundary settings: outbox, changelog, DLQ and lateness. Those are the same in both matrices.

**What happens without those boundary settings** (the naive matrix, plain stream, no protections):

| Schedule | Archive (of valid) | Metrics | What went wrong |
| --- | --- | --- | --- |
| A | 60 | 53/60 | Metrics dropped 7 updates as "late" when readers caught up after the crash (default allowed lateness 5 s). |
| B | 14 | 14/60 | 46 notices refused during the outage and never resent (no outbox). |
| C | 20 | 20/57 | No DLQ, so poison blocked all 3 partitions for both readers. Backlog stuck. |
| B→C, B→A, etc. | 14 | 14/60 | The outage loss dominates. |
| A→C / C→A | 33 / 20 | — | Blocked partitions plus lateness. |
| Triples | 14–33 | — | All fail. |

Full rows: [naive matrix in check_results.md](submission_evidence/use_case_4/analysis/check_results.md). 15 of 16 schedules fail and only the healthy baseline passes. My predictions for A, B and C were right, except that in A the archive survived even in the naive setup. That's because the lab's default `--state-recovery` is already `changelog`. I hadn't realized that until I saw it, so I ran `--state-recovery none` separately (section 7).

## 6. Protection order

My chain, outermost first:

```
--mitigation deadline --mitigation queue --mitigation retry --mitigation attempt-timeout
--deadline 45s --attempt-timeout 3s --queue-limit 60 --max-attempts 5 --backoff exponential --jitter on
```

- **deadline (45 s)** wraps everything. The clock starts at the original submission, so time spent waiting in the queue and between retries counts against it. I set it at 45 s to leave margin under the 60 s requirement. A short deadline would turn slow documents into failures, which is worse for the librarian than waiting.
- **queue (4 active, 60 waiting)** holds a request while all slots are busy, instead of refusing it.
- **retry (5 attempts, exponential backoff + jitter, transient errors only)** sits inside the queue, so a request keeps its queue slot while it backs off.
- **attempt-timeout (3 s)** limits each single attempt. A normal attempt takes about 0.55 s, so 3 s only fires if something is really stuck.

Changed order: `deadline → retry → queue → attempt-timeout` (retry moved outside the queue), everything else the same.

| Schedule | Order 1 (final) | Order 2 | Evidence |
| --- | --- | --- | --- |
| A→B pair | PASS, same numbers | PASS, same numbers | [O1 matrix 04](submission_evidence/use_case_4/matrix-20261215-210737-fa23d2/04-consumer-loss-then-broker-outage/summary.json) / [O2](submission_evidence/use_case_4/run-20261215-210758-7e5da5/summary.json) |
| A→B→C triple | PASS, 57 + 3 | PASS, 57 + 3 | [O1 matrix 10](submission_evidence/use_case_4/matrix-20261215-210737-fa23d2/10-consumer-loss-then-broker-outage-then-poison-event/summary.json) / [O2](submission_evidence/use_case_4/run-20261215-210759-9e1955/summary.json) |
| C→B→A triple | PASS, 51 + 9 | PASS, 51 + 9 | [O1 matrix 15](submission_evidence/use_case_4/matrix-20261215-210737-fa23d2/15-poison-event-then-broker-outage-then-consumer-loss/summary.json) / [O2](submission_evidence/use_case_4/run-20261215-210800-e905b3/summary.json) |
| Surge (extra) | 150/150, 53 retries, 203 attempts, peak waiting 37, p50 3.2 s, p95 5.8 s, max 6.2 s | 150/150, 49 retries, 199 attempts, peak waiting 28, p50 2.2 s, p95 4.9 s, max 8.9 s | [O1](submission_evidence/use_case_4/run-20261215-210801-222fd8/summary.json) / [O2](submission_evidence/use_case_4/run-20261215-210803-d57536/summary.json) |

On the required pair and triples, order made no difference for the same reason as section 5: those faults never reach the request chain. To see order actually matter, I ran both orders under surge, where the request chain is under pressure:

- **Order 1** (retry inside the queue): when a job is sent to a full worker and has to back off, it keeps its queue slot during the wait. Other requests can't use that slot, so more of them pile up (peak 37 waiting) and the typical wait is longer (p50 3.2 s).
- **Order 2** (retry outside the queue): the job gives up its slot between attempts and re-enters the queue. Fewer requests wait (peak 28) and p50/p95 are lower. The downside is that a request can lose its place and re-queue behind newer ones, which is why its *slowest* request was worse (8.9 s vs 6.2 s).
- **Which timeout fires first?** In both orders the 3 s attempt-timeout is the only one that can realistically fire, since a single attempt takes about 0.55 s. The 45 s deadline never came close. If I had put attempt-timeout *outside* retry, it would limit the whole retry sequence to 3 s, and then backoff could eat it.

Both orders meet everything. I kept order 1 because it's the one I committed to before testing, and for this workload the difference is a couple of seconds. If surges were common, I'd switch to order 2 for the better typical wait.

## 7. Recovery and streaming investigation

All of these use my final config except for the one setting being tested. Readings: messaging and streaming outline (delivery vs processing, message replay, time windows, DLQ, transactional outbox, producer acks) and the resilience study guide (retries and idempotency, too much work, thundering herds).

**State recovery after reader loss** (consumer-loss at 5 s, readers back at 25 s):

| Setting | Archive | Metrics | Reader backlog | Evidence |
| --- | --- | --- | --- | --- |
| local + changelog (final) | 60 | 60 | 0 | [matrix 01](submission_evidence/use_case_4/matrix-20261215-210737-fa23d2/01-consumer-loss/summary.json) (`state_restorations: 1`) |
| local + **none** | **47** | **47** | **0** | [state_none](submission_evidence/use_case_4/run-20261215-210811-f23d55/summary.json) |
| external state, no changelog | 60 | 60 | 0 | [external](submission_evidence/use_case_4/run-20261215-210812-7c976b/summary.json) |

This was the most important result for my case. With `none`, the cursors for both readers are at the end of every partition and the backlog is 0. By the "is the reader caught up?" test it looks finished. But the 13 summaries archived before the crash were wiped with the local view, and since the cursor already moved past them, nothing re-reads them. **A zero backlog with missing archive records is failed recovery**, which is exactly what the case warns about. The cursor is only a position; it isn't the data. The changelog fixes this by replaying saved state changes back into the view without calling the readers again, so there are no duplicate effects. Keeping state external works too. The cost is that changelog writes every state change twice, and external state means a network call per update in a real system.

**Late data / windows** (consumer-loss, which makes events arrive in a burst after 25 s):

- Allowed lateness 5 s: metrics 52/60, 8 updates dropped ([lateness5](submission_evidence/use_case_4/run-20261215-210812-88523e/summary.json)).
- `--late-policy drop`: 36/60, 24 dropped ([drop](submission_evidence/use_case_4/run-20261215-210813-51b66a/summary.json)).
- Revise with 40 s lateness (final): 60/60, with 24 window revisions.

When readers come back, one partition can push the watermark (the highest event time seen) past the end of a window while another partition still has events for that window. Those then look late. Since the case needs every completion counted, I allow revisions for 40 s. The cost is that window totals can change after they're first reported, so a dashboard reading them early would see a number go up. I also tried `late-events` from my menu ([late_events](submission_evidence/use_case_4/run-20261215-210817-7e0209/summary.json)): 15 messages arrived 8 s late and all 60 were still counted, with 13 revisions.

**Broker outage, outbox and producer acks:**

- No outbox: 46 notices refused and never sent, so archive and metrics are 14/60 ([no_outbox](submission_evidence/use_case_4/run-20261215-210814-c3a9b5/summary.json)).
- Outbox but `--producer-acks 0`: **also 14/60**, with `unconfirmed_losses: 46` ([acks0](submission_evidence/use_case_4/run-20261215-210813-ff21ed/summary.json)). The outbox marked them as sent because with acks 0 the sender assumes success, but the broker never stored them. So the outbox is only as good as the acknowledgment it waits for.
- Outbox + acks `all` (final): 0 lost, outbox peaked at 46 and drained after recovery.

**Dead letter queue:**

- No DLQ: after 5 failed tries the reader blocks that partition, ending with 6 blocked partitions (3 per reader), backlog 80, and only 20 archived ([no_dlq](submission_evidence/use_case_4/run-20261215-210814-0bb481/summary.json)). One bad message stopped good ones behind it.
- With DLQ, each bad event is stored with reader, ID, reason and attempt count (5) for someone to review, and the cursor moves on. The study guide's point that malformed input shouldn't be retried like a temporary outage shows up here: retrying a schema error 5 times doesn't fix it. It just delays it.

**Duplicates and the inbox** (`duplicate-events` is in my menu but I didn't put it in the matrix):

- Inbox off: 46 events delivered twice, archive got 46 repeat records and metrics counted **106** instead of 60 ([dup_off](submission_evidence/use_case_4/run-20261215-210816-d269e7/summary.json)).
- Inbox on: 92 duplicate deliveries suppressed, archive 60 with no repeats, metrics 60 ([dup_on](submission_evidence/use_case_4/run-20261215-210815-4acf82/summary.json)).

This is delivery vs processing again: the broker delivered twice, but the inbox records "this reader already processed this event ID" in the same transaction as the effect and cursor, so it's processed once. The inbox didn't change any of my matrix results (no duplicates there), but I kept it because "counted once" is a hard requirement and it's cheap.

**Retention and replay.** Retention is 120 s, longer than the 80 s run, so no records were removed (`records_removed: 0` in every run) and the stream stayed a complete source to rebuild from. I didn't turn on compaction. It keeps only the latest record per key, and with `event_key conversation` that would throw away most completions, which breaks an archive that needs all of them.

**What a real system would need that the lab simplifies.** This is a prediction, not something I measured. A real broker (like Kafka) would need partition leaders and in-sync replicas for acks=all to mean something, and the outbox would be a database table read by a relay or by change data capture. The changelog would be a compacted topic. Here it's all one SQLite file, so "reader crash" doesn't test disk durability at all.

## 8. Recommendation and limitations

**Final command:**

```bash
python final_project/distributed_ai_lab.py run --use-case 4 --duration 80s --recover-at 25s \
  --messaging-streaming STREAM --messaging-use events \
  --event-use archive --event-use metrics \
  --window-size 10s --window-advance 10s --time-basis event \
  --outbox on --inbox on --dead-letter on --max-attempts 5 --allowed-lateness 40s \
  --mitigation deadline --mitigation queue --mitigation retry --mitigation attempt-timeout \
  --deadline 45s --attempt-timeout 3s --queue-limit 60 --backoff exponential --jitter on
```

(Storage settings are the case 4 defaults: HASH_MOD, CLIENT_AWARE, owner routing, LOG_WITH_SNAPSHOT, ACK_QUORUM, APP_RECONCILE, AT_LEAST_ONCE + SNAPSHOT resume, NO_SESSION, BULLY, SINGLE_KEY_ONLY. Late policy revise, state recovery changelog, producer acks all, retention 120 s, 3 partitions, 2 consumers.)

**Requirement status:** every fixed requirement is **met** on all 16 schedules in both matrices. Normal-service timing, failure-service timing, no pending work, archive and metrics completeness, DLQ handling with disjoint per-reader sets, and invalid events not counted are all shown in [check_results.md](submission_evidence/use_case_4/analysis/check_results.md) and [reader_accounting.md](submission_evidence/use_case_4/analysis/reader_accounting.md). Nothing is marked not met for the assessed config.

**Tradeoffs I'm accepting:**

- Every completion is stored in the stream and in the outbox.
- Bad messages take 5 delivery attempts before quarantine, which is wasted work on something that will never succeed.
- Metric windows can be revised for 40 s, so an early reading of the count can be wrong.
- The request protections cost waiting time under load (p95 5.8 s in surge vs 0.65 s normally), but that's better than refusing 44 documents.

**Limitations and things I'd still worry about:**

- My request protections weren't really tested by my three assessed problems. They only mattered in the surge exploration. If AI workers were slow or unavailable (not in my case menu), I haven't shown the deadline and retry settings are right.
- The lab's fixed turn order makes "overloaded" happen when one worker is full even if another is free. Some of my retries were just moving work to the other worker. A real load balancer would do that without a retry (REAL_AI_SERVICES.md, point 1).
- Summaries in the lab take the same time no matter how long the document is. Real long documents take much longer, so a 45 s deadline might actually be too short for a big PDF. That's a prediction.
- The DLQ just stores the bad event. Nobody "reviews" it in the lab, and the librarian still has 3–9 documents whose summaries exist but aren't archived. A real service would need an alert and a way to fix and replay those.
- Storage write failures (18 during storage-loss) don't affect anything the librarian sees in the lab. In a real service, if the summary only lived in that storage, that would be data loss.

**When I'd choose differently.** If the librarian submitted thousands of documents in one go, I'd put the requests on a durable job queue too (`--messaging-use both`, or a separate QUEUE for work). Requests would wait (I saw p95 11.5 s even with no faults), but a crashed request handler wouldn't lose submitted jobs, and workers could pull work at their own pace. Real document-summary services usually work that way. For 60 documents where the requirement is "finish in 60 s", direct requests were faster and simpler, and the stream was only needed for the completion notices.

## 9. Individual contribution and sources

I chose use case 4 for team3:

- I ran every experiment listed in [run_index.md](submission_evidence/use_case_4/analysis/run_index.md) from a clean checkout at commit `288d483`: 1 baseline, 3 matrices (48 runs), 3 changed-order runs, surge runs, transport comparisons, recovery investigations, and storage comparisons. That's 84 run folders in total.
- I wrote the small script [check4.py](submission_evidence/use_case_4/analysis/check4.py). It reads each run's `summary.json`, `requests.jsonl`, `observations.jsonl`, `events.jsonl` and the `dead_letters` table in `state.sqlite3`, and checks each case 4 requirement (fresh within 60 s, pending, archive unique IDs and repeats, metrics total vs valid IDs, DLQ per reader, union coverage). It's a reading tool only. It doesn't change any lab files, and the run folders are exactly what the lab saved.
- I read the messaging plugin code (`week06/messaging_streaming.py`) to understand why the cursor survives a crash but the view doesn't, and why acks=0 defeats the outbox.

Sources:

- Course case description `final_project/use_cases/use_case_4.md`, project README, LAB_REFERENCE.md, TERMINOLOGY.md, REAL_AI_SERVICES.md
- Messaging and streaming outline (temporal decoupling, transactional outbox, delivery vs processing, message replay, time windows and out-of-sequence events, dead letter queue, producer acknowledgments)
- Resilience study guide (timeouts and propagation, retries and idempotency, five ways to handle too much work, thundering herds)
- All evidence: `final_project/submission_evidence/use_case_4/`
