"""Write the Data Requirements that Component 1's SRS does not have.

Component 1 gives only functional (and non-functional) requirements. A class
diagram needs data requirements: the classes, attributes and relationships.
So before the class diagram is generated, Qwen writes them from the functional
requirements, in the fixed DR sentence style that srs_facts.py can read.
The user reviews and edits them in the web app, and then they are added to the SRS.
This also lets the SRS check (semantic_check.py) work for Component 1's SRS.

    python dr_extraction.py srs/calc_fr_only.txt
"""
import re
import sys

from srs_facts import expected_facts, read_drs

DR_PROMPT = """You are a software analyst.

Read the functional requirements below and write the data requirements for a UML class diagram.

Rules:
1. Write one requirement per line, numbered DR-01, DR-02, DR-03 ...
2. Use ONLY these sentence patterns (X, Y and Z are class names):
   - "X is an abstract class with a and b."
   - "A X has a, b and c."
   - "Y and Z are kinds of X."
   - "X is an enum with the values A, B, C."
   - "One X has many Y. Each Y belongs to exactly one X."
   - "One X has exactly one Y."
   - "A X contains many Y, and a Y cannot exist without its X."
   - "X is an interface with a m method. Y implements X."
3. Write each class name as ONE word in PascalCase, for example GPAReport, not "GPA Report".
4. Only include classes and relationships that the functional requirements support. Do not invent features.
5. Ignore non-functional requirements (speed, platforms, number of users).
6. Return ONLY the DR lines. No headings, no explanations.

Example (a different system, only to show the style):
DR-01: Person is an abstract class with a name and an email.
DR-02: Member and Librarian are kinds of Person.
DR-03: A Book has a title and an ISBN.
DR-04: One member has many loans. Each loan belongs to exactly one member.

Functional requirements:

{srs}
"""

DR_IN_REPLY = re.compile(r"^\s*(?:[-*]\s*)?DR-?\s*\d+\s*[:.)-]\s*(.+?)\s*$", re.I)


def has_drs(srs_text):
    """True if the SRS already has DR-xx lines."""
    return bool(read_drs(srs_text))


def clean_reply(reply):
    """Keep only the DR lines of Qwen's answer and number them again from DR-01."""
    texts = [m[1] for m in map(DR_IN_REPLY.match, reply.splitlines()) if m]
    return [f"DR-{i:02d}: {t}" for i, t in enumerate(texts, 1)]


def understood(dr_lines):
    """For the review box: which DR lines srs_facts.py can turn into facts.
    A line that is not understood is still sent to Qwen, but the SRS check cannot check it."""
    facts = expected_facts("\n".join(dr_lines))
    used = set()

    def walk(x):
        if isinstance(x, dict):
            for k, v in x.items():
                if k == "dr":
                    used.add(v)
                else:
                    walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
        elif isinstance(x, str) and re.fullmatch(r"DR-\d+", x):
            used.add(x)

    walk(facts)
    return [{"line": line, "understood": line.split(":")[0] in used} for line in dr_lines]


def derive_drs(srs_text, model, temperature=0.0):
    """Ask Qwen for the data requirements. Returns a list of 'DR-01: ...' lines."""
    from llm_client import ask                      # imported here, so the tests above need no LLM
    reply = ask(DR_PROMPT.replace("{srs}", srs_text.strip()), model=model, temperature=temperature)
    return clean_reply(reply)


def add_drs(srs_text, dr_lines):
    """The SRS with the (reviewed) data requirements added at the end."""
    return srs_text.rstrip() + "\n\nData Requirements\n" + "\n".join(dr_lines) + "\n"


if __name__ == "__main__":
    from llm_client import DEFAULT_MODEL
    srs = open(sys.argv[1], encoding="utf-8").read()
    if has_drs(srs):
        print("This SRS already has data requirements.")
    else:
        for row in understood(derive_drs(srs, DEFAULT_MODEL)):
            print(("ok  " if row["understood"] else "??  ") + row["line"])
