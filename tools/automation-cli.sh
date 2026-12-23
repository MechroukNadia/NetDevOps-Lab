#!/bin/sh
# Commande SSH imposée. Aucune entrée cliente n'est transmise à vtysh.
set -eu
export VTYSH_PAGER=cat
port=$(cat /opt/netdevops/transit)
case "$port" in eth1|eth2) ;; *) exit 1 ;; esac
changed=0

description() {
    config=$(/usr/bin/vtysh -c 'show running-config' </dev/null) || return 1
    printf '%s\n' "$config" | awk -v port="$port" '
        /^interface / {active=($2==port); if (active) found=1}
        /^(exit|!)/ {active=0}
        active && $1=="description" {sub(/^ +description +/,""); value=$0}
        END {if (!found) exit 1; print value}'
}

configure() {
    /usr/bin/vtysh -c 'configure terminal' -c "interface $port" -c "$1" </dev/null
}

restore() {
    [ "$changed" = 1 ] || return 0
    current=$(description) || return 1
    case "$current" in
        NETDEVOPS-TEST) configure 'no description' || return 1 ;;
        '') ;;
        *) echo "ERROR modification concurrente"; return 1 ;;
    esac
    current=$(description) || return 1
    [ -z "$current" ] || return 1
    changed=0
}

trap 'restore' EXIT
trap 'exit 1' HUP TERM INT
stty -echo
printf 'READY %s\n' "$port"
while IFS= read -r request; do
    case "$request" in
        '') continue ;;
        neighbors) /usr/bin/vtysh -c 'show ip ospf neighbor' </dev/null ;;
        status) printf 'DESCRIPTION=%s\n' "$(description || echo ERROR)" ;;
        apply)
            previous=$(description)
            if [ -n "$previous" ]; then
                echo 'ERROR description déjà définie'
            else
                changed=1
                if configure 'description NETDEVOPS-TEST'; then
                    echo 'OK apply'
                else
                    echo 'ERROR apply'
                fi
            fi ;;
        restore)
            if restore; then echo 'OK restore'; else echo 'ERROR restore'; fi ;;
        exit) break ;;
        *) echo 'DENIED' ;;
    esac
    echo END-LAB
done
