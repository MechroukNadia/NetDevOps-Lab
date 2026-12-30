"""Contrôles hors ligne de la sauvegarde et du retour à la valeur initiale."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import backup
import check_restore


def config(router, value):
    return (f"interface {backup.PORTS[router]}\n description confidentielle\n"
            f" ip ospf cost {value}\n ip ospf network point-to-point\nexit\n"
            "interface eth9\n ip ospf cost 99\nexit\n").encode()


class BackupTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.data = {"r1": config("r1", 20), "r2": config("r2", 30)}
        reader = patch.object(backup, "running", side_effect=self.data.__getitem__)
        reader.start()
        self.addCleanup(reader.stop)

    def test_private_snapshot_and_summary(self):
        folder = backup.save(self.root)
        self.assertEqual(backup.load(folder), self.data)
        self.assertEqual(folder.stat().st_mode & 0o777, 0o700)
        for file in folder.iterdir():
            self.assertEqual(file.stat().st_mode & 0o777, 0o600)
        self.assertEqual(backup.summary(backup.load(folder)), {
            "r1": {"interface": "eth2", "ospf_cost": 20},
            "r2": {"interface": "eth1", "ospf_cost": 30},
        })
        self.assertNotEqual(folder, backup.save(self.root))

    def test_invalid_costs_and_duplicate(self):
        for value in (0, 65536, "20 extra", "20\n ip ospf cost 30"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                backup.cost("r1", config("r1", value))

    def test_incomplete_capture_removed(self):
        self.data["r2"] = b""
        with self.assertRaises(ValueError):
            backup.save(self.root)
        self.assertEqual(list(self.root.iterdir()), [])

    @patch.object(backup, "set_cost")
    def test_corruption_blocks_restore(self, write):
        folder = backup.save(self.root)
        self.data["r1"] = config("r1", 40)
        (folder / "r2.conf").write_bytes(config("r2", 45))
        with self.assertRaisesRegex(ValueError, "altérée"):
            backup.restore(folder, "r1")
        write.assert_not_called()

    @patch.object(backup, "set_cost")
    def test_missing_router_in_manifest(self, write):
        folder = backup.save(self.root)
        (folder / "manifest.json").write_text(json.dumps({"r1": "incomplet"}))
        with self.assertRaises(ValueError):
            backup.restore(folder, "r1")
        write.assert_not_called()

    @patch.object(backup, "set_cost")
    def test_cost_from_disk_and_concurrent_change(self, write):
        self.data["r1"] = config("r1", 47)
        folder = backup.save(self.root)
        self.assertFalse(backup.restore(folder, "r1"))
        self.data["r1"] = config("r1", 57)
        with self.assertRaisesRegex(RuntimeError, "concurrente"):
            backup.restore(folder, "r1", expected=50)
        write.assert_not_called()
        self.assertTrue(backup.restore(folder, "r1", expected=57))
        write.assert_called_once_with("r1", 47)

    @patch.object(backup, "vtysh")
    def test_write_must_be_confirmed(self, cli):
        with self.assertRaisesRegex(RuntimeError, "non confirmée"):
            backup.set_cost("r1", 40)
        cli.assert_called_once()

    def test_restore_even_when_route_check_fails(self):
        folder = backup.save(self.root)

        def write(router, value):
            self.data[router] = config(router, value)

        with (patch("builtins.print"),
              patch.object(check_restore, "save", return_value=folder),
              patch.object(check_restore, "metric", return_value=30),
              patch.object(check_restore, "wait_metric", side_effect=RuntimeError("test route")),
              patch.object(check_restore, "set_cost", side_effect=write),
              patch.object(backup, "set_cost", side_effect=write) as rollback):
            with self.assertRaisesRegex(RuntimeError, "test route"):
                check_restore.main()
            rollback.assert_called_once_with("r1", 20)
        self.assertEqual(self.data, backup.load(folder))
