import json
import math
import os
import sqlite3
import sys

LIMIT = 15.0
NODES = ["n0", "n1", "n2"]
PHOTOS = ["shared:image:0", "shared:image:1", "shared:image:2", "shared:image:3"]


def load_json(path):
    file = open(path)
    data = json.load(file)
    file.close()
    return data


def load_requests(path):
    requests = []
    file = open(path)
    for line in file:
        line = line.strip()
        if line != "":
            requests.append(json.loads(line))
    file.close()
    return requests


def count_status(requests, status):
    count = 0
    for request in requests:
        if request["status"] == status:
            count = count + 1
    return count


def count_good(requests):
    count = 0
    for request in requests:
        if request["status"] != "completed":
            continue
        if request["write_acknowledged"] != True:
            continue
        if request["elapsed"] <= LIMIT:
            count = count + 1
    return count


def slowest_time(requests):
    slowest = 0.0
    i = 0
    while i < len(requests):
        request = requests[i]
        if request["status"] != "pending" and request["elapsed"] > slowest:
            slowest = request["elapsed"]
        i = i + 1
    return slowest


def needed_count(total, faults):
    if len(faults) == 0:
        return total
    return math.ceil(0.95 * total)


def count_label_copies(summary):
    labels = summary["week06"]["shared_labels"]
    copies = 0
    for node in NODES:
        for photo in PHOTOS:
            value = labels[node].get(photo, "")
            parts = value.split(",")
            if len(parts) == 2 and "bird" in parts and "wetland" in parts:
                copies = copies + 1
    return copies


def load_archive_ids(path):
    ids = []
    db = sqlite3.connect(path)
    rows = db.execute("SELECT value FROM state WHERE reader='archive'")
    for row in rows:
        record = json.loads(row[0])
        ids.append(record["event_id"])
    db.close()
    return ids


def count_unique(ids):
    seen = []
    for i in range(len(ids)):
        if ids[i] not in seen:
            seen.append(ids[i])
    return len(seen)


def find_run_folders(root):
    folders = []
    for path, subfolders, files in os.walk(root):
        if "summary.json" in files:
            folders.append(path)
    return folders


def load_labels(path):
    labels = {}
    file = open(path)
    for line in file:
        parts = line.strip().split("\t")
        if len(parts) == 2:
            labels[parts[0]] = parts[1]
    file.close()
    return labels


def run_name(folder, root, labels):
    name = os.path.relpath(folder, root)
    for label in labels:
        real = labels[label]
        if name == real:
            name = label
        elif name.startswith(real + "/"):
            name = label + name[len(real):]
    return name


def check_run(folder, root, labels):
    summary = load_json(os.path.join(folder, "summary.json"))
    requests = load_requests(os.path.join(folder, "observations.jsonl"))
    ids = load_archive_ids(os.path.join(folder, "state.sqlite3"))

    total = len(requests)
    good = count_good(requests)
    needed = needed_count(total, summary["fault_order"])
    copies = count_label_copies(summary)

    result = "PASS"
    if good < needed:
        result = "FAIL"
    if count_status(requests, "pending") > 0:
        result = "FAIL"
    if slowest_time(requests) > LIMIT + 0.001:
        result = "FAIL"
    if copies != 12:
        result = "FAIL"
    if len(ids) != count_unique(ids):
        result = "FAIL"
    if len(ids) != count_status(requests, "completed"):
        result = "FAIL"

    name = run_name(folder, root, labels)
    return (name, good, total, needed, copies, len(ids), result)


def print_table(rows):
    print("| Run | Good | Needed | Labels | Archive records | Result |")
    print("| --- | --- | --- | --- | --- | --- |")
    for name, good, total, needed, copies, records, result in rows:
        print(f"| {name} | {good}/{total} | {needed} | {copies}/12 | {records} | {result} |")


root = sys.argv[1]
labels = {}
if len(sys.argv) > 2:
    labels = load_labels(sys.argv[2])

rows = []
for folder in find_run_folders(root):
    rows.append(check_run(folder, root, labels))
rows.sort()

print_table(rows)
