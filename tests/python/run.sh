#!/bin/sh
# Python tests, with the interpreter in $PYTHON (it needs numpy and mpmath).
cd "$(dirname "$0")/../.." && PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=python:engine:tests/python \
  exec "${PYTHON:-python3}" -m unittest discover -s tests/python "$@"
