# Jour 1 · Comprendre le projet et vérifier son poste

[Accueil](../README.md) · [Architecture](architecture.md) · [Parcours](parcours.md)

**Objectif de la première séance** — Choisir un environnement adapté, savoir où les commandes vont s’exécuter et collecter les informations nécessaires avant toute installation.

## 1. Partir d’un besoin métier

L’équipe informatique reçoit une demande. Les salariés doivent pouvoir lire l’intranet hébergé sur un autre site. Les invités utilisent les mêmes commutateurs mais n’ont pas ce droit.

En administration manuelle, on peut ouvrir une session sur les routeurs, modifier des règles, vérifier le résultat depuis deux postes et noter le changement. Sur deux routeurs, cela se fait vite. Si demain dix agences doivent suivre la même règle, il faut vérifier dix fois les paramètres et retrouver précisément les versions à restaurer.

Avec NetDevOps, on garde cette expertise réseau et on rend les étapes répétables avec les pratiques du développement logiciel.

| Question | Réponse dans ce projet |
| --- | --- |
| Quel état veut-on ? | Un plan d’adressage, des données YAML et une matrice des flux autorisés. |
| Qu’est-ce qui a changé ? | Git affiche une comparaison de deux versions. Une demande de fusion permet la relecture. |
| Peut-on détecter une erreur tôt ? | Un test refuse une adresse en double avant de joindre les routeurs. |
| Comment reproduire le changement ? | Jinja2 génère les fichiers à partir des données. Ansible organise leur application. |
| Comment savoir si le service fonctionne ? | Une sonde produit une requête HTTP depuis le réseau des salariés. Un autre test vérifie l’interdiction depuis le réseau des invités. |
| Que faire en cas d’échec ? | Revenir à la version connue, la réappliquer et contrôler à nouveau les deux flux. |

Une erreur dans un modèle peut se propager à tous les équipements. C’est pourquoi on examine d’abord les différences, on essaie sur un périmètre réduit et on prépare le retour arrière. Une sauvegarde de la configuration active peut aussi conserver une erreur déjà présente. D’où l’intérêt de comparer cette sauvegarde avec la dernière version validée.

**Lien avec la BI** — Une adresse en double ressemble à une violation de contrainte d’unicité dans une table. Une métrique est une série de valeurs horodatées. Grafana sert à les explorer. En exploitation, il faut aussi décider quelle valeur doit déclencher une alerte, qui la recevra et quel test prouvera le rétablissement.

## 2. Repérer les environnements

| Environnement | Rôle | Quand l’utiliser |
| --- | --- | --- |
| Windows et PowerShell | Vérifier le PC et le sous-système Linux | Maintenant, si le poste est sous Windows |
| WSL 2 | Exécuter un noyau Linux dans une machine virtuelle légère sous Windows | Après diagnostic, si nécessaire |
| Ubuntu dans WSL 2 ou Ubuntu natif | Utiliser Git, Python, Docker Engine et Containerlab dans un même environnement Linux | Après validation |
| Conteneurs | Isoler les interfaces, processus et routes des équipements tout en partageant le noyau Linux | À partir du Jour 2 |
| GitHub | Conserver le code et exécuter des tests hors du réseau personnel | Au fil des versions |

Docker fournit les conteneurs. Containerlab lit la liste des équipements et des liens et demande à Docker de démarrer ces conteneurs. Docker Compose organisera les services de supervision. Il n’y a pas besoin d’une machine virtuelle complète par routeur.

## 3. Seule manipulation à réaliser maintenant

### Si le PC est sous Windows

Ouvrir **Démarrer → PowerShell** en mode normal. Chaque ligne est indépendante. Lancer les commandes une par une. Elles consultent l’état du PC. Si Windows propose d’installer WSL, fermer l’invite sans accepter pour le moment.

```powershell
Get-CimInstance Win32_OperatingSystem | Select-Object Caption, Version, BuildNumber, OSArchitecture
Get-CimInstance Win32_ComputerSystem | Select-Object NumberOfLogicalProcessors, HypervisorPresent, @{Name='RAM_Gio';Expression={[math]::Round($_.TotalPhysicalMemory / 1GB, 1)}}
Get-PSDrive -Name C | Select-Object @{Name='Libre_Gio';Expression={[math]::Round($_.Free / 1GB, 1)}}
wsl --version
wsl --list --verbose
```

| Ligne | Comment la lire | Résultat utile |
| --- | --- | --- |
| 1 | Get-CimInstance lit la classe Windows indiquée. La barre verticale transmet le résultat à Select-Object, qui conserve les champs choisis. | Édition, version, build et architecture de Windows. |
| 2 | NumberOfLogicalProcessors compte les processeurs logiques. HypervisorPresent signale un hyperviseur actif. La colonne calculée divise les octets de RAM par 1 Gio et arrondit à une décimale. | Par exemple, 8 processeurs logiques et 15,8 Gio. False ne prouve pas que la virtualisation est désactivée. |
| 3 | Get-PSDrive lit le lecteur sélectionné par -Name. La propriété Free donne les octets disponibles. Remplacer C si la distribution doit résider ailleurs. | Espace disponible sur le disque concerné. |
| 4 | --version affiche les versions du logiciel WSL et de ses composants. | Une version, ou un message si WSL est ancien ou absent. |
| 5 | --list énumère les distributions Linux. --verbose précise leur état et leur génération. | La valeur 2 dans la colonne VERSION indique WSL 2. Stopped signifie simplement que la distribution est arrêtée. |

Dans les colonnes calculées, `@{...}` décrit le nom et le calcul, `$_` représente l’objet en cours et `[math]::Round(..., 1)` arrondit à une décimale.

Vérifier aussi **Ctrl + Maj + Échap → Performances → Processeur → Virtualisation**. Noter le statut et préciser si Docker Desktop est déjà installé. Ne modifier aucun réglage pour cette étape.

### Si le PC utilise déjà Ubuntu natif

Dans le terminal Ubuntu, sans sudo, relever les valeurs suivantes. WSL est inutile sur Ubuntu natif.

```bash
grep PRETTY_NAME /etc/os-release
uname -m
nproc
free -h
df -h "$HOME"
```

- `grep` extrait le nom de la distribution du fichier système.
- `uname -m` affiche l’architecture matérielle, par exemple x86_64.
- `nproc` indique le nombre de processeurs logiques disponibles.
- `free -h` affiche la mémoire en unités lisibles. Relever le total de la ligne Mem.
- `df -h "$HOME"` affiche l’espace disponible sur le disque du dossier personnel. La colonne utile est Avail ou Dispo.

### Interprétation et dépannage

Ces chiffres sont des estimations pour l’ensemble du poste, à confirmer en observant la consommation réelle.

| Situation | Décision proposée |
| --- | --- |
| 16 Gio ou plus, 4 processeurs logiques ou plus, 25 Gio de disque libre | Viser le scénario complet avec supervision simultanée. |
| Environ 8 Gio et 15 à 20 Gio libres | Démarrer avec deux routeurs, un client et le serveur. Ajouter les autres composants progressivement. |
| Moins de 8 Gio ou très peu de disque | Commencer par les contrôles hors ligne. Évaluer une machine Linux disponible avant tout téléchargement important. |
| WSL absent ou option --version inconnue | Relever exactement le message. Une ancienne version de WSL peut ignorer cette option. |
| VERSION vaut 1 | On étudiera une distribution en WSL 2 et les sauvegardes nécessaires avant de modifier l’existant. |
| Virtualisation désactivée | Ne modifier ni le firmware ni le démarrage sans avoir vérifié le modèle du PC et les droits d’administration. |
| Docker Desktop présent | Identifier son intégration WSL avant de choisir le moteur. Éviter deux moteurs dans la même distribution. |

**Point d’arrêt** — Transmettre uniquement le système, le nombre de processeurs logiques, la RAM, le disque libre, la virtualisation, l’état de WSL et la présence de Docker Desktop. Ne pas envoyer de nom de machine, de clé ni de fichier de configuration personnel.

## 4. Suite prévue après validation

1. Choisir Ubuntu existant ou une distribution WSL 2 dédiée, selon le diagnostic.
2. Vérifier Git, Python et les environnements virtuels, puis installer les composants manquants.
3. Vérifier Docker Engine et le module Compose, puis Containerlab. Tester les fonctions réseau du noyau, dont les VLAN 802.1Q et le filtrage.
4. Vérifier l’image FRR et le support SSH, puis réaliser le test local du plan. La création de la topologie appartient au Jour 2.

Chaque étape sera validée séparément. Le diagnostic actuel ne nécessite aucun téléchargement.

### Comment fonctionne le vérificateur fourni ?

Le [CSV](../design/adressage.csv) contient une ligne par adresse fixe. Les colonnes désignent le segment logique, le réseau en notation CIDR, le nœud, son interface et son adresse IPv4 sans masque. Les adresses de gestion dynamiques n’y figurent pas.

Le [script Python](../tools/check_plan.py) repère le CSV à partir de son propre emplacement. Il vérifie l’en-tête et chaque ligne avec la bibliothèque standard ipaddress. Un dictionnaire conserve le préfixe de chaque segment. Deux ensembles repèrent les doublons d’adresse et de couple équipement/interface. Les erreurs donnent un code de sortie non nul, que la future CI pourra exploiter. Le script suppose une adresse par interface et un seul espace d’adressage. Il ne valide ni le routage ni les règles de filtrage.

## Exercice et entretien

**Exercice** — Le test HTTP du salarié réussit après une modification. Peut-on conclure que la politique d’accès est respectée ?

<details><summary>Correction</summary>

Non. Il faut vérifier que le poste invité atteint sa propre passerelle, que sa requête HTTP est bloquée et que le compteur de la règle correspondante augmente. Sinon un câble virtuel mal raccordé pourrait donner un faux succès au test de refus.

</details>

**Pourquoi deux tests, dans GitHub puis dans le laboratoire ?** La CI détecte par exemple une adresse en double sans toucher au réseau. Seul un test en conditions réelles vérifie ensemble les interfaces, les routes, le filtrage et la réponse du service.

**Qu’est-ce que l’idempotence ?** Avec la même configuration souhaitée, une seconde exécution ne doit pas introduire de nouvelle modification. On le vérifiera avec le bilan Ansible et une comparaison de l’état réel.

**Pourquoi ne pas utiliser simplement ping ?** Une réponse ICMP indique qu’une adresse répond. Le serveur HTTP peut être arrêté et un filtrage peut autoriser ICMP tout en bloquant TCP.

Références — [WSL, commandes Microsoft](https://learn.microsoft.com/fr-fr/windows/wsl/basic-commands) · [Containerlab sous Windows](https://containerlab.dev/windows/) · [Installation Docker Engine sur Ubuntu](https://docs.docker.com/engine/install/ubuntu/)
