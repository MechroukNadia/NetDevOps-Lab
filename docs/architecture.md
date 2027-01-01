# Architecture cible et choix d’exploitation

[Accueil](../README.md) · [Plan des adresses](../design/adressage.csv) · [Tests](parcours.md)

## Choisir l’environnement

| Critère | GNS3 | Containerlab |
| --- | --- | --- |
| Premier contact | Interface graphique familière après Packet Tracer | Quelques notions de terminal et de YAML à acquérir |
| Ressources | Accepte Docker et des machines virtuelles. Une VM GNS3 est souvent recommandée sous Windows. | Pour ce projet, tous les équipements sont des conteneurs Linux. Sous Windows, un environnement WSL 2 héberge l’ensemble. |
| Reproduction | Projet exportable avec dépendances à vérifier | Définition textuelle des nœuds, images et liens facile à relire dans Git |
| Images | Choix ouvert. Certaines images Cisco requièrent un accès distinct. | FRRouting et Linux permettent de réaliser ce laboratoire avec des logiciels libres. |
| Cas favorable | Explorer visuellement des équipements de différents constructeurs | Tester des changements et reconstruire souvent la même topologie |

**Environnement retenu.** Containerlab avec Docker Engine sur Linux. La validation automatisée utilise Ubuntu 24.04. Sous Windows, utiliser une distribution Ubuntu sous WSL 2 ou une VM Linux avec prise en charge des VLAN et de nftables. Les tests de la CI concernent uniquement la machine Ubuntu temporaire.

## Suivre une requête

```mermaid
flowchart TD
    PC1["PC1 · 10.42.10.10"] ---|"Accès VLAN 10"| SW["SW1 · pont Linux avec filtrage VLAN"]
    PC2["PC2 · 10.42.20.10"] ---|"Accès VLAN 20"| SW
    SW ---|"Trunk étiqueté 10 et 20"| R1["R1 · passerelles des deux VLAN"]
    R1 ---|"10.42.0.0/30 · OSPF aire 0"| R2["R2 · passerelle du réseau serveurs"]
    R2 ---|"10.42.30.0/24"| WEB["WEB1 · 10.42.30.10 · HTTP"]
```

1. PC1 connaît la route du réseau des serveurs via 10.42.10.1. Il cherche l’adresse MAC de cette passerelle avec ARP.
2. SW1 reçoit une trame non étiquetée sur le port d’accès de PC1. Il ajoute l’étiquette VLAN 10 en sortie sur le lien partagé vers R1. Le VLAN 20 emprunte le même câble virtuel avec une autre étiquette.
3. R1 reçoit le paquet sur eth1.10. Le filtrage Linux vérifie si le transfert est permis. OSPF lui a appris le préfixe 10.42.30.0/24 via R2.
4. R2 remet le paquet au serveur. WEB1 utilise 10.42.30.1 pour revenir vers les deux réseaux clients. R2 doit avoir appris ces réseaux via R1. La réponse emprunte le chemin inverse.
5. Pour PC2, le trafic entre par eth1.20. La politique de filtrage interdit l’accès à l’intranet. On mesure le compteur de refus pour distinguer cette décision d’une absence de route.

**OSPF** échange les routes sur le transit uniquement. Les réseaux locaux sont annoncés avec des interfaces passives, qui n’essaient pas de former de voisinage avec les postes. Ce premier réseau n’a qu’un chemin entre sites. Une coupure provoquera une indisponibilité, ce qui permettra de tester la détection. Un troisième routeur offrira ensuite un chemin de secours.

**Séparation des flux.** Seuls PC1, R1 et R2 sont raccordés au réseau de gestion par eth0. PC2 et WEB1 utilisent uniquement leur interface de données. Le contrôle HTTP impose eth1 et vérifie le prochain saut. Aucune route de gestion n’est annoncée dans OSPF. Les pare-feu interdisent le transit entre la gestion et les réseaux de données.

## Qui fait quoi ?

| Composant | Choix et limite | Vérification prévue |
| --- | --- | --- |
| Containerlab et FRR | La CI installe Containerlab 0.83.0 et construit [une image locale](../tools/router.Dockerfile) à partir de FRR 10.7.1. Le [script de démarrage](../tools/start-router.sh) installe le filtrage avant de lancer SSH puis FRR. | Contrôler les préfixes appris et l’état Full sur les deux routeurs. |
| Linux | Le pont de SW1 filtre les VLAN. R1 termine la liaison 802.1Q. Les deux routeurs appliquent une politique de refus par défaut sur les entrées et les transferts. | Contrôler les deux passerelles, la réponse HTTP de WEB1 et les compteurs de refus. |
| SSH et automatisation | Le compte `observer` est limité à `show ip ospf neighbor`. Le compte `automation` utilise une [commande imposée](../tools/automation-cli.sh) qui limite les écritures à une description temporaire sur le transit. | Vérifier les clés d’hôte, les refus depuis les postes et la commande réellement exécutée depuis la gestion. |
| Ansible et Jinja2 | Le [playbook](../tools/transit.yml) s’exécute sur `localhost`. Il rend un fragment FRR par routeur et appelle `vtysh` par la console Docker. | Contrôler les coûts actifs et comparer les configurations complètes après deux exécutions. |
| Supervision | Blackbox Exporter teste HTTP depuis le réseau de PC1. Une sonde TCP distincte teste le service SSH des routeurs sur le réseau de gestion. Prometheus collecte les mesures. Les tableaux de bord Grafana et la transmission des alertes sont prévus à l’étape 9. | Interrompre le transit. La sonde doit rester joignable et le contrôle HTTP doit échouer. Un test SSH ne valide pas OSPF. |
| Extension SNMP | FRR peut communiquer avec un agent via AgentX. Il faut un agent SNMP et un collecteur tel que snmp_exporter. Cette extension servira aux compteurs d’interfaces. | Comparer les compteurs avec les statistiques locales. Évaluer SNMPv3 avant déploiement. |

## Du code à la mesure

```mermaid
flowchart TD
    Git["Git · données et modèles"] --> CI["GitHub Actions · maquette temporaire"]
    CI -->|"Statut de la révision"| Human["Relecture et décision locale"]
    Human -->|"Même commit"| Ansible["Ansible et Jinja2 · rendu local"]
    Ansible -->|"Prévisualisation puis application des écarts"| Lab["Laboratoire local"]
    Check["Python et Netmiko"] -->|"SSH · lecture et essai réversible"| Lab
    Probe["Sonde depuis PC1"] -->|"HTTP par le transit"| Lab
    Prom["Prometheus"] -->|"Lit les mesures"| Probe
    Prom -.->|"Étape 9"| AM["Alertmanager"]
    Grafana["Grafana"] -.->|"Étape 9"| Prom
```

Le transfert entre GitHub et la machine est initié par la personne qui déploie. Le statut de la CI ne lance aucune commande sur le PC. Vérifier l’identifiant du commit, les différences et la sauvegarde. Tester un changement réduit avant de généraliser. Si le test échoue, restaurer l’état précédent depuis la gestion locale, tester les deux flux et conserver la chronologie de l’incident.

## Contrôles avant déploiement

La tâche `validation` exécute [check_ci.sh](../tools/check_ci.sh) sur un environnement Python isolé. Le [contrôle préalable](../tools/preflight.py) compare le plan IPv4 à la topologie, vérifie le câblage, les clés YAML et les coûts OSPF, puis rend le modèle Jinja2 avec les variables de chaque routeur. Le résultat doit contenir exactement les trois lignes FRR attendues. La compilation Python, les vérifications de syntaxe des scripts shell et du playbook Ansible et les tests unitaires complètent cette étape.

La tâche `integration` dépend du succès de `validation`. Elle s’exécute sur une nouvelle machine GitHub Actions pour les modifications techniques sur `master` ou un lancement manuel sur cette branche. Une demande de fusion vers `master` exécute uniquement les contrôles préalables. Le [test T05](../tools/test_preflight.py) lance le même validateur sur une copie où PC1 possède l’adresse de sa passerelle. Il attend un refus pour doublon, rétablit la copie et vérifie son acceptation. Le fichier du dépôt reste intact.

## Collecte HTTP et TCP

Le [projet Compose](../tools/compose.yml) ajoute trois services à la maquette Linux. Les mesures suivent deux chemins distincts.

```mermaid
flowchart TD
    Prom["Prometheus · hôte Linux"] -->|"Réseau de gestion"| HTTP["Sonde HTTP · réseau de PC1"]
    Prom -->|"Boucle locale"| TCP["Sonde TCP · réseau de l’hôte"]
    HTTP -->|"VLAN 10 et transit OSPF"| Web["WEB1 · port 80"]
    TCP -->|"Gestion"| R1["R1 · port 22"]
    TCP -->|"Gestion"| R2["R2 · port 22"]
```

La [sonde HTTP](../tools/probe-http.yml) partage l’espace réseau de PC1. Elle reçoit les demandes de mesure sur `172.28.42.21:9115` et joint WEB1 par `eth1`. Une réponse valide doit avoir le code 200 et contenir `NetDevOps-WEB1`. Une requête distincte vers une page absente permet de vérifier que la sonde signale un échec et que WEB1 voit bien l’adresse source de PC1.

La [sonde TCP](../tools/probe-ssh.yml) partage le réseau de l’hôte et écoute sur `127.0.0.1:9116`. Elle ouvre une connexion vers le port 22 de chaque routeur et attend la bannière SSH sans s’authentifier. Les tests de clés et de restrictions de commandes restent assurés par [check_access.sh](../tools/check_access.sh).

[Prometheus](../tools/prometheus.yml) écoute sur `127.0.0.1:9090` et collecte les mesures toutes les cinq secondes. Le [contrôle de collecte](../tools/check_monitoring.py) exige deux échantillons distincts, postérieurs au lancement du test et âgés de quinze secondes au plus. Les huit séries comprennent quatre états de collecte, trois résultats de sonde et un code HTTP. Le délai maximal de démarrage prévu est de 90 secondes.

| Indicateur | Interprétation |
| --- | --- |
| `up = 0` | Prometheus ne parvient pas à collecter les métriques de la cible. |
| `up = 1` et `probe_success = 0` | La sonde répond mais le service contrôlé échoue au test. |
| `up = 1` et `probe_success = 1` | La collecte et la vérification du service réussissent. |

## Modification réversible du transit

Le [client Netmiko](../tools/ospf.py) ouvre une session SSH par routeur. Le pilote `terminal_server` dialogue avec la commande imposée par OpenSSH. Sur R1, le voisin attendu est `2.2.2.2` sur `eth2`. Sur R2, il s’agit de `1.1.1.1` sur `eth1`. Le script exige un seul voisin en état `Full` sur l’interface prévue.

La description d’interface permet de tester une écriture dans la configuration active de FRRouting sans modifier le coût OSPF ni les adresses. Si la description est déjà renseignée, le test s’arrête sur ce routeur. Sinon, le client applique `NETDEVOPS-TEST`, relit la valeur et contrôle l’adjacence. Le bloc `finally` demande le retrait du marqueur, y compris si le client provoque une exception. La commande imposée refuse de supprimer une autre valeur.

Le [script de contrôle](../tools/check_automation.sh) enregistre la section de configuration de chaque interface de transit par la console Docker. Après chaque scénario, il la compare octet par octet à la référence initiale. Ce contrôle indépendant complète la relecture par SSH. Les essais portent sur une maquette dédiée, sans modification concurrente.

## Déploiement des coûts OSPF

Les [variables YAML](../tools/costs.yml) définissent un coût sortant entier par routeur. Le playbook valide les deux valeurs avant toute écriture et vérifie que chaque interface de transit est configurée en mode OSPF point à point. Il applique le [modèle Jinja2](../tools/transit.j2) à R1 puis à R2.

| Routeur | Interface locale | Voisin | Coût demandé |
| --- | --- | --- | --- |
| R1 | `eth2` | R2 | 20 |
| R2 | `eth1` | R1 | 30 |

Le mode `--check` lit la configuration active et présente les écarts. En mode normal, le playbook conserve les fragments dans `generated/`, répertoire exclu de Git. Il ne transmet les commandes de configuration qu’aux interfaces dont le coût diffère, puis relit les deux configurations. Les comptes SSH restent inchangés. L’accès au moteur Docker est nécessaire sur l’hôte qui exécute Ansible.

Le [test T04](../tools/check_ansible.sh) compare les sorties complètes de `show running-config` avant et après la prévisualisation, puis entre les deux applications. Cette seconde comparaison complète le compteur de changements déclaré par Ansible. Les copies temporaires sont supprimées en fin de test. Les deux écritures sont successives et le playbook ne réalise pas de retour arrière automatique si la seconde échoue.

## Sauvegarde et vérification de la restauration

Sur l’hôte du laboratoire, [backup.py](../tools/backup.py) lit la sortie de `show running-config` sur chacun des deux routeurs. Chaque capture crée un sous-répertoire privé en mode `0700` et trois fichiers en mode `0600`. Les fichiers `r1.conf` et `r2.conf` contiennent les configurations FRR actives. Le fichier `manifest.json` contient leurs empreintes SHA-256. La relecture vérifie les deux fichiers avant toute restauration. Ces empreintes permettent de détecter une altération accidentelle. Leur conservation dans le même dossier suppose un hôte de confiance.

Le [résumé JSON](exemple-sauvegarde.json) est construit à partir de champs prédéfinis. Il exclut les descriptions libres et les autres lignes de configuration. Les copies complètes restent locales. Dans GitHub Actions, elles disparaissent avec la machine temporaire.

La restauration extrait un seul coût entier compris entre 1 et 65535 sur l’interface point à point prévue. Elle refuse une valeur absente ou ambiguë. La commande `restore` sélectionne le routeur, applique uniquement ce coût si nécessaire et le relit. Le script ne rejoue aucune commande provenant des fichiers sauvegardés.

Le [test de restauration](../tools/check_restore.py) observe sur R1 la route OSPF vers `10.42.30.0/24` via `10.42.0.2`. Il attend au maximum 45 secondes à chaque changement de métrique. Si la vérification intermédiaire échoue, le bloc `finally` tente de rétablir le coût initial. Si une troisième valeur apparaît pendant l’essai, le test s’arrête pour préserver cette modification concurrente. La comparaison finale porte sur les deux sorties FRR complètes. R2 sert de témoin.

## Sécurité dès le premier démarrage

- Le compte `observer` reçoit une clé publique temporaire pendant le test. La clé privée reste dans un répertoire temporaire de l’hôte. Le serveur ignore les clés personnelles éventuellement installées par Containerlab dans les répertoires utilisateurs. Aucun port de routeur n’est publié sur l’hôte.
- Le compte `automation` accepte uniquement la clé publique temporaire placée dans `/run/automation.pub`. Le script de contrôle retire cette autorisation sur les deux routeurs à la fin des essais.
- Le client compare la clé d’hôte présentée en SSH à celle obtenue par la console Docker. La confiance repose donc sur l’intégrité du moteur Docker. Pour une observation locale persistante, le fichier réservé à la clé publique est `/etc/ssh/lab_authorized_keys` dans chaque routeur. Le test utilise un fichier distinct dans `/run`.
- WEB1 écoute sur 10.42.30.10:80 dans la maquette. La future interface Grafana devra rester locale. La CI construit sa propre maquette, sans accès au moteur Docker du poste personnel.
- Conserver les sauvegardes réelles hors du dépôt. Examiner les fichiers indexés et leur historique avant publication. Révoquer un secret divulgué, même si le fichier a ensuite été supprimé.

## Documentation technique

- [GNS3 et les images d’équipement](https://docs.gns3.com/docs/using-gns3/beginners/install-from-marketplace) · [Containerlab sur Windows](https://containerlab.dev/windows/) · [Type FRR et accès SSH](https://containerlab.dev/manual/kinds/frr/)
- [OSPFv2 dans FRR](https://docs.frrouting.org/en/latest/ospfd.html) · [Netmiko, plateformes testées](https://github.com/ktbyers/netmiko/blob/develop/PLATFORMS.md) · [Ansible, module template](https://docs.ansible.com/projects/ansible/latest/collections/ansible/builtin/template_module.html)
- [Blackbox Exporter](https://github.com/prometheus/blackbox_exporter) · [SNMP et FRR](https://docs.frrouting.org/en/latest/snmp.html) · [Sécurité de GitHub Actions](https://docs.github.com/en/actions/reference/security/secure-use)
