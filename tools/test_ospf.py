"""Tests hors ligne du scénario Netmiko et du contrôle des voisins."""
import re
import unittest
from ospf import TrialFailure, audit, neighbor, request

FULL = "2.2.2.2 1 Full/- 5s 35s 10.42.0.2 eth2:10.42.0.1 0 0 0"


class FakeSession:
    def __init__(self, value="", failed_restore=False):
        self.value = value
        self.failed_restore = failed_restore
        self.commands = []

    def write_channel(self, command):
        self.commands.append(command.strip())

    def read_until_pattern(self, pattern, read_timeout, re_flags=0):
        # Netmiko ajoute un groupe capturant lors du découpage de la réponse.
        text = self.response()
        parts = re.split(f"({pattern})", text, maxsplit=1, flags=re_flags)
        if len(parts) != 3:
            raise TimeoutError("Marqueur de réponse absent")
        return parts[0] + parts[1]

    def response(self):
        if not self.commands:
            return "READY eth2"
        command = self.commands[-1]
        if command == "apply":
            self.value = "NETDEVOPS-TEST"
        if command == "restore" and not self.failed_restore:
            self.value = ""
        return {
            "neighbors": FULL,
            "status": "DESCRIPTION=" + self.value,
            "apply": "OK apply",
            "restore": "OK restore",
        }[command] + "\nEND-LAB\n"


class OspfTests(unittest.TestCase):
    def test_neighbor_validation(self):
        for bad in ["", FULL.replace("Full", "Init"), FULL.replace("eth2", "eth1"),
                    FULL.replace("2.2.2.2", "3.3.3.3"), FULL + "\n" + FULL]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                neighbor(bad, "2.2.2.2", "eth2")

    def test_read_only(self):
        session = FakeSession()
        audit(session, "r1", "read", {})
        self.assertEqual(session.commands, ["neighbors"])

    def test_write_acknowledgment(self):
        session = FakeSession()
        for message in ["", "ERROR apply", "OK restore", "% diagnostic"]:
            session.response = lambda: message + "\nEND-LAB\n"
            with self.subTest(message=message), self.assertRaises(RuntimeError):
                request(session, "apply")

    def test_trial(self):
        report = {}
        audit(FakeSession(), "r1", "trial", report)
        self.assertTrue(report["restored"])
        self.assertEqual(report["before"], report["after"])

    def test_preserve_existing(self):
        session = FakeSession("existant")
        with self.assertRaises(RuntimeError):
            audit(session, "r1", "trial", {})
        self.assertNotIn("apply", session.commands)

    def test_interruption(self):
        session = FakeSession()
        with self.assertRaises(TrialFailure):
            audit(session, "r1", "simulate-failure", {})
        self.assertEqual(session.value, "")

    def test_restore_failure_has_priority(self):
        with self.assertRaisesRegex(RuntimeError, "Restauration"):
            audit(FakeSession(failed_restore=True), "r1", "simulate-failure", {})
