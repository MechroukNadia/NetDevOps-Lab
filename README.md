# NetDevOps Lab

## Automatisation, sécurisation et supervision d’une infrastructure réseau multisite

Ce projet étudie l’effet d’une modification du routage sur l’accès à un intranet d’entreprise. La maquette relie un site utilisateur à un site hébergeant un serveur web. Les salariés doivent pouvoir consulter l’intranet, tandis que les invités doivent rester exclus de ce service, y compris après une modification de la configuration réseau.

L’étude repose sur la comparaison de trois observations avant et après chaque modification : les routes apprises par les routeurs, les décisions de filtrage et les réponses HTTP obtenues depuis les postes clients. Cette comparaison permet notamment de distinguer un refus d’accès prévu par la politique de sécurité d’une perte de connectivité entre les sites.

## Architecture de la maquette

La maquette repose sur des conteneurs Linux orchestrés par Containerlab. Sur le premier site, le commutateur SW1 sépare les salariés et les invités en deux VLAN. Une liaison 802.1Q transporte le trafic des deux VLAN vers le routeur R1, qui filtre les flux avec nftables. Sur le second site, R2 dessert le réseau de l’intranet.

```mermaid
flowchart TD
    PC1["PC1 · Salariés · VLAN 10"] --- SW["SW1 · Pont Linux"]
    PC2["PC2 · Invités · VLAN 20"] --- SW
    SW ---|"802.1Q · VLAN 10 et 20"| R1["R1 · Site utilisateurs"]
    R1 ---|"OSPF · Aire 0 · 10.42.0.0/30"| R2["R2 · Site serveurs"]
    R2 --- WEB["WEB1 · Intranet · 10.42.30.10"]
```

Les deux routeurs échangent les préfixes des réseaux locaux au moyen d’OSPF, mis en œuvre avec FRRouting. La topologie initiale comporte une seule liaison intersite. Sa coupure permettra donc d’étudier la détection d’une interruption de service et le délai de rétablissement après restauration de la liaison.

## Méthode expérimentale

GitHub Actions déploie une maquette temporaire et vérifie le routage, les règles de filtrage et les accès SSH. Un script Python utilise Netmiko pour contrôler les voisins OSPF et tester une modification réversible sur les deux routeurs. Ansible génère ensuite deux fragments de configuration avec Jinja2 et ajuste les coûts OSPF sur le transit. Un second passage sert à vérifier l’idempotence du déploiement.

| Test | Critère de validation |
| --- | --- |
| Routage intersite | L’adjacence OSPF atteint l’état `FULL`. R1 apprend le réseau des serveurs et R2 apprend les deux réseaux utilisateurs. |
| Accès des salariés | Une requête HTTP émise depuis PC1 vers WEB1 reçoit le code `200`. |
| Isolation des invités | PC2 atteint sa passerelle. Sa tentative d’accès à WEB1 incrémente le compteur de la règle de refus sur R1. |
| Modification réversible | Les deux interfaces de transit retrouvent leur configuration initiale après un essai normal et après une exception simulée. |
| Idempotence du déploiement | Une seconde exécution d’Ansible avec les mêmes paramètres ne modifie aucune configuration. |
| Restauration du coût OSPF | La métrique de la route vers WEB1 varie pendant l’essai puis revient à sa valeur initiale. Les configurations de R1 et R2 correspondent aux copies locales. |
| Contrôle préalable | Une copie du plan contenant une adresse en double est rejetée. La version corrigée passe. |
| Supervision | La collecte distingue l’accès HTTP depuis PC1 et les deux connexions TCP de gestion. |
| Interruption et reprise du service | Les horodatages de la coupure, de l’alerte, de la restauration de la liaison et de la première réponse HTTP réussie permettent de calculer les délais de détection et de reprise. |

Blackbox Exporter émet des requêtes HTTP depuis le réseau des salariés et contrôle séparément le service SSH des routeurs. Prometheus collecte les mesures par le réseau de gestion. La simulation d’une coupure, la visualisation avec Grafana et la transmission d’alertes avec Alertmanager sont prévues à l’étape 9.

## Validation avant déploiement

Le [workflow GitHub Actions](.github/workflows/network.yml) sépare les vérifications en deux tâches. La première, `validation`, compare le plan IPv4 à la topologie, contrôle le YAML et les rendus Jinja2, vérifie la syntaxe des scripts et du playbook Ansible et exécute les tests Python. Elle peut être reproduite sans démarrer Docker. Depuis la racine du dépôt, avec Python 3.12, exécuter les commandes suivantes.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r tools/requirements.txt
bash tools/check_ci.sh
deactivate
```

Le [test T05](tools/test_preflight.py) donne à PC1 l’adresse de sa passerelle dans une copie temporaire. Le test exige le rejet de cette copie pour doublon, puis l’acceptation du plan corrigé. Une erreur sur le plan de référence bloque le déploiement.

La seconde tâche, `integration`, ne commence qu’après la réussite de la première sur `master`. Elle crée une maquette sur une machine Ubuntu temporaire. Les demandes de fusion vers `master` exécutent uniquement la validation préalable. Aucune connexion au poste personnel n’est nécessaire.

Pour appliquer une révision localement, vérifier son identifiant et l’état du dépôt avec `git rev-parse HEAD` et `git status --short`. Comparer la révision au commit testé dans GitHub Actions. Après validation locale, suivre les sections de déploiement, de prévisualisation Ansible et de contrôle réseau ci-dessous.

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

## Politique de sécurité

Les règles [de R1](tools/r1.nft) et [de R2](tools/r2.nft) sont chargées au démarrage avant FRRouting et OpenSSH. Les chaînes d’entrée et de transfert rejettent par défaut les flux sans autorisation. La politique de transfert autorise le trafic HTTP du VLAN 10 vers WEB1 et les réponses associées. R1 rejette explicitement les connexions HTTP du VLAN 20 avec une réinitialisation TCP et incrémente le compteur `guest_http`.

L’accès SSH est réservé à l’hôte Linux du laboratoire, identifié par l’adresse `172.28.42.1` sur le pont Docker. Les deux serveurs écoutent uniquement sur leurs adresses de gestion. Le compte `observer` s’authentifie par clé et ne peut consulter que les voisins OSPF. La [configuration SSH](tools/sshd_config) interdit les mots de passe, les connexions root et les redirections de ports. Seul le compte `automation` peut ouvrir un pseudo-terminal. Il exécute une [commande imposée](tools/automation-cli.sh) qui limite les écritures à la description de l’interface de transit.

## Déploiement et validation du réseau

La [topologie Containerlab](netdevops.clab.yml) définit six nœuds et cinq liens. Les ports `eth1` et `eth2` de SW1 affectent les trames entrantes aux VLAN 10 et 20. Sur `eth3`, les deux VLAN sont étiquetés. R1 les termine sur `eth1.10` et `eth1.20`. Seul le transit entre R1 et R2 permet de former une adjacence OSPF. Les réseaux locaux sont annoncés sur des interfaces passives.

L’expérience nécessite un hôte Linux isolé, Docker Engine, un client OpenSSH, [Containerlab avec prise en charge du type FRR](https://containerlab.dev/manual/kinds/frr/) (0.80 ou ultérieur) et un noyau compatible avec les ponts Linux et 802.1Q. Vérifier que les préfixes du plan sont libres, notamment `172.28.42.0/24` pour la gestion. Les commandes suivantes s’exécutent depuis la racine du dépôt.

```bash
python3 tools/check_plan.py
sudo docker build -f tools/router.Dockerfile -t netdevops-router:10.7.1 tools
sudo containerlab deploy -t netdevops.clab.yml
sudo bash tools/check_lab.sh
```

Le [script de validation réseau](tools/check_lab.sh) affiche la table VLAN de SW1 et teste les deux passerelles. Il attend ensuite la convergence pendant au plus 60 secondes avant de contrôler l’accès au serveur. Il appelle ensuite le [test des accès](tools/check_access.sh). Ce dernier vérifie les clés d’hôte à partir de la console Docker, crée une clé cliente temporaire et supprime cette clé et les autorisations de test à la fin de l’essai. Exécuter un seul test à la fois sur un laboratoire dédié.

| Contrôle | Observation attendue |
| --- | --- |
| T01 · Routage | Chaque routeur voit son voisin en état FULL. R1 apprend le réseau serveur via `10.42.0.2`. R2 apprend les deux réseaux utilisateurs via `10.42.0.1`. |
| T02 · Service | PC1 emprunte `eth1` via `10.42.10.1` et reçoit le code HTTP 200 avec le contenu `NetDevOps-WEB1`. |
| T03 · Invités | PC2 atteint sa passerelle. Sa connexion à WEB1 échoue, le compteur de refus augmente et PC1 obtient toujours la page. |
| SSH · Gestion | Les deux routeurs refusent PC1 sur le réseau de gestion. R1 refuse PC2 sur sa passerelle. Les deux lectures depuis l’hôte renvoient le voisin attendu en état Full. |

En cas d’échec, les commandes suivantes permettent de distinguer un défaut de segmentation, une absence de voisinage et une route de retour manquante.

```bash
sudo docker exec clab-netdevops-r1 nft list table inet lab
sudo docker exec clab-netdevops-sw1 bridge vlan show
sudo docker exec clab-netdevops-r1 vtysh -c 'show ip ospf neighbor'
sudo docker exec clab-netdevops-r2 vtysh -c 'show ip route ospf'
```

### Automatisation avec Python et Netmiko

Exécuter les commandes suivantes après le déploiement et le premier contrôle réseau, depuis la racine du dépôt. Le compte utilisé doit pouvoir exécuter `docker exec` sur la maquette. La création de l’environnement virtuel requiert le module Python `venv`.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r tools/requirements.txt
python -m unittest discover -s tools -v
bash tools/check_automation.sh
bash tools/check_lab.sh
deactivate
```

Le [test d’intégration](tools/check_automation.sh) crée une clé SSH temporaire, vérifie les clés d’hôte et lance trois scénarios. Le [client Python](tools/ospf.py) produit pour chaque scénario un rapport JSON contenant les résultats de R1 et R2.

| Scénario | Contrôle effectué |
| --- | --- |
| `read` | Vérification de l’identifiant du voisin, de son état `Full` et de l’interface de transit. |
| `trial` | Ajout de la description `NETDEVOPS-TEST` sur R1 et R2, contrôle du voisinage puis retrait de la description. Une description existante empêche l’écriture. |
| `simulate-failure` | Déclenchement d’une exception Python après l’écriture pour vérifier la restauration. Le lien reste actif pendant cet essai. |

Le client renvoie le code `2` pour l’exception volontaire sur les deux routeurs après restauration. Le script de contrôle attend ce code uniquement pour le dernier scénario. Il compare également la configuration de chaque interface de transit à son état initial via la console Docker. Le dernier passage de `check_lab.sh` vérifie le routage, le service HTTP, le filtrage et les accès SSH.

### Configuration des coûts OSPF avec Ansible

Le [playbook Ansible](tools/transit.yml) utilise les [variables YAML](tools/costs.yml) et un [modèle Jinja2](tools/transit.j2) commun. Le coût sortant vaut 20 sur `eth2` de R1 et 30 sur `eth1` de R2. Ces valeurs distinctes permettent de vérifier que chaque configuration cible la bonne interface. La topologie ne comporte qu’un chemin entre sites. L’essai évalue donc la configuration des coûts et la continuité du service, sans comparer plusieurs chemins.

Depuis la racine du dépôt, sur la maquette déjà déployée, réactiver l’environnement Python préparé ci-dessus. La validation sur Ubuntu 24.04 utilise Python 3.12. Si l’environnement existait avant l’ajout d’Ansible, actualiser les dépendances.

```bash
source .venv/bin/activate
python -m pip install -r tools/requirements.txt
ansible-playbook -i localhost, --syntax-check tools/transit.yml
ansible-playbook -i localhost, --check --diff tools/transit.yml
```

La prévisualisation indique les écarts entre le coût actif et le coût demandé. Après lecture des différences, exécuter la recette sur la maquette dédiée.

```bash
bash tools/check_ansible.sh
bash tools/check_lab.sh
deactivate
```

Le [test T04](tools/check_ansible.sh) vérifie le rejet d’un coût nul et l’absence d’écriture lors de la prévisualisation. Il applique ensuite le playbook deux fois. Il contrôle les fragments `generated/r1.conf` et `generated/r2.conf`, les coûts relus dans FRRouting, le bilan `changed=0` du second passage et l’égalité des configurations actives entre les deux passages. Le test réseau vérifie ensuite les routes et les accès.

Pour une application unique après prévisualisation, utiliser `ansible-playbook -i localhost, --diff tools/transit.yml` avec l’environnement activé. Les coûts restent actifs dans les conteneurs. Une destruction suivie d’un nouveau déploiement rétablit la configuration de démarrage définie dans la topologie.

### Sauvegarde locale et restauration du coût OSPF

Après le déploiement Ansible, les deux interfaces de transit ont un coût explicite. Le [script de sauvegarde](tools/backup.py) enregistre les configurations actives de FRRouting sur l’hôte dans un répertoire horodaté sous `backups/`. Les fichiers bruts restent exclus de Git. La commande `summary` produit un [résumé expurgé](docs/exemple-sauvegarde.json) limité aux noms des routeurs, aux interfaces de transit et aux coûts OSPF.

```bash
dossier=$(python3 tools/backup.py save)
python3 tools/backup.py summary "$dossier"
```

Pour reproduire l’essai sur une maquette dédiée, laisser les deux routeurs accessibles et éviter toute autre modification pendant le test.

```bash
python3 tools/check_restore.py
bash tools/check_lab.sh
```

Le [scénario de restauration](tools/check_restore.py) crée sa propre sauvegarde, modifie le coût de R1 et attend que la métrique de la route vers le réseau de WEB1 évolue. Il relit le coût initial sur disque et le rétablit. Le contrôle final compare les deux configurations actives aux copies initiales, puis `check_lab.sh` vérifie le routage, l’intranet, le filtrage et les accès SSH.

Pour rétablir séparément le coût de R1 à partir du premier dossier, utiliser `python3 tools/backup.py restore "$dossier" r1`, puis `bash tools/check_lab.sh`. La commande accepte aussi `r2`. La restauration porte uniquement sur le coût explicite de l’interface de transit. Les autres paramètres FRR et les règles nftables restent inchangés.

### Supervision avec Prometheus et Blackbox Exporter

Sur l’hôte Linux du laboratoire, Docker Compose doit être disponible et PC1 doit déjà fonctionner. Vérifier la configuration et démarrer les [trois services de supervision](tools/compose.yml) après les essais réseau.

```bash
docker compose -f tools/compose.yml config --quiet
docker compose -f tools/compose.yml up -d
docker compose -f tools/compose.yml ps
python3 tools/check_monitoring.py
```

[Prometheus](http://127.0.0.1:9090/) est accessible depuis l’hôte. La [sonde HTTP](tools/probe-http.yml) emprunte le réseau de PC1 pour consulter WEB1. La [sonde TCP](tools/probe-ssh.yml) part de l’hôte pour lire la bannière SSH de chaque routeur sur le réseau de gestion. La collecte est configurée toutes les cinq secondes dans [prometheus.yml](tools/prometheus.yml).

| Requête PromQL | Observation attendue |
| --- | --- |
| `up` | Quatre cibles collectées, toutes à 1. |
| `probe_success{job="intranet_http"}` | Une série à 1 pour la page de WEB1 depuis PC1. |
| `probe_http_status_code{job="intranet_http"}` | Le serveur répond avec le code 200. |
| `probe_success{job="gestion_ssh"}` | Deux séries à 1, une par routeur. |

Le [test de collecte](tools/check_monitoring.py) exige deux mesures récentes par série. Si une sonde répond mais que le service échoue, `up` peut rester à 1 tandis que `probe_success` passe à 0. Consulter `docker compose -f tools/compose.yml logs --tail 40` pour identifier le service concerné.

Arrêter la supervision avant de détruire la maquette, car la sonde HTTP partage le réseau de PC1. La commande locale conserve le volume des métriques.

```bash
docker compose -f tools/compose.yml down
sudo containerlab destroy -t netdevops.clab.yml
```

### Résultats expérimentaux

Le 20 décembre 2026, le [test d’intégration sur GitHub Actions](https://github.com/MechroukNadia/NetDevOps-Lab/actions/runs/50609362907) a validé T01 et T02 sur une machine Ubuntu temporaire. Chaque poste a reçu deux réponses ICMP de sa passerelle sur deux requêtes. Les deux routeurs ont atteint l’état `Full` et les trois routes attendues ont été installées. Depuis PC1, la requête vers `10.42.30.10` est passée par `10.42.10.1` sur `eth1`. WEB1 a répondu `HTTP/1.0 200 OK` avec le texte `NetDevOps-WEB1`.

Le [premier essai](https://github.com/MechroukNadia/NetDevOps-Lab/actions/runs/50609224290) avait validé le routage, mais la connexion TCP au port 80 échouait. L’image Alpine ne fournissait pas la commande BusyBox `httpd`. Le [correctif de WEB1](https://github.com/MechroukNadia/NetDevOps-Lab/commit/3929290c2580345a562b5b4a4e8e853cbdedff39) démarre le serveur HTTP de Python après la configuration du réseau. Ce cas illustre l’intérêt de vérifier le contenu de la réponse en plus des routes.

Une [deuxième exécution réussie](https://github.com/MechroukNadia/NetDevOps-Lab/actions/runs/50609502948) a reproduit ces résultats sur une nouvelle machine. Le [workflow de validation](.github/workflows/network.yml) déploie les six nœuds, exécute les contrôles et détruit la maquette à chaque essai. Il se lance manuellement ou lors d’une modification de la topologie, du plan IPv4, des fichiers du dossier `tools` ou du workflow sur `master`.

Le 21 décembre 2026, après un [premier essai du filtrage](https://github.com/MechroukNadia/NetDevOps-Lab/actions/runs/50769864899), la [recette avec filtrage et accès SSH](https://github.com/MechroukNadia/NetDevOps-Lab/actions/runs/50770162711) a confirmé les routes OSPF et la réponse HTTP 200 pour PC1. PC2 a reçu une réponse de sa passerelle, mais R1 a bloqué sa requête HTTP. Le compteur `guest_http` est passé de 0 à 1. Les trois tentatives de connexion au port 22 depuis les postes ont été rejetées. Depuis l’hôte, les deux sessions SSH ont renvoyé la liste des voisins OSPF. Après le retrait de la clé de test, les deux serveurs ont refusé une nouvelle authentification avec cette clé.

Le 23 décembre 2026, le [premier essai Netmiko](https://github.com/MechroukNadia/NetDevOps-Lab/actions/runs/51391169509) a échoué avant l’écriture sur les routeurs. Netmiko regroupait le motif de lecture SSH entre parenthèses, ce qui rendait invalide la position de l’option multiligne. Le [correctif](https://github.com/MechroukNadia/NetDevOps-Lab/commit/54afd4ab149fed6120f24a63f8470d327d2a8c96) transmet cette option séparément. Les tests unitaires reproduisent désormais ce traitement des réponses.

Lors du [deuxième essai](https://github.com/MechroukNadia/NetDevOps-Lab/actions/runs/51391594210), la collecte des voisins a réussi. Le client a ensuite interprété la note `% Configuration applied with notes` comme une erreur. Le [contrôle des écritures](https://github.com/MechroukNadia/NetDevOps-Lab/commit/91be29d602ad8897498ca72bf4d559d4920815ca) tient désormais compte du code de retour de `vtysh` et de la valeur relue sur chaque routeur. Les diagnostics restent visibles dans les journaux.

La [validation du 23 décembre 2026](https://github.com/MechroukNadia/NetDevOps-Lab/actions/runs/51392049405) a confirmé les sept tests unitaires et les trois scénarios Netmiko. R1 et R2 ont conservé leur voisin en état `Full` à chaque relevé. Après les deux essais d’écriture, y compris celui avec exception simulée, les configurations des interfaces de transit étaient identiques aux références initiales. Avant et après les essais, PC1 a reçu la page attendue avec le code HTTP 200. Les deux requêtes de PC2 ont fait passer le compteur `guest_http` de 0 à 1 puis de 1 à 2.

Le 30 décembre 2026, la [recette Ansible sur GitHub Actions](https://github.com/MechroukNadia/NetDevOps-Lab/actions/runs/52640848172) a validé T04. La prévisualisation a signalé les deux écarts sans modifier les routeurs. Les coûts relus après application étaient de 20 sur R1 et de 30 sur R2. Le second passage a donné `changed=0`, `unreachable=0` et `failed=0`. La comparaison des configurations FRR a confirmé l’absence de changement.

Après le déploiement, la métrique OSPF de la route vers le réseau serveur était de 30 sur R1. Celle des deux routes vers les VLAN utilisateurs était de 40 sur R2. Ces métriques incluent le coût du réseau de destination. Les voisins sont restés en état `Full` lors des contrôles. PC1 a reçu le contenu attendu avec le code HTTP 200 et le refus de PC2 a fait passer le compteur `guest_http` de 2 à 3. Les contrôles SSH ont également réussi.

Le 30 décembre 2026, le [test de restauration sur les six conteneurs](https://github.com/MechroukNadia/NetDevOps-Lab/actions/runs/52857070682) a mis en évidence l’effet du coût de transit sur la route vers WEB1.

| Mesure sur R1 | Avant | Pendant | Après restauration |
| --- | ---: | ---: | ---: |
| Coût OSPF de l’interface `eth2` | 20 | 30 | 20 |
| Métrique de la route vers `10.42.30.0/24` | 30 | 40 | 30 |

Les deux configurations FRR finales étaient identiques aux copies sauvegardées. Les trois routes attendues étaient installées. PC1 a reçu la page de WEB1 avec le code HTTP 200. La requête de PC2 a fait passer le compteur de refus de 3 à 4. Les contrôles des accès SSH ont réussi sur les deux routeurs.

Le 1er janvier 2027, [la validation du pipeline](https://github.com/MechroukNadia/NetDevOps-Lab/actions/runs/53175211889) a confirmé le rejet de la copie du plan contenant un doublon sur PC1. Le plan corrigé a été accepté. Les 21 tests de cette révision ont réussi avant le démarrage de la tâche d’intégration.

Le même jour, [le test de supervision](https://github.com/MechroukNadia/NetDevOps-Lab/actions/runs/53175784855) a validé 26 tests Python et deux mesures récentes pour chacune des huit séries. La sonde de PC1 a reçu le code 200 et le contenu attendu de WEB1. Les deux routeurs ont présenté leur bannière SSH. Pour la page absente, la sonde a renvoyé `probe_http_status_code 404` et `probe_success 0`. Le journal de WEB1 a confirmé l’adresse source `10.42.10.10`. Le dernier contrôle réseau a confirmé le service pour PC1 et le refus pour PC2.

## Documentation

- [Architecture et choix techniques](docs/architecture.md)
- [Préparation de l’environnement](docs/jour-01.md)
- [Étapes de réalisation et critères de validation](docs/parcours.md)
