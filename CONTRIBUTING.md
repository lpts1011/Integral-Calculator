# Contributing

Thank you for helping with Integral Calculator. Bug reports, ideas and pull
requests are all welcome.

## Report a bug or ask for a feature

Open an [issue](https://github.com/lpts1011/Integral-Calculator/issues/new/choose)
and pick **Bug report** or **Feature request**. For a wrong result, give the
integral exactly as you typed it, the limits, and what you expected.

## Set up

Use Python 3.13 or 3.14 in a virtual environment:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r python/requirements-ci.txt "ruff>=0.17,<0.18"
cd python
python Integral_Calculator.py
```

## Before you open a pull request

From the repository root:

```sh
ruff format .
ruff check .
cd python && python run_tests.py
```

CI runs the same three checks on every pull request (`lint` and `python`).
On Linux without a display, run the tests with `QT_QPA_PLATFORM=offscreen`.

## How changes are made

- Work on a branch and open a pull request to `main`; it is squash-merged once
  the checks pass.
- Add a line to the `[Unreleased]` section of [CHANGELOG.md](CHANGELOG.md) for
  anything a user would notice.
- Every text the user sees goes in both `python/locales/en.py` and
  `python/locales/zh_cn.py`; a test checks that the two have the same keys.
- `python/solving` (the bundled symbolic library) and `python/numpy` are
  vendored. Keep changes to them small and say why in the pull request.
- Versions are `MAJOR.MINOR` and tags are `vMAJOR.MINOR`. A release pull request
  updates `VERSION`, the build scripts, the README and the CHANGELOG.

By contributing, you agree that your work is released under the
[MIT License](LICENSE).
