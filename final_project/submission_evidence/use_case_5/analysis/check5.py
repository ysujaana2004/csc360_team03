"""Check use case 5 runs against the case requirements.

Usage:
    python check5.py RUN_OR_MATRIX_FOLDER [...]
    python check5.py --json RUN_OR_MATRIX_FOLDER [...]

A matrix folder is expanded into its 16 child runs.
"""

import json
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

DEADLINE = 8.0
SETTLE = 60.0
PURCHASES = 60
SUBMISSIONS = 66


def load_jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def check_run(folder):
    folder = Path(folder)
    config = json.loads((folder / "config.json").read_text())
    summary = json.loads((folder / "summary.json").read_text())
    obs = load_jsonl(folder / "observations.jsonl")
    events = load_jsonl(folder / "events.jsonl")
    stop = summary["simulated_seconds"]

    # first click time for each purchase
    first_arrival = {}
    for o in obs:
        rid = o["request"]
        first_arrival[rid] = min(first_arrival.get(rid, o["arrived"]), o["arrived"])
    ids = sorted(first_arrival)

    tx = {}
    partial = set()
    for e in events:
        if e["event"] == "week06_transaction_result":
            rid = e["request"]
            tx[rid] = tx.get(rid, False) or e["ok"]
            if e.get("partial_effect"):
                partial.add(rid)

    fresh = 0
    late = 0
    status = Counter()
    max_wait = 0.0
    for o in obs:
        status[o["status"]] += 1
        if o["status"] == "completed":
            max_wait = max(max_wait, o["elapsed"])
            if o["elapsed"] <= DEADLINE and tx.get(o["request"]) and o["request"] not in partial:
                fresh += 1
            elif o["elapsed"] > DEADLINE:
                late += 1

    unacked = sum(1 for o in obs if o.get("write_acknowledged") is False)
    mismatched = sum(1 for o in obs if o.get("read_matches_write") is False)
    tx_states = Counter(e.get("state") for e in events if e["event"] == "week06_transaction_result")
    run_ok = Counter(e.get("ok") for e in events if e["event"] == "week06_run_result")

    by_id = Counter(o["request"] for o in obs)
    repeat_ids = sorted(r for r, n in by_id.items() if n > 1)

    db = sqlite3.connect(folder / "state.sqlite3")
    stored = db.execute("select count(distinct request_id) from requests").fetchone()[0]
    usage = {k: int(v) for k, v in db.execute("select state_key, value from state where reader='usage'")}
    archive_keys = [k for (k,) in db.execute("select state_key from state where reader='archive'")]
    outbox_pending = db.execute("select count(*) from outbox where sent=0").fetchone()[0]
    db.close()

    archive_per_id = Counter(k.split("#")[0].rsplit(":", 1)[0] for k in archive_keys)
    missing_charge = [r for r in ids if usage.get(r, 0) == 0]
    double_charge = [r for r in ids if usage.get(r, 0) > 1]
    missing_archive = [r for r in ids if archive_per_id.get(r, 0) == 0]
    extra_archive = [r for r in ids if archive_per_id.get(r, 0) > 1]

    # time each reader first applied a purchase
    applied = defaultdict(dict)
    for e in events:
        if e["event"] == "event_processed" and e.get("effect") == "applied":
            reader, rid = e["reader"], e["request"]
            if rid not in applied[reader]:
                applied[reader][rid] = e["time"]
    late_settle = []
    last_settle = 0.0
    for reader in ("usage", "archive"):
        for rid, t in applied[reader].items():
            last_settle = max(last_settle, t)
            if t > first_arrival.get(rid, 0) + SETTLE or t > stop:
                late_settle.append((reader, rid))

    counts = summary["counts"]
    messaging = summary.get("messaging", {})
    lag = sum(x["pending_records"] for x in messaging.get("reader_lag", []) if x["reader"] in ("usage", "archive"))
    starts = counts.get("ai_worker_starts", 0)
    faults = summary.get("fault_order", [])

    result = {
        "run": str(folder),
        "faults": faults,
        "mitigations": summary.get("mitigation_order", []),
        "offered": counts.get("offered", 0),
        "fresh_within_8s": fresh,
        "status": dict(status),
        "completed_late": late,
        "max_wait": round(max_wait, 3),
        "pending": summary.get("pending_requests", 0),
        "worker_starts": starts,
        "repeat_ids": len(repeat_ids),
        "tx_ok_ids": sum(1 for r in ids if tx.get(r)),
        "partial_effects": len(partial),
        "tx_states": dict(tx_states),
        "write_unacked": unacked,
        "read_mismatch": mismatched,
        "workflow_failed": run_ok.get(False, 0),
        "retries": summary["counts"].get("retries", 0),
        "stored_results": stored,
        "archive_records": len(archive_keys),
        "archive_ids": sum(1 for r in ids if archive_per_id.get(r)),
        "extra_archive": len(extra_archive),
        "missing_archive": len(missing_archive),
        "usage_total": sum(usage.values()),
        "missing_charge": len(missing_charge),
        "double_charge": len(double_charge),
        "outbox_pending": outbox_pending,
        "reader_lag": lag,
        "last_settle": round(last_settle, 2),
        "late_settle": len(late_settle),
    }
    checks = {
        "responses": fresh == SUBMISSIONS and result["offered"] == SUBMISSIONS and result["pending"] == 0,
        "starts": starts == PURCHASES if not faults else True,
        "transaction": result["tx_ok_ids"] == PURCHASES and not partial,
        "stored": stored == PURCHASES,
        "archive": result["archive_records"] == PURCHASES and not missing_archive and not extra_archive,
        "usage": not missing_charge and not double_charge,
        "settled": not late_settle and lag == 0 and outbox_pending == 0,
    }
    result["checks"] = checks
    result["pass"] = all(checks.values())
    return result


def expand(paths):
    for p in map(Path, paths):
        if (p / "matrix.json").exists():
            yield from sorted(c for c in p.iterdir() if (c / "config.json").exists())
        else:
            yield p


def main(argv):
    as_json = "--json" in argv
    paths = [a for a in argv if a != "--json"]
    rows = [check_run(p) for p in expand(paths)]
    if as_json:
        print(json.dumps(rows, indent=1))
        return
    head = "run fresh max_wait starts tx partial stored arch charges miss dbl last_settle verdict"
    print(head)
    for r in rows:
        failed = [k for k, ok in r["checks"].items() if not ok]
        print(
            Path(r["run"]).name[:48].ljust(48),
            f"{r['fresh_within_8s']}/{r['offered']}",
            r["max_wait"], r["worker_starts"], r["tx_ok_ids"], r["partial_effects"],
            r["stored_results"], r["archive_records"], r["usage_total"],
            r["missing_charge"], r["double_charge"], r["last_settle"],
            "PASS" if r["pass"] else "FAIL " + ",".join(failed),
        )


if __name__ == "__main__":
    main(sys.argv[1:])
