"""Contrôles avant déploiement, sans Docker ni connexion aux équipements."""
import argparse
import csv
from ipaddress import IPv4Network
from pathlib import Path
import sys

from jinja2 import Environment, StrictUndefined, TemplateError
import yaml

from check_plan import PLAN, check

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
LINKS = [
    {"pc1:eth1", "sw1:eth1"}, {"pc2:eth1", "sw1:eth2"},
    {"sw1:eth3", "r1:eth1"}, {"r1:eth2", "r2:eth1"}, {"r2:eth2", "web1:eth1"},
]


class UniqueLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        result = super().construct_mapping(node, deep=deep)
        if len(result) != len(node.value):
            raise ValueError(f"Clé YAML en double près de la ligne {node.start_mark.line + 1}")
        return result


def read_yaml(path):
    try:
        return yaml.load(path.read_text(encoding="utf-8"), Loader=UniqueLoader)
    except (yaml.YAMLError, ValueError) as exc:
        raise ValueError(f"{path.name} : {exc}") from exc


def check_topology(lab, plan):
    topology = lab["topology"]
    nodes = topology["nodes"]
    if lab["name"] != "netdevops" or set(nodes) != {"pc1", "pc2", "sw1", "r1", "r2", "web1"}:
        raise ValueError("Inventaire Containerlab incorrect")
    links = [link["endpoints"] for link in topology["links"]]
    if (len(links) != len(LINKS) or any(len(pair) != 2 for pair in links)
            or any(pair not in [set(link) for link in links] for pair in LINKS)):
        raise ValueError("Câblage Containerlab incorrect")
    with plan.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    for row in rows:
        router, port = row["equipement"].lower(), row["interface"]
        node = nodes[router]
        address = row["adresse"]
        cidr = f"{address}/{IPv4Network(row['cidr']).prefixlen}"
        if port == "eth0":
            valid = node.get("mgmt-ipv4") == address and lab["mgmt"]["ipv4-subnet"] == row["cidr"]
        elif node["kind"] == "frr":
            valid = f"interface {port}\n ip address {cidr}\n" in node["startup-config"]
        else:
            valid = f"ip addr add {cidr} dev {port}" in node["exec"]
        if not valid:
            raise ValueError(f"Écart entre le plan et la topologie sur {router}/{port}")


def check_render(costs, ports, source):
    if ports != {"r1": "eth2", "r2": "eth1"} or set(costs) != set(ports):
        raise ValueError("Interfaces ou routeurs du transit incorrects")
    template = Environment(undefined=StrictUndefined).from_string(source)
    for router, port in ports.items():
        value = costs[router]
        if type(value) is not int or not 1 <= value <= 65535:
            raise ValueError(f"Coût OSPF invalide pour {router}")
        fragment = template.render(ports=ports, router=router, ospf_costs=costs)
        if fragment.splitlines() != [f"interface {port}", f" ip ospf cost {value}", "exit"]:
            raise ValueError(f"Fragment FRR inattendu pour {router}")


def validate(plan):
    if check(plan) != (5, 11):
        raise ValueError("La maquette attend cinq réseaux et onze adresses")
    check_topology(read_yaml(ROOT / "netdevops.clab.yml"), plan)
    read_yaml(ROOT / ".github/workflows/network.yml")
    files = {path.name: read_yaml(path) for path in TOOLS.glob("*.yml")}
    play = files["transit.yml"][0]
    if play["hosts"] != "localhost" or play["connection"] != "local":
        raise ValueError("Le playbook doit cibler la maquette locale")
    check_render(files["costs.yml"]["ospf_costs"], play["vars"]["ports"],
                 (TOOLS / "transit.j2").read_text(encoding="utf-8"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, default=PLAN)
    try:
        validate(parser.parse_args().plan)
    except (ValueError, KeyError, TypeError, IndexError, OSError, csv.Error, TemplateError) as exc:
        sys.exit(f"ÉCHEC : {exc}")
    print("Validation OK : plan IPv4, topologie, YAML et rendus Jinja2 de R1 et R2")
