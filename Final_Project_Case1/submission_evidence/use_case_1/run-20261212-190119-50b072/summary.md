# Experiment: AI lecture captions

This is a deterministic classroom simulation using the supplied storage and coordination plugins.
Times and capacity are simulated, not measurements of a production AI service.

- Use case: 1
- Protection order: ['rate-limit', 'queue', 'retry', 'circuit-breaker', 'attempt-timeout', 'deadline']
- Fault order: ['late-events', 'surge', 'ai-worker-slow']
- Exploratory run: no
- Simulated stopping time: 50.0 seconds
- Submissions offered: 180
- Completed responses: 104
- Reduced responses: 0
- Responses refused due to overload: 0
- Responses timed out: 3
- Dependency errors: 0
- Invalid requests: 0
- Circuit-open responses: 73
- Requests still pending at the stopping point: 0
- AI worker starts: 109; retries: 172
- Pending outbox records: 0
- Duplicate fictional credit effects: 0
- 95th-percentile response time: 1.266667 simulated seconds
  (This includes failed responses; pending requests are listed separately.)

## Submissions by customer group

- alpha: 146 offered; 85 completed; 0 reduced
- beta: 34 offered; 19 completed; 0 reduced

These totals do not check every requirement in your case. Compare them with
the individual request outcomes and saved application state before recording a verdict.

Inspect summary.json for counts and state, requests.jsonl for caller outcomes,
events.jsonl for contextual events,
observations.jsonl for all offered work, and state.sqlite3 for application state.
In config.json, repository_commit is the HEAD of the checkout used for this run.
It may be the group repository's commit, and it does not record uncommitted changes.
Compare the saved settings and results with your predictions and case requirements.
A timed-out caller does not prove that remote work or a storage change did not occur.

Acks and mode names inherit the teaching implementation's limitations.
Report observed mismatches and partial transactions rather than claiming guarantees from a flag.
