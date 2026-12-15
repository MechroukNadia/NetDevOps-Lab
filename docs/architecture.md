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

**Décision provisoire** — Containerlab sur Ubuntu, avec WSL 2 si le poste utilise Windows. Le choix dépend du diagnostic et du support réseau du noyau. Une VM Ubuntu dédiée reste une solution de repli si les fonctions VLAN ou de filtrage manquent. GNS3 reste pertinent si l’objectif devient la manipulation graphique. Les deux approches acceptent des conteneurs. La consommation réelle dépend des images retenues.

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

**OSPF** échange les routes sur le transit uniquement. Les réseaux locaux seront annoncés avec des interfaces passives, qui n’essaient pas de former de voisinage avec les postes. Ce premier réseau n’a qu’un chemin entre sites. Une coupure provoquera une indisponibilité, ce qui permettra de tester la détection. Un troisième routeur offrira ensuite un chemin de secours.

**Séparation** — eth0 est réservée à la gestion. Les préfixes des sites ne doivent jamais emprunter la passerelle Docker. Les routes vers les réseaux du laboratoire seront explicites sur les hôtes. Le service HTTP écoutera sur son adresse de données. Le poste invité ne doit pas avoir accès au réseau de gestion. Au lancement on vérifiera les interfaces des conteneurs, l’isolation des chemins de gestion, les conflits VPN/Docker et les ports réellement accessibles. Aucune route de gestion ne sera annoncée dans OSPF.

## Qui fait quoi ?

| Composant | Choix et limite | Vérification prévue |
| --- | --- | --- |
| Containerlab et FRR | Candidat de référence, Containerlab 0.80 ou ultérieur avec le type frr et l’image quay.io/frrouting/frr:containerlab-10.7.1. Versions exactes à verrouiller après essai. L’image FRR standard de même numéro ne lance pas SSH. | Valider le téléchargement, le démarrage de zebra et ospfd et l’adjacence FULL. |
| Linux | Pont avec filtrage VLAN sur SW1. Sur R1, sous-interfaces 802.1Q et règles nftables pour les flux transférés. Une liste de préfixes OSPF ne remplace pas un filtre de paquets. | Contrôler les étiquettes, les deux passerelles et les compteurs. Si l’image FRR ne contient pas les utilitaires, piloter l’espace réseau depuis Ubuntu avec les outils de l’hôte. |
| Python et Netmiko | Pilote linux vers un shell Linux du laboratoire, puis appel de vtysh, la console de FRR. Le compte admin de l’image ouvre directement vtysh. Le shell Linux fourni via root est très privilégié. Le réserver au lab isolé, par clé dédiée et avec contrôle de la clé hôte. Préférer un compte restreint dès que possible. | Vérifier le type de shell avant le premier essai en lecture. Lire les voisins et essayer une modification réversible, par exemple une description d’interface. |
| Ansible et Jinja2 | Rendu local avec ansible.builtin.template. Ansible exécuté sur localhost pourra appliquer via le moteur Docker local et vtysh. Cela évite de supposer Python installé dans les routeurs ou une collection FRR maintenue. | Rendre deux fichiers différents depuis le même modèle, comparer et appliquer seulement les changements nécessaires. Confirmer l’idempotence. |
| Supervision | Blackbox Exporter teste HTTP depuis le réseau de PC1. Une sonde TCP distincte teste le service SSH des routeurs sur le réseau de gestion. Prometheus collecte les mesures. Grafana les affiche. Alertmanager groupe et transmet les alertes. | Interrompre le transit. La sonde doit rester joignable et le contrôle HTTP doit échouer. Un test SSH ne valide pas OSPF. |
| Extension SNMP | FRR peut communiquer avec un agent via AgentX. Il faut un agent SNMP et un collecteur tel que snmp_exporter. Cette extension servira aux compteurs d’interfaces. | Comparer les compteurs avec les statistiques locales. Évaluer SNMPv3 avant déploiement. |

## Du code à la mesure

```mermaid
flowchart TD
    Git["Git · données et modèles"] --> CI["GitHub Actions · contrôles hors ligne"]
    CI -->|"Statut de la révision"| Human["Relecture et décision locale"]
    Human -->|"Même commit"| Ansible["Ansible et Jinja2 · rendu local"]
    Ansible -->|"Diff et sauvegarde avant application"| Lab["Laboratoire local"]
    Check["Python et Netmiko"] -->|"SSH · lecture avant et après"| Lab
    Probe["Sonde depuis PC1"] -->|"HTTP par le transit"| Lab
    Prom["Prometheus"] -->|"Lit les mesures"| Probe
    Prom -->|"Règle déclenchée"| AM["Alertmanager"]
    Grafana["Grafana"] -->|"Requêtes"| Prom
```

Le transfert entre GitHub et la machine est initié par la personne qui déploie. Le statut de la CI ne lance aucune commande sur le PC. Vérifier l’identifiant du commit, les différences et la sauvegarde. Tester un changement réduit avant de généraliser. Si le test échoue, restaurer l’état précédent depuis la gestion locale, tester les deux flux et conserver la chronologie de l’incident.

## Sécurité dès le premier démarrage

- Isoler le laboratoire avant de démarrer SSH. Remplacer les identifiants par défaut de l’image, restreindre les sources d’administration et vérifier le refus d’une connexion par mot de passe. Ne publier aucun port de routeur sur l’hôte.
- Utiliser des clés dédiées locales. Vérifier l’empreinte des hôtes via la console locale. Contrôler les clés publiques que Containerlab injecte automatiquement. Ne transmettre aucune clé privée à GitHub Actions.
- Restreindre les interfaces web à 127.0.0.1. Ne connecter ni le laboratoire ni le socket Docker au service d’intégration en ligne. L’accès à Docker donne des privilèges importants.
- Conserver les sauvegardes réelles hors du dépôt. Examiner les fichiers indexés et leur historique avant publication. Révoquer un secret divulgué, même si le fichier a ensuite été supprimé.

## Documentation technique

- [GNS3 et les images d’équipement](https://docs.gns3.com/docs/using-gns3/beginners/install-from-marketplace) · [Containerlab sur Windows](https://containerlab.dev/windows/) · [Type FRR et accès SSH](https://containerlab.dev/manual/kinds/frr/)
- [OSPFv2 dans FRR](https://docs.frrouting.org/en/latest/ospfd.html) · [Netmiko, plateformes testées](https://github.com/ktbyers/netmiko/blob/develop/PLATFORMS.md) · [Ansible, module template](https://docs.ansible.com/projects/ansible/latest/collections/ansible/builtin/template_module.html)
- [Blackbox Exporter](https://github.com/prometheus/blackbox_exporter) · [SNMP et FRR](https://docs.frrouting.org/en/latest/snmp.html) · [Sécurité de GitHub Actions](https://docs.github.com/en/actions/reference/security/secure-use)
