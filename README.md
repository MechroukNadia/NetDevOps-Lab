# NetDevOps Lab

## Automatisation, sécurisation et supervision d’une infrastructure réseau multisite

Ce projet étudie l’effet d’une modification du routage sur l’accès à un intranet d’entreprise. La maquette relie un site utilisateur à un site hébergeant un serveur web. Les salariés doivent pouvoir consulter l’intranet, tandis que les invités doivent rester exclus de ce service, y compris après une modification de la configuration réseau.

L’étude repose sur la comparaison de trois observations avant et après chaque modification : les routes apprises par les routeurs, les décisions de filtrage et les réponses HTTP obtenues depuis les postes clients. Cette comparaison permet notamment de distinguer un refus d’accès prévu par la politique de sécurité d’une perte de connectivité entre les sites.

## Architecture proposée

La maquette repose sur des conteneurs Linux orchestrés par Containerlab. Sur le premier site, le commutateur SW1 sépare les salariés et les invités en deux VLAN. Une liaison 802.1Q transporte le trafic des deux VLAN vers le routeur R1, chargé du filtrage avec nftables. Sur le second site, R2 dessert le réseau de l’intranet.

```mermaid
flowchart TD
    PC1["PC1 · Salariés · VLAN 10"] --- SW["SW1 · Pont Linux"]
    PC2["PC2 · Invités · VLAN 20"] --- SW
    SW ---|"802.1Q · VLAN 10 et 20"| R1["R1 · Site utilisateurs"]
    R1 ---|"OSPF · Aire 0 · 10.42.0.0/30"| R2["R2 · Site serveurs"]
    R2 --- WEB["WEB1 · Intranet · 10.42.30.10"]
```

Les deux routeurs échangeront les préfixes des réseaux locaux au moyen d’OSPF, mis en œuvre avec FRRouting. La topologie initiale comporte une seule liaison intersite. Sa coupure permettra donc d’étudier la détection d’une interruption de service et le délai de rétablissement après restauration de la liaison.

## Méthode expérimentale

Les configurations seront générées à partir de modèles Jinja2 et versionnées avec Git. Après validation des fichiers par GitHub Actions, Ansible appliquera les configurations dans le laboratoire local. Des scripts Python utilisant Netmiko relèveront l’état du voisinage OSPF et les routes apprises avant et après chaque intervention.

| Test prévu | Critère de validation |
| --- | --- |
| Routage intersite | L’adjacence OSPF atteint l’état `FULL`. R1 apprend le réseau des serveurs et R2 apprend les deux réseaux utilisateurs. |
| Accès des salariés | Une requête HTTP émise depuis PC1 vers WEB1 reçoit le code `200`. |
| Isolation des invités | PC2 atteint sa passerelle. Sa tentative d’accès à WEB1 incrémente le compteur de la règle de refus sur R1. |
| Idempotence du déploiement | Une seconde exécution d’Ansible avec les mêmes paramètres ne modifie aucune configuration. |
| Interruption et reprise du service | Les horodatages de la coupure, de l’alerte, de la restauration de la liaison et de la première réponse HTTP réussie permettent de calculer les délais de détection et de reprise. |

Pour le dernier test, Blackbox Exporter émettra des requêtes HTTP depuis le réseau des salariés. Prometheus collectera les mesures par un réseau de gestion indépendant de la liaison intersite. La sonde restera ainsi accessible pendant la panne. Grafana présentera l’évolution de la disponibilité du service et Alertmanager transmettra les alertes.

## État d’avancement

La topologie et le [plan d’adressage IPv4](design/adressage.csv) sont définis. Le [script de validation](tools/check_plan.py) vérifie hors ligne l’absence de chevauchement entre les sous-réseaux, l’appartenance des adresses à leur préfixe et l’unicité des adresses et des couples équipement-interface.

Exécution depuis la racine du dépôt avec Python 3 :

```bash
python3 tools/check_plan.py
```

Résultat obtenu sur le plan d’adressage actuel :

```text
OK : 5 réseaux distincts, 11 adresses utilisables et uniques.
```

Ce contrôle porte uniquement sur la cohérence du fichier CSV. Le déploiement de la maquette et les mesures de disponibilité restent à réaliser.

## Documentation

- [Architecture et choix techniques](docs/architecture.md)
- [Préparation de l’environnement](docs/jour-01.md)
- [Étapes de réalisation et critères de validation](docs/parcours.md)
