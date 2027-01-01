"""Vérification hors ligne des critères de collecte."""
import unittest
from check_monitoring import PROBES, verify


def row(metric, job, source="", device="", instance="127.0.0.1:9090", value="1"):
    return {"metric": {"__name__": metric, "job": job, "source": source,
                       "device": device, "instance": instance},
            "values": [[101, value], [106, value]]}


class MonitoringTests(unittest.TestCase):
    def setUp(self):
        self.rows = [row("up", "prometheus")]
        for target in PROBES:
            self.rows.extend([row("up", *target), row("probe_success", *target)])
        self.rows.append(row("probe_http_status_code", *PROBES[0], value="200"))

    def test_collection(self):
        verify(self.rows, 100, 107)

    def test_missing_router(self):
        with self.assertRaisesRegex(ValueError, "absentes"):
            verify([r for r in self.rows if r["metric"]["device"] != "r2"], 100, 107)

    def test_stale_data(self):
        for start, now in [(103, 107), (100, 125)]:
            with self.subTest(start=start), self.assertRaisesRegex(ValueError, "récentes"):
                verify(self.rows, start, now)

    def test_failed_scrape_probe_or_http(self):
        for index in (1, 2, 4, 6, 7):
            with self.subTest(index=index), self.assertRaisesRegex(ValueError, "incorrecte"):
                original = self.rows[index]["values"]
                self.rows[index]["values"] = [[101, "0"], original[1]]
                verify(self.rows, 100, 107)
            self.rows[index]["values"] = original

    def test_wrong_source(self):
        self.rows[2]["metric"]["source"] = "host"
        with self.assertRaisesRegex(ValueError, "inattendue"):
            verify(self.rows, 100, 107)
