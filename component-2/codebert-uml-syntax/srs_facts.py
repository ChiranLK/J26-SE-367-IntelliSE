"""Read the Data Requirements of an SRS and turn them into "expected facts".

The SRS must use the simple DR sentence style of our demo SRS files, e.g.
    DR-01: User is an abstract class with a name and an email.
    DR-02: Student and Lecturer are kinds of User.
    DR-05: Grade is an enum with the values A, B, C, D, F.
    DR-08: One module has many results. Each result is for exactly one module.
    DR-09: A semester contains many results, and a result cannot exist without its semester.
    DR-12: Printable is an interface with a print method. GPAReport implements Printable.

    python srs_facts.py srs/gpa_demo_final.txt
"""
import json
import re
import sys

DR_LINE = re.compile(r"^\s*(DR-\d+)\s*:\s*(.*)$")


def key(name):
    """'GPA Report', 'gpaReport', 'GPAReport' -> 'gpareport' (used for comparing names)."""
    return re.sub(r"[^a-z0-9]", "", name.lower())


def read_drs(srs_text):
    """{'DR-01': 'User is an abstract class ...', ...} (lines that continue a DR are joined)."""
    drs, current = {}, None
    for line in srs_text.splitlines():
        m = DR_LINE.match(line)
        if m:
            current = m.group(1)
            drs[current] = m.group(2).strip()
        elif current and line.strip() and not re.match(r"^\s*\d+\.\s", line):
            drs[current] += " " + line.strip()
        else:
            current = None
    return drs


def sentences(text):
    return [s.strip() for s in re.split(r"[.;]\s*|,\s*and\s+", text) if s.strip()]


def split_names(text):
    """'Student, Lecturer and Admin' -> ['Student', 'Lecturer', 'Admin']"""
    return [n.strip() for n in re.split(r",|\band\b", text) if n.strip()]


def expected_facts(srs_text):
    facts = {"classes": {}, "abstract": {}, "interfaces": {}, "enums": {},
             "inherits": [], "implements": [], "associations": [], "compositions": []}
    drs = read_drs(srs_text)

    def add_class(name, dr):
        facts["classes"].setdefault(key(name), {"name": name, "dr": dr})

    # pass 1: class names, types, inheritance, enums, interfaces
    for dr, text in drs.items():
        for s in sentences(text):
            if m := re.match(r"^(?:an? )?(\w+) is an abstract class", s, re.I):
                add_class(m[1], dr)
                facts["abstract"][key(m[1])] = dr
            elif m := re.match(r"^(\w+) is an interface", s, re.I):
                add_class(m[1], dr)
                facts["interfaces"][key(m[1])] = dr
            elif m := re.match(r"^(\w+) is an enum with the values (.+)$", s, re.I):
                add_class(m[1], dr)
                facts["enums"][key(m[1])] = {"values": split_names(m[2]), "dr": dr}
            elif m := re.match(r"^([\w ,]+?) (?:are|is) (?:kinds?|a kind) of (\w+)$", s, re.I):
                add_class(m[2], dr)
                for child in split_names(m[1]):
                    add_class(child, dr)
                    facts["inherits"].append({"child": child, "parent": m[2], "dr": dr})
            elif m := re.match(r"^(\w+) implements (\w+)$", s, re.I):
                add_class(m[1], dr)
                facts["implements"].append({"cls": m[1], "iface": m[2], "dr": dr})
            elif m := re.match(r"^(?:[Aa]n? )?(?!One\b|Each\b)([A-Z]\w*) has ", s):  # "(A) Module has a code ..."
                add_class(m[1], dr)

    known = facts["classes"]

    def class_of(word):
        """'results' -> 'Result' when Result is a known class."""
        for k in (key(word), key(word)[:-1], key(word)[:-2]):        # results, result, classes
            if k in known:
                return known[k]["name"]
        return None

    def add_assoc(a, a_mult, b, b_mult, dr):
        a, b = class_of(a), class_of(b)
        if not a or not b:
            return
        pair = {key(a), key(b)}
        taken = [{key(x["a"]), key(x["b"])} for x in facts["associations"]]
        taken += [{key(x["whole"]), key(x["part"])} for x in facts["compositions"]]
        if pair in taken:
            return                                      # the first sentence about a pair wins
        facts["associations"].append({"a": a, "a_mult": a_mult, "b": b, "b_mult": b_mult, "dr": dr})

    # pass 2: relationships between the known classes
    for dr, text in drs.items():
        whole_part = "cannot exist without" in text.lower()
        for s in sentences(text):
            if m := re.match(r"^(?:one|an?) (\w+) (?:contains|is made of) many (\w+)", s, re.I):
                whole, part = class_of(m[1]), class_of(m[2])
                if whole and part:
                    if whole_part:
                        facts["compositions"].append({"whole": whole, "part": part, "dr": dr})
                    else:
                        add_assoc(m[1], "one", m[2], "many", dr)
            elif m := re.match(r"^one (\w+) \w+ many (\w+)$", s, re.I):         # One module has many results
                add_assoc(m[1], "one", m[2], "many", dr)
            elif m := re.match(r"^one (\w+) \w+ exactly one (\w+)$", s, re.I):  # One student has exactly one GPAReport
                add_assoc(m[1], "one", m[2], "one", dr)
            elif m := re.match(r"^each (\w+) has one (\w+)$", s, re.I):          # Each result has one Grade
                add_assoc(m[1], "many", m[2], "one", dr)
    return facts


if __name__ == "__main__":
    print(json.dumps(expected_facts(open(sys.argv[1], encoding="utf-8").read()), indent=2))
