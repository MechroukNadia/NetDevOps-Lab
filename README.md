# NetDevOps Lab

**Comment vérifier qu’un changement réseau laisse l’intranet accessible aux salariés et interdit aux invités ?**

Ce laboratoire reproduira le réseau de deux sites avec des conteneurs Linux. Une modification de routage sera revue dans Git, testée avant déploiement, puis vérifiée depuis un poste utilisateur. Une coupure contrôlée permettra de mesurer la détection et le retour du service.

**État du projet · Jour 1** — Conception et diagnostic du poste. Les schémas décrivent la cible. Aucun réseau ni service de supervision n’est encore déployé. Le premier outil exécutable contrôle le plan d’adressage hors ligne.

[Commencer le Jour 1](docs/jour-01.md) · [Architecture et choix techniques](docs/architecture.md) · [Plan IPv4](design/adressage.csv) · [Planning et tests](docs/parcours.md)

## Le réseau à construire

```mermaid
flowchart TD
    U["PC salarié · VLAN 10"] --> SW["SW1 · pont Linux"]
    G["PC invité · VLAN 20"] --> SW
    SW -->|"Trunk 802.1Q"| R1["R1 · site utilisateurs"]
    R1 <-->|"OSPF · aire 0"| R2["R2 · site serveurs"]
    R2 --> WEB["WEB1 · intranet Linux"]
    P["Prometheus"] -.->|"Lit les mesures de la sonde"| U
    D["Grafana"] -->|"Interroge"| P
    P -->|"Alertes"| A["Alertmanager"]
```

Le chemin en pointillés sert à collecter les résultats. La requête HTTP de la sonde passe par SW1, R1 et R2. C’est cette séparation qui rend le test de panne utile.

## Démonstration visée

| Action | Preuve recherchée |
| --- | --- |
| Vérifier le routage | Les deux voisins OSPF sont en état FULL et chaque site apprend les réseaux distants. |
| Tester les droits | Le salarié obtient HTTP 200. L’invité atteint sa passerelle mais n’accède pas à l’intranet. Le compteur de filtrage augmente. |
| Modifier une configuration | Le diff est relu. Le second passage Ansible ne change rien. |
| Interrompre le transit | La sonde reste joignable, le test HTTP échoue, puis l’alerte arrive dans Alertmanager. |
| Restaurer | Une version connue rétablit les routes, les droits et le service. Les délais sont mesurés. |

## Contrôle local disponible

Depuis la racine du projet, dans Ubuntu avec Python 3, la commande suivante vérifie les adresses de la maquette. Elle ne contacte aucun équipement.

```bash
python3 tools/check_plan.py
```

Résultat attendu — `OK : 5 réseaux distincts, 11 adresses utilisables et uniques.` Ce contrôle ne connaît pas les routes du PC, d’un VPN ou de Docker.

## Règles du projet

- GitHub Actions validera du code et des exemples fictifs sur un environnement hébergé. Le déploiement sera lancé localement sur une révision validée.
- Aucun accès entrant depuis Internet. Les interfaces web resteront sur la boucle locale. Les clés privées, fichiers de variables locales, captures et sauvegardes brutes restent hors du dépôt.
- La version publique contiendra des modèles, des configurations d’exemple relues et des résultats expurgés. Le fichier `.gitignore` réduit les ajouts accidentels. Il ne détecte pas les secrets et ne retire rien de l’historique.
- Aucun résultat de performance ne sera annoncé avant mesure.
