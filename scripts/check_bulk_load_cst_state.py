#!/usr/bin/env python3
"""Read-only check: where does each subnet of a bulk assignment load stand for CST sync?

Usage (on the server, from the project folder):
    backend/.venv/bin/python scripts/check_bulk_load_cst_state.py <load.csv> [--db backend/ipam.db] [--all]

<load.csv> is the bulk assignment file that was loaded (a `cidr` column is enough).
For every CIDR it reports one state:

  NOT LOADED          no assignment with this CIDR in the local database
  NOT ACTIVE          assignment exists but is retired/rejected (not synced)
  QUEUED              a CST job for it (or for the CST record it replaces) is already waiting/failed
  IN SYNC             CST holds this CIDR with the same status and organization: nothing to send
  UPDATE              CST holds this CIDR with older content: an UpdateLIR row in Create Migration Job
  PARTIAL             overlaps CST record(s) of another size: a partial reassignment row
  SEND                CST holds nothing here: a SendLIR row

Only rows that are not UPDATE / PARTIAL / SEND are listed, unless --all is given.
Nothing is written to the database.
"""
from __future__ import annotations

import argparse
import csv
import ipaddress
import json
import sqlite3
from collections import Counter
from pathlib import Path

OPEN_JOB_STATUSES = ("PENDING", "RUNNING", "FAILED", "BLOCKED")


def find_value(value: object, key: str) -> object:
    if isinstance(value, dict):
        if key in value:
            return value[key]
        for item in value.values():
            found = find_value(item, key)
            if found not in (None, ""):
                return found
    elif isinstance(value, list):
        for item in value:
            found = find_value(item, key)
            if found not in (None, ""):
                return found
    return None


def norm(value: object) -> str:
    return " ".join(str(value if value is not None else "").split()).casefold()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("load_csv", type=Path)
    parser.add_argument("--db", type=Path, default=Path("backend/ipam.db"))
    parser.add_argument("--all", action="store_true", help="list every CIDR, not only the ones that will not appear in Create Migration Job")
    args = parser.parse_args()

    with open(args.load_csv, encoding="utf-8-sig", newline="") as handle:
        cidrs = [str(ipaddress.ip_network(row["cidr"].strip(), strict=False)) for row in csv.DictReader(handle) if (row.get("cidr") or "").strip()]

    connection = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    resource_columns = {row["name"] for row in connection.execute("PRAGMA table_info(ip_resources)")}

    def col(row: sqlite3.Row | None, name: str) -> str:
        return str(row[name] or "") if row is not None and name in row.keys() else ""

    # Active CST records: not retired and sent successfully at least once.
    active = []
    for row in connection.execute(
        """
        SELECT l.* FROM cst_transaction_ledger l
        WHERE l.retired_at = ''
          AND (l.last_status = 'SUCCESS' OR EXISTS (
                SELECT 1 FROM cst_sync_jobs j WHERE j.transaction_id = l.transaction_id
                AND j.operation IN ('SEND', 'UPDATE') AND j.status = 'SUCCESS'))
        """
    ):
        try:
            active.append((ipaddress.ip_network(str(row["cidr"]), strict=False), row))
        except ValueError:
            continue

    def last_success_payload(transaction_id: str) -> dict:
        row = connection.execute(
            "SELECT payload_json FROM cst_sync_jobs WHERE transaction_id = ? AND operation IN ('SEND', 'UPDATE') AND status = 'SUCCESS' ORDER BY updated_at DESC, created_at DESC LIMIT 1",
            (transaction_id,),
        ).fetchone()
        try:
            return json.loads(row["payload_json"] or "{}") if row else {}
        except (TypeError, ValueError):
            return {}

    def open_jobs(resource_uuid: str, transaction_ids: list[str]) -> list[sqlite3.Row]:
        marks = ",".join("?" for _ in OPEN_JOB_STATUSES)
        rows = list(connection.execute(f"SELECT id, batch_id, operation, status, cidr FROM cst_sync_jobs WHERE resource_uuid = ? AND status IN ({marks})", (resource_uuid, *OPEN_JOB_STATUSES)))
        for transaction_id in transaction_ids:
            rows += list(connection.execute(f"SELECT id, batch_id, operation, status, cidr FROM cst_sync_jobs WHERE transaction_id = ? AND status IN ({marks})", (transaction_id, *OPEN_JOB_STATUSES)))
        unique = {row["id"]: row for row in rows}
        return list(unique.values())

    results = []
    for cidr in cidrs:
        network = ipaddress.ip_network(cidr)
        assignment = connection.execute("SELECT * FROM assignments WHERE cidr = ? ORDER BY created_at DESC LIMIT 1", (cidr,)).fetchone()
        if assignment is None:
            results.append((cidr, "NOT LOADED", "no assignment with this CIDR"))
            continue
        status = norm(assignment["status"])
        conflict = norm(assignment["migration_conflict_status"]) if "migration_conflict_status" in assignment.keys() else ""
        resource = connection.execute(
            "SELECT * FROM ip_resources WHERE source_entity_type = 'assignment' AND source_entity_id = ?", (assignment["id"],)
        ).fetchone()
        who = col(assignment, "customer_name") or col(assignment, "organization_name")
        if status in {"retiring", "retired"} or conflict == "rejected":
            results.append((cidr, "NOT ACTIVE", f"assignment status {assignment['status']} {conflict}".strip()))
            continue
        if resource is None:
            results.append((cidr, "NOT LOADED", f"assignment {assignment['id']} has no subnet record (ip_resources)"))
            continue
        same = [row for record, row in active if record == network]
        overlapping = [row for record, row in active if record.overlaps(network) and record != network]
        jobs = open_jobs(resource["resource_uuid"], [str(row["transaction_id"]) for row in same + overlapping])
        if jobs:
            detail = "; ".join(f"{job['operation']} {job['cidr']} {job['status']} in {job['batch_id']}" for job in jobs[:4])
            results.append((cidr, "QUEUED", f"{who}: {detail}"))
            continue
        if same:
            record = same[0]
            payload = last_success_payload(str(record["transaction_id"]))
            held = (norm(find_value(payload, "assignmentStatusId")), norm(find_value(payload, "organizationId")), norm(find_value(payload, "organizationName")))
            local = (
                norm(col(resource, "assignment_status_id")),
                norm(col(resource, "organization_id")) if "organization_id" in resource_columns else "",
                norm(col(resource, "organization_name") or col(resource, "customer_name")),
            )
            if held == local:
                results.append((cidr, "IN SYNC", f"{who}: CST record {record['transaction_id']} already has status {held[0]}, organization {held[1]} / {held[2]}"))
            else:
                results.append((cidr, "UPDATE", f"{who}: CST {held} -> local {local} (Transaction ID {record['transaction_id']})"))
            continue
        if overlapping:
            results.append((cidr, "PARTIAL", f"{who}: overlaps " + ", ".join(f"{row['cidr']} ({row['transaction_id']})" for row in overlapping[:4])))
            continue
        results.append((cidr, "SEND", f"{who}: CST holds nothing here (local CST status {col(resource, 'cst_sync_status') or '-'})"))

    counts = Counter(state for _cidr, state, _detail in results)
    print(f"{len(results)} CIDRs checked: " + ", ".join(f"{state} {count}" for state, count in sorted(counts.items())))
    expected = counts["UPDATE"] + counts["PARTIAL"] + counts["SEND"]
    print(f"Expected in Create Migration Job: {expected} (partial reassignments that share a CST record are one row)")
    for cidr, state, detail in results:
        if args.all or state not in {"UPDATE", "PARTIAL", "SEND"}:
            print(f"{state:11} {cidr:20} {detail}")


if __name__ == "__main__":
    main()
