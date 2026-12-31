"""Writes the site's three files: the program, its loader and FriCAS's databases.

python pack.py DATA fricas.mjs fricas.wasm DIST WORK
"""

import gzip
import json
import shutil
import sys
from pathlib import Path

# browse.daase holds the documentation of the algebra, which nobody asks for here.
FILES = (
    "algebra/interp.daase",
    "algebra/operation.daase",
    "algebra/category.daase",
    "share/msgs/s2-us.msgs",
)
NO_DOCUMENTATION = b"(48 . 3957973021)".ljust(48) + b"NIL\n"


def main() -> None:
    data, loader, program, out = map(Path, sys.argv[1:5])
    # A few build paths are compiled in, and nothing uses them here. Another path of the same
    # length keeps the name of the builder's folder out of the site.
    work = sys.argv[5].encode()
    code = program.read_bytes().replace(work, b"/build".ljust(len(work), b"/"))
    out.mkdir(exist_ok=True)
    parts = {name: (data / name).read_bytes() for name in FILES}
    parts["algebra/browse.daase"] = NO_DOCUMENTATION
    # One line of JSON with the names and sizes, then the files one after the other.
    head = json.dumps([[name, len(content)] for name, content in parts.items()]).encode() + b"\n"
    for name, content in (
        ("fricas.data.gz", head + b"".join(parts.values())),
        ("fricas.wasm.gz", code),
    ):
        (out / name).write_bytes(gzip.compress(content, 9, mtime=0))
    shutil.copyfile(loader, out / "fricas.mjs")
    print({path.name: path.stat().st_size for path in sorted(out.iterdir())})


if __name__ == "__main__":
    main()
