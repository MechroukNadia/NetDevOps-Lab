"""Audit OSPF et essai réversible, limités aux deux routeurs du laboratoire."""
import argparse
import json
from pathlib import Path
import re
import sys

# Adresse de gestion, identifiant du voisin, interface de transit
ROUTERS = {
    "r1": ("172.28.42.11", "2.2.2.2", "eth2"),
    "r2": ("172.28.42.12", "1.1.1.1", "eth1"),
}


class TrialFailure(RuntimeError):
    """Incident volontaire pour contrôler le chemin de restauration."""


def neighbor(text, expected, port):
    rows = [line.split() for line in text.splitlines() if re.match(r"^\s*\d+\.", line)]
    if len(rows) != 1 or len(rows[0]) < 7:
        raise ValueError("Nombre ou format de voisins inattendu")
    row = rows[0]
    if row[0] != expected or row[2].split("/")[0].lower() != "full":
        raise ValueError(f"Voisin attendu {expected} Full, reçu {row[0]} {row[2]}")
    if not any(field.startswith(port + ":") for field in row):
        raise ValueError("Interface du voisin inattendue")
    return {"id": row[0], "state": "Full", "interface": port}


def request(session, command):
    session.write_channel(command + "\n")
    output = session.read_until_pattern(pattern=r"^END-LAB\s*$", re_flags=re.MULTILINE, read_timeout=10)
    body = output.rsplit("END-LAB", 1)[0].strip()
    if command in {"apply", "restore"}:
        # Le code de retour de vtysh et la relecture font foi. Conserver les
        # diagnostics de ces deux commandes fixes, même en cas de succès.
        lines = body.splitlines()
        if not lines or lines[-1] != f"OK {command}":
            raise RuntimeError(f"Échec de {command} : {body[:500]}")
        if len(lines) > 1:
            print(f"FRR ({command}) : {lines[:-1]}", file=sys.stderr)
        return body
    if "ERROR" in body or "DENIED" in body or "%" in body:
        raise RuntimeError(f"Opération refusée ou en erreur : {command}")
    return body


def audit(session, name, mode, report):
    _, peer, port = ROUTERS[name]
    session.read_until_pattern(pattern=rf"^READY {port}\s*$", re_flags=re.MULTILINE, read_timeout=10)
    report["before"] = neighbor(request(session, "neighbors"), peer, port)
    if mode == "read":
        return
    if request(session, "status") != "DESCRIPTION=":
        raise RuntimeError("Description déjà renseignée ou illisible, modification annulée")
    report["restored"] = False
    try:
        request(session, "apply")
        if request(session, "status") != "DESCRIPTION=NETDEVOPS-TEST":
            raise RuntimeError("Description temporaire non confirmée")
        report["temporary_description"] = "NETDEVOPS-TEST"
        report["during"] = neighbor(request(session, "neighbors"), peer, port)
        if mode == "simulate-failure":
            raise TrialFailure("Interruption simulée après application")
    finally:
        request(session, "restore")
        if request(session, "status") != "DESCRIPTION=":
            raise RuntimeError("Restauration non confirmée")
        report["restored"] = True
        report["after"] = neighbor(request(session, "neighbors"), peer, port)


def main():
    from netmiko import ConnectHandler

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--key", required=True, type=Path)
    parser.add_argument("--known-hosts", required=True, type=Path)
    parser.add_argument("--mode", choices=["read", "trial", "simulate-failure"], default="read")
    args = parser.parse_args()
    key = str(args.key.resolve(strict=True))
    hosts = str(args.known_hosts.resolve(strict=True))
    reports = {}
    for name, (host, _, _) in ROUTERS.items():
        report = reports[name] = {"mode": args.mode, "host": host}
        try:
            with ConnectHandler(
                device_type="terminal_server", host=host, username="automation",
                key_file=key, allow_agent=False, use_keys=False,
                ssh_strict=True, alt_host_keys=True, alt_key_file=hosts,
                conn_timeout=5, auth_timeout=8, banner_timeout=8,
            ) as session:
                audit(session, name, args.mode, report)
                report["status"] = "ok"
        except Exception as exc:
            report["status"] = "simulated_failure" if isinstance(exc, TrialFailure) else "error"
            report["error"] = f"{type(exc).__name__}: {exc}"
    print(json.dumps(reports, indent=2, ensure_ascii=False))
    statuses = {r["status"] for r in reports.values()}
    if statuses == {"simulated_failure"}:
        return 2
    return 0 if statuses == {"ok"} else 1


if __name__ == "__main__":
    sys.exit(main())
