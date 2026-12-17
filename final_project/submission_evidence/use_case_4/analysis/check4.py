"""Check one use case 4 run folder against the case requirements.

Usage: python check4.py RUN_DIR [RUN_DIR ...]  (or a matrix folder)
Prints one line per run and writes check4.json next to each run's summary.
"""
import json, sqlite3, sys
from collections import Counter
from pathlib import Path


def check(run: Path) -> dict:
    summary = json.loads((run / "summary.json").read_text())
    config = json.loads((run / "config.json").read_text())
    reqs = [json.loads(l) for l in (run / "requests.jsonl").read_text().splitlines() if l.strip()]
    obs = [json.loads(l) for l in (run / "observations.jsonl").read_text().splitlines() if l.strip()]
    all_ids = sorted({o["request"] for o in obs})
    statuses = Counter(r["status"] for r in reqs)
    fresh = {r["request"] for r in reqs if r["status"] == "completed" and r["elapsed"] <= 60.0}
    pending = summary.get("pending_requests", 0)

    invalid, processed = set(), {"archive": set(), "metrics": set()}
    unpublished = set()
    for line in (run / "events.jsonl").read_text().splitlines():
        e = json.loads(line)
        kind = e.get("event")
        if kind == "invalid_delivery":
            invalid.add(e["event_id"].rsplit(":", 1)[0] if "event_id" in e else e.get("request"))
        elif kind == "event_processed" and e.get("effect") == "applied" and e.get("reader") in processed:
            processed[e["reader"]].add(e["event_id"].rsplit(":", 1)[0])
        elif kind == "event_not_published":
            unpublished.add(e["event_id"].rsplit(":", 1)[0])

    db = sqlite3.connect(run / "state.sqlite3")
    quarantined = {"archive": set(), "metrics": set()}
    for reader, event_id in db.execute("SELECT reader, event_id FROM dead_letters"):
        if reader in quarantined:
            quarantined[reader].add(event_id.rsplit(":", 1)[0])
    db.close()

    state = summary["messaging"].get("state", {})
    archive_keys = list(state.get("archive", {}).keys())
    archive_ids = Counter(k.split("#")[0].rsplit(":", 1)[0] for k in archive_keys)
    archive_repeats = sum(v - 1 for v in archive_ids.values() if v > 1)
    metric_total = sum(int(v) for v in state.get("metrics", {}).values())
    counters = summary["messaging"]["counters"]

    valid_ids = [i for i in all_ids if i not in invalid]
    archive_saved = set(archive_ids) & set(valid_ids)
    archive_missing = sorted(set(valid_ids) - set(archive_ids))
    union = {r: (archive_saved if r == "archive" else processed["metrics"] & set(valid_ids)) | quarantined[r]
             for r in ("archive", "metrics")}
    missing_from_union = {r: sorted(set(all_ids) - union[r]) for r in union}
    invalid_not_quarantined = {r: sorted(invalid - quarantined[r]) for r in quarantined}

    result = {
        "run": run.name,
        "faults": [f["name"] for f in config["faults"]],
        "offered": len(all_ids),
        "statuses": dict(statuses),
        "fresh_within_60s": len(fresh),
        "pending_at_stop": pending,
        "max_elapsed": round(max((r["elapsed"] for r in reqs), default=0), 3),
        "invalid_ids": len(invalid),
        "archive_unique_valid": len(archive_saved),
        "archive_repeat_records": archive_repeats,
        "archive_missing": len(archive_missing),
        "metrics_total": metric_total,
        "metrics_expected": len(valid_ids),
        "late_dropped": counters.get("late_window_updates_dropped", 0),
        "quarantined": {r: len(v) for r, v in quarantined.items()},
        "invalid_not_quarantined": {r: len(v) for r, v in invalid_not_quarantined.items()},
        "union_missing": {r: len(v) for r, v in missing_from_union.items()},
        "unpublished_events": len(unpublished) + counters.get("unconfirmed_losses", 0),
        "outbox_pending": summary["messaging"].get("outbox_pending", 0),
        "duplicates_suppressed": counters.get("duplicates_suppressed", 0),
        "blocked_partitions": counters.get("blocked_partitions", 0),
        "state_restorations": counters.get("state_restorations", 0),
        "reader_backlog": sum(x["pending_records"] for x in summary["messaging"].get("reader_lag", [])),
    }
    result["pass_fresh"] = len(fresh) == len(all_ids)
    result["pass_pending"] = pending == 0
    result["pass_archive"] = not archive_missing and archive_repeats == 0
    result["pass_metrics"] = metric_total == len(valid_ids)
    result["pass_dlq"] = all(v == 0 for v in result["invalid_not_quarantined"].values()) and \
        all(v == 0 for v in result["union_missing"].values())
    result["pass_all"] = all(result[k] for k in ("pass_fresh", "pass_pending", "pass_archive", "pass_metrics", "pass_dlq"))
    return result


def runs(path: Path):
    if (path / "summary.json").exists():
        yield path
    for child in sorted(path.iterdir()):
        if child.is_dir() and (child / "summary.json").exists():
            yield child


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        for run in runs(Path(arg)):
            r = check(run)
            pass
            flags = "".join(k[5] .upper() if r[k] else "." for k in ("pass_fresh", "pass_pending", "pass_archive", "pass_metrics", "pass_dlq"))
            print(f"{'PASS' if r['pass_all'] else 'FAIL'} {flags} {'+'.join(r['faults']) or 'none':45s} "
                  f"fresh={r['fresh_within_60s']}/{r['offered']} pend={r['pending_at_stop']} "
                  f"arch={r['archive_unique_valid']}(miss {r['archive_missing']},rep {r['archive_repeat_records']}) "
                  f"met={r['metrics_total']}/{r['metrics_expected']} inv={r['invalid_ids']} q={r['quarantined']} "
                  f"lost={r['unpublished_events']} maxlat={r['max_elapsed']}")
