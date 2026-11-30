# Ce qui reste en ligne de commande

Presque toute l'administration se fait depuis l'interface : sources, lecteurs, étagères, comptes,
imports, sauvegarde, trousseau, modules, file des tâches et réglages. Quelques commandes restent
**volontairement** en ligne de commande, sur le serveur (`docker compose exec shelfhold shelfhold …`).
Ce sont des opérations de secours : elles s'utilisent rarement, souvent avec Shelfhold arrêté ou sur
une autre machine, et une erreur y coûte cher. Les garder hors du navigateur évite qu'une session
volée ou un clic de trop les déclenche.

Chaque ligne dit pourquoi la commande n'a pas d'écran.

## Après une panne ou une restauration

| Commande | Pourquoi elle reste en ligne de commande |
| --- | --- |
| `backup restore` | Elle remplace les données : elle se fait sur une machine où Shelfhold ne tourne pas, vers un dossier neuf (voir [restauration.md](restauration.md)). Un serveur ne peut pas se restaurer lui-même depuis sa propre page. |
| `root takeover`, `root reinit`, `root restored` | Elles décident à qui appartient un dossier de bibliothèque après un déplacement de disque ou une restauration : une décision prise en regardant le disque, sur le serveur. |
| `store reinit` | Elle repart d'un stockage vide : irréversible, réservée au secours. |
| `restore acknowledge` | Elle confirme, après une restauration, qu'on a compris ce qui a été perdu ; le serveur la refuse même à une session d'administrateur fraîche. |
| `reconcile` | Elle confronte la base et les disques après un incident ; ses choix (oublier un dossier, confirmer des suppressions) se lisent dans le terminal, ligne à ligne. |
| `tombstone list`, `lift`, `flush`, `set-aside-journal`, `accept-lost-keyring`, `rekey` | Le registre des effacements protège ce qui a été retiré à la demande ; y toucher n'arrive qu'après une perte de trousseau ou une restauration (voir [secrets.md](secrets.md)). |
| `intents list`, `intents resolve` | Les intentions restées ouvertes après un arrêt brutal se règlent une à une, au vu des journaux. |

## Réparations et reconstructions

| Commande | Pourquoi elle reste en ligne de commande |
| --- | --- |
| `migrate` | La mise à niveau du schéma de la base se fait au démarrage ou à la main, Shelfhold arrêté. |
| `meta rebuild`, `meta check` | Elles reconstruisent ou contrôlent les métadonnées de toute la bibliothèque : long, coûteux en disque, à lancer en connaissance de cause. |
| `search rebuild` | Elle reconstruit l'index de recherche ; utile seulement si l'index est abîmé. |
| `normalize migrate` | Elle réécrit les noms de toute la bibliothèque d'après une nouvelle règle. |
| `content reneutralize` | Elle refait le traitement des originaux ; à ne lancer qu'après un incident sur les fichiers. |
| `library normalize-pages`, `library assemble-volume` | Elles réécrivent des fichiers de livres ; des réparations ponctuelles, faites en regardant les fichiers. |
| `coverage resplit` | Elle redécoupe les chapitres portés par des fichiers déjà envoyés. |
| `source migrate-ids` | Elle change en masse les identifiants d'une source (après un changement côté source). |
| `edition renumber-id` | Elle renumérote l'identifiant externe d'une édition : une correction rare, aux effets en chaîne. |
| `contributor set-died-for-france` | Un fait juridique sur une personne, qui change le calcul du domaine public : il se saisit en connaissance de cause. |

## Transferts d'instance, de secrets et de modules

| Commande | Pourquoi elle reste en ligne de commande |
| --- | --- |
| `import-all` | Elle remplit une instance neuve avec l'export complet d'une autre : une fois, sur une instance vide. |
| `secrets rotate` | Le changement de la clé du trousseau touche tous les secrets d'un coup et demande d'arrêter les travaux en cours. L'**export** du trousseau, lui, est dans **Réglages → Sécurité**. |
| `secrets import` | Elle remplace le trousseau par un fichier exporté : une opération de restauration. |
| `plugin adopt`, `plugin migrate-to` | Elles déplacent les données retenues d'un module ou ses sources vers un remplaçant : des transferts rares, décidés module par module. L'installation et la désinstallation depuis un index sont dans **Réglages → Avancé → Modules**. |
| `plugin install <roue> --sha256 …` | Une roue donnée à la main n'a pas de signataire : elle reste la décision de l'administrateur, sur le serveur. Depuis l'écran, on n'installe que ce qu'un index épinglé signe. |
| `config apply` | Elle applique un fichier de configuration déclaratif, versionné à côté du fichier compose. |

Toutes ces commandes écrivent leur ligne dans le journal d'audit, comme les écrans.
