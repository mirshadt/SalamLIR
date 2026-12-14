"""RIPE reconciliation: RIPE inetnum assignments (maintainer ITC-NOC-MNT) against local LIR assignments.

Per subnet:
  * Subnets are matched on the exact address range. A RIPE range and a local assignment that only overlap
    are reported as SIZE_MISMATCH; a subnet on one side only is RIPE_ONLY / LIR_ONLY.
  * On a range match, the customer name is compared with a fuzzy score (0-100), since RIPE netnames are
    upper case with underscores and drop special characters, and descr/org texts are written differently
    from the BSS customer name.
  * When the name matches, every other attribute RIPE holds is compared character by character with what
    the LIR would publish (netname, descr, status, country, admin-c, tech-c, mnt-by).
"""
from __future__ import annotations

import bisect
import re
from difflib import SequenceMatcher
from ipaddress import IPv4Address, IPv4Network, summarize_address_range
from typing import Any, Callable

NAME_MATCH_SCORE = 85  # at or above: same customer
NAME_REVIEW_SCORE = 60  # between review and match: probably the same, check it

CATEGORY_ORDER = ["NAME_MISMATCH", "NAME_REVIEW", "ATTRIBUTE_DIFFERENCES", "SIZE_MISMATCH", "RIPE_ONLY", "LIR_ONLY", "MATCHED"]

# Words that say nothing about which customer it is.
NAME_STOPWORDS = {
    "co", "company", "companies", "corp", "corporation", "inc", "ltd", "limited", "llc", "plc", "est", "establishment",
    "the", "and", "for", "of", "group", "holding", "holdings", "trading", "ksa", "sa", "wll", "jsc", "cjsc", "intl",
    "international", "services", "service", "net", "network", "assigned", "to", "customer", "a",
}


def name_tokens(value: str) -> list[str]:
    text = str(value or "").lower().replace("&", " and ")
    text = re.sub(r"[^a-z0-9؀-ۿ]+", " ", text)
    return [token for token in text.split() if token]


def meaningful_tokens(value: str) -> list[str]:
    tokens = name_tokens(value)
    kept = [token for token in tokens if token not in NAME_STOPWORDS]
    return kept or tokens


def compact(value: str) -> str:
    return "".join(meaningful_tokens(value))


def name_confidence(left: str, right: str) -> int:
    """0-100: how likely two names are the same customer, ignoring case, special characters and filler words."""
    a_tokens, b_tokens = meaningful_tokens(left), meaningful_tokens(right)
    if not a_tokens or not b_tokens:
        return 0
    a_compact, b_compact = "".join(a_tokens), "".join(b_tokens)
    if a_compact == b_compact:
        return 100
    a_set, b_set = set(a_tokens), set(b_tokens)
    common = a_set & b_set
    token_score = 2 * len(common) / (len(a_set) + len(b_set))
    containment = len(common) / min(len(a_set), len(b_set))
    sequence = SequenceMatcher(None, a_compact, b_compact).ratio()
    contained = 0.0
    shorter, longer = sorted((a_compact, b_compact), key=len)
    if len(shorter) >= 4 and shorter in longer:
        contained = 0.9 * (0.6 + 0.4 * len(shorter) / len(longer))
    # Acronyms: "CITC" against "Communications and Information Technology Commission", "STC" against
    # "Saudi Telecom Company" (initials taken with and without the filler words).
    acronym = 0.0
    for short_tokens, long_raw in ((a_tokens, name_tokens(right)), (b_tokens, name_tokens(left))):
        if len(short_tokens) != 1 or len(short_tokens[0]) < 3:
            continue
        initials_all = "".join(token[0] for token in long_raw)
        initials_kept = "".join(token[0] for token in long_raw if token not in NAME_STOPWORDS)
        if short_tokens[0] in (initials_all, initials_kept) or short_tokens[0] in long_raw:
            acronym = 0.88
    score = max(sequence, 0.55 * token_score + 0.45 * sequence, 0.85 * containment if len(common) >= 2 else 0.0, contained, acronym)
    return int(round(min(score, 1.0) * 100))


def best_name_match(ripe_names: list[str], local_names: list[str]) -> tuple[int, str, str]:
    best = (0, "", "")
    for ripe_name in ripe_names:
        for local_name in local_names:
            score = name_confidence(ripe_name, local_name)
            if score > best[0]:
                best = (score, ripe_name, local_name)
    return best


def inetnum_bounds(inetnum: str) -> tuple[int, int] | None:
    parts = [part.strip() for part in str(inetnum or "").split("-")]
    if len(parts) != 2:
        return None
    try:
        return int(IPv4Address(parts[0])), int(IPv4Address(parts[1]))
    except ValueError:
        return None


def range_label(start: int, end: int) -> str:
    networks = list(summarize_address_range(IPv4Address(start), IPv4Address(end)))
    return str(networks[0]) if len(networks) == 1 else ", ".join(str(network) for network in networks)


def ripe_values(row: dict[str, Any], key: str) -> list[str]:
    value = row.get(key, "")
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    return [part.strip() for part in str(value or "").split("\n") if part.strip()]


def reconcile(
    ripe_rows: list[dict[str, Any]],
    local_assignments: list[dict[str, Any]],
    expected_object: Callable[[dict[str, Any]], dict[str, str]],
) -> list[dict[str, Any]]:
    """One result row per subnet. local_assignments: dicts with cidr, start, end (ints), id, customer_name,
    organization_name, assignment_target_type, status. expected_object(local) gives the RIPE attributes the LIR
    would publish for it (netname, descr, status, country, admin-c, tech-c, mnt-by)."""
    local_sorted = sorted(local_assignments, key=lambda item: (item["start"], item["end"]))
    starts = [item["start"] for item in local_sorted]
    widest = max((item["end"] - item["start"] for item in local_sorted), default=0)
    by_range = {(item["start"], item["end"]): item for item in local_sorted}
    matched_local: set[str] = set()
    results: list[dict[str, Any]] = []

    def overlapping(start: int, end: int) -> list[dict[str, Any]]:
        found = []
        index = bisect.bisect_right(starts, end)
        while index > 0:
            index -= 1
            item = local_sorted[index]
            if item["start"] + widest < start:
                break
            if item["end"] >= start:
                found.append(item)
        return sorted(found, key=lambda item: item["start"])

    for ripe in ripe_rows:
        bounds = inetnum_bounds(str(ripe.get("inetnum", "")))
        if bounds is None:
            continue
        start, end = bounds
        ripe_names = [*ripe_values(ripe, "netname"), *ripe_values(ripe, "descr"), *ripe_values(ripe, "org-name"), *ripe_values(ripe, "org")]
        base = {
            "cidr": range_label(start, end),
            "ripe_inetnum": str(ripe.get("inetnum", "")),
            "ripe_netname": " / ".join(ripe_values(ripe, "netname")),
            "ripe_descr": " / ".join(ripe_values(ripe, "descr")),
            "ripe_status": " / ".join(ripe_values(ripe, "status")),
            "ripe_last_modified": " / ".join(ripe_values(ripe, "last-modified")),
            "local_cidr": "",
            "local_assignment_id": "",
            "local_customer": "",
            "local_target": "",
            "confidence": 0,
            "matched_names": "",
            "differences": [],
        }
        local = by_range.get((start, end))
        if local is None:
            near = overlapping(start, end)
            if near:
                matched_local.update(item["id"] for item in near)
                results.append({**base, "category": "SIZE_MISMATCH",
                                "local_cidr": ", ".join(item["cidr"] for item in near),
                                "local_customer": " / ".join(sorted({item.get("customer_name") or item.get("organization_name") or "" for item in near})),
                                "note": "RIPE and LIR cover this space with different subnet sizes"})
            else:
                results.append({**base, "category": "RIPE_ONLY", "note": "In RIPE, no active LIR assignment"})
            continue
        matched_local.add(local["id"])
        local_names = [name for name in (local.get("customer_name"), local.get("organization_name")) if str(name or "").strip()]
        score, ripe_name, local_name = best_name_match(ripe_names, local_names)
        row = {**base, "local_cidr": local["cidr"], "local_assignment_id": local["id"],
               "local_customer": local.get("customer_name") or local.get("organization_name") or "",
               "local_target": local.get("assignment_target_type", ""), "confidence": score,
               "matched_names": f"{ripe_name} ~ {local_name}" if ripe_name else ""}
        if score < NAME_REVIEW_SCORE:
            results.append({**row, "category": "NAME_MISMATCH", "note": "Customer name differs"})
            continue
        if score < NAME_MATCH_SCORE:
            results.append({**row, "category": "NAME_REVIEW", "note": "Name probably the same customer; check it"})
            continue
        expected = expected_object(local)
        differences = []
        for attribute, wanted in expected.items():
            actual = ripe_values(ripe, attribute)
            if not wanted:
                continue
            if wanted not in actual:
                differences.append({"attribute": attribute, "ripe": " / ".join(actual), "lir": wanted})
        row["differences"] = differences
        if differences:
            results.append({**row, "category": "ATTRIBUTE_DIFFERENCES", "note": "Same customer; " + ", ".join(item["attribute"] for item in differences) + " differ"})
        else:
            results.append({**row, "category": "MATCHED", "note": "Same subnet, customer and attributes"})

    for local in local_sorted:
        if local["id"] in matched_local:
            continue
        results.append({
            "category": "LIR_ONLY", "cidr": local["cidr"], "ripe_inetnum": "", "ripe_netname": "", "ripe_descr": "", "ripe_status": "",
            "ripe_last_modified": "", "local_cidr": local["cidr"], "local_assignment_id": local["id"],
            "local_customer": local.get("customer_name") or local.get("organization_name") or "", "local_target": local.get("assignment_target_type", ""),
            "confidence": 0, "matched_names": "", "differences": [], "note": "Active LIR assignment with no RIPE inetnum",
        })
    order = {name: index for index, name in enumerate(CATEGORY_ORDER)}
    results.sort(key=lambda item: (order.get(item["category"], 99), int(IPv4Network(item["cidr"].split(",")[0].strip(), strict=False).network_address)))
    return results
