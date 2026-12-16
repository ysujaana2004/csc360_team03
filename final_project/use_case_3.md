# Individual report: use case 3 — AI wildlife labeling

**Report due: December 16, 2026, at 6:30 p.m.** Submit it on the main branch of your group's repository.

- Student name: Sushanta Sapkota
- Group: Group 3
- Repository checkout commit: `288d483034b9897e85aae54a9855254b2939a715`
- Final exam choice: 100-question multiple-choice quiz

Presentations will be recorded for later evaluation.

Every time in this report is in simulated seconds from the lab. They are not real measurements. The lab also just gives fixed labels, it doesn't actually look at any photos.

## 1. My use case and its required outcomes

My case is about two departments labeling the same 4 wildlife photos. Alpha adds `bird` and goes through storage computer n0. Beta adds `wetland` and goes through n2. Both labels are supposed to stay on every photo. The problem is that one write can just replace the other, and then one department's work is gone.

A request handler takes each request and runs my protections. There are 2 AI workers that return the label, and each one can do 2 jobs at a time. There are 3 storage computers (n0, n1, n2) and each keeps its own copy of the photo records. Last, an archive reader saves one record for every finished job. The workload is 60 requests coming in at 3 per second.

My case description and exact requirements are in `final_project/use_cases/use_case_3.md` in the supplied course repository. When I say a request is "good" in this report, I mean it completed, it was acknowledged, and it took 15 s or less.

| Required outcome | Schedule or probe | Verdict | Evidence and explanation |
| --- | --- | --- | --- |
| Normal: all 60 get a fresh, acknowledged result within 15 s | Baseline | **Met** | [Baseline](submission_evidence/use_case_3/matrix-20261216-202229-2eca5c/00-baseline/): 60/60, slowest 0.419 s |
| Failure: at least 95% (57 of 60) good within 15 s | All 15 fault schedules | **Met** | [Protected matrix](submission_evidence/use_case_3/matrix-20261216-202229-2eca5c/): 60/60 in each, slowest 12.049 s |
| Failure: the rest fail explicitly within 15 s, nothing pending | All 15 fault schedules | **Met** | No failed or pending requests |
| Data: n0, n1, n2 all hold both labels for all 4 photos at 60 s | Baseline + 15 schedules | **Met** | 12 of 12 copies (`shared_labels` in each `summary.json`) |
| Data: each completion event is in the archive once | Baseline + 15 schedules | **Met** | 60 records for 60 event IDs in each |
| Data: repeated delivery makes no extra labels | Schedules with duplicates | **Met** | Every copy is exactly `bird,wetland` |
| Essential check: conflicts and replication in a network partition | Single `network-split` | **Met** | [Run](submission_evidence/use_case_3/matrix-20261216-202229-2eca5c/01-network-split/): 60/60 acknowledged, 12/12 copies |
| Essential check: duplicate delivery | Single `duplicate-events` | **Met** | [Run](submission_evidence/use_case_3/matrix-20261216-202229-2eca5c/02-duplicate-events/): 105 notices, 45 repeats dropped, 60 records |
| Recovery: a split must not lose an accepted label | Extra probe, split at 1 s | **Met** | [Run](submission_evidence/use_case_3/run-20261216-202301-8b814b/): the sides differed during the split, 12/12 copies at 60 s |

All of these verdicts are for my final settings. The starting settings did not pass, and I show that in sections 2, 3 and 5.

## 2. Storage and coordination decisions

For this part I kept my final settings and changed one setting at a time while the network was split (n2 is cut off from 5 s to 25 s). In the table, "Ack" means how many of the 60 writes were acknowledged.

| Topic | My choice | Alternative or relevance | Tradeoff and evidence |
| --- | --- | --- | --- |
| Partitioning | `HASH_MOD` | `KEY_RANGE` | [Same result](submission_evidence/use_case_3/run-20261216-202244-bc9fa4/), since every computer copies all 4 records |
| Request routing | `FORWARD` | `CLIENT_AWARE` | [Both passed](submission_evidence/use_case_3/run-20261216-202243-1e777a/). `FORWARD` keeps the departments on different computers |
| Leader replication | `MULTI_LEADER` | `SINGLE_LEADER`, `OWNER`, `LEADERLESS` | Ack: `SINGLE_LEADER` [39](submission_evidence/use_case_3/run-20261216-202241-b185de/), `OWNER` [38](submission_evidence/use_case_3/run-20261216-202242-f4dc58/), `LEADERLESS` [60](submission_evidence/use_case_3/run-20261216-202241-03c8c7/), mine 60. Copies can differ until they merge |
| Replication | `STATE` | `LOG` | [Same result](submission_evidence/use_case_3/run-20261216-202243-f93141/). Sending the whole value is cheap because records are tiny |
| Write completion | `ACK_ONE` | `ACK_ALL`, `ACK_QUORUM` | Ack: `ACK_ALL` [15](submission_evidence/use_case_3/run-20261216-202239-6500e8/), `ACK_QUORUM` [39](submission_evidence/use_case_3/run-20261216-202240-247fb2/), mine 60. Less durable |
| Conflict resolution | `OP_CRDT` | `APP_RECONCILE`, `STATE_CRDT` | Copies with both labels: `APP_RECONCILE` [0/12](submission_evidence/use_case_3/run-20261216-202238-2cb948/), `STATE_CRDT` [12/12](submission_evidence/use_case_3/run-20261216-202239-5583ee/), mine 12/12 |
| Processing guarantees and resume | `AT_LEAST_ONCE`, `LOG` | `EXACTLY_ONCE` | Adding the same label twice is harmless. Not tested |
| Session models | `NO_SESSION` | `READ_OWN_WRITES` | Seeing the other department's label too is correct here. Not tested |
| Leader election | `RAFT_STYLE` | `BULLY` | Not central, since every computer accepts writes. Not tested |
| Atomic commit | `SINGLE_KEY_ONLY` | `TWO_PC`, `SAGA` | Not used, since each request changes one record |

Conflict resolution is the one that matters most. `APP_RECONCILE` only keeps the latest write. So `wetland` was gone on all 12 copies, and that happened even with [no fault](submission_evidence/use_case_3/run-20261216-202221-3e2479/). Nothing has to break for a label to get lost. `OP_CRDT` treats the labels as a set and merges them, so both stay. It's not perfect though. The cost is that it can't remove a wrong label.

Write completion and leader replication come down to availability versus consistency. During the split n2 is by itself. So any setting that needs a second computer to agree is going to leave some writes unacknowledged. I get why someone would pick those settings, they are safer. But in this case labels only get added, so it's fine to accept them on one side and merge later. What I give up is that during a split Beta gets told "saved" when only n2 actually has the label.

The next table compares what each department was told with what was actually stored. In every run in it the caller saw `completed`. The only place the difference shows up is `write_acknowledged`. So if I only counted `completed`, I would have missed the problem completely.

| Setting during the split | Alpha told "saved" | Beta told "saved" | Copies with both labels at 60 s | Archive records |
| --- | --- | --- | --- | --- |
| `ACK_ONE` + `MULTI_LEADER` (mine) | 32/32 | 28/28 | 12/12 | 60 |
| [`ACK_ALL`](submission_evidence/use_case_3/run-20261216-202239-6500e8/) | 8/32 | 7/28 | 12/12 | 60 |
| [`ACK_QUORUM`](submission_evidence/use_case_3/run-20261216-202240-247fb2/) | 32/32 | 7/28 | 12/12 | 60 |
| [`SINGLE_LEADER`](submission_evidence/use_case_3/run-20261216-202241-b185de/) | 32/32 | 7/28 | 12/12 | 60 |
| [`OWNER`](submission_evidence/use_case_3/run-20261216-202242-f4dc58/) | 26/32 | 12/28 | 12/12 | 60 |

With the stricter settings the labels were still stored and merged, and the archive still has every job. The department just got told it wasn't saved. That's the cost of waiting for agreement. Beta is on the cut-off side, so it loses most of its confirmations. `OWNER` hurts both sides, because n1 owns three of the photos and n2 owns one. My choice has the opposite cost. Every write gets confirmed, but for 20 s a confirmed `wetland` only exists on n2. If n2 failed before the split ended, that label would be lost. That last part is my prediction, I did not test it.

## 3. Messaging and streaming

The messages here are completion notices, one for each finished job. The archive is the only thing reading them. I went with a QUEUE and turned the inbox on. Every run in the table below has duplicate delivery.

| Configuration | Purpose and activities | Result and evidence | Benefit / cost |
| --- | --- | --- | --- |
| QUEUE, inbox on (mine) | Notices to the archive | [60 records](submission_evidence/use_case_3/matrix-20261216-202229-2eca5c/02-duplicate-events/) | Caller does not wait for the archive |
| QUEUE, inbox off | Same | [105 records](submission_evidence/use_case_3/run-20261216-202245-87c523/), **fails** | The inbox is what stops repeats |
| STREAM, inbox off / on | Same, notices retained | [105](submission_evidence/use_case_3/run-20261216-202246-76e2b9/), **fails** / [60](submission_evidence/use_case_3/run-20261216-202246-26f10d/) | Allows replay and more readers, uses more storage |
| DIRECT | Archive called directly | [60 records](submission_evidence/use_case_3/run-20261216-202244-657fdd/) | The fault only affects the broker. Caller waits for the archive |

I only have one reader, so I don't need a stream that keeps the notices around. That's why this is the smaller stream comparison.

### Getting requests to the AI worker

| Request path | No fault | slow-documents |
| --- | --- | --- |
| Direct (mine) | [60/60](submission_evidence/use_case_3/run-20261216-202248-c83502/), slowest 0.439 s | [60/60](submission_evidence/use_case_3/run-20261216-202249-8071d9/), slowest 11.97 s |
| Queue | [60/60](submission_evidence/use_case_3/run-20261216-202248-7ee762/), slowest 0.832 s | [50/60](submission_evidence/use_case_3/run-20261216-202249-4cb7e3/), 10 timed out |

The queue did worse, and the reason is pretty simple. It has 2 consumers and each one holds a single request, so only 2 jobs ran at a time when the workers could have done 4. The 10 requests that timed out waited past the deadline and got thrown away. I also tried it with the [broker down](submission_evidence/use_case_3/run-20261216-202303-8f2bef/). 45 requests couldn't be handed off at all and failed right away. I did not test a request arriving twice. So I recommend direct.

I also ran a surge, where 150 requests were offered instead of 60. [Without protections](submission_evidence/use_case_3/run-20261216-202250-2fd9b8/) 118 completed and 32 were refused. [With protections](submission_evidence/use_case_3/run-20261216-202251-d646d2/) all 150 got to a worker and completed, and the slowest took 0.539 s. The difference is basically that a request could wait a moment for a free slot instead of getting refused. At most 2 requests were waiting at once and there were 0 retries. So retries did not pile on and make the rush worse, which is the thundering herd problem.

## 4. My three problems and predictions

| Problem | What happens and why it matters | CLI name | My prediction |
| --- | --- | --- | --- |
| A: Network partition (replication and conflict resolution) | n2 cannot talk to n0 and n1, so each side misses the other's labels. This is the main risk for two departments writing on different computers | `network-split` | A label is lost with the starting setting. A set merge keeps both |
| B: Delivery guarantees / idempotent operations | The same notice is published twice, so a job could be archived twice and the history would be wrong | `duplicate-events` | Extra records without an inbox, one per event with it |
| C: Timeouts / progressive collapse | Document jobs take 3.4 s instead of 0.4 s and hold the worker slots, so both departments wait or get refused | `slow-documents` | Many refused without a waiting queue |

All three are from the case 3 list. A and B are also the two essential checks for this case, so both are covered by the single-problem runs in my matrix.

## 5. Experiments and evidence

The full command for every run is saved in its `config.json`. Both matrices use the same capacity: 2 AI workers x 2 jobs, 4 application workers, and a waiting queue limit of 20. That is all inside the project budget.

```bash
# Without request protections
python final_project/distributed_ai_lab.py matrix --use-case 3 --duration 60s --recover-at 25s \
  --event-use archive \
  --conflicts OP_CRDT --leader-replication MULTI_LEADER --write-completion ACK_ONE \
  --messaging-streaming QUEUE --messaging-use events --inbox on \
  --problems network-split duplicate-events slow-documents

# With protections: the same command with these added
  --mitigation deadline --mitigation queue --mitigation retry --mitigation attempt-timeout \
  --deadline 15s --attempt-timeout 5s --max-attempts 5
```

A→B means A starts first and is still going when B starts. The problems start at 5 s, 10 s and 15 s, and all of them end at 25 s. Each cell shows the good requests out of 60 (57 are needed when there is a fault) and the slowest time. In all 32 runs both labels were on 12 of 12 copies, and there was one archive record for each completed request.

| Schedule | Prediction | Without protections: outcome and evidence | With protections: outcome and evidence |
| --- | --- | --- | --- |
| No problem | All 60 on time | Met: 60/60, max 0.419 s ([files](submission_evidence/use_case_3/matrix-20261216-202222-e21e7a/00-baseline/)) | Met: 60/60, max 0.419 s ([files](submission_evidence/use_case_3/matrix-20261216-202229-2eca5c/00-baseline/)) |
| A | No change in timing | Met: 60/60, max 0.419 s ([files](submission_evidence/use_case_3/matrix-20261216-202222-e21e7a/01-network-split/)) | Met: 60/60, max 0.419 s ([files](submission_evidence/use_case_3/matrix-20261216-202229-2eca5c/01-network-split/)) |
| B | No change in timing | Met: 60/60, max 0.419 s ([files](submission_evidence/use_case_3/matrix-20261216-202222-e21e7a/02-duplicate-events/)) | Met: 60/60, max 0.419 s ([files](submission_evidence/use_case_3/matrix-20261216-202229-2eca5c/02-duplicate-events/)) |
| C | Many refused | **Not met**: 41/60, max 3.413 s ([files](submission_evidence/use_case_3/matrix-20261216-202222-e21e7a/03-slow-documents/)) | Met: 60/60, max 12.049 s ([files](submission_evidence/use_case_3/matrix-20261216-202229-2eca5c/03-slow-documents/)) |
| A→B | No change in timing | Met: 60/60, max 0.419 s ([files](submission_evidence/use_case_3/matrix-20261216-202222-e21e7a/04-network-split-then-duplicate-events/)) | Met: 60/60, max 0.419 s ([files](submission_evidence/use_case_3/matrix-20261216-202229-2eca5c/04-network-split-then-duplicate-events/)) |
| A→C | Fewer refused (C starts at 10 s) | **Not met**: 45/60, max 3.419 s ([files](submission_evidence/use_case_3/matrix-20261216-202222-e21e7a/05-network-split-then-slow-documents/)) | Met: 60/60, max 9.616 s ([files](submission_evidence/use_case_3/matrix-20261216-202229-2eca5c/05-network-split-then-slow-documents/)) |
| B→A | No change in timing | Met: 60/60, max 0.419 s ([files](submission_evidence/use_case_3/matrix-20261216-202222-e21e7a/06-duplicate-events-then-network-split/)) | Met: 60/60, max 0.419 s ([files](submission_evidence/use_case_3/matrix-20261216-202229-2eca5c/06-duplicate-events-then-network-split/)) |
| B→C | Fewer refused (C starts at 10 s) | **Not met**: 45/60, max 3.419 s ([files](submission_evidence/use_case_3/matrix-20261216-202222-e21e7a/07-duplicate-events-then-slow-documents/)) | Met: 60/60, max 9.616 s ([files](submission_evidence/use_case_3/matrix-20261216-202229-2eca5c/07-duplicate-events-then-slow-documents/)) |
| C→A | Many refused | **Not met**: 41/60, max 3.413 s ([files](submission_evidence/use_case_3/matrix-20261216-202222-e21e7a/08-slow-documents-then-network-split/)) | Met: 60/60, max 12.049 s ([files](submission_evidence/use_case_3/matrix-20261216-202229-2eca5c/08-slow-documents-then-network-split/)) |
| C→B | Many refused | **Not met**: 41/60, max 3.413 s ([files](submission_evidence/use_case_3/matrix-20261216-202222-e21e7a/09-slow-documents-then-duplicate-events/)) | Met: 60/60, max 12.049 s ([files](submission_evidence/use_case_3/matrix-20261216-202229-2eca5c/09-slow-documents-then-duplicate-events/)) |
| A→B→C | Fewest refused (C starts at 15 s) | **Not met**: 53/60, max 3.419 s ([files](submission_evidence/use_case_3/matrix-20261216-202222-e21e7a/10-network-split-then-duplicate-events-then-slow-documents/)) | Met: 60/60, max 6.258 s ([files](submission_evidence/use_case_3/matrix-20261216-202229-2eca5c/10-network-split-then-duplicate-events-then-slow-documents/)) |
| A→C→B | Fewer refused (C starts at 10 s) | **Not met**: 45/60, max 3.419 s ([files](submission_evidence/use_case_3/matrix-20261216-202222-e21e7a/11-network-split-then-slow-documents-then-duplicate-events/)) | Met: 60/60, max 9.616 s ([files](submission_evidence/use_case_3/matrix-20261216-202229-2eca5c/11-network-split-then-slow-documents-then-duplicate-events/)) |
| B→A→C | Fewest refused (C starts at 15 s) | **Not met**: 53/60, max 3.419 s ([files](submission_evidence/use_case_3/matrix-20261216-202222-e21e7a/12-duplicate-events-then-network-split-then-slow-documents/)) | Met: 60/60, max 6.258 s ([files](submission_evidence/use_case_3/matrix-20261216-202229-2eca5c/12-duplicate-events-then-network-split-then-slow-documents/)) |
| B→C→A | Fewer refused (C starts at 10 s) | **Not met**: 45/60, max 3.419 s ([files](submission_evidence/use_case_3/matrix-20261216-202222-e21e7a/13-duplicate-events-then-slow-documents-then-network-split/)) | Met: 60/60, max 9.616 s ([files](submission_evidence/use_case_3/matrix-20261216-202229-2eca5c/13-duplicate-events-then-slow-documents-then-network-split/)) |
| C→A→B | Many refused | **Not met**: 41/60, max 3.413 s ([files](submission_evidence/use_case_3/matrix-20261216-202222-e21e7a/14-slow-documents-then-network-split-then-duplicate-events/)) | Met: 60/60, max 12.049 s ([files](submission_evidence/use_case_3/matrix-20261216-202229-2eca5c/14-slow-documents-then-network-split-then-duplicate-events/)) |
| C→B→A | Many refused | **Not met**: 41/60, max 3.413 s ([files](submission_evidence/use_case_3/matrix-20261216-202222-e21e7a/15-slow-documents-then-duplicate-events-then-network-split/)) | Met: 60/60, max 12.049 s ([files](submission_evidence/use_case_3/matrix-20261216-202229-2eca5c/15-slow-documents-then-duplicate-events-then-network-split/)) |

A and B did not slow anything down. The storage settings and the inbox take care of them in both matrices. C is the real problem. All 11 schedules with C failed without protections, because the AI workers were full and requests just got refused. The later C started, the fewer got refused.

With protections the requests wait instead of getting refused. It works, but the slowest one took 12.049 s, and that's close to the limit.

My predictions held up in the unprotected matrix. A and B did not change the timing, and the later C started the fewer requests were refused (19, then 15, then 7).

## 6. Protection order

```text
deadline (15 s) → queue → retry (5 attempts) → attempt-timeout (5 s) → AI worker
```

Each protection wraps the ones after it. The deadline covers everything, including the waiting and the retries. The queue holds a request until a slot opens up. I put retry inside the queue on purpose, so a request keeps its slot while it tries the other AI worker. The attempt timeout is longer than a slow job (3.4 s), so it never ran out. Retries use exponential backoff, which is the default. Jitter is off and I did not test it.

For the changed order I moved retry outside the queue (`deadline → retry → queue → attempt-timeout`).

| Schedule | My order | Changed order |
| --- | --- | --- |
| C alone | [60/60](submission_evidence/use_case_3/matrix-20261216-202229-2eca5c/03-slow-documents/) | [57/60](submission_evidence/use_case_3/run-20261216-202252-e31f6d/) |
| Pair C→A | [60/60](submission_evidence/use_case_3/matrix-20261216-202229-2eca5c/08-slow-documents-then-network-split/) | [57/60](submission_evidence/use_case_3/run-20261216-202253-9c9f08/) |
| Triple C→A→B | [60/60](submission_evidence/use_case_3/matrix-20261216-202229-2eca5c/14-slow-documents-then-network-split-then-duplicate-events/) | [57/60](submission_evidence/use_case_3/run-20261216-202254-569de4/) |
| Triple B→C→A | [60/60](submission_evidence/use_case_3/matrix-20261216-202229-2eca5c/13-duplicate-events-then-slow-documents-then-network-split/) | [58/60](submission_evidence/use_case_3/run-20261216-202254-d8140e/) |

With retry outside, a refused request gives up its slot and goes to the back of the line every single time it tries (28 retries instead of 23 on C alone). After that some requests hit the 15 s deadline, and others ran out of attempts first.

| C alone | My order | Changed order |
| --- | --- | --- |
| Good | 60/60 | 57/60 (2 timed out, 1 overloaded) |
| Retries | 23 | 28 |
| Most requests waiting at once | 18 | 18 |
| AI worker slots busy at peak | 4 of 4 | 4 of 4 |

Which timeout runs out first? In my order the 5 s attempt timeout never fires, because a slow job only takes 3.4 s. All 23 retries happened because an AI worker was full (`runner_rejections: 23`). None of them came from a timeout. So the 15 s deadline is really the only limit that matters, and nobody reached it. In the changed order both limits can run out. Two requests used up the whole 15 s deadline, and one used all 5 attempts first. My order does have a cost though. A request that is retrying holds a queue slot that another request could be using.

I did four more runs on C alone:

- [Queue without retry](submission_evidence/use_case_3/run-20261216-202255-9befd8/): 44/60. The lab sends requests to the 2 AI workers in turn. So the one it picks can be full while the other one has room. Retry is what gets the request to the other one.
- [2 s attempt timeout](submission_evidence/use_case_3/run-20261216-202256-1a23e0/): 35/60. 2 s is shorter than a 3.4 s job, so good jobs got cut off and retried (72 retries). The cut-off jobs kept running anyway and held their slots (`late_ai_worker_completions: 21`), so the retries got rejected too.
- [8 application workers](submission_evidence/use_case_3/run-20261216-202256-2ca3f7/): 42/60. This lets 8 requests through to AI workers that can only run 4, so they got rejected 115 times and used up their attempts. Adding workers in front only helps if there is capacity behind them.
- [4 AI workers and 8 application workers](submission_evidence/use_case_3/run-20261216-202303-ff132b/): 60/60, slowest 5.225 s. Raising both together works. The downside is that it doubles the AI worker cost.

## 7. Recovery and streaming investigation

The matrix doesn't really test the merge after a split, because both labels are already copied everywhere before the split even starts. That's why I also ran a [split at 1 s](submission_evidence/use_case_3/run-20261216-202301-8b814b/). During that one, n0 and n1 only had `bird` while n2 had `wetland` for photo 1. After the repair at 25 s all 12 copies had both. With `APP_RECONCILE` only [`bird` was left](submission_evidence/use_case_3/run-20261216-202301-3bbc7b/).

Delivery and processing are different things. The broker delivers at least once, so getting repeats is normal. The inbox remembers the event IDs and skips the ones it already saw. That makes the reader idempotent.

I also tried a broker outage. All 60 callers got an answer, but [45 archive records were lost](submission_evidence/use_case_3/run-20261216-202257-d3f5d4/). With [`--outbox on`](submission_evidence/use_case_3/run-20261216-202258-0459eb/) all 60 were saved, because the notices wait locally until the broker comes back.

Then I made the archive reader lose its state. The [changelog](submission_evidence/use_case_3/run-20261216-202300-bc1a2e/) (the default) rebuilt all 60 records. [Without it](submission_evidence/use_case_3/run-20261216-202300-0909bc/) only 46 were left.

The slow-documents problem is basically a small version of progressive collapse. The slow jobs held all 4 slots, and the quick jobs stuck behind them were refused. My chain turned the refusals into waiting, but it did not stop the slowdown from spreading. Quick jobs still waited up to 11.4 s. A bulkhead (separate slots for quick jobs) would be the next thing I'd try. I did not test it.

The study guide sections I used for this part were the ones on timeouts, retries and idempotency, progressive collapse, the consumer-managed inbox, and the transactional outbox. The queue versus retained stream comparison in section 3 comes from the Week 7 messaging and streaming outline.

## 8. Recommendation and limitations

```bash
python final_project/distributed_ai_lab.py run --use-case 3 --duration 60s --recover-at 25s \
  --event-use archive \
  --conflicts OP_CRDT --leader-replication MULTI_LEADER --write-completion ACK_ONE \
  --messaging-streaming QUEUE --messaging-use events --inbox on \
  --mitigation deadline --mitigation queue --mitigation retry --mitigation attempt-timeout \
  --deadline 15s --attempt-timeout 5s --max-attempts 5
```

With this command every fixed requirement in section 1 is **met**, for the [baseline](submission_evidence/use_case_3/run-20261216-202222-a379a4/) and for all 15 fault schedules in the [protected matrix](submission_evidence/use_case_3/matrix-20261216-202229-2eca5c/).

I'm not claiming it's perfect. The weaknesses are:

- A broker outage loses archive records. `--outbox on` fixed it in one run, but I did not run the full matrix with it, so it is **not demonstrated** there.
- The slowest request took 12.049 s out of the 15 s. A longer slowdown could push it over.
- The set merge can't remove a wrong label.

If a wrong label was worse than a late one, I would choose differently. I would use `ACK_QUORUM` or `SINGLE_LEADER` and accept that some writes go unconfirmed during a split.

The lab also has limits. Everything runs in one process with fixed labels, so it does not test real broker copies, lost disks, or real labeling time. One prediction about a real service, which I did not measure: it would pick the AI worker by load, so my retries for a full worker would matter less.

## 9. Individual contribution and sources

My part of the group project was use case 3. The evidence is 71 runs made on my computer at the commit listed above: 2 baselines, the two 16-run matrices, 10 storage runs, 5 messaging runs, 4 request-path runs, 2 surge runs, 4 changed-order runs, 4 chain runs, 4 recovery runs, and 4 follow-up probes. All of it is saved under [`submission_evidence/use_case_3/`](submission_evidence/use_case_3/).

Each run was checked for three things: good requests within 15 s (`observations.jsonl`), both labels on all 12 copies (`summary.json`), and one archive record per completed request (`state.sqlite3`). The checks are in [`use_case_3_check.py`](use_case_3_check.py), and running `python final_project/use_case_3_check.py final_project/submission_evidence/use_case_3` prints a PASS or FAIL table for every run. The biggest thing I found was that the starting conflict setting lost `wetland`. After that, slow document jobs caused every failure in the unprotected matrix, and my final settings passed all 16 schedules.

Sources: the project `README.md`, `use_cases/use_case_3.md`, `LAB_REFERENCE.md`, `TERMINOLOGY.md` and `REAL_AI_SERVICES.md`, the resilience study guide, the Week 7 messaging and streaming outline, and the Week 6 replication and conflict resolution material.

used ai to help me draft the report.