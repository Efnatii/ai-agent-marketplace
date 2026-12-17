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
sys.dont_write_bytecode = True
if __name__ == "__main__" and str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import review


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
    # Keep the archival ID as an alias. Published ACL URLs must use the canonical ID.
    prof = review.read_json(review.RESEARCH / "provenance.json")
    redirects = {identifier(k): v for k, v in prof["archive_aliases"].items()}
    aliases = dict(cards.get("aliases", {}))
    updated = set()
    for row in publications + supplement:
        before = identifier(row["id"])
        if before not in redirects:
            continue
        after = redirects[before]
        row["archive_id"] = row["id"]
        row["id"] = "ACL:" + after
        row["url"] = "https://aclanthology.org/" + after + "/"
        aliases[before.upper()] = after
        updated.add(before)
    reg = review.registry()
    for row in focus + documents:
        record = reg["sources"][row["id"]]
        row.update({key:record[key] for key in ("url","published_url","edition","rules","limit","locator","evidence_url","finding","application") if key in record})
        row["current_depth"]=record.get("depth",row.get("depth"))
    stats = {
        "archive_rows": len(archive), "supplement_rows": len(supplement), "cross_catalogue_overlap": overlap,
        "unique_publications_in_union": len(publications), "focused_cards": len(focus), "documentation": len(documents),
        "archive_decisions": dict(Counter(row["decision"] for row in archive)),
        "focused_card_depth": dict(Counter(row["depth"] for row in focus)),
    }
    stats.update(canonical_redirects=len(updated), expert_profiles=len(reg["profiles"]),
                 rules=len(reg["rules"]), source_cards=len(reg["sources"]))
    return focus, documents, publications, supplement, aliases, stats


def read_card(record):
    data = (ARCHIVE / record["file"]).read_text(encoding="utf-8")
    start = re.search(r"^## " + re.escape(record["id"]) + r"\b.*$", data, re.MULTILINE)
    if start is None:
        raise ValueError(f"Card heading missing for {record['id']}")
    follow = re.search(r"\n(?:<a id=|## )", data[start.end():])
    return data[start.start():start.end() + follow.start() if follow else len(data)].strip()


def from_scope(name, group, focus, docs, all_publications, supplement):
    if name=="sources":
        return [dict(row,scope="context") for row in review.registry()["sources"].values()]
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
    action.add_argument("--rule",help="Rule ID with action, test, limits and original sources")
    action.add_argument("--id", help="Exact card, ACL ID or DOI")
    action.add_argument("--query", help="Space-separated terms matched in titles and catalogue notes")
    parser.add_argument("--scope", choices=("all", "card", "documentation", "publications", "archive", "screen", "sources"), default="all")
    parser.add_argument("--decision", choices=("keep", "uncertain", "exclude"))
    parser.add_argument("--limit", type=int, default=8)
    opts = parser.parse_args()
    if not 1 <= opts.limit <= 50:
        parser.error("--limit must be between 1 and 50")
    try:
        focus, docs, papers, supplement, aliases, stats = load_records()
        scope = from_scope(opts.scope, focus + docs + papers, focus, docs, papers, supplement)
        if opts.rule:
            output = review.lookup(review.registry(),opts.rule)
        elif opts.stats:
            output = stats
        elif opts.id:
            raw = opts.id.strip()
            wanted = identifier(aliases.get(identifier(raw).upper(),raw))
            found = next((row for row in scope if identifier(row["id"]) == wanted or
                          (row.get("doi") and doi(row["doi"]) == doi(raw))), None)
            if found is None and opts.scope=="all" and raw.upper() in review.registry()["sources"]:
                print(json.dumps(review.lookup(review.registry(),raw),ensure_ascii=False,indent=2))
                return 0
            if found is None:
                print(json.dumps({"error": "No matching evidence record", "query": raw}, ensure_ascii=False))
                return 1
            output = {"record": found}
            if found["scope"] in {"card","documentation","context"}:
                output["current"]=review.lookup(review.registry(),found["id"])
            if found["scope"] in {"card", "documentation"}:
                output["text"] = read_card(found)
                output["note"]="Архивный текст сохраняет исходную оценку. Поле current содержит актуальный локатор, уточнения и применимость."
            elif found["scope"] in {"archive","screen"}:
                with (review.RESEARCH / "literature.jsonl").open(encoding="utf-8") as src:
                    record = next((d for d in map(json.loads,src) if identifier(d["id"])==identifier(found["id"])),None)
                if record:
                    output["abstract_index"] = record
                    output["reading_note"] = "Flags and candidate_rules are search cues, not validation of an effect."
        else:
            query = fold(opts.query)
            if not query:
                parser.error("--query requires at least one term")
            tokens = query.split()
            matches = []
            if opts.scope=="all":
                known={r["id"] for r in focus+docs}
                scope=scope+[dict(row,scope="context") for k,row in review.registry()["sources"].items() if k not in known]
            for row in scope:
                if opts.decision and row.get("decision") != opts.decision:
                    continue
                title = fold(row["title"])
                searchable = fold(" ".join(row.get(key) or "" for key in
                                           ("title", "family", "all_topics", "outcome_ru", "limit_ru", "empirical_design", "finding", "limit")))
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
    if hasattr(sys.stdout,"reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr,"reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")
    raise SystemExit(main())
