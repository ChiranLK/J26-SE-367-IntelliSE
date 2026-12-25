import csv
import sys
from collections import Counter, defaultdict

from uml_parser import clean_name, endpoint_kind, kind_lookup, parse 
from class_rules import (check_attribute_refs, check_class_extras, check_enum_in_class, 
                         check_generalization_direction, check_missing_generalization,
                         check_realization, check_relation_in_body, class_keywords)
from usecase_rules import _usecase_relationships, check_extend_with_actor, check_usecase_cycle

RULE_LABELS = ["DUPLICATE_ELEMENT", "GENERALIZATION_CYCLE", "INVALID_USECASE_RELATIONSHIP"]


def check_rules(text: str, diagram_type: str = None):
    """Return a list of (label, line_no, message). Empty list = no rule broken."""
    elements, relations = parse(text)
    problems = []
    problems += _duplicates(elements)
    problems += _generalization_cycles(relations)
    if diagram_type == "USE_CASE" or any(e["kind"] in ("actor", "usecase") for e in elements):
        problems += _usecase_relationships(elements, relations)
    return problems


def _duplicates(elements):
    problems, seen = [], {}
    for e in elements:
        if e.get("inline"):
            continue       
        if e["kind"] == "class" and not e.get("has_body"):
            continue        
        key = (e["kind"], e["scope"] if e["kind"] == "class" else (), e["name"])
        if key in seen:
            problems.append(("DUPLICATE_ELEMENT", e["line"],
                             f"{e['kind']} '{e['name']}' is already defined on line {seen[key]}"))
        else:
            seen[key] = e["line"]
    return problems


def _generalization_cycles(relations):
    parents, first_line = defaultdict(set), {}
    for r in relations:
        if r["kind"] == "generalization":
            parents[r["child"]].add(r["parent"])
            first_line.setdefault((r["child"], r["parent"]), r["line"])

    problems, reported = [], set()
    for (child, parent), line in first_line.items():
        todo, visited = [parent], set()
        while todo:
            n = todo.pop()
            if n == child:
                pair = frozenset((child, parent))
                if pair not in reported:
                    problems.append(("GENERALIZATION_CYCLE", line,
                                     f"'{child}' and '{parent}' inherit from each other"))
                    reported.add(pair)
                break
            if n not in visited:
                visited.add(n)
                todo.extend(parents.get(n, ()))
    return problems


def check_unconnected(text: str, diagram_type: str = "USE_CASE"):

    elements, relations = parse(text)
    linked = {clean_name(r["a"]) for r in relations} | {clean_name(r["b"]) for r in relations}
    wanted = ("class",) if diagram_type == "CLASS" else ("actor", "usecase")

    problems, seen = [], set()
    for e in elements:
        if e["kind"] not in wanted or e.get("inline") or (e["kind"], e["name"]) in seen:
            continue
        seen.add((e["kind"], e["name"]))
        if clean_name(e["ref"]) not in linked and e["name"] not in linked:
            problems.append(("UNCONNECTED_ELEMENT", e["line"],
                             f"{e['kind']} '{e['display']}' is not connected to anything", e["kind"], e["ref"]))
    return problems



def _selftest(path):
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    per_type, empty, viol, examples = Counter(), Counter(), Counter(), defaultdict(list)
    for r in rows:
        dt = r.get("diagram_type", "")
        per_type[dt] += 1
        elements, _ = parse(r["text"])
        if not elements:
            empty[dt] += 1
        probs = check_rules(r["text"], dt)
        found = {p[0] for p in probs}
        for lab in found:
            viol[(dt, lab)] += 1
            if len(examples[lab]) < 2:
                msg = next(p[2] for p in probs if p[0] == lab)
                examples[lab].append((r.get("diagram_id", "?"), msg))
        if found:
            viol[(dt, "ANY")] += 1
        for lab, check in (("MISSING_GENERALIZATION", check_missing_generalization),
                           ("ENUM_WRITTEN_AS_CLASS", check_enum_in_class),
                           ("RELATIONSHIP_INSIDE_CLASS", check_relation_in_body),
                           ("INVALID_REALIZATION", check_realization)):
            found_extra = check(r["text"]) if dt == "CLASS" else []
            if found_extra:
                viol[(dt, lab)] += 1
                if len(examples[lab]) < 3:
                    examples[lab].append((r.get("diagram_id", "?"), found_extra[0][2]))
        for lab, check in (("USECASE_RELATION_CYCLE", check_usecase_cycle),
                           ("EXTEND_HAS_ACTOR", check_extend_with_actor)):
            found_extra = check(r["text"]) if dt == "USE_CASE" else []
            if found_extra:
                viol[(dt, lab)] += 1
                if len(examples[lab]) < 3:
                    examples[lab].append((r.get("diagram_id", "?"), found_extra[0][2]))
        if dt == "CLASS" and check_generalization_direction(r["text"]):
            viol[(dt, "REVERSED_GENERALIZATION")] += 1
            if len(examples["REVERSED_GENERALIZATION"]) < 3:
                examples["REVERSED_GENERALIZATION"].append(
                    (r.get("diagram_id", "?"), check_generalization_direction(r["text"])[0][2]))

    print("diagrams per type:", dict(per_type))
    print("diagrams where NO element was recognised (parser mismatch?):", dict(empty))
    for dt in per_type:
        print(f"\n{dt}: rule violations in clean data")
        for lab in RULE_LABELS + ["ANY", "REVERSED_GENERALIZATION", "MISSING_GENERALIZATION", "ENUM_WRITTEN_AS_CLASS",
                               "RELATIONSHIP_INSIDE_CLASS", "INVALID_REALIZATION",
                               "USECASE_RELATION_CYCLE", "EXTEND_HAS_ACTOR"]:
            n = viol[(dt, lab)]
            print(f"  {lab:30s} {n:6d}  ({100 * n / max(per_type[dt], 1):5.1f}%)")
    for lab, ex in examples.items():
        print(f"\nexamples for {lab}:")
        for did, msg in ex:
            print(f"  {did}: {msg}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
    else:
        _selftest(sys.argv[1])