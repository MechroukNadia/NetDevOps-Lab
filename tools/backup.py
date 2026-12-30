"""Sauvegarde locale de FRR et restauration ciblée des coûts de transit."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

PORTS = {"r1": "eth2", "r2": "eth1"}
ROOT = Path(__file__).resolve().parents[1] / "backups"


def vtysh(router, *commands):
    if router not in PORTS:
        raise ValueError("Routeur hors maquette")
    args = ["docker", "exec", f"clab-netdevops-{router}", "vtysh"]
    for command in commands:
        args.extend(["-c", command])
    return subprocess.run(args, capture_output=True, check=True, timeout=15).stdout


def running(router):
    return vtysh(router, "show running-config")


def cost(router, config):
    """Exiger un seul coût explicite sur le transit point à point."""
    port = PORTS[router]
    sections = re.findall(rf"^interface {port}\n((?:[ \t]+.*\n)+)", config.decode() + "\n", re.M)
    if len(sections) != 1:
        raise ValueError(f"{router} : interface de transit absente ou ambiguë")
    lines = [line.strip() for line in sections[0].splitlines()]
    if "ip ospf network point-to-point" not in lines:
        raise ValueError(f"{router} : transit OSPF inattendu")
    entries = [line for line in lines if line.startswith("ip ospf cost")]
    match = re.fullmatch(r"ip ospf cost ([1-9][0-9]{0,4})", entries[0]) if len(entries) == 1 else None
    if not match or int(match[1]) > 65535:
        raise ValueError(f"{router} : coût absent ou invalide, vérifier le déploiement Ansible")
    return int(match[1])


def private_write(path, data):
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as stream:
        stream.write(data)


def save(root=ROOT):
    root.mkdir(mode=0o700, exist_ok=True)
    if root.is_symlink() or not root.is_dir():
        raise ValueError("Répertoire de sauvegarde invalide")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-")
    folder = Path(tempfile.mkdtemp(prefix=stamp, dir=root))
    try:
        manifest = {}
        for router in PORTS:
            config = running(router)
            cost(router, config)
            private_write(folder / f"{router}.conf", config)
            manifest[router] = sha256(config).hexdigest()
        private_write(folder / "manifest.json", json.dumps(manifest, indent=2).encode())
        return folder
    except Exception:
        shutil.rmtree(folder)
        raise


def load(folder):
    manifest = json.loads((folder / "manifest.json").read_bytes())
    if not isinstance(manifest, dict) or manifest.keys() != PORTS.keys():
        raise ValueError("Inventaire de sauvegarde incorrect")
    configs = {}
    for router in PORTS:
        data = (folder / f"{router}.conf").read_bytes()
        if sha256(data).hexdigest() != manifest[router]:
            raise ValueError(f"{router} : sauvegarde altérée")
        cost(router, data)
        configs[router] = data
    return configs


def summary(configs):
    # Construire une liste fermée de champs. Aucun texte libre issu de FRR.
    return {name: {"interface": port, "ospf_cost": cost(name, configs[name])}
            for name, port in PORTS.items()}


def set_cost(router, value):
    if type(value) is not int or not 1 <= value <= 65535:
        raise ValueError("Coût hors limites")
    vtysh(router, "configure terminal", f"interface {PORTS[router]}",
          f"ip ospf cost {value}", "end")
    if cost(router, running(router)) != value:
        raise RuntimeError(f"{router} : écriture du coût non confirmée")


def restore(folder, router, expected=None):
    target = cost(router, load(folder)[router])
    current = cost(router, running(router))
    if current == target:
        return False
    if expected is not None and current != expected:
        raise RuntimeError(f"{router} : modification concurrente, restauration interrompue")
    set_cost(router, target)
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("save")
    commands.add_parser("summary").add_argument("folder", type=Path)
    recovery = commands.add_parser("restore")
    recovery.add_argument("folder", type=Path)
    recovery.add_argument("router", choices=PORTS)
    args = parser.parse_args()
    if args.action == "save":
        print(save())
    elif args.action == "summary":
        print(json.dumps(summary(load(args.folder)), indent=2))
    else:
        changed = restore(args.folder, args.router)
        print(args.router, "coût restauré" if changed else "coût déjà conforme")


if __name__ == "__main__":
    main()
