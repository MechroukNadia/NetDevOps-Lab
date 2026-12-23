#!/bin/sh
set -eu
case "$LAB_ROUTER" in
    r1) address=172.28.42.11 port=eth2 ;;
    r2) address=172.28.42.12 port=eth1 ;;
    *) echo "Routeur inconnu" >&2; exit 1 ;;
esac

# Aucune interface de données ne doit acheminer de trafic avant le filtrage.
nft -f "/opt/netdevops/$LAB_ROUTER.nft"
echo "$port" > /opt/netdevops/transit
chmod 644 /opt/netdevops/transit
umask 077
mkdir -p /run/sshd
chmod 755 /run/sshd
ssh-keygen -q -t ed25519 -N '' -f /run/lab_host
printf 'ListenAddress %s\n' "$address" > /run/lab_sshd.conf
cat /opt/netdevops/sshd_config >> /run/lab_sshd.conf
/usr/sbin/sshd -t -f /run/lab_sshd.conf
/usr/sbin/sshd -f /run/lab_sshd.conf
umask 022
exec /usr/lib/frr/docker-start
