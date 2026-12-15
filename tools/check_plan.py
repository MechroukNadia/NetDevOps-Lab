"""Contrôle hors ligne du plan IPv4. Aucune connexion réseau."""
import csv
from ipaddress import IPv4Address, IPv4Network
from pathlib import Path
import sys

PLAN = Path(__file__).resolve().parents[1] / "design" / "adressage.csv"
FIELDS = ["segment", "cidr", "equipement", "interface", "adresse"]


def check(path):
    networks, addresses, interfaces = {}, set(), set()
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.DictReader(stream)
        if rows.fieldnames != FIELDS:
            raise ValueError("En-tête attendu : " + ",".join(FIELDS))
        for row in rows:
            if None in row or not all((v or "").strip() for v in row.values()):
                raise ValueError(f"Ligne {rows.line_num} : colonnes invalides")
            name, cidr, node, port, address = (row[k].strip() for k in FIELDS)
            try:
                subnet, ip = IPv4Network(cidr), IPv4Address(address)
            except ValueError as exc:
                raise ValueError(f"Ligne {rows.line_num} : {exc}") from exc
            label = f"Ligne {rows.line_num} ({node} {port})"
            if name in networks and networks[name] != subnet:
                raise ValueError(f"{label} : deux préfixes pour {name}")
            for other, existing in networks.items():
                if name != other and subnet.overlaps(existing):
                    raise ValueError(f"{label} : chevauchement avec {other}")
            reserved = subnet.prefixlen < 31 and ip in (
                subnet.network_address, subnet.broadcast_address
            )
            if ip not in subnet or reserved:
                raise ValueError(f"{label} : {ip} inutilisable sur {subnet}")
            if ip in addresses or (node, port) in interfaces:
                raise ValueError(f"{label} : adresse ou interface en double")
            networks[name] = subnet
            addresses.add(ip)
            interfaces.add((node, port))
    if not addresses:
        raise ValueError("Plan vide")
    return len(networks), len(addresses)


if __name__ == "__main__":
    try:
        nets, ips = check(PLAN)
    except (ValueError, OSError, csv.Error) as error:
        sys.exit(f"ÉCHEC : {error}")
    print(f"OK : {nets} réseaux distincts, {ips} adresses utilisables et uniques.")
