"""Vérifier la restauration d’un coût après le déploiement Ansible."""
import re
import time

from backup import PORTS, cost, load, restore, running, save, set_cost, vtysh


def metric():
    routes = vtysh("r1", "show ip route ospf").decode()
    match = re.search(
        r"^O>\*\s+10\.42\.30\.0/24\s+\[110/(\d+)\]\s+via 10\.42\.0\.2,", routes, re.M
    )
    return int(match[1]) if match else None


def wait_metric(expected):
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        if metric() == expected:
            return
        time.sleep(1)
    raise RuntimeError(f"Métrique OSPF attendue vers WEB1 non observée : {expected}")


def main():
    folder = save()
    original = load(folder)
    print(f"Sauvegarde locale vérifiée dans {folder.name}", flush=True)
    initial = cost("r1", original["r1"])
    baseline = metric()
    if baseline is None:
        raise RuntimeError("Route initiale vers WEB1 absente")
    delta = 10 if initial <= 65525 else -10
    trial = initial + delta
    print(f"Avant : coût R1 {initial}, métrique vers WEB1 {baseline}", flush=True)
    try:
        set_cost("r1", trial)
        wait_metric(baseline + delta)
        print(f"Pendant : coût R1 {trial}, métrique vers WEB1 {baseline + delta}", flush=True)
    finally:
        restore(folder, "r1", expected=trial)

    wait_metric(baseline)
    for router in PORTS:
        if running(router) != original[router]:
            raise RuntimeError(f"{router} : configuration différente après restauration")
    print(f"Après : coût R1 {initial}, métrique vers WEB1 {baseline}")
    print("Restauration OK : configurations FRR de R1 et R2 identiques aux sauvegardes")


if __name__ == "__main__":
    main()
