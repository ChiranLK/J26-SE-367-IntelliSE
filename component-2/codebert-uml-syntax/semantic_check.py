"""Semantic validation: does the class diagram match the SRS data requirements?

    expected facts  <- srs_facts.py   (from the DR sentences)
    actual facts    <- diagram_facts() (from the PlantUML, with uml_parser.py)
    compare         -> problems, each with the DR number and a concrete fix

    python semantic_check.py srs/gpa_demo_final.txt outputs/web/web_CLASS_r1.puml
"""
import re
import sys

from class_rules import class_keywords
from srs_facts import expected_facts, key
from uml_parser import ARROW, END

# like REL in uml_parser.py, but it also keeps the two multiplicities
REL_M = re.compile(rf'^\s*(?P<a>{END})\s*(?:"(?P<ma>[^"]*)"\s*)?(?P<arrow>{ARROW})\s*'
                   rf'(?:"(?P<mb>[^"]*)"\s*)?(?P<b>{END})\s*(?::\s*(?P<label>.*))?$')


def many_or_one(mult):
    if not mult:
        return None
    return "many" if "*" in mult or "n" in mult.lower() else "one"


def diagram_facts(puml):
    """{'kinds': {key: 'class'/'abstract'/'interface'/'enum'}, 'edges': [...]}"""
    kinds = {key(name): kind for name, kind in class_keywords(puml).items()}
    edges = []
    for line in puml.splitlines():
        m = REL_M.match(line.strip())
        if not m or not ("-" in m["arrow"] or "." in m["arrow"]):
            continue
        a, b, arrow = m["a"].strip('"'), m["b"].strip('"'), m["arrow"]
        edge = {"a": a, "b": b, "ma": many_or_one(m["ma"]), "mb": many_or_one(m["mb"]),
                "line": line.strip()}
        if arrow.startswith("<|") or arrow.endswith("|>"):
            parent, child = (a, b) if arrow.startswith("<|") else (b, a)
            edge.update(type="realization" if "." in arrow else "generalization", parent=parent, child=child)
        elif arrow.startswith("*") or arrow.endswith("*"):
            whole, part = (a, b) if arrow.startswith("*") else (b, a)
            edge.update(type="composition", whole=whole, part=part)
        else:
            edge.update(type="association")
        edges.append(edge)
    return {"kinds": kinds, "edges": edges}


def between(edges, x, y):
    return [e for e in edges if {key(e["a"]), key(e["b"])} == {key(x), key(y)}]


def mult_text(m):
    return "1" if m == "one" else "0..*"


def check_semantics(srs_text, puml):
    """Returns (label, dr, message). Empty list = the diagram covers every DR."""
    exp, act = expected_facts(srs_text), diagram_facts(puml)
    kinds, edges = act["kinds"], act["edges"]
    problems = []

    def problem(label, dr, msg):
        problems.append((label, dr, f"{dr}: {msg}"))

    # 1. classes and their kind
    for k, c in exp["classes"].items():
        if k not in kinds:
            problem("MISSING_CLASS", c["dr"], f"the SRS needs a class {c['name']}, but the diagram has none")
    for k, dr in exp["abstract"].items():
        if kinds.get(k) not in (None, "abstract"):
            problem("NOT_ABSTRACT", dr, f'{exp["classes"][k]["name"]} must be declared as "abstract class"')
    for k, dr in exp["interfaces"].items():
        if kinds.get(k) not in (None, "interface"):
            problem("NOT_INTERFACE", dr, f'{exp["classes"][k]["name"]} must be declared as "interface"')
    for k, e in exp["enums"].items():
        if kinds.get(k) not in (None, "enum"):
            problem("NOT_ENUM", e["dr"], f'{exp["classes"][k]["name"]} must be declared as "enum" '
                                         f'with the values {", ".join(e["values"])}')

    # 2. inheritance and interfaces
    for f in exp["inherits"]:
        found = between(edges, f["child"], f["parent"])
        if any(e["type"] == "generalization" and key(e["parent"]) == key(f["parent"]) for e in found):
            continue
        what = "is drawn the wrong way" if found else "is missing"
        problem("WRONG_INHERITANCE", f["dr"], f'{f["child"]} is a kind of {f["parent"]}, but the inheritance '
                                              f'{what}. Write: {f["parent"]} <|-- {f["child"]}')
    for f in exp["implements"]:
        found = between(edges, f["cls"], f["iface"])
        if any(e["type"] == "realization" and key(e["parent"]) == key(f["iface"]) for e in found):
            continue
        what = "is drawn the wrong way" if found else "is missing"
        problem("WRONG_REALIZATION", f["dr"], f'{f["cls"]} implements {f["iface"]}, but the realization '
                                              f'{what}. Write: {f["iface"]} <|.. {f["cls"]}')

    # 3. composition
    for f in exp["compositions"]:
        found = between(edges, f["whole"], f["part"])
        if any(e["type"] == "composition" and key(e["whole"]) == key(f["whole"]) for e in found):
            continue
        what = "is not a composition" if found else "is missing"
        problem("WRONG_COMPOSITION", f["dr"], f'a {f["part"]} cannot exist without its {f["whole"]}, but the link '
                                              f'{what}. Write: {f["whole"]} "1" *-- "0..*" {f["part"]}')

    # 4. associations and multiplicities
    for f in exp["associations"]:
        found = [e for e in between(edges, f["a"], f["b"]) if e["type"] in ("association", "composition")]
        fix = f'{f["a"]} "{mult_text(f["a_mult"])}" -- "{mult_text(f["b_mult"])}" {f["b"]}'
        if not found:
            problem("MISSING_ASSOCIATION", f["dr"], f'{f["a"]} and {f["b"]} must be linked. Write: {fix}')
            continue
        e = found[0]
        got = (e["ma"], e["mb"]) if key(e["a"]) == key(f["a"]) else (e["mb"], e["ma"])
        if got != (f["a_mult"], f["b_mult"]):
            problem("WRONG_MULTIPLICITY", f["dr"], f'the SRS says {f["a_mult"]} {f["a"]} to {f["b_mult"]} {f["b"]}, '
                                                   f'but the diagram has "{e["line"]}". Write: {fix}')
    return problems


if __name__ == "__main__":
    srs, puml = (open(p, encoding="utf-8").read() for p in sys.argv[1:3])
    found = check_semantics(srs, puml)
    for label, dr, msg in found:
        print(f"{label:22} {msg}")
    print(f"\n{len(found)} problem(s)")
