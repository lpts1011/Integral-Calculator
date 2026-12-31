# Contributing

Bug reports, ideas and pull requests are welcome. Open an [issue](https://github.com/lpts1011/Integral-Calculator/issues/new/choose); for a wrong result, give the integral exactly as you typed it, the limits, what you expected, and whether you used the Mac app or the website.

## Set up

Python 3.13 or 3.14 and Node.js 20 or later. From the repository root:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r python/requirements-ci.txt "ruff>=0.17,<0.18"
python -m pip install --no-deps passagemath-giac==10.8.16
python -m pip install --no-deps --target python/build/fricas-wheel/runtime passagemath-fricas==10.8.16 passagemath-ecl==10.8.16
```

Giac and FriCAS are only for the Mac app, which works without them too. Then start one of these:

```sh
python desktop/integral_studio.py                      # the Mac app
python web/build.py --out web/dist                     # the website, then:
python web/tests/serve.py --port 8765                  # http://127.0.0.1:8765/
```

The first build of the site downloads Pyodide and checks it against `web/pyodide.lock.json`.

## Tests

```sh
ruff format --check . && ruff check .
(cd python && python run_tests.py)                     # the engine as the Mac app has it
python python/browser/run_tests.py                     # the engine as the browser has it
(cd desktop && python -m unittest discover -s tests)   # the Mac app, both modes
node --test web/tests/unit/*.mjs desktop/tests/*.mjs   # JavaScript
cd web/tests && npm ci && npx playwright install chromium
npx playwright test                                    # the website
npx playwright test -c canvas                          # the Canvas page, with both engines
```

GitHub runs all of these except the Mac app's own (`desktop/tests/*.py`) and the Canvas tests with its engine. Run those here before a release.

`PYTHON` names another Python for the browser tests. Safari's engine: `BROWSER=webkit npx playwright test -c canvas`.

## The engine

There is one engine, in `python/`. Fix a wrong answer there and both the app and the website have it. `python/browser/` holds the four modules that replace the desktop's of the same name, because a browser has no second process:

- `giac_process.py` and `fricas_session.py`: how these engines are reached.
- `symbolic_service.py`: runs work at once, within a time limit, instead of in a process of its own.
- `integral_dispatcher.py`: the order in which the engines are asked.

Whether an integral converges is decided in `convergence.py`, by theorems, and what they do not cover is reported as undecided. `endpoint_quadrature.py` gives the number that an exact value must agree with. Neither may guess: an answer of "I cannot tell" is right, a wrong value is not.

Two rules that sample the same points agree on the same mistake. So `landmarks.py` reads the place and width of narrow peaks from the formula, for every rule and for the check of antiderivatives, and `restated.py` moves an interval that is far away or tiny to 0 by exact arithmetic before anything is calculated.

Keep it to these. Add a regression test in `python/tests/`; most of them run with both engines (see the list in `python/browser/run_tests.py`).

## The Canvas page

`web/canvas/` is the only copy. On the website its integrals are solved in Web Workers. The Mac app serves the same files, and puts `desktop/canvas_port.js` before `web/compute.js`, which then takes its engines from `window.integralStudioPort(mode)`: a function that returns an object like a Worker, with `postMessage`, `onmessage`, `onerror` and `terminate`. The website itself has no such provider, looks for none and sends nothing anywhere.

After a change in `rust/`, run `tools/build_numerics.sh` and commit `web/canvas/numerics.wasm` with it.

## Text and vendored code

The program is in English only, and the engine's texts are in `python/locales/en.py`. `python/solving` and `python/numpy` are vendored: keep changes to them small and say why.

## Release

Versions are `MAJOR.MINOR.PATCH`, tags `vMAJOR.MINOR.PATCH`. The app and the website have the same version, in `VERSION`. Numbers below 2.0.0 belong to the [projects before](docs/VERSIONS.md) and are not used again.

1. Update `VERSION`, the README and [CHANGELOG.md](CHANGELOG.md), and open a pull request. It is squash-merged when the checks pass.
2. Build the app from the merged commit, with `python -m pip install pyinstaller==6.21.0` and `PYTHON_BIN="$PWD/.venv/bin/python" desktop/packaging/build_app.sh`. Test an unzipped copy with `--self-test report.json`.
3. Run the workflow **Website** by hand to publish the site, and check it. The tests run once, in the pull request: what is merged has the same files, so main and the website only look up that they passed (`already-tested.yml`), and test everything when they find nothing.
4. Create the release with the app and a ZIP of the sources.

By contributing, you agree that your work is released under the [GNU General Public License v3](LICENSE).
