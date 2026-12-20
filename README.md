# NetDevOps Lab

## Automatisation, sécurisation et supervision d’une infrastructure réseau multisite

Ce projet étudie l’effet d’une modification du routage sur l’accès à un intranet d’entreprise. La maquette relie un site utilisateur à un site hébergeant un serveur web. Les salariés doivent pouvoir consulter l’intranet, tandis que les invités doivent rester exclus de ce service, y compris après une modification de la configuration réseau.

L’étude repose sur la comparaison de trois observations avant et après chaque modification : les routes apprises par les routeurs, les décisions de filtrage et les réponses HTTP obtenues depuis les postes clients. Cette comparaison permet notamment de distinguer un refus d’accès prévu par la politique de sécurité d’une perte de connectivité entre les sites.

## Architecture de la maquette

La maquette repose sur des conteneurs Linux orchestrés par Containerlab. Sur le premier site, le commutateur SW1 sépare les salariés et les invités en deux VLAN. Une liaison 802.1Q transporte le trafic des deux VLAN vers le routeur R1, sur lequel le filtrage par nftables est prévu. Sur le second site, R2 dessert le réseau de l’intranet.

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

## Contrôle du plan IPv4

La topologie et le [plan d’adressage IPv4](design/adressage.csv) sont définis. Le [script de validation](tools/check_plan.py) vérifie hors ligne l’absence de chevauchement entre les sous-réseaux, l’appartenance des adresses à leur préfixe et l’unicité des adresses et des couples équipement-interface.

Exécution depuis la racine du dépôt avec Python 3 :

```bash
python3 tools/check_plan.py
```

Résultat obtenu sur le plan d’adressage actuel :

```text
OK : 5 réseaux distincts, 11 adresses utilisables et uniques.
```

## Déploiement et validation du routage

La [topologie Containerlab](netdevops.clab.yml) définit six nœuds et cinq liens. Les ports `eth1` et `eth2` de SW1 affectent les trames entrantes aux VLAN 10 et 20. Sur `eth3`, les deux VLAN sont étiquetés. R1 les termine sur `eth1.10` et `eth1.20`. Seul le transit entre R1 et R2 permet de former une adjacence OSPF. Les réseaux locaux sont annoncés sur des interfaces passives.

L’expérience nécessite un hôte Linux isolé, Docker Engine, [Containerlab avec prise en charge du type FRR](https://containerlab.dev/manual/kinds/frr/) (0.80 ou ultérieur) et un noyau compatible avec les ponts Linux et 802.1Q. Vérifier que les préfixes du plan sont libres, notamment `172.28.42.0/24` pour la gestion. Les commandes suivantes s’exécutent depuis la racine du dépôt.

```bash
python3 tools/check_plan.py
sudo containerlab deploy -t netdevops.clab.yml
sudo bash tools/check_lab.sh
```

Le [script de validation réseau](tools/check_lab.sh) affiche la table VLAN de SW1 et teste les deux passerelles. Il attend ensuite la convergence pendant au plus 60 secondes avant de contrôler l’accès au serveur.

| Contrôle | Observation attendue |
| --- | --- |
| T01 · Routage | Chaque routeur voit son voisin en état FULL. R1 apprend le réseau serveur via `10.42.0.2`. R2 apprend les deux réseaux utilisateurs via `10.42.0.1`. |
| T02 · Service | PC1 emprunte `eth1` via `10.42.10.1` et reçoit le code HTTP 200 avec le contenu `NetDevOps-WEB1`. |

En cas d’échec, les commandes suivantes permettent de distinguer un défaut de segmentation, une absence de voisinage et une route de retour manquante.

```bash
sudo docker exec clab-netdevops-sw1 bridge vlan show
sudo docker exec clab-netdevops-r1 vtysh -c 'show ip ospf neighbor'
sudo docker exec clab-netdevops-r2 vtysh -c 'show ip route ospf'
```

Pour arrêter et retirer les conteneurs de la maquette après les essais, exécuter `sudo containerlab destroy -t netdevops.clab.yml`.

### Résultats expérimentaux

Le 20 décembre 2026, le [test d’intégration sur GitHub Actions](https://github.com/MechroukNadia/NetDevOps-Lab/actions/runs/50609362907) a validé T01 et T02 sur une machine Ubuntu temporaire. Chaque poste a reçu deux réponses ICMP de sa passerelle sur deux requêtes. Les deux routeurs ont atteint l’état `Full` et les trois routes attendues ont été installées. Depuis PC1, la requête vers `10.42.30.10` est passée par `10.42.10.1` sur `eth1`. WEB1 a répondu `HTTP/1.0 200 OK` avec le texte `NetDevOps-WEB1`.

Le [premier essai](https://github.com/MechroukNadia/NetDevOps-Lab/actions/runs/50609224290) avait validé le routage, mais la connexion TCP au port 80 échouait. L’image Alpine ne fournissait pas la commande BusyBox `httpd`. Le [correctif de WEB1](https://github.com/MechroukNadia/NetDevOps-Lab/commit/3929290c2580345a562b5b4a4e8e853cbdedff39) démarre le serveur HTTP de Python après la configuration du réseau. Ce cas illustre l’intérêt de vérifier le contenu de la réponse en plus des routes.

Une [deuxième exécution réussie](https://github.com/MechroukNadia/NetDevOps-Lab/actions/runs/50609502948) a reproduit ces résultats sur une nouvelle machine. Le [workflow de validation](.github/workflows/network.yml) déploie les six nœuds, exécute les contrôles et détruit la maquette à chaque essai. Il se lance manuellement ou lors d’une modification de la topologie, du plan IPv4, des scripts de contrôle ou du workflow sur `master`.

**Périmètre actuel.** Cette version utilise l’image FRR standard sans serveur SSH. La séparation en VLAN laisse possible un accès routé de PC2 à WEB1. Le filtrage des invités et la protection des accès d’administration feront l’objet de l’étape suivante.

## Documentation

- [Architecture et choix techniques](docs/architecture.md)
- [Préparation de l’environnement](docs/jour-01.md)
- [Étapes de réalisation et critères de validation](docs/parcours.md)
