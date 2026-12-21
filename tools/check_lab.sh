#!/usr/bin/env bash
# Contrôles en lecture seule après le déploiement de netdevops.clab.yml.
set -euo pipefail

run() {
    local node=$1
    shift
    docker exec "clab-netdevops-$node" "$@"
}

neighbor() {
    run "$1" vtysh -c 'show ip ospf neighbor' |
        awk -v peer="$2" '$1 == peer && tolower($0) ~ /full/ {ok=1} END {exit !ok}'
}

route() {
    run "$1" vtysh -c 'show ip route ospf' |
        awk -v net="$2" -v hop="$3" '$1 ~ /^O>\*/ && $2 == net && index($0, "via " hop ",") {ok=1} END {exit !ok}'
}

converged() {
    neighbor r1 2.2.2.2 && neighbor r2 1.1.1.1 &&
    route r1 10.42.30.0/24 10.42.0.2 &&
    route r2 10.42.10.0/24 10.42.0.1 &&
    route r2 10.42.20.0/24 10.42.0.1
}

for node in pc1 pc2 sw1 r1 r2 web1; do
    run "$node" true || { echo "Conteneur inaccessible : $node" >&2; exit 1; }
done

run sw1 bridge vlan show
run pc1 ping -I eth1 -c 2 -W 2 10.42.10.1
run pc2 ping -I eth1 -c 2 -W 2 10.42.20.1

deadline=$((SECONDS + 60))
until converged; do
    if (( SECONDS >= deadline )); then
        echo 'Échec de la convergence OSPF' >&2
        for router in r1 r2; do
            run "$router" vtysh -c 'show ip ospf neighbor' -c 'show ip route' >&2
        done
        exit 1
    fi
    sleep 2
done
echo 'T01 OK : adjacence FULL et trois routes OSPF installées'

run pc1 ip route get 10.42.30.10 | grep -F 'via 10.42.10.1 dev eth1'
response=$(run pc1 curl --noproxy '*' --interface eth1 -fsS --max-time 5 \
    -w '%{http_code}' http://10.42.30.10/)
if [[ "$response" != $'NetDevOps-WEB1\n200' ]]; then
    echo 'Réponse HTTP inattendue depuis PC1' >&2
    exit 1
fi
echo 'T02 OK : HTTP 200 et contenu de WEB1 vérifié depuis PC1'

bash "$(dirname "$0")/check_access.sh"
