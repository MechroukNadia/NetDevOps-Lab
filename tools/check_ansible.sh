#!/usr/bin/env bash
# Depuis la racine du dépôt, sur la maquette dédiée et sans autre intervention.
set -euo pipefail
export ANSIBLE_NOCOLOR=1
umask 077
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
play=(ansible-playbook -i localhost, tools/transit.yml)

snapshot() {
    local router
    for router in r1 r2; do
        docker exec "clab-netdevops-$router" vtysh -c 'show running-config' > "$work/$router.$1"
    done
}

compare() {
    local router
    for router in r1 r2; do
        cmp "$work/$router.$1" "$work/$router.$2"
    done
}

snapshot before
if "${play[@]}" --check -e '{"ospf_costs":{"r1":20,"r2":0}}' > "$work/invalid" 2>&1; then
    echo "Un coût nul a été accepté" >&2
    exit 1
fi
grep -Fq 'Coûts OSPF invalides' "$work/invalid" || { cat "$work/invalid"; exit 1; }
echo 'Validation YAML OK : coût nul rejeté'

"${play[@]}" --check --diff
snapshot preview
compare before preview
echo 'Prévisualisation OK : aucune modification des routeurs'

"${play[@]}" --diff
snapshot first
python3 - "$work" <<'PY'
from pathlib import Path
import re
import sys
import yaml

costs = yaml.safe_load(Path("tools/costs.yml").read_text())["ospf_costs"]
for router, port in (("r1", "eth2"), ("r2", "eth1")):
    config = (Path(sys.argv[1]) / (router + ".first")).read_text()
    section = re.findall(rf"^interface {port}\n((?:[ \t]+.*\n)+)", config, re.M)
    expected = f"ip ospf cost {costs[router]}"
    if len(section) != 1 or [s.strip() for s in section[0].splitlines()
                             if s.strip().startswith("ip ospf cost ")] != [expected]:
        raise SystemExit(f"{router}/{port} : coût actif incorrect")
    fragment = Path(f"generated/{router}.conf").read_text().splitlines()
    if fragment != [f"interface {port}", f" {expected}", "exit"]:
        raise SystemExit(f"{router} : fragment Jinja2 incorrect")
    print(f"{router}/{port} OK : {expected}")
PY

"${play[@]}" | tee "$work/second.log"
grep -Eq '^localhost +: .*changed=0 +unreachable=0 +failed=0( |$)' "$work/second.log"
snapshot second
compare first second
echo 'T04 OK : changed=0 et configurations FRR identiques sur R1 et R2'
