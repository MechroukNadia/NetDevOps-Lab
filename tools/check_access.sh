#!/usr/bin/env bash
# À lancer après T01/T02. La clé privée temporaire ne quitte jamais l’hôte.
set -euo pipefail

run() {
    local node=$1
    shift
    docker exec "clab-netdevops-$node" "$@"
}

packets() {
    run "$1" nft list counter inet lab "$2" |
        awk '$1=="packets" && $2 ~ /^[0-9]+$/ {print $2; found=1} END {exit !found}'
}

# Un rejet TCP doit être attribuable à la règle visée.
expect_refusal() {
    local router=$1 counter=$2 client=$3 iface=$4 url=$5 before after rc=0
    before=$(packets "$router" "$counter")
    run "$client" curl --noproxy '*' --interface "$iface" --max-time 4 \
        --silent --output /dev/null "$url" || rc=$?
    after=$(packets "$router" "$counter")
    echo "$router / $counter : $before -> $after paquets ($client, curl=$rc)"
    if (( rc != 7 || after <= before )); then
        echo "Rejet non démontré pour $client vers $url" >&2
        exit 1
    fi
}

if run pc2 ip link show eth0 >/dev/null 2>&1 || run pc2 ip route get 172.28.42.11 >/dev/null 2>&1; then
    echo 'PC2 dispose d’un chemin de gestion inattendu' >&2
    exit 1
fi
echo 'PC2 : aucune interface eth0 ni route vers la gestion de R1'
run pc2 ip route get 10.42.30.10 | grep -F 'via 10.42.20.1 dev eth1'
run pc2 ping -I eth1 -c 1 -W 2 10.42.20.1
expect_refusal r1 guest_http pc2 eth1 http://10.42.30.10/
run pc1 curl --noproxy '*' --interface eth1 -fsS --max-time 5 http://10.42.30.10/ |
    grep -Fx NetDevOps-WEB1
echo 'T03 OK : refus sur R1 pour PC2 et service disponible pour PC1'

# Tester le port TCP avant toute authentification, sur les deux chemins.
expect_refusal r1 ssh_denied pc2 eth1 http://10.42.20.1:22/
expect_refusal r1 ssh_denied pc1 eth0 http://172.28.42.11:22/
expect_refusal r2 ssh_denied pc1 eth0 http://172.28.42.12:22/

umask 077
work=$(mktemp -d)
cleanup() {
    for router in r1 r2; do
        run "$router" rm -f /run/lab_test.pub || echo "Retrait de la clé à vérifier sur $router" >&2
    done
    rm -rf -- "$work"
}
trap cleanup EXIT
ssh-keygen -q -t ed25519 -N '' -f "$work/id"
for router in r1 r2; do
    if [[ $router == r1 ]]; then
        address=172.28.42.11 peer=2.2.2.2
    else
        address=172.28.42.12 peer=1.1.1.1
    fi
    # La console Docker fournit la clé d’hôte de référence indépendamment de SSH.
    printf '%s %s\n' "$address" "$(run "$router" cat /run/lab_host.pub)" >> "$work/known_hosts"
    config=$(run "$router" /usr/sbin/sshd -T -f /run/lab_sshd.conf)
    for setting in 'passwordauthentication no' 'kbdinteractiveauthentication no' \
        'permitrootlogin no' 'authenticationmethods publickey' 'disableforwarding yes'; do
        grep -Fxq "$setting" <<< "$config" || { echo "Option absente : $setting" >&2; exit 1; }
    done
    docker exec -i "clab-netdevops-$router" sh -ec \
        'cat > /run/lab_test.pub && chmod 644 /run/lab_test.pub' < "$work/id.pub"
    client=(ssh -F /dev/null -i "$work/id" -o BatchMode=yes -o IdentitiesOnly=yes \
        -o ConnectTimeout=5 -o StrictHostKeyChecking=yes -o GlobalKnownHostsFile=/dev/null \
        -o UserKnownHostsFile="$work/known_hosts" "observer@$address")
    output=$("${client[@]}" 'echo SHELL_ACCESS')
    [[ $output != *SHELL_ACCESS* ]]
    awk -v peer="$peer" '$1==peer && tolower($0) ~ /full/ {ok=1} END {exit !ok}' <<< "$output"
    run "$router" rm /run/lab_test.pub
    # Après révocation, une panne TCP ou un échec de clé hôte ne vaut pas un refus d’authentification.
    if LC_ALL=C "${client[@]}" true 2>"$work/denied"; then
        echo "Clé de test encore autorisée sur $router" >&2
        exit 1
    fi
    grep -Fq 'Permission denied (publickey)' "$work/denied" || { cat "$work/denied" >&2; exit 1; }
    echo "Révocation OK : $router, seule la méthode publickey est proposée"
    echo "SSH OK : $router, clé vérifiée, commande imposée, voisin $peer Full"
done
