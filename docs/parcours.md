# Parcours en dix séances

[Accueil](../README.md) · [Préparation du poste](jour-01.md)

Le calendrier est indicatif. Chaque séance se termine par une preuve et un point de validation. Les durées incluent une prise en main mais excluent les téléchargements longs et les problèmes de compatibilité.

| Jour | Travail prévu | Critère de validation | Durée indicative |
| --- | --- | --- | --- |
| 1 | Comprendre les flux, diagnostiquer le PC puis préparer Ubuntu, Git, Python, Docker, Compose et Containerlab. | Versions relevées, moteur accessible, prérequis réseau vérifiés. | 2 à 4 h |
| 2 | Décrire les nœuds et les liens en YAML. Configurer les adresses, le pont, les VLAN et OSPF. | Voisins FULL, routes aller et retour apprises et trafic testé depuis PC1. | 4 à 6 h |
| 3 | Restreindre SSH et le trafic entre réseaux, vérifier les règles et les chemins de gestion. | Les flux permis et refusés sont prouvés séparément. | 3 à 4 h |
| 4 | Utiliser Python et Netmiko pour collecter les voisins et appliquer un changement réversible. | Rapport par routeur, cas d’échec explicite, restauration de la valeur initiale. | 3 à 5 h |
| 5 | Définir les variables YAML, rendre les configurations avec Jinja2, appliquer par Ansible. | Diff relu et deuxième exécution sans modification. | 4 à 6 h |
| 6 | Sauvegarder localement, expurger les exemples et versionner. | Restauration réelle d’un élément modifié, vérifiée depuis le réseau. | 2 à 3 h |
| 7 | Préparer GitHub Actions, tester le code, le plan, YAML, les modèles et les playbooks. Documenter l’application locale. | Une erreur volontaire dans un jeu de test est détectée. La version corrigée passe. Aucune connexion à la maquette personnelle. | 3 à 4 h |
| 8 | Démarrer Prometheus et les sondes avec Docker Compose. | Collecte disponible, TCP de gestion et HTTP utilisateur testés séparément. | 3 à 5 h |
| 9 | Créer le tableau Grafana, les règles Prometheus et la réception dans Alertmanager. Simuler et corriger une panne. | Historique avant, pendant et après, horodatage de la détection puis du retour du service. | 4 à 6 h |
| 10 | Reconstruire depuis une copie propre, relire la documentation et préparer la publication. | README reproductible, schéma, captures nettoyées, démonstration, pitch, deux versions CV, texte LinkedIn et questions corrigées. | 3 à 5 h |

## Si le temps manque

**Démonstration minimale** — Deux routeurs en aire 0, un client et un serveur HTTP, deux réseaux locaux et le transit. Tester SSH par clé, un flux autorisé et un refus contrôlé. Automatiser une lecture avec Python et une modification avec Ansible. Sauvegarder avant le changement. Valider sur une maquette temporaire dans GitHub Actions, déployer localement et montrer une panne HTTP détectée puis résolue.

**Cible sur dix jours** — Ajouter le pont avec deux vrais VLAN et le poste invité, la modification réversible par Netmiko, le tableau Grafana exportable, les alertes et la documentation complète. Des sous-réseaux seuls ne constituent pas une démonstration de VLAN.

**Extensions** — Troisième routeur et mesure de convergence OSPF, SNMPv3, DNS et DHCP internes, capture Wireshark commentée et scénarios de tests supplémentaires. Ne pas ajouter de cloud payant pour exécuter ce laboratoire.

## Fiche de recette

| Test | Action dans la maquette | Attendu | Résultat observé |
| --- | --- | --- | --- |
| T01 | Consulter les voisins des deux routeurs et les routes distantes. | FULL, un prochain saut correct dans chaque sens. | Validé le 20/12/2026 · [T01](https://github.com/MechroukNadia/NetDevOps-Lab/actions/runs/50609362907) · Voisinage Full des deux côtés et trois routes OSPF installées. |
| T02 | Demander la page depuis PC1. | HTTP 200 et contenu prévu. | Validé le 20/12/2026 · [T02](https://github.com/MechroukNadia/NetDevOps-Lab/actions/runs/50609362907) · HTTP 200 et contenu `NetDevOps-WEB1` via eth1. |
| T03 | Vérifier la passerelle de PC2 puis demander la même page. | Passerelle joignable, accès refusé, compteur correspondant en hausse. | [Validé le 21/12/2026](https://github.com/MechroukNadia/NetDevOps-Lab/actions/runs/50770162711) · Rejet TCP sur R1, compteur de 0 à 1, PC1 toujours servi. |
| SSH | Comparer les accès depuis les postes et depuis l’hôte. | Rejet des postes et consultation des voisins par clé depuis l’hôte. | [Validé le 21/12/2026](https://github.com/MechroukNadia/NetDevOps-Lab/actions/runs/50770162711) · Trois rejets comptés et deux lectures OSPF réussies. |
| Netmiko | Relever les voisins et tester une description temporaire avec et sans exception. | Voisinage Full et configuration du transit restaurée sur chaque routeur. | [Validé le 23/12/2026](https://github.com/MechroukNadia/NetDevOps-Lab/actions/runs/51392049405) · Trois scénarios sur R1 et R2, restauration vérifiée par SSH et par la console Docker. T01 à T03 et SSH validés avant et après. |
| T04 | Prévisualiser les coûts OSPF puis appliquer deux fois le [playbook](../tools/transit.yml). | Aucune écriture en prévisualisation, puis aucun changement au second passage. | [Validé le 30/12/2026](https://github.com/MechroukNadia/NetDevOps-Lab/actions/runs/52640848172) · Coûts 20 et 30, `changed=0` au second passage et configurations FRR identiques. T01 à T03 et SSH validés après application. |
| Restauration | Sauvegarder R1 et R2, modifier le coût de R1 puis [le restaurer depuis le disque](../tools/check_restore.py). | Retour à la métrique initiale, configurations identiques et accès conformes. | [Validé le 30/12/2026](https://github.com/MechroukNadia/NetDevOps-Lab/actions/runs/52857070682) · Coût de R1 de 20 à 30 puis 20. Métrique vers WEB1 de 30 à 40 puis 30. T01 à T03 et SSH validés après restauration. |
| T05 | Introduire une adresse en double dans une copie du plan, puis la corriger. | Refus avant déploiement, puis acceptation du plan corrigé. | [Validé le 01/01/2027](https://github.com/MechroukNadia/NetDevOps-Lab/actions/runs/53175211889) · Doublon détecté sur PC1, copie corrigée acceptée et plan de référence inchangé. |
| Supervision | Démarrer Compose, interroger Prometheus et demander une page absente depuis PC1. | Collecte active, HTTP 200 pour WEB1, bannière SSH sur R1 et R2 et échec détecté pour la page absente. | [Validé le 01/01/2027](https://github.com/MechroukNadia/NetDevOps-Lab/actions/runs/53175784855) · Deux mesures récentes sur chacune des huit séries. Réponse 404 et `probe_success=0` pour la requête témoin provenant de PC1. |
| T06 | Couper le transit virtuel en conservant la gestion. | Échec HTTP, collecte disponible, alerte après le délai prévu. | À mesurer |
| T07 | Rétablir le transit et restaurer la configuration validée si nécessaire. | Voisinage FULL, T02 et T03 conformes et alerte résolue. | À mesurer |
| T08 | Arrêter uniquement la sonde. | La collecte échoue. Cette alerte est distinguée de la panne HTTP. | À mesurer |

Pour chaque essai conserver la révision, l’heure, la commande, la sortie expurgée et la conclusion. Pour T06, le délai de détection est la différence entre le début de la panne et le déclenchement de l’alerte. Pour T07, distinguer la première réponse HTTP correcte de la résolution de l’alerte.
