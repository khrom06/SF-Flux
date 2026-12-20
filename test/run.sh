#!/bin/bash
# Offline checks of the blueprint (no Home Assistant needed). The decision tests (test/decision.py) and the end-to-end test (test/e2e/flux.mjs)
# need a Home Assistant: see the README.
set -uo pipefail
cd "$(dirname "$0")/.."
python3 test/check_blueprints.py || exit 1
python3 test/check_readme_template.py
