# FriCAS for the browser

`dist/` is FriCAS 1.3.12 on ECL 26.5.5 (with its GMP and garbage collector), compiled for this
site to WebAssembly with Emscripten 4.0.12:

- `fricas.wasm.gz`: the interpreter and 823 of FriCAS's 1393 modules of algebra, those that
  integrals and limits can need (`build/modules.py`)
- `fricas.data.gz`: FriCAS's databases and messages, without its documentation
- `fricas.mjs`: Emscripten's loader

`index.mjs` starts it. FriCAS and ECL are not changed. What this site adds is in `build/`.

## Source

| Archive | SHA-256 |
|---|---|
| [fricas-1.3.12-full.tar.bz2](https://github.com/fricas/fricas/releases/tag/1.3.12) | `33201f9f56c20b1266d38f5290efe7486a38422ea90f707f0345f6a589e31c8d` |
| [ecl-26.5.5.tgz](https://ecl.common-lisp.dev/static/files/release/ecl-26.5.5.tgz) | `a01a5bcda8c5b73e59dda3494fd13e5fec5db6aa1dad782c3cc3bb57f1633435` |
| [wasm-binaries-arm64.tar.xz](https://storage.googleapis.com/webassembly/emscripten-releases-builds/mac/209b886304498eff50dd835850dc5715803401ed/wasm-binaries-arm64.tar.xz), the tools for a Mac with Apple silicon | `853dff1a8451b54ff7cdd95f923851dd9b58ab36873b7b600d16243a5fb6d907` |

Put them in an empty folder whose path has no spaces and run `build/build.sh FOLDER`. It takes
about ten minutes on a Mac and writes `dist/`. A changed ECL or GMP can be used by replacing its
archive.

## Licenses

FriCAS is under a BSD license (`LICENSES/fricas_web_bsd_license.txt`), ECL and GMP under the GNU Lesser
General Public License (`LICENSES/ecl_lgpl_license.txt`), and the garbage collector under its own
permissive license (at the end of the same file).
