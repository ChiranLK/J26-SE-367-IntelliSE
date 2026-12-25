
import re

from uml_parser import clean_name, endpoint_kind, kind_lookup, parse


def _usecase_relationships(elements, relations):
    kinds = kind_lookup(elements)
    problems = []
    for r in relations:
        ka, kb = endpoint_kind(r["a"], kinds), endpoint_kind(r["b"], kinds)
        if ka is None or kb is None:
            continue        
        pair = {ka, kb}
        msg = None
        if r["kind"] == "include_extend" and "actor" in pair:
            msg = "<<include>>/<<extend>> may only connect two use cases"
        elif r["kind"] == "generalization" and pair == {"actor", "usecase"}:
            msg = "an actor cannot generalize a use case (or vice versa)"
        elif r["kind"] == "association" and ka == kb == "actor":
            msg = "two actors may not be associated (only generalization)"
        elif r["kind"] == "association" and ka == kb == "usecase":
            msg = "two use cases need <<include>>, <<extend>> or generalization, not a plain association"
        if msg:
            problems.append(("INVALID_USECASE_RELATIONSHIP", r["line"], msg))
    return problems


def check_usecase_cycle(text: str):
    """<<include>>/<<extend>> in both directions (A -> B and B -> A), or a use case linked to itself."""
    _, relations = parse(text)
    problems, seen = [], {}
    for r in relations:
        if r["kind"] != "include_extend":
            continue
        a, b = clean_name(r["a"]), clean_name(r["b"])
        if r["arrow"].startswith("<"):
            a, b = b, a                                  
        if a == b:
            problems.append(("USECASE_RELATION_CYCLE", r["line"], f"'{r['a']}' is linked to itself"))
        elif (b, a) in seen:
            problems.append(("USECASE_RELATION_CYCLE", r["line"],
                             f"'{r['a']}' and '{r['b']}' point to each other (see line {seen[(b, a)]}); keep only one direction"))
        seen.setdefault((a, b), r["line"])
    return problems


EXTEND = re.compile(r"<<\s*extends?\s*>>", re.I)


def check_extend_with_actor(text: str):
    """An extending use case runs only when its condition happens, so no actor starts it.
        Show Error Message ..> Add Module Result : <<extend>>
        Student --> Show Error Message                  <- flagged
    NOT used in the validator: 113 of 588 real ModelSet use case diagrams (19.2%)
    connect an actor to an extending use case, so this is a style, not a UML error.
    Returns (label, line, message)."""
    elements, relations = parse(text)
    kinds = kind_lookup(elements)
    extending = set()
    for r in relations:
        if r["kind"] == "include_extend" and EXTEND.search(r["label"] or ""):
            extending.add(clean_name(r["b"] if r["arrow"].startswith("<") else r["a"]))
    problems = []
    for r in relations:
        if r["kind"] != "association":
            continue
        ka, kb = endpoint_kind(r["a"], kinds), endpoint_kind(r["b"], kinds)
        uc = r["b"] if ka == "actor" else r["a"] if kb == "actor" else None
        if uc and clean_name(uc) in extending:
            problems.append(("EXTEND_HAS_ACTOR", r["line"],
                             f"'{uc}' extends another use case, so no actor should start it directly"))
    return problems