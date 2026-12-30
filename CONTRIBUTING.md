# Working on Integral Studio Web

## Development

Use Python 3.13 or 3.14 in a virtual environment and Node.js 20 or later. Run the checks from the repository root.

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r python/requirements-ci.txt -c web/tests/parity-constraints.txt 'ruff>=0.17,<0.18'
ruff check .
ruff format --check .
(cd python && python3 -m unittest discover -s tests)
node --test web/tests/unit/*.mjs
(cd web/tests && npm ci && npx playwright install chromium && npm test)
```

The Playwright setup builds the site and calculates reference answers with this repository's Python engine. It uses `python3` by default. Set `PYTHON` or `PARITY_PYTHON` to override the interpreter. Browser tests cover offline updates, recovery, numerical results and mobile layouts. The test server uses port 8765.

Use the [web issue tracker](https://github.com/lpts1011/Integral-Studio-Web/issues) for browser problems. Include the version from the status bar, browser and operating system, expression, limits, selected method and expected result. For calculation fixes, add a regression case in `python/tests/` or `python/web_parity_cases.py`.

## Desktop parity and computation ports

Check behavior against Integral Studio in both modes. Include a round trip, an existing conflicting parameter, a bound using only a parameter and a non-x integration variable. Keep the previous calculator directly usable in Integral mode. The build packages one copy of MathLive, Pyodide and the Python engine for both workspaces.

The production build has no remote adapter, discovery request or endpoint. A future trusted deployment can install `window.integralStudioPort(mode)` before `compute.js` runs. It must synchronously return a fresh Worker-compatible object with `postMessage`, `onmessage`, `onerror` and `terminate`. A replacement worker starts a fresh session. Termination must cancel the outstanding computation and discard late replies.

- `integral` follows [worker.js](web/worker.js). After `{type:"init"}` it returns `{type:"ready",info}`. Each operation receives `{type,id,...fields}`.
- `canvas` follows [solver-worker.js](web/canvas/js/solver-worker.js). It sends `{type:"ready",labels,methods,engines}` at startup, then accepts `{id,name,args}`. Its extra engine and verification requests are in [solver.js](web/canvas/js/solver.js). The sheet reader stays local.
- Both return `{type:"reply",id,value}` or `{type:"failed",id,message}`. Keep calculations local until a user explicitly opts into a service. A future server must validate allowed operations, inputs and resource limits independently. Never expose Python module dispatch directly to clients.

## Publish a web release

1. Update `VERSION` using two numbers such as `8.3`. Update the README and move the changes into a dated section in CHANGELOG.md. The desktop project has its own version numbers.
2. Open a pull request. Wait for lint, Python and browser checks, then squash merge it. GitHub Actions builds a fresh site on main and deploys it to GitHub Pages.
3. Check the live version, a calculation with a graph, and an offline reload. The Pages workflow can also be run manually.
4. Create a GitHub release on the tested commit with a matching tag such as `v8.3` and the dated changelog entry. Attach the static site archive from the Pages build. Preserve the directory structure when serving it over HTTPS or localhost.

Keep the Pyodide lock file and parity constraints in sync when updating scientific libraries. The service worker uses the application version and file hashes to refresh the page and a separate Pyodide cache for the pinned runtime.

## Canvas graph engine

The Rust sources and prebuilt `web/canvas/numerics.wasm` come from [IntegralCanvas 2.0](https://github.com/lpts1011/IntegralCanvas/tree/v2.0). With Rust and the wasm32-unknown-unknown target installed, run `tools/build_numerics.sh` from the repository root to rebuild offline. Commit the binary alongside any source changes. Run `node --test web/tests/unit/numerics.test.mjs` to compare the geometry against the JavaScript fallback. The browser tests cover local storage migration, cached graph selection, blocked Wasm and offline drawing.
