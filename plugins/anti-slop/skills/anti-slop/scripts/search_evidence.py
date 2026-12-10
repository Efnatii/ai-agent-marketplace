#!/usr/bin/env python3
"""Search Anti-slop evidence by source, ID, DOI, or title without a network call."""

import argparse
import csv
import json
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path


RESOURCES = Path(__file__).resolve().parents[3] / "resources"
ARCHIVE = RESOURCES / "anti-slop-v1.2/references"
SUPPLEMENT = RESOURCES / "research-v2/authors-abstracts.tsv"


def fold(value):
    return unicodedata.normalize("NFKC", value or "").casefold().strip()


def identifier(value):
    return fold(value).removeprefix("acl:")


def doi(value):
    return fold(value).removeprefix("doi:").removeprefix("https://doi.org/").removeprefix("http://doi.org/").strip()


def index(filename):
    return json.loads((ARCHIVE / filename).read_text(encoding="utf-8"))


def load_records():
    cards = index("evidence-index.json")
    focus = [row | {"scope": "card", "evidence_type": "focused_review"} for row in cards["records"]]
    documents = [
        row | {"scope": "documentation", "evidence_type": "primary_documentation"}
        for name in ("engineering-sources.json", "visual-sources.json")
        for row in index(name)["records"]
    ]
    with (ARCHIVE / "research-index.jsonl").open(encoding="utf-8") as file:
        archive = [json.loads(line) | {"scope": "archive", "evidence_type": "primary_abstract_review"}
                   for line in file if line.strip()]
    with SUPPLEMENT.open(encoding="utf-8-sig", newline="") as file:
        supplement = [
            {"id": "ACL:" + row["id"], "doi": row["doi"], "title": row["title"], "year": int(row["year"]),
             "url": row["url"], "family": row["topic"], "all_topics": row["all_topics"],
             "abstract_sha256": row["abstract_sha256"], "scope": "screen",
             "evidence_type": "automated_primary_abstract_screen"}
            for row in csv.DictReader(file, delimiter="\t")
        ]
    archive_by_id = {identifier(row["id"]): row for row in archive}
    archive_by_doi = {doi(row["doi"]): row for row in archive if doi(row["doi"])}
    for row in archive:
        row["catalogues"] = ["archive"]
    seen_additional = set()
    overlap = 0
    publications = archive[:]
    for row in supplement:
        key, reference = identifier(row["id"]), doi(row["doi"])
        if key in seen_additional:
            raise ValueError(f"Duplicate additional catalogue ID {key}")
        seen_additional.add(key)
        old = archive_by_id.get(key) or archive_by_doi.get(reference)
        if old is not None:
            old["catalogues"].append("screen")
            overlap += 1
        else:
            row["catalogues"] = ["screen"]
            publications.append(row)
    stats = {
        "archive_rows": len(archive), "supplement_rows": len(supplement), "cross_catalogue_overlap": overlap,
        "unique_publications_in_union": len(publications), "focused_cards": len(focus), "documentation": len(documents),
        "archive_decisions": dict(Counter(row["decision"] for row in archive)),
        "focused_card_depth": dict(Counter(row["depth"] for row in focus)),
    }
    return focus, documents, publications, supplement, cards.get("aliases", {}), stats


def read_card(record):
    data = (ARCHIVE / record["file"]).read_text(encoding="utf-8")
    start = re.search(r"^## " + re.escape(record["id"]) + r"\b.*$", data, re.MULTILINE)
    if start is None:
        raise ValueError(f"Card heading missing for {record['id']}")
    follow = re.search(r"\n(?:<a id=|## )", data[start.end():])
    return data[start.start():start.end() + follow.start() if follow else len(data)].strip()


def from_scope(name, group, focus, docs, all_publications, supplement):
    collections = {
        "all": group, "card": focus, "documentation": docs, "publications": all_publications,
        "archive": [row for row in all_publications if row["scope"] == "archive"],
        "screen": supplement,
    }
    return collections[name]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--stats", action="store_true")
    action.add_argument("--id", help="Exact card, ACL ID or DOI")
    action.add_argument("--query", help="Space-separated terms matched in titles and catalogue notes")
    parser.add_argument("--scope", choices=("all", "card", "documentation", "publications", "archive", "screen"), default="all")
    parser.add_argument("--decision", choices=("keep", "uncertain", "exclude"))
    parser.add_argument("--limit", type=int, default=8)
    opts = parser.parse_args()
    if not 1 <= opts.limit <= 50:
        parser.error("--limit must be between 1 and 50")
    try:
        focus, docs, papers, supplement, aliases, stats = load_records()
        scope = from_scope(opts.scope, focus + docs + papers, focus, docs, papers, supplement)
        if opts.stats:
            output = stats
        elif opts.id:
            raw = opts.id.strip()
            wanted = identifier(aliases.get(raw.upper(), raw))
            found = next((row for row in scope if identifier(row["id"]) == wanted or
                          (row.get("doi") and doi(row["doi"]) == doi(raw))), None)
            if found is None:
                print(json.dumps({"error": "No matching evidence record", "query": raw}, ensure_ascii=False))
                return 1
            output = {"record": found}
            if found["scope"] in {"card", "documentation"}:
                output["text"] = read_card(found)
        else:
            query = fold(opts.query)
            if not query:
                parser.error("--query requires at least one term")
            tokens = query.split()
            matches = []
            for row in scope:
                if opts.decision and row.get("decision") != opts.decision:
                    continue
                title = fold(row["title"])
                searchable = fold(" ".join(row.get(key) or "" for key in
                                           ("title", "family", "all_topics", "outcome_ru", "limit_ru", "empirical_design")))
                if all(token in searchable for token in tokens):
                    rank = (query not in title, -sum(token in title for token in tokens),
                            row["scope"] != "card", -int(row.get("year", 0)), row["id"])
                    matches.append((rank, row))
            matches.sort(key=lambda hit: hit[0])
            output = {"matched": len(matches), "scope": opts.scope, "records": [row for _, row in matches[:opts.limit]],
                      "reading_note": "Catalogue matches identify material to inspect. Check its evidence type and limits."}
        print(json.dumps(output, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError) as error:
        print(str(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
