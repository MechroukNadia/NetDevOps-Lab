"""Tests de non-régression des contrôles avant déploiement."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from jinja2 import UndefinedError
import yaml

from preflight import PLAN, ROOT, TOOLS, UniqueLoader, check_render, check_topology, read_yaml


class PreflightTests(unittest.TestCase):
    def test_t05_invalid_then_corrected(self):
        original = PLAN.read_bytes()
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "plan.csv"
            cmd = [sys.executable, str(TOOLS / "preflight.py"), "--plan", str(copy)]
            copy.write_bytes(original.replace(b",10.42.10.10", b",10.42.10.1", 1))
            failed = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(failed.returncode, 1)
            self.assertIn("adresse ou interface en double", failed.stderr)
            copy.write_bytes(original)
            passed = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(passed.returncode, 0, passed.stderr)
        self.assertEqual(original, PLAN.read_bytes())
        print("T05 OK : doublon refusé, copie corrigée acceptée, plan initial inchangé")

    def test_yaml_duplicate(self):
        with self.assertRaisesRegex(ValueError, "double"):
            yaml.load("costs:\n  r1: 20\n  r1: 30", Loader=UniqueLoader)

    def test_wrong_address(self):
        lab = read_yaml(ROOT / "netdevops.clab.yml")
        lab["topology"]["nodes"]["pc1"]["mgmt-ipv4"] = "172.28.42.99"
        with self.assertRaisesRegex(ValueError, "pc1/eth0"):
            check_topology(lab, PLAN)

    def test_wrong_link(self):
        lab = read_yaml(ROOT / "netdevops.clab.yml")
        lab["topology"]["links"].pop()
        with self.assertRaisesRegex(ValueError, "Câblage"):
            check_topology(lab, PLAN)

    def test_invalid_cost(self):
        for value in (0, 65536, True, "20"):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "Coût"):
                check_render({"r1": value, "r2": 30}, {"r1": "eth2", "r2": "eth1"}, "")

    def test_undefined_or_extra_command(self):
        costs = {"r1": 20, "r2": 30}
        ports = {"r1": "eth2", "r2": "eth1"}
        with self.assertRaises(UndefinedError):
            check_render(costs, ports, "{{ missing }}")
        with self.assertRaisesRegex(ValueError, "Fragment"):
            check_render(costs, ports, (TOOLS / "transit.j2").read_text() + "exit\n")
