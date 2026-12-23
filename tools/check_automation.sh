#!/usr/bin/env bash
# Lancer sur la maquette dédiée après check_lab.sh, depuis la racine du dépôt.
set -euo pipefail
umask 077
work=$(mktemp -d)
installed=()
cleanup() {
    local rc=$?
    for router in "${installed[@]}"; do
        docker exec "clab-netdevops-$router" rm -f /run/automation.pub || rc=1
    done
    rm -rf -- "$work"
    exit "$rc"
}
trap cleanup EXIT
ssh-keygen -q -t ed25519 -N '' -f "$work/id"

# La console Docker fournit une mesure indépendante de la session SSH.
snapshot() {
    docker exec "clab-netdevops-$1" vtysh -c 'show running-config' |
        awk -v port="$2" '/^interface / {active=($2==port); if(active) found=1}
            /^(exit|!)/ {active=0} active {print} END {exit !found}'
}

for router in r1 r2; do
    if [[ $router == r1 ]]; then
        address=172.28.42.11 port=eth2
    else
        address=172.28.42.12 port=eth1
    fi
    snapshot "$router" "$port" > "$work/$router.before"
    hostkey=$(docker exec "clab-netdevops-$router" cat /run/lab_host.pub)
    printf '%s %s\n' "$address" "$hostkey" >> "$work/known_hosts"
    docker exec -i "clab-netdevops-$router" sh -ec \
        'set -C; cat > /run/automation.pub; chmod 644 /run/automation.pub' < "$work/id.pub"
    installed+=("$router")
done

for mode in read trial simulate-failure; do
    rc=0
    python3 tools/ospf.py --key "$work/id" --known-hosts "$work/known_hosts" \
        --mode "$mode" > "$work/report.json" || rc=$?
    cat "$work/report.json"
    snapshot r1 eth2 > "$work/r1.after"
    snapshot r2 eth1 > "$work/r2.after"
    for router in r1 r2; do
        cmp "$work/$router.before" "$work/$router.after"
    done
    expected=0
    if [[ $mode == simulate-failure ]]; then expected=2; fi
    if (( rc != expected )); then
        echo "Code de retour inattendu pour $mode : $rc au lieu de $expected" >&2
        exit 1
    fi
    echo "$mode OK : configuration de transit identique sur R1 et R2"
done
