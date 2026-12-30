"""Chooses FriCAS's modules for the site and writes the C table of their initializers.

    python modules.py SOURCES INTERPRETER_LIST OUT

FriCAS has some 1400 modules of algebra. The site gets those that 558 test integrals
and as many limits loaded (traced.txt), the integration packages, those that export
what the calculator calls, and everything these refer to.
"""

import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PACKAGES = (
    "INT|DEF|ELEM|RAT|TRANS|ALG|RDE|LODO|LAPL|LIMITPS|EFSTRUC|FSPECF|LF$|LIOUV|TRIGM|SIGNEF|FS2"
    "|EXPEXP|UPXS|PRIM|GENU"
)


# What the calculator calls by name: FriCAS picks the package by the types it meets.
CALLED = ("integrate", "limit", "unparse")


def closed_set(folder: Path) -> list[str]:
    texts = {path.stem: path.read_text(errors="replace") for path in folder.glob("*.lsp")}
    owner: dict[str, str] = {}
    for module, text in texts.items():
        names = re.findall(r"MAKEPROP '\|([^|]+)\| '(?:\|infovec\||NILADIC)", text)
        names += re.findall(r"\(NOTINLINE \|([^|;]+);\|\)", text)
        for name in names:
            owner.setdefault(name, module)
    found = set((HERE / "traced.txt").read_text().split())
    found |= {module for module in texts if re.match(f"({PACKAGES})", module)}
    # A database starts with the place of its index: ((name . place) ...).
    data = (folder.parents[1] / "target/algebra/operation.daase").read_text(errors="replace")
    index = data[int(re.search(r"\d+", data)[0]) :]
    places = {name: int(at) for name, at in re.findall(r"\(\|?([^\s|()]+)\|? \. (\d+)\)", index)}
    for name in CALLED:
        end = min((at for at in places.values() if at > places[name]), default=len(data))
        entry = data[places[name] : end]
        found |= {owner[used] for used in re.findall(r"\|([^|]+)\|", entry) if used in owner}
    todo = list(found)
    while todo:
        module = todo.pop()
        used = re.findall(r"\|([A-Z][A-Za-z0-9]*&?)\|", texts[module])
        near = {owner[name] for name in used if name in owner}
        near |= {f"{name}-" for name in near | {module} if f"{name}-" in texts}
        todo += near - found
        found |= near
    return sorted(found)


def c_name(module: str) -> str:
    return "fri_" + "".join(
        c if c.isalnum() else "_m" if c == "-" else f"_{ord(c):X}" for c in module
    )


def main() -> None:
    sources, interpreter, out = map(Path, sys.argv[1:])
    first = [Path(line.split("\t")[1]).stem for line in interpreter.read_text().splitlines()]
    algebra = [*closed_set(sources / "pre-generated/src/algebra"), "exposed"]
    lines = ["#include <ecl/ecl.h>"]
    lines += [f"extern void {c_name(name)}(cl_object);" for name in first + algebra]
    lines += ["typedef struct {const char *name; void (*init)(cl_object);} module;"]
    for table, names in (("interpreter", first), ("algebra", algebra)):
        rows = "".join(f'{{"{name}",{c_name(name)}}},\n' for name in names)
        lines += [f"static module {table}[] = {{\n{rows}{{0,0}}}};"]
    (out / "modules.h").write_text("\n".join(lines) + "\n")
    (out / "algebra.txt").write_text("\n".join(algebra) + "\n")
    print(len(algebra), "modules of algebra")


if __name__ == "__main__":
    main()
