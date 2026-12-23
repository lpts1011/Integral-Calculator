#!/bin/sh
# Double-click to start IntegralCanvas.
cd "$(dirname "$0")" && exec python3 serve.py --open
