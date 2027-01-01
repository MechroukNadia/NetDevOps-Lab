# NetDevOps Lab

**Automatisation, sécurisation et supervision d’un réseau d’entreprise multisite**

**Après une modification du routage, comment vérifier que les salariés peuvent toujours consulter l’intranet et que les invités en restent exclus ?**

Pour répondre à cette question, j’ai reproduit deux sites d’entreprise avec **Docker et Containerlab**. Dans cette maquette, un salarié et un invité tentent d’ouvrir la même page web depuis deux réseaux distincts. J’ai automatisé les changements de configuration et les tests d’accès pour pouvoir répéter cette expérience avant et après chaque intervention.

## Architecture de la solution

La maquette comprend six nœuds. Le premier site regroupe les postes utilisateurs, un commutateur et un routeur. Le second héberge le serveur de l’intranet derrière son propre routeur.

```mermaid
flowchart TD
    subgraph A["Site 1 · Utilisateurs"]
        PC1["PC1 · Salarié · 10.42.10.10"] ---|VLAN 10| SW1["SW1 · Commutateur Linux"]
        PC2["PC2 · Invité · 10.42.20.10"] ---|VLAN 20| SW1
        SW1 ---|Liaison 802.1Q| R1["R1 · Routage et filtrage"]
    end
    subgraph B["Site 2 · Serveurs"]
        R2["R2 · Passerelle du site"] ---|10.42.30.0/24| WEB1["WEB1 · Intranet · 10.42.30.10"]
    end
    R1 ---|OSPF · Aire 0 · 10.42.0.0/30| R2
```

**Comment une requête arrive-t-elle jusqu’à l’intranet ?**

1. **Séparation des utilisateurs.** SW1 place le poste salarié dans le VLAN 10 et le poste invité dans le VLAN 20. Sur la liaison commune vers R1, une étiquette 802.1Q indique à quel VLAN appartient chaque trame.
2. **Contrôle des accès.** R1 sert de passerelle aux deux VLAN. Ses règles `nftables` autorisent les requêtes HTTP de PC1 vers WEB1 et rejettent celles de PC2. Les VLAN séparent les deux groupes. Le pare-feu détermine ensuite quels échanges sont autorisés.
3. **Routage entre les sites.** Les routeurs utilisent FRRouting pour échanger leurs routes avec OSPF. R1 apprend comment joindre le réseau des serveurs (`10.42.30.0/24`). R2 apprend les routes de retour vers les deux réseaux utilisateurs.

Un réseau de gestion distinct, `172.28.42.0/24`, permet à l’hôte Linux d’administrer les routeurs par SSH avec une clé. Les postes utilisateurs ne sont pas autorisés à ouvrir de session SSH sur les routeurs.

## Comment j’ai vérifié les accès

Un échec de connexion depuis le poste invité peut avoir plusieurs causes. Pour l’attribuer au filtrage, j’ai associé chaque essai à une observation sur le réseau.

| Essai | Résultat observé | Ce que j’ai pu vérifier |
| --- | --- | --- |
| Les deux postes contactent leur passerelle | Les deux reçoivent une réponse au ping | Chaque poste communique avec son routeur local. |
| R1 et R2 échangent leurs routes | Voisinage OSPF à l’état `Full` et trois routes apprises | Les deux sites disposent des routes aller et retour. |
| Le salarié ouvre l’intranet | Code HTTP `200` et contenu `NetDevOps-WEB1` | PC1 atteint le bon serveur et reçoit la page attendue. |
| L’invité ouvre la même page | Connexion refusée et compteur `guest_http` en hausse sur R1 | La règle prévue pour le VLAN 20 a bien rejeté la requête. |

Après le refus de la requête de PC2, je vérifie de nouveau l’accès depuis PC1. Ce dernier contrôle permet d’écarter une indisponibilité générale de l’intranet.

## Automatiser les changements et vérifier leur effet

Avec **Python et Netmiko**, j’ai automatisé la lecture des voisins OSPF sur les deux routeurs via SSH. Pour tester une première modification réversible, mon script ajoute une description temporaire sur les interfaces de transit, puis rétablit leur état initial. J’ai aussi provoqué une erreur dans le script après l’écriture pour vérifier que la restauration fonctionne dans ce cas.

Avec **Ansible et Jinja2**, j’ai séparé les paramètres propres à chaque routeur du modèle de configuration commun. Le playbook lit les coûts OSPF dans un fichier YAML, affiche les différences en mode prévisualisation, puis applique les changements demandés. Au second passage, Ansible indique `changed=0`. C’est le principe de l’**idempotence**. Une fois la configuration souhaitée en place, relancer le playbook avec les mêmes paramètres ne modifie plus les routeurs.

### Une expérience sur le coût OSPF

J’ai sauvegardé les configurations actives des deux routeurs, augmenté le coût de la liaison sur R1, puis restauré sa valeur initiale à partir de la sauvegarde locale.

| Mesure sur R1 | Avant | Après modification | Après restauration |
| --- | ---: | ---: | ---: |
| Coût de l’interface de transit `eth2` | 20 | 30 | 20 |
| Métrique de la route vers le réseau de WEB1 | 30 | 40 | 30 |

Pourquoi la métrique initiale vaut-elle 30 alors que le coût du transit vaut 20 ? OSPF additionne les coûts du trajet. Ici, les 10 points supplémentaires correspondent au coût de l’interface de R2 vers le réseau des serveurs. La maquette possède une seule liaison entre les sites, ce qui explique pourquoi le chemin emprunté est resté le même.

Après restauration, les configurations actives correspondaient aux sauvegardes. J’ai ensuite contrôlé les routes et les accès des deux postes pour vérifier le résultat du point de vue des utilisateurs.

## Tester automatiquement avec GitHub Actions

J’ai organisé les contrôles en deux temps pour détecter les erreurs le plus tôt possible.

- **Avant le déploiement**, le workflow vérifie le plan IPv4, la topologie, les configurations générées et la syntaxe des scripts et du playbook. Dans une copie du plan, un test attribue volontairement à PC1 la même adresse IP que sa passerelle. Le contrôle détecte le doublon, puis accepte la copie corrigée.
- **Sur une machine Ubuntu temporaire**, GitHub Actions déploie les six nœuds avec Containerlab et teste le routage, le filtrage, l’automatisation, la restauration et la supervision. À la fin de l’essai, les conteneurs sont supprimés.

Le 1er janvier 2027, les **26 tests Python** et les essais d’intégration sur la maquette ont réussi.

## Superviser le service avec Prometheus

J’ai déployé Prometheus et deux sondes Blackbox Exporter avec Docker Compose. Prometheus collecte les mesures toutes les cinq secondes. Le point de départ de chaque sonde dépend de ce que je cherche à vérifier.

| Sonde | Point de départ | Vérification |
| --- | --- | --- |
| HTTP | Réseau de PC1, dans le VLAN des salariés | WEB1 renvoie le code `200` et le contenu attendu. |
| TCP | Hôte Linux, sur le réseau de gestion | R1 et R2 répondent sur le port 22 et présentent une bannière SSH. |

Pour tester la sonde HTTP, je lui ai demandé de consulter une page inexistante. WEB1 a répondu `404` et la sonde a indiqué `probe_success=0`. Le journal du serveur a confirmé que la requête provenait de PC1.

Cet essai illustre la différence entre deux mesures. La métrique `up` indique si Prometheus a pu récupérer les mesures de la sonde. La métrique `probe_success` indique si le service testé a répondu comme prévu. Une collecte peut donc réussir alors que la page demandée est indisponible.

<details>
<summary><strong>Reproduire les essais sur un hôte Linux</strong></summary>

Exécuter les commandes depuis la racine du dépôt. Les contrôles préalables nécessitent Python 3.12 et le module `venv`.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r tools/requirements.txt
bash tools/check_ci.sh
```

Pour la suite, utiliser un hôte Linux dédié avec Docker Engine, Docker Compose, Containerlab et le client OpenSSH. Le compte doit pouvoir exécuter `docker` et utiliser `sudo` pour Containerlab. Vérifier que les réseaux définis dans `design/adressage.csv` sont libres. La maquette a été testée sur Ubuntu 24.04 avec Containerlab 0.83.0.

**Déployer le réseau et contrôler les accès**

```bash
docker build -f tools/router.Dockerfile -t netdevops-router:10.7.1 tools
sudo containerlab deploy -t netdevops.clab.yml
bash tools/check_lab.sh
```

**Tester les modifications et la restauration**

Ces commandes modifient les routeurs de la maquette. Exécuter les essais dans l’ordre, sans autre intervention sur les routeurs.

```bash
bash tools/check_automation.sh
bash tools/check_lab.sh
ansible-playbook -i localhost, --check --diff tools/transit.yml
bash tools/check_ansible.sh
bash tools/check_lab.sh
python3 tools/check_restore.py
bash tools/check_lab.sh
```

**Démarrer la supervision**

```bash
docker compose -f tools/compose.yml config --quiet
docker compose -f tools/compose.yml up -d
python3 tools/check_monitoring.py
```

Le contrôle attend deux mesures récentes pour chacune des huit séries suivies. Dans l’interface de Prometheus, accessible depuis l’hôte sur `127.0.0.1:9090`, comparer les requêtes `up`, `probe_success` et `probe_http_status_code`.

**Arrêter le laboratoire**

La sonde HTTP partage le réseau de PC1. Arrêter la supervision avant de supprimer la maquette. Le volume local des métriques est conservé.

```bash
docker compose -f tools/compose.yml down
sudo containerlab destroy -t netdevops.clab.yml
deactivate
```

</details>

## Ce que j’ai appris

Lors de mes premiers essais, les routeurs échangeaient correctement leurs routes, mais PC1 ne parvenait pas à ouvrir l’intranet. En examinant le démarrage de WEB1, j’ai découvert que l’image utilisée ne contenait pas le serveur HTTP prévu. J’ai corrigé le démarrage du service avec le serveur HTTP de Python. Depuis, mes tests vérifient aussi le contenu de la page reçue.

Cette expérience a changé ma façon de diagnostiquer un incident. Je commence par localiser le problème en suivant le trajet de la requête, de la passerelle du poste jusqu’à l’application. Pour chaque changement de configuration, je relève l’état initial, je prévois le retour en arrière et je vérifie le résultat depuis les deux postes. C’est cette démarche que j’ai progressivement automatisée dans ce projet.
