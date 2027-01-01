"""Contrôler deux collectes Prometheus récentes sur la maquette locale."""
import json
import sys
import time
from urllib.parse import urlencode
from urllib.request import build_opener, ProxyHandler

API = "http://127.0.0.1:9090/api/v1/query"
QUERY = '{__name__=~"up|probe_success|probe_http_status_code",job=~"intranet_http|gestion_ssh|prometheus"}[20s]'
PROBES = [
    ("intranet_http", "pc1", "web1", "http://10.42.30.10/"),
    ("gestion_ssh", "host", "r1", "172.28.42.11:22"),
    ("gestion_ssh", "host", "r2", "172.28.42.12:22"),
]


def query():
    opener = build_opener(ProxyHandler({}))
    with opener.open(API + "?" + urlencode({"query": QUERY}), timeout=4) as response:
        payload = json.load(response)
    if payload.get("status") != "success" or payload["data"]["resultType"] != "matrix":
        raise ValueError("Réponse Prometheus inattendue")
    return payload["data"]["result"]


def verify(series, start, now):
    expected = {("up", "prometheus", "", "", "127.0.0.1:9090"): 1}
    for target in PROBES:
        expected[("up", *target)] = 1
        expected[("probe_success", *target)] = 1
    expected[("probe_http_status_code", *PROBES[0])] = 200
    seen = set()
    for row in series:
        labels = row["metric"]
        key = tuple(labels.get(k, "") for k in ("__name__", "job", "source", "device", "instance"))
        if key not in expected or key in seen:
            raise ValueError(f"Série inattendue ou dupliquée : {key}")
        samples = [(t, float(v)) for t, v in row["values"] if max(start, now - 15) <= t <= now]
        if len(samples) < 2 or samples[-1][0] <= samples[-2][0]:
            raise ValueError(f"Deux mesures récentes attendues pour {key}")
        if any(value != expected[key] for _, value in samples[-2:]):
            raise ValueError(f"Mesure incorrecte pour {key} : {samples[-2:]}")
        seen.add(key)
    if seen != set(expected):
        raise ValueError(f"Séries absentes : {sorted(set(expected) - seen)}")


def main():
    start = time.time()
    deadline = time.monotonic() + 90
    while True:
        try:
            rows = query()
            verify(rows, start, time.time())
            break
        except (OSError, ValueError, KeyError) as exc:
            if time.monotonic() >= deadline:
                sys.exit(f"Échec de la supervision : {exc}")
            time.sleep(2)
    print("Collecte OK : deux mesures récentes pour chacune des huit séries")
    print("HTTP OK : PC1 vers WEB1, probe_success=1 et code 200")
    print("TCP OK : bannières SSH de R1 et R2 depuis l’hôte, probe_success=1")


if __name__ == "__main__":
    main()
