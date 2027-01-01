#!/usr/bin/env bash
# Contrôles locaux et GitHub Actions avant la création des conteneurs.
set -euo pipefail
cd "$(dirname "$0")/.."
python3 tools/preflight.py
python3 -m compileall -q tools
for script in tools/check*.sh; do bash -n "$script"; done
for script in tools/start-router.sh tools/automation-cli.sh; do sh -n "$script"; done
ansible-playbook -i localhost, --syntax-check tools/transit.yml
python3 -m unittest discover -s tools -v
