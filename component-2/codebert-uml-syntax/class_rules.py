
import re
from collections import Counter

from uml_parser import ARROW, CLASS_DECL, END, REL, class_bodies, clean_name, display_name, parse


ATTR = re.compile(r"^[+\-#~]?\s*(\w+)\s*:\s*([\w.]+(?:\s*<\s*\w+\s*>)?(?:\[\])?)\s*$")


def check_attribute_refs(text: str):
    """Class diagrams: an attribute typed with another class of the diagram
    ('customer : Customer', 'seats : List<Seat>') while the two classes have no
    relationship line. In UML that link should be drawn as an association.
    Returns (label, line, message, owner, attribute, target, many)."""
    elements, relations = parse(text)
    classes = {e["ref"].strip('"') for e in elements if e["kind"] == "class"}
    linked_pairs = {frozenset((clean_name(r["a"]), clean_name(r["b"]))) for r in relations}

    problems = []
    for owner, lines in class_bodies(text).items():
        for no, line in lines:
            m = ATTR.match(line)
            if not m:
                continue
            typ = m.group(2)
            inner = re.search(r"<\s*(\w+)\s*>", typ)       # List<Seat> -> Seat
            many = bool(inner) or typ.endswith("[]")
            target = inner.group(1) if inner else typ.rstrip("[]")
            if target in classes and target != owner and \
                    frozenset((clean_name(owner), clean_name(target))) not in linked_pairs:
                problems.append(("ATTRIBUTE_INSTEAD_OF_ASSOCIATION", no,
                                 f"'{line}' in {owner} refers to class {target}, but there is no association line",
                                 owner, line, target, many))
    return problems


def class_keywords(text: str):
    """name -> 'class', 'abstract', 'interface' or 'enum'."""
    kinds = {}
    for line in text.split("\n"):
        m = CLASS_DECL.match(line.strip())
        if m:
            kw = m.group("kw").lower()
            kw = "abstract" if kw.startswith("abstract") else kw
            kinds[clean_name(m.group("alias") or m.group("name"))] = kw
    return kinds


def check_generalization_direction(text: str):
    _, relations = parse(text)
    kinds = class_keywords(text)

    problems = []
    for r in relations:
        if r["kind"] != "generalization" or r["parent"] not in kinds or r["child"] not in kinds:
            continue
        if kinds[r["child"]] in ("abstract", "interface") and kinds[r["parent"]] == "class":
           
            a, b = display_name(r["a"]), display_name(r["b"])
            parent, child = (a, b) if r["arrow"].startswith("<|") else (b, a)
            what = "an interface" if kinds[r["child"]] == "interface" else "abstract"
            problems.append(("REVERSED_GENERALIZATION", r["line"],
                             f"the generalization direction looks reversed: {child} is {what} "
                             f"but is drawn as the child of the normal class {parent}"))
    return problems


IS_A = re.compile(r"^\s*(is\s+an?|is\s+a\s+kind\s+of|is\s+a\s+type\s+of|kind\s+of|type\s+of|"
                  r"extends|inherits(\s+from)?|subclass(\s+of)?|specializ\w*|generaliz\w*)\s*$", re.I)

BARE_IS = re.compile(r"^\s*(is|are)\s*$", re.I)


def check_missing_generalization(text: str):
    """Inheritance drawn as an association labelled "is a" / "extends" / "kind of" ...
        e.g. Person "1" -- "0..*" Student : is a      -> Person <|-- Student
    (An abstract class with no subclass is NOT flagged: ModelSet has 11 such
    diagrams, mostly library classes or unfinished models, and Qwen would
    invent a subclass to "fix" it.)"""
    _, relations = parse(text)
    kinds = class_keywords(text)
    is_a = [r for r in relations if r["kind"] == "association" and IS_A.match(r["label"] or "")]
   
    for r in relations:
        if r["kind"] == "association" and BARE_IS.match(r["label"] or "") and \
                {kinds.get(clean_name(r["a"])), kinds.get(clean_name(r["b"]))} & {"abstract", "interface"}:
            is_a.append(r)

    count = Counter()
    for r in is_a:
        count[clean_name(r["a"])] += 1
        count[clean_name(r["b"])] += 1

    problems = []
    for r in is_a:
        a, b = display_name(r["a"]), display_name(r["b"])
        ka, kb = kinds.get(clean_name(a)), kinds.get(clean_name(b))
        if kb in ("abstract", "interface") and ka not in ("abstract", "interface"):
            parent, child = b, a
        elif ka in ("abstract", "interface") or count[clean_name(a)] >= count[clean_name(b)]:
            parent, child = a, b
        else:
            parent, child = b, a
        arrow = "<|.." if kinds.get(clean_name(parent)) == "interface" else "<|--"
        problems.append(("MISSING_GENERALIZATION", r["line"],
                         f"inheritance is written as an association; write it as \"{parent} {arrow} {child}\""))

    return sorted(problems, key=lambda p: p[1])


def check_enum_in_class(text: str):
    """'class Grade { enum { A, B, C } }' - an enum written inside a class.
    PlantUML draws it, but Grade is then a normal class. It must be 'enum Grade'.
    Returns (label, line, message)."""
    problems = []
    for owner, lines in class_bodies(text).items():
        for no, line in lines:
            m = re.match(r"^enum\s*\{?\s*([^}]*)\}?\s*$", line.strip(), re.I)
            if m:
                values = [v.strip() for v in re.split(r"[,\s]+", m.group(1)) if v.strip()]
                problems.append(("ENUM_WRITTEN_AS_CLASS", no,
                                 f"{owner} is a list of fixed values, so it must be declared as "
                                 f"\"enum {owner}\" with values {', '.join(values)}"))
    return problems


# "..> Course : uses" written inside a class, without the class name in front
ARROW_FIRST = re.compile(rf"^(?P<arrow>{ARROW})\s*(?P<b>{END})\s*(?::\s*(?P<label>.*))?$")


def check_relation_in_body(text: str):
    """A relationship line written INSIDE a class block:
        class Visit {
          VisitStatus "1" -- "0..*" Visit : has      <- PlantUML shows this as text
        }
    Returns (label, line, message)."""
    problems = []
    for owner, lines in class_bodies(text).items():
        for no, line in lines:
            # check "..> Course" first: REL would read the ".." as a class name
            m = ARROW_FIRST.match(line)
            # the arrow needs 2+ '-' or '.': "-username" would otherwise read as the arrow "-u" (up)
            if m and sum(ch in "-." for ch in m.group("arrow")) >= 2:
                moved = f"{owner} {line}"
            else:
                m = REL.match(line)
                if not m or len(m.group("arrow")) < 2 or not ("-" in m.group("arrow") or "." in m.group("arrow")):
                    continue
                moved = line
            problems.append(("RELATIONSHIP_INSIDE_CLASS", no,
                             f"a relationship is written inside class {owner}; write it after all the "
                             f"class blocks as \"{moved}\""))
    return problems


def check_realization(text: str):
    _, relations = parse(text)
    kinds = class_keywords(text)
    src_lines = text.split("\n")
    problems = []
    for r in relations:
        if r["kind"] != "generalization" or "." in r["arrow"]:
            continue
        if CLASS_DECL.match(src_lines[r["line"] - 1].strip()):
            continue    # "class Student implements Notifiable" - the keyword is fine
        if kinds.get(r["parent"]) == "interface" and kinds.get(r["child"]) in ("class", "abstract"):
            arrow = r["arrow"].replace("-", ".")
            fixed = f'{display_name(r["a"])} {arrow} {display_name(r["b"])}'
            problems.append(("INVALID_REALIZATION", r["line"],
                             f"a class implements an interface with a solid arrow; write it as \"{fixed}\""))
    return problems



def check_class_extras(text: str):

    return (check_generalization_direction(text) + check_missing_generalization(text)
            + check_enum_in_class(text) + check_relation_in_body(text) + check_realization(text))