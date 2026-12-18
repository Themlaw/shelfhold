# Journal des modifications

Format : [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/). Versionnement : [SemVer](https://semver.org/lang/fr/). Procédure de release : `docs/releasing.md`.

## Renumérotation des versions (2026-12-03)

Versions renumérotées le 2026-12-03 : les anciennes 1.0 à 1.4-rc étaient des pré-versions. La version issue des tests d'usage devient la **1.0.0**. Les sections ci-dessous portent les nouveaux numéros ; les étiquettes Git, les versions GitHub et les images publiées sous les anciens numéros sont refaites à part (voir `docs/releasing.md`, « Anciennes étiquettes »).

| Ancien numéro | Nouveau numéro |
|---|---|
| 0.1.0, 0.2.0 | inchangés |
| 1.0.0-rc.1, 1.0.0, 1.0.1 | 0.3.0-rc.1, 0.3.0, 0.3.1 |
| 1.1.0-rc.1, 1.1.0-rc.2, 1.1.0 | 0.4.0-rc.1, 0.4.0-rc.2, 0.4.0 |
| 1.2.0-rc.1, 1.2.0-rc.2 (jamais sortie en finale) | 0.5.0-rc.1, 0.5.0-rc.2 |
| 1.3.0-rc.1, 1.3.0 | 0.6.0-rc.1, 0.6.0 |
| 1.4.0-rc.1, 1.4.0-rc.2 | 1.0.0-rc.1, 1.0.0-rc.2 |

## Non publié

## 1.1.0-rc.4 - 2026-12-18

Quatrième candidate de la 1.1.0 : les retours du premier essai de l'assistant de mise en route (lecteur, étagères, bibliothèque).

Migration : non, réversible : oui.

### Modifié

- **Lecteur dans l'assistant** : la clé Kavita collée est gardée telle quelle ; l'échange identifiant + mot de passe crée une clé au nom unique. « Tester la connexion » pour Kavita et Komga (`POST /targets/{kavita,komga}/test`), sans rien enregistrer. L'assistant propose aussi Komga, Kobo et un simple dossier. Un dossier de destination absent ne donne plus de 500 : il est créé si le volume est monté, sinon 422 `target.root_missing` (L91).
- **Étagères** : l'étape « Étagères » part des étagères existantes, dit combien de séries attendent et relie en un clic une étagère au lecteur ; elle n'est « Fait » que si rien n'attend. Bandeau d'accueil « N séries attendent une étagère ». Destinations : « Relier une étagère à <lecteur> », sans répéter le type quand il est le nom. Étagères dans la navigation (L92).
- **Bibliothèque** : la vignette de la source sert de couverture en attendant celle d'un fournisseur ; les nouvelles Éditions sont enrichies en tâche de fond, avec « Compléter les infos » sur la fiche ; annonce quand des séries arrivent ; pagination « Afficher plus » sans rangée tronquée ; proposition de regrouper les séries sœurs (L93).

## 1.1.0-rc.3 - 2026-12-07

Troisième candidate de la 1.1.0 : les sources repensées par type (plusieurs catalogues OPDS, interrupteurs, bibliothèques libres à régler), et un assistant de première installation d'un seul tenant, Kavita compris.

Migration : non, réversible : oui (le premier catalogue garde la clé `opds`, avec ses réglages et son secret là où ils sont).

### Modifié

- **Sources et première installation repensées** : `/sources` liste les types de source (inactifs par défaut) avec « Voir la source » ; `/sources/suwayomi` porte la configuration de Suwayomi et son interrupteur ; `/sources/opds` liste les catalogues OPDS de l'administrateur (état vide, « Ajouter un catalogue OPDS », formulaire clair), chacun avec son interrupteur, « Modifier » et « Supprimer » après confirmation, puis les bibliothèques libres, chacune avec un interrupteur éteint par défaut ; `/sources/ajouter` renvoie vers `/sources`.
- **Assistant d'un seul tenant** : une question par étape, avec « Valider » ou « Continuer » (rien ne s'affiche pendant la saisie), « Modifier » sur les étapes faites, « Passer » partout, un choix multiple des sources suivi de la configuration de celles qui en ont besoin, la connexion de Kavita dans la colonne, et un compteur « Question n sur N » au vrai nombre d'étapes. Kavita, le dossier, les étagères, le trousseau et le pays se règlent là ; « Mise en route » ne garde que « Modifier » et « Reprendre ».

### Ajouté

- **Plusieurs catalogues OPDS** : chaque catalogue est une source à part (`opds` pour le premier, puis `opds-<8 hex>`, une clé qui a servi n'est jamais redonnée), avec son nom, son adresse, son authentification facultative et son interrupteur, et son secret scellé comme celui de toute source. `GET|POST /api/v1/sources/opds/catalogues` (liste, ajout : le catalogue naît éteint), `PATCH` et `DELETE /api/v1/sources/opds/catalogues/{clé}`. Ajout, modification et interrupteur demandent la même action réservée (session récente, jamais une clé d'API), la suppression celle des secrets de source. Le secret n'est jamais renvoyé : la liste dit seulement s'il est enregistré, et il est effacé quand l'adresse change d'hôte ou que la façon de s'identifier change. Une clé écrite dans l'adresse est refusée (`{apiKey}` à sa place).
- `PUT /api/v1/sources/{clé}/active` : allume ou éteint une bibliothèque libre, un catalogue OPDS ou Suwayomi (action réservée existante, sans nouvelle permission) ; le choix reprend au démarrage. Un Suwayomi éteint n'est plus interrogé et reste éteint quand on modifie son adresse ; une bibliothèque libre sans son réglage obligatoire (Gutenberg sans miroir) ne s'allume pas (`source.not_configured`, 409) et s'affiche « à régler ». Le journal d'audit nomme la source et le choix (`source.switched`, `source.catalogue_added`, `source.catalogue_removed`).

## 1.1.0-rc.2 - 2026-12-04

Seconde candidate de la 1.1.0 : la première installation redessinée de bout en bout (compte, mise en route, connexion de Kavita, adoption), la connexion de Kavita par clé réparée, et la langue de l'instance en réglage.

Migration : non, réversible : oui.

### Ajouté

- **Première installation redessinée** : la création du compte administrateur pose une question à la fois (le code d'installation, puis l'identifiant, puis le mot de passe), garde les réponses données au-dessus avec « Modifier », et montre une erreur sous le champ en cause avec le geste qui répare ; plus de sélecteur de langue à cet écran (la langue vient du réglage de l'instance). La mise en route a un sommaire de toute l'installation (fait, en cours, à faire, remis à plus tard), replié en bandeau sur téléphone, une seule prochaine étape mise en avant, sans badge « À faire » sur ce qui est facultatif, et un décompte qui ne dit jamais tout réglé quand une étape a été remise.
- **Connexion à Kavita et adoption en conversation** : la connexion d'un lecteur Kavita pose une question à la fois (l'adresse, puis la façon — une clé Kavita, recommandée, ou un compte et son mot de passe —, puis la clé ou les identifiants, puis la question des droits d'administrateur), chaque question apparaissant sans clic dès que la réponse précédente tient ; les réponses restent au-dessus avec « Modifier », et le récapitulatif ne dit jamais la clé (un simple « Clé fournie », et rien une fois le formulaire envoyé). Chaque refus arrive sous le champ en cause, en deux phrases avec le geste qui répare (l'adresse injoignable propose l'adresse habituelle d'une installation voisine, la clé refusée propose de rouvrir Kavita ou de prendre un compte, le mot de passe refusé propose la clé), les détails techniques restant repliés. L'écran de succès résume ce que le serveur sait (adresse, compte, version de Kavita, expiration de la clé) puis ouvre la fiche du lecteur de lui-même. Le renouvellement de clé depuis la fiche du lecteur suit la même conversation, et l'adoption d'une bibliothèque Kavita existante parle pareil : une question quand plusieurs lecteurs sont connectés, un résumé calme de ce qui serait adopté, une attente qui dit qu'elle peut prendre des minutes, et rien d'écrit sans confirmation.
- **Langue de l'instance** : `SHELFHOLD_LANGUAGE` (ou `language` dans `config.toml`) vaut `fr` (défaut) ou `en`, et se lit comme les autres réglages : l'environnement l'emporte sur le fichier, et une autre valeur refuse le démarrage. C'est la langue du texte qui ne s'adresse à personne en particulier : la ligne de commande, la ligne du journal qui donne le code du premier compte, et les écrans d'avant la connexion. `GET /api/v1/setup/status` la renvoie (`language`), l'interface la parle avant toute connexion, et le premier compte administrateur créé par l'assistant la reçoit comme préférence. Un profil garde la sienne ; celle de l'instance est le repli.

### Corrigé

- **Kavita par clé** : la clé collée est refusée par un vrai Kavita récent, qui exige les champs `username` et `password` de sa connexion (même vides) et répondait `400` avant de lire la clé ; Shelfhold prenait ce `400` pour une clé refusée. La connexion par clé envoie maintenant `{"username": "", "password": "", "apiKey": …}` ; un `400` n'est plus présenté comme une clé refusée (`key_login_unavailable`), seuls `401` et `403` le sont. Les deux faux Kavita du dépôt refusent maintenant une clé seule, comme le vrai.

## 1.1.0-rc.1 - 2026-12-04

Candidate de la 1.1.0 : confort de lecture pour un enfant, langue d'un profil enfant réglée par le parent, et panneau de sauvegarde plus clair. Deux ajouts au contrat HTTP (`GET /api/v1/works?check=titles`, `PUT /api/v1/profiles/{id}/language`), d'où une mineure.

Migration : non, réversible : oui.

### Ajouté

- **Langue d'un profil enfant réglée par le parent** : un enfant ne change plus sa langue lui-même (`PATCH /me/preferences` répond `403 language_change_child`, rien d'autre n'est modifié). L'administrateur la règle depuis **Réglages, Profils** (ligne « Langue de l'interface »), par `shelfhold profile set <profil> --language fr|en` ou par `PUT /api/v1/profiles/{id}/language` (action réservée, session d'administration récente, jamais une clé d'API ; refusée pour un profil adulte avec `language_only_for_child`). Le changement est tracé (`profile.language_set`).
- **Confort de lecture et de première utilisation** : les œuvres au titre pauvre (« 12 », « IMG », « scan final », « Sans titre »…) ou sans auteur passent en fin de liste pour un compte enfant (rien n'est caché), et l'administrateur les retrouve dans « Titres à vérifier » (`GET /api/v1/works?check=titles`, réservé à l'administrateur) pour corriger le titre sur la fiche d'administration. Les favoris ont un cœur, distinct de « Mettre de côté », et un texte qui ne renvoie plus d'un bouton à l'autre. « Mes recherches gardées » disparaît pour un enfant (bouton et écran). La fiche dit « Reprendre au chapitre N (67 %) » (« Reprendre (67 %) » pour un livre seul), et le lecteur d'un livre jamais lu part de 0 %. À la dernière page du dernier chapitre ou tome, le lecteur dit « Bravo, tu as fini ! » (« vous avez fini ») avec le retour à la fiche et un lien pour choisir une autre lecture. Le sous-titre de « Compte et sécurité » ne promet les clés d'accès qu'à l'administrateur, qui les a. Avant toute connexion, l'assistant de premier lancement s'appelle « Configuration » et ne montre ni le nom ni le logo ; la marque apparaît une fois connecté. Pour un enfant, une recherche sans résultat dit « Rien trouvé pour « … » ».

### Corrigé

- **Panneau de sauvegarde** : il dit ce qui manque (le dossier, la phrase de passe, ou les deux ; aucun dossier n'est choisi à votre place) et, une fois la sauvegarde faite, le nom du fichier, sa taille et sa date.

## 1.0.0 - 2026-12-03

Première version stable de Shelfhold. Elle est issue de plusieurs tours de tests d'usage menés sur une installation réelle (les candidates `1.0.0-rc.1` et `1.0.0-rc.2`, puis les essais en navigateur) : ce qui suit corrige ce que ces essais ont montré, de la mise en route à la lecture, et resserre la portée des clés d'API. C'est la première version que l'on peut installer et utiliser au quotidien.

Migration : oui (0119 depuis la 0.6.0), réversible : non (`shelfhold migrate` sauvegarde la base avant de migrer).

### Ajouté

- **Sources et lecteurs depuis l'écran** : liste complète des sources avec leur état et fiche par source (réglages, secrets, cookies, revérifier, reconnecter, droits du compte de service), ajout de Suwayomi avec test de connexion sans écriture, bibliothèques libres et recherche par la famille ; lecteurs (Kavita, Komga, Calibre-Web Automated, Kobo, dossier, ou aucun) avec fiche (revérifier, reconnecter, renouveler la clé, progression). Nouvelles routes : `GET /api/v1/sources`, `POST /api/v1/sources/suwayomi/test`, `POST /api/v1/sources/suwayomi/confirm-roles` ; `GET /api/v1/targets` donne l'adresse, le compte, l'expiration de la clé et les dossiers.
- **Kavita par clé** : `target add kavita --api-key-file` (et `rotate-key --api-key-file`, `POST /api/v1/targets` avec `api_key`) : la clé collée sert une fois à créer la clé nommée de Shelfhold, vérifie que le compte est administrateur, et n'est jamais gardée. Le refus d'un Kavita sans mot de passe (OIDC) est dit précisément.

### Sécurité

- **Portée des clés d'API (SEC-1, EF-USR-024)** : une clé de lecture de l'admin lit comme son profil et n'ouvre plus aucune surface d'administration (vue d'ensemble des profils, statistiques, configuration, plugins, audits de comptes, connexion d'appareils, recherche fédérée, recherche et estimation sur une source…) : 403. Une seule règle partagée (session de l'admin ou clé de portée `admin` qui écrit), vérifiée route par route par un méta-test sur tout le document OpenAPI.
- `admin keys create --scope admin --read-only` (ou `--scope request --read-only`) est refusé avec `key-scope-read-only-conflict` au lieu de créer en silence une clé admin qui écrit.
- Les réponses JSON de `/api/v1/` portent `Cache-Control: no-store` par défaut ; une route qui fixe sa politique (`ETag`, `Cache-Control`) la garde.

### Corrigé

- **Âges et contrôle parental, lisibles pour tous** : un livre non classé est dit « Non classé » (jamais le code de langue brut) et se classe depuis sa fiche ou en lot depuis « À classer », que la bibliothèque, l'import et le profil de l'enfant annoncent avec le nombre de livres cachés ; « À classer » liste aussi les livres sans âge dès qu'un profil d'enfant existe, même sans étagère famille. Un parent non administrateur lit dans « Compte et sécurité » qui règle ce que voient les enfants et ce que chacun voit (`GET /api/v1/household`, aucun droit en plus). L'enfant n'est plus renvoyé vers un ajout impossible, ne se voit plus proposer le changement de mot de passe, la langue ni le lien « Version liseuse », et les refus et les pages introuvables lui parlent avec ses mots.
- **Reprise de lecture (EF-LEC-007, EF-LEC-008)** : le lecteur rouvre le livre à la page (ou au passage) où le profil s'était arrêté, au lieu de la première page ; la fiche d'un livre dit « Reprendre au chapitre N » d'après la progression de ce livre (elle demandait 50 séries à une route qui en accepte 24 et recevait un 422 à chaque fiche). « Quitter la lecture » ramène à la fiche du livre même quand le lecteur a été ouvert directement sur son adresse (plus de page blanche), et une adresse de lecteur sans livre (`/lire/1`) le dit simplement sans rien demander au serveur.
- **Fiche d'un livre (EF-USR-007)** : les marques « Favori » et « Suivre cette série », qui existaient côté serveur pour chaque profil sans écran, sont sur la fiche, pour les adultes comme pour les enfants. Le bouton « Lire » tient sa place pendant que le serveur vérifie le fichier ; le texte d'un livre sans fichier lisible ne promet plus un bouton « Signaler ».
- **Bibliothèque et recherche** : la page Bibliothèque ne demande plus les étagères (réservées à l'administrateur) aux autres profils, et la recherche d'un membre adulte ne demande plus la recherche fédérée (réservée à l'administrateur) : deux refus 403 de moins à chaque page, sans changer aucun droit. Cliquer sur une couverture ouvre la fiche (la grille comme la liste). `/favicon.ico` répond par une réponse vide au lieu d'un 404 à chaque chargement (sans logo avant la connexion).
- **Administration plus claire (essai en navigateur)** : la recherche de séries interroge un Suwayomi branché depuis l'écran sans rien activer dans la configuration (elle disait « aucune source activée » alors qu'il répondait) ; l'ajout d'une source ne cite plus de variable d'environnement. Kavita par clé : un Kavita qui ne sait pas se connecter par clé n'est plus accusé de refuser la clé (nouvelle raison `key_login_unavailable`), la clé reste dans le champ après une erreur, et la fiche du lecteur dit si les livres sont arrivés avec « Envoyer maintenant ». Les faux Kavita du dépôt savent se connecter par clé (`POST /api/Account/login {apiKey}`) et répondre à `GET /api/Users`. La sauvegarde dit en une phrase pourquoi elle demande le fichier compose, avec « Copier » ; Santé ne dit plus « Tout fonctionne » tant que des étapes de mise en route manquent ; les tâches et réglages s'affichent en phrases, jamais en codes. Import : le dossier surveillé est affiché, la liste suit l'import toute seule, « importé » remplace « retiré du dossier », les noms accentués ne sont plus affichés échappés, « Nouveau dossier » n'est plus pris pour une série, et un titre se corrige d'un clic sur la fiche. Comptes : un seul seuil de mot de passe (10 caractères), « Nom d'utilisateur » partout, « Mot de passe oublié ? » ouvre une explication, les boutons « Fermer » nomment l'appareil. Accessibilité : les panneaux du lecteur retiennent le focus et le rendent au bouton qui les a ouverts, « Aller au contenu » sur la connexion, focus sur le champ de /chercher, barres non fixes sur une fenêtre basse (zoom 200 %), menus non rognés ; le message « Reconnecte-toi… » est vouvoyé et ne déforme plus la barre du lecteur. Une page « Clés d'API » est liée depuis Réglages.
- **Mise en route, Santé, étagères et import plus justes (2e essai en navigateur)** : « Je lis dans Shelfhold » ne laisse plus aucune mention de Kavita (les étagères proposées se disent sans lui) ; « Sources » n'est fait que pour une source en service (marquer une bibliothèque libre « famille » en laissait une ligne), et Santé dit « désactivée » d'une source éteinte au lieu de « en bon état » ; elle ne dit plus « rien à sauvegarder » dès qu'un livre est importé, et parle d'un « pays pour le domaine public ». La confirmation d'identité s'ouvre dans la vue, avec le focus, et ce qui a été enregistré après elle est dit et affiché ; la liste des liaisons d'une étagère ne demande plus de session récente (un simple affichage répondait 401), ni `/me/preferences` avant la connexion. Import : bouton « Actualiser », mise à jour dès qu'un livre est rangé, plus de « dossier vide » pendant la lecture. Lecteur Kavita : lier une étagère existante avant d'en créer une (`max_age: keep` sur `POST /api/v1/setup/shelf`), avertissement sur un nom voisin ; « Envoyer maintenant » dit combien de livres sont partis, ou pourquoi aucun. Plafond d'âge d'un enfant avec l'âge qui lui correspond ; clé d'API avec un exemple `curl` ; travaux périodiques en phrases ; une couverture cherchée au clavier ne passe plus sous le bandeau. Un CBZ marqué `Manga` (ou rangé sous un dossier `manga`) est un manga, plus une BD.
- **Étagères au départ, Suwayomi, Kavita et fiches (3e essai en navigateur)** : le premier compte crée aussi les étagères proposées (Manga, Comics et BD, Livres, Famille), qui reçoivent les livres importés ; « Créer les étagères proposées » reste offert si aucune n'existe, la mise en route dit comment un enfant voit un livre et mène à « Tout ranger » (depuis la mise en route et après un classement). Créer une étagère sous un nom pris répond 409 « Une étagère porte déjà ce nom » (`shelf.name_taken`) au lieu d'une erreur interne. Suwayomi : suivre une série dont la clé contient un « / » fonctionne (`GET /api/v1/sources/{source_key}/series/{remote_id}/estimate` prend la fin du chemin), le bouton d'ajout dit pourquoi il est grisé, un résultat de recherche s'intitule par le titre de la série, puis sa source ; une adresse sans réponse est signalée en 8 secondes au plus. Kavita : quand l'étagère liée est vide, la fiche du lecteur le dit et mène à « À ranger » ou à l'import (`shelf_books` et `unshelved_books` sur `GET /api/v1/targets`). Fiche d'un livre : « Lire » n'attend plus l'ouverture du fichier (`GET /api/reader/{carrier_type}/{carrier_id}/access`) ; l'administrateur sans fichier lisible reçoit l'action à faire ; un livre seul ne parle ni de série ni de chapitres. Changer son mot de passe affiche la réussite en haut de la page.
- **Le dossier d'import comprend les séries (EF-SRC-012, EF-BIB-025)** : les fichiers d'une même série (même dossier, même `Series` du `ComicInfo.xml`, même `calibre:series` d'un EPUB) forment une seule Œuvre dont chaque fichier est un chapitre ou un tome, au lieu d'une Œuvre « Alpha_Chapter 103 » par fichier. Les métadonnées internes l'emportent, puis les dossiers (source, `Specials`, `Volume 2`… reconnus), puis le nom du fichier ; auteur, résumé, langue, sens de lecture et couverture (première page) sont repris. `shelfhold import regroup [--apply]` (et `POST /api/v1/imports/regroup`, action réservée) regroupe ce qui a déjà été importé à plat, sans perdre lecture, favoris ni notes. Voir `docs/admin/dossier-import.md`.

## 0.6.0 - 2026-11-25

Clôture de M6 : plugins tiers isolés et index signé, SDK 2.0 prêt à publier sur PyPI, trackers, synchronisation Kobo minimale, dossier Kobo et KEPUB, caches et quotas, écrans (modules, trackers, webhooks, « Même œuvre ? »), copies hors ligne pour tout profil, annulation d'une marque de lecture, Komga (relais de scan, audit quotidien, preuve fraîche), une seule requête « lu ailleurs ». Candidate : `0.6.0-rc.1`. **La 0.5.0 n'a pas été publiée** : la 0.6.0 la contient (section suivante), on passe directement de la 0.4.0 à la 0.6.0.

### Ajouté

- **Plugins tiers isolés et compagnon (M6 L04, L05, L06, EF-SRC-016, ENF-SEC-009)** : fil `rpc_protocol` 1 (JSON-RPC à préfixe de longueur) entre le cœur et un plugin isolé ; compagnon `plugin-runner` sous un uid distinct, sans `/data`, sans socket CLI, sans réseau, en lecture seule, un sous-processus par plugin, auto-contrôle au démarrage ; compose et compose e2e. Garde sous les noms de la spécification dans les deux modes : isolé par défaut, activer un plugin isolé est une action réservée, le mode intégré reste derrière un drapeau ; attestation appliquée aux plugins isolés.
- **Index de plugins signé (M6 L07, L08, EF-SRC-017, D14)** : signature minisign avec commentaire signé, version monotone, expiration, sha256, révocation, rotation ; installation depuis l'index, clé épinglée à son signataire (un nouveau signataire = une nouvelle installation), état et secrets déplacés seulement après confirmation.
- **Cycle de vie d'un plugin (M6 L09a, L09b)** : mise à jour, épinglage, retour arrière, désinstallation ; liaisons orphelines signalées sans perte de contenu ; migrations d'état et montée de version de l'hôte (`migrate_state`), refus du retour arrière sur un état plus récent, drapeau d'incompatibilité ABI, `replaced_by` à travers les tombstones.
- **Exemple et chemin d'auteur (M6 L10, L11)** : exemple de plugin tiers installé depuis un index signé et exécuté isolé ; le kit passe dans les deux modes ; le cœur démarre les plugins isolés autorisés. Chemin d'auteur complet : publication, enregistrement et hébergement d'index, qui signe, `deprecated`/`replaced_by`/`min_host`, `migrate_state`, licence.
- **SDK 2.0 (M6 L02, L03)** : `shelfhold-sdk` 2.0 comme distribution propre (MIT), prête à publier sur PyPI par publication de confiance (OIDC, environnements protégés, attestations PEP 740), essai à blanc sur chaque PR.
- **Contrat `Tracker` et hôte (M6 L13, EF-INT-010, D18, D-P6)** : `link`, `push_progress`, `pull` ; hôte lié par profil, opt-in pour la poussée, tirée comme indice ; jeton distant scellé ; aucune marque « lu » écrite par la tirée.
- **Émulation de synchronisation Kobo, surface minimale (M6 L17a, EF-INT-012, D20)** : jeton d'appareil dans le chemin, initialisation, synchronisation de la bibliothèque page par page ; trois routes réelles et un attrape-tout ; l'état de lecture GET/PUT, le KEPUB et les couvertures en cache et le proxy du store sont reportés.
- **Dossier Kobo (M6 L16)** : destination qui écrit un arbre de `.kepub.epub` depuis le dérivé neutralisé.
- **Rétention et quotas des caches dérivés (M6 L12, EF-BIB-018, D17)** : balayage quotidien de `/data`, éviction protégée par une allowlist fermée, état dans `shelfhold status` et la page Santé, neuf réglages `SHELFHOLD_CACHE_*`.
- **Écran des modules (M6 L15)** : index, installation, activation, attestation, carte de confiance, mise à jour, épinglage et retour arrière ; écran des trackers d'un profil.
- **Écran des webhooks (M6 L23b)** : liste, création, rotation, suppression, dernières livraisons.
- **Rotation du secret d'un webhook (M6 L23a, EF-INT-005, D23)** : fenêtre de deux signatures pendant 24 h, événement `webhook.dead`.
- **Écran « Même œuvre ? » (M6 L24, EF-BIB-029)** : proposition, plan de fusion par l'API existante, tombstones consultés.
- **Copies hors ligne pour tout profil (M6 L20, D-P7 (b))** : bouton dans le lecteur, verrou entre onglets, base orpheline effacée, `/hors-ligne` à jour en direct.
- **Annulation d'une marque de lecture (M6 L18, EF-LEC-014, D21)** : route et écran, le membre pour lui-même, l'administrateur pour un enfant ; journalisée, propagée à la destination.
- **Étagère de l'enfant remplie à l'arrivée (M6 L21, EF-USR-020)** : un livre demandé atterrit sur l'étagère de lecture de l'enfant à son arrivée.
- **Komga (M6 L22, EF-EXP-020, EF-EXP-047, ENF-SEC-016)** : relais de scan de la passe, audit quotidien des comptes, preuve fraîche pour un lien familial ; conflits de disposition au rattachement.
- **Une seule requête « lu ailleurs » (M6 L19, EF-LEC-008, EF-INT-007)** : définition unique dans `content_access`, `target` par type de destination, PSE selon D-P7a ; `open_urls` par profil.
- **Textes et documentation (M6 L26)** : textes M6 (fr, en) pour tout le code nouveau ; index, trackers, Kobo, caches, hors ligne.
- **Dettes de M6 (M6 L25)** : allowlist vidée ou déplacée vers des déclencheurs écrits, méthodes CWA inutilisées retirées, EF-INT-012 soldée, traçabilité à 100 %.

### Modifié

- **Performance de l'export** : le miroir d'une série est écrit une fois par plan, les alias une fois par passe ; la version d'étape d'un apply parcourt les lignes de l'étagère ; le banc du dossier natif mesure sa propre passe.
- **Komga** : une liaison Komga qui posséderait l'arbre est refusée (`binding.komga_layout_conflict`) ; le rendu n'est jamais réécrit.
- **PSE** : n'applique plus la règle « lu ailleurs » et ne la demande plus (D-P7a) ; un volume d'une page redevient un flux.
- **`open_urls`** : par profil, l'adresse est portée par l'entrée (`ContinueItemOut.open_url`), plus de `kavita_url`.
- **Allowlist de joignabilité** : aucune entrée `until = "M6"` ne reste ; les entrées restantes portent un déclencheur écrit.

### Sécurité

- Plugins isolés : sous-processus distinct, pas de `/data`, pas de réseau, lecture seule, attestation appliquée ; activer un plugin isolé est une action réservée.
- Index signé : signature minisign, version monotone, révocation, rotation ; un nouveau signataire est une nouvelle installation.
- Trackers : jeton scellé, jamais journalisé, jamais dans une réponse ; le plugin ne reçoit qu'une façade `get`/`post`.
- Kobo : jeton dans le chemin, jamais journalisé, TLS requis pour `/kobo` ; un jeton d'une autre porte n'ouvre rien.
- Caches : l'effaceur ne touche qu'un fichier régulier ou un lien, jamais un dossier ; chemin borné par une allowlist fermée.
- Komga : preuve fraîche (36 h) pour un lien familial ; audit quotidien et à la demande.

### Correctifs de la relecture de clôture

Le contradicteur de jalon (`docs/decisions/M6.md`, « Clôture : contradicteur de jalon ») a trouvé deux défauts de gravité élevée, cinq moyens et un bogue d'écran ; tous sont corrigés avant la 0.6.0.

- **Révocation qui désactive (S1)** : un rafraîchissement d'index qui porte une révocation retire l'activation des installations dont la clé ou la roue est révoquée, écrit `plugin.revoked`, et le démarrage et la liste des modules la jugent de nouveau. Une révocation est liée au couple (dépôt, signataire) qui l'a publiée : un autre index ne révoque rien (migration 0118). Le plugin déjà chargé ne s'arrête pas à chaud : la réponse du rafraîchissement donne `restart_required` (HTTP et CLI) avec les clés désactivées.
- **Mise de côté des secrets (S2)** : une roue installée à la main met de côté l'état et les secrets d'une installation signée précédente (`plugin.state_held`), avant de poser la roue, et la retire sur tout échec ; une identité déjà prise reçoit le suffixe libre suivant, aucune mise de côté n'est perdue.
- **Clé unique (S6)** : une roue qui déclare une clé déjà installée par une autre distribution est refusée (`conflict`) ; son sha256 est vérifié avant qu'elle soit ouverte. `migrate-to` refuse un remplaçant absent ou d'un autre signataire.
- **Signaux et lectures entre plugins dans le compagnon (S5, S7)** : un plugin ne peut ni signaler le compagnon ou un autre plugin, ni lire le dossier de travail d'un autre. Landlock ABI 6 porte `scoped = SIGNAL | ABSTRACT_UNIX_SOCKET` ; en dessous, seccomp refuse `kill`, `tkill`, `tgkill`, `rt_sigqueueinfo`, `pidfd_send_signal` vers tout autre processus que le plugin et son groupe, et neutralise `F_SETOWN`, `F_SETOWN_EX`, `FIOSETOWN` et `SIOCSPGRP` (le noyau enverrait `SIGIO` à un autre processus). Landlock gère `READ_FILE` et `READ_DIR` : un plugin lit le système, l'interpréteur et son environnement, les roues installées, son dossier de travail, `/dev/null` et `/dev/urandom`. Le cœur lit `SO_PEERCRED` et refuse un compagnon dont l'uid n'est pas 1001 ; `RLIMIT_NPROC` et `RLIMIT_FSIZE` sont posés ; `HOME` et `TMPDIR` valent le dossier de travail du plugin.
- **Contrôle parental (S4, S3)** : un changement de rôle supprime l'autorisation de tracker du profil (`tracker.allowance_cleared_role_change`) et on n'autorise un tracker que pour un enfant (`tracker_refused`, `not_a_child`) ; `?since=` rend `removed_editions` et le client évince les copies hors ligne d'une Édition devenue invisible, même quand l'Œuvre reste visible par une autre Édition.
- **Écran des modules par clé (F1)** : `PluginOut` expose `key` ; épingler, désépingler, mettre à jour, revenir en arrière et les attestations s'adressent à la clé du plugin, plus au nom de la distribution.
- **`plugin.failed` (502)** : un plugin isolé qui meurt pendant un appel donne un refus codé, plus un 500 sans code ; rien du plugin n'atteint la réponse.
- **Autres** : une mise à jour qui croise un épinglage ne l'écrase plus (S10) ; le retour arrière HTTP refusé par l'installeur répond comme la mise à jour (S12) ; `DataFolder.touch` ne suit plus un lien (S11) ; l'annulation d'une marque d'enfant par l'administrateur écrit une ligne d'audit.
- **Simplicité** : une seule boucle d'éviction des caches, un seul rejeu de ré-authentification pour les écrans M6, la page Kobo sans appareil et du code mort retirés.

### Ruptures

- **Le compagnon `plugin-runner` exige un noyau 6.2 ou plus (Landlock ABI 3).** Un hôte plus ancien (Debian 12, noyau 6.1, ABI 2) ne démarre plus les plugins isolés : le compagnon sort avec le code 3 et le dit dans son journal (`restart: unless-stopped` le relance en boucle). Mettez à jour le noyau, ou gardez le mode `in_process` (confirmation tapée) en connaissance de cause. Le texte « Landlock 5.13 ou plus » des fichiers compose est corrigé.
- **`pids_limit` du compagnon : 640.** Le conteneur `plugin-runner` du compose passe de 128 à 640 tâches (512 pour les plugins, 128 de marge) ; reportez la valeur dans votre compose.

### Reporté en M7

Aucun nouvel élément reporté ; les points ouverts restent dans « Limites connues » (essais sur appareil réel, second registre et miroir, relecture juridique de l'exception de plugin).

### Limites connues

- **Synchronisation Kobo** : surface minimale ; l'état de lecture GET/PUT, le KEPUB et les couvertures en cache et le proxy du store sont reportés ; l'usage passe par KOReader.
- **Essais sur appareil réel** : KOReader, `/lite` depuis une Kobo et la lecture d'un EPUB sur téléphone ne sont prouvés en CI que par des vecteurs de requêtes ; D-P8 (b) garde trois exigences en `[[partial]]` (EF-LEC-009, EF-LEC-010, ENF-COMP-002).
- **Publication du SDK sur PyPI** : le workflow de publication de confiance est prêt et essayé à blanc ; la première publication de `shelfhold-sdk` 2.0.0 est faite par le porteur (compte PyPI).
- **Second registre et miroir (ENF-GOV-004)** : le code est livré, la poussée réelle attend le compte et le secret ; la release part sur GHCR seul.
- **Plugins en mode intégré** : la façade garde `_inner` ; la vraie frontière n'existe qu'en mode isolé.
- **Copies hors ligne** : une copie déjà téléchargée n'est pas révocable à distance (R66).
- **Compagnon** : en repli seccomp (noyau 6.2 à 6.11, sans portée de signaux), `F_SETOWN`, `F_SETOWN_EX`, `FIOSETOWN` et `SIOCSPGRP` réussissent sans effet : une bibliothèque qui compte sur `SIGIO` pour elle-même ne le reçoit pas ; un plugin n'arrête ses sous-processus que par `killpg` (`subprocess.run(timeout=…)` et `Popen.terminate()` lèvent `PermissionError`). Les plugins du compagnon partagent ses 512 Mio et ses tâches : un plugin peut en priver les autres (déni de service), limite écrite.
- **Plugins** : `migrate_state` ne tourne que pour un plugin en processus (le garde `state_newer` du retour arrière est presque inerte pour un plugin isolé) ; le retour arrière ne rafraîchit pas l'index ; un plugin tracker isolé est refusé en 0.6.0 (le contrat `Tracker` reste en processus, first-party). Deux `update` ou `rollback` simultanés d'un même plugin peuvent laisser le disque en désaccord avec la base (échec fermé), et une révocation qu'un index ultérieur omet ne revient qu'avec un index de nouveau numéro de version : v0.6.1.
- **Webhooks** : pas de rotation immédiate, la fenêtre de 24 h est obligatoire (v0.6.1).
- **Copies hors ligne** : une session d'adulte expirée sans déconnexion laisse ses copies lisibles sur ce navigateur ; se déconnecter les efface.

Migration : oui (0100 à 0118 depuis la 0.4.0), réversible : non (`shelfhold migrate` sauvegarde la base avant de migrer).

## 0.5.0 - non publiée (incluse dans la 0.6.0)

Clôture de M5 : un lecteur intégré (images et EPUB) pour le contenu non exporté et pour « Lire un extrait », des liseuses mieux servies (jetons d'appareil enregistrés, kosync pour EPUB, OPDS-PSE, OPDS 2.0, KEPUB, page `/lite` sans JavaScript), la connexion OpenID Connect, l'application installable avec copies hors ligne. Reprend les changements de la candidate `0.5.0-rc.1`. Jamais publiée seule : ses changements sont livrés par la 0.6.0.

### Ajouté

- **Fraîcheur OIDC, déliaison et écran des identités (M5 L04, EF-USR-024)** : une session ouverte par le fournisseur n'est fraîche qu'après un renvoi chez lui avec `prompt=login` et `max_age` (`SHELFHOLD_OIDC_MAX_AGE_S`, 300 s par défaut) et un `auth_time` présent, récent et de la même identité ; sinon refus, la ré-authentification par mot de passe ou clé d'accès reste possible (`POST /api/v1/auth/oidc/reauth`, méthode `oidc` dans le 401 `reauth-required`). On délie par `DELETE /api/v1/auth/oidc/identities` (ou, pour un administrateur, `DELETE /api/v1/profiles/{id}/oidc`) : actions réservées fraîches, sessions du fournisseur fermées, ligne d'audit, et le titulaire est prévenu par le canal de notification existant, à sa propre destination seule (liaison par un administrateur comprise), avec la trace sur l'écran. `restore acknowledge` liste les liens du fournisseur à vérifier ; le début d'une connexion OIDC a son budget propre ; le retour d'une liaison arrive sur `/reglages/compte/oidc`, qui remplace `/compte/identites`. Une fraîcheur prouvée par le fournisseur seul n'ajoute pas d'accès durable (clé d'accès, clé d'API, jeton, lien) à un compte qui a un mot de passe ou une clé d'accès : il prouve ici ; un compte sans facteur local garde la preuve du fournisseur. La règle suit les effets des actions : elle couvre aussi l'appairage et la rotation d'une liseuse, la création et la modification d'un profil (rôle compris) et les secrets collés. Migration 0107 (ligne 0.5) : `session.proof`.

- **Réglages du lecteur (M5 L13)** : chaque profil garde ses réglages de lecture, avec une priorité par type — le sens épinglé à une série l'emporte sur le mode du profil, le confort d'un appareil l'emporte sur le défaut. Changer un réglage de confort demande sa portée : « pour cet appareil » ou « partout ». L'écran de lecture offre le sens de la série et le remplissage de la page ; raccourcis clavier complets (flèches selon le sens, Espace, Début, Fin, `?` pour l'aide, Échap vers les commandes), ordre de tabulation barre puis contenu puis pagination, focus toujours visible. Migration 0103. La relecture adverse est corrigée : l'export du membre tient ses réglages, la purge d'une Œuvre emporte les réglages épinglés à elle, la portée « pour cet appareil » vaut pour le sens aussi (une ligne d'un appareil ne décide que pour lui), une clé de série n'est gardée que pour une Œuvre visible du profil (une clé cachée ou absente répond de la même façon, aucun oracle), au plus 500 lignes par profil (refus typé au-delà), et la question de portée est annoncée (région vivante polie).
- **Pages `/lite` sans JavaScript (M5 L17a)** : HTML rendu côté serveur pour les navigateurs de liseuse sans script moderne : connexion par l'identifiant et le secret d'un jeton d'appareil, étagères, séries, œuvres, recherche, couvertures et téléchargement du bloc de série, en lecture seule. Cookie limité à `/lite`, lié au secret du jeton (la rotation ou la révocation l'arrête à la requête suivante), profil et visibilité relus à chaque requête (un enfant ne voit que ce que son plafond permet ; caché et absent donnent la même page), CSRF sur chaque formulaire, CSP sans script, `no-store` partout. Aucune migration.
- **Passage d'EPUB par kosync (M5 L09)** : le xpointer d'une liseuse est gardé tel quel et son document du spine est lu avec des bornes ; un livre n'est « lu » qu'à la fin du dernier document du spine, par une lecture plausible du même appareil (la position d'un autre appareil n'est plus une preuve). Vers Kavita, un EPUB part par son pourcentage seul, par les deux routes kosync de Kavita ajoutées à la liste fermée de la clé d'un membre (la clé est dans le chemin : contrat de Kavita). La position d'une liseuse et celle du lecteur fusionnent par la règle du lecteur (`carrier_type` et `carrier_id` dans les positions rendues). Aucune migration.
- **Lecteur EPUB (M5 L12)** : un EPUB se lit dans Shelfhold (texte reflowable et mise en page fixe, foliate-js), jamais un script du livre ne s'exécute : le lecteur est une page à part (`/lire`) sous sa propre politique de sécurité, chaque document du livre passe par un filtre en liste blanche, et un lien externe n'est ouvert qu'après confirmation, hors du lecteur. Navigateurs minimums : Safari et iOS 16.4, Chromium 110, Firefox 115 (en dessous, le lecteur propose Kavita). La SPA n'admet plus d'images `blob:`.
- **Lecteur d'images (M5 L10)** : un livre d'images (CBZ) se lit dans Shelfhold, page à page de gauche à droite ou de droite à gauche (les flèches suivent le sens de lecture), ou en défilement continu sans espace pour un webtoon. Les pages voisines sont préchargées dans une limite de nombre et d'octets ; chaque page passe par la route de contenu, qui revérifie le profil. La position est envoyée après chaque tour de page (avec un court délai). La fiche d'une série propose « Lire » quand la copie conservée se lit en entier, « Lire un extrait » sinon : un extrait s'arrête à sa borne et n'écrit aucune position. Pas de lecteur d'EPUB dans ce lot.
- **Dettes de M4 sur la progression (M5 L22a)** : une Unité qu'un fichier ne couvre qu'en partie n'est jamais « lue » depuis ce fichier (la vue `reading_progress`, migration 0106) ; une position, qu'elle vienne du lecteur, de KOReader ou de Kavita, attend le verrou de l'Œuvre qu'une mise à niveau ou un assemblage est en train de remplacer (`503 progress_busy`, l'appareil réessaie) ; un assemblage de tome annulé remet à leur place les chapitres qu'il avait déjà pris ; `shelfhold follow export` écrit le dernier chapitre lu d'un profil (`--user`, le premier administrateur par défaut), jamais celui des autres.
- **Registre d'appareils et rotation du secret (M5 L02)** : chaque appairage fait un appareil (libellé, type, « vu pour la dernière fois ») ; l'écran « Connecter une liseuse » les liste par profil, change le secret d'un appareil sans réappairer (l'ancien est refusé à la requête suivante) et retire un appareil (tous ses jetons sont révoqués). Actions réservées `device_token.rotate` et `device.remove`, jamais ouvertes à une clé ni à un jeton ; un membre ne voit que ses appareils, un enfant aucun. `GET /api/v1/devices`, `POST /api/v1/devices/{id}/rotate`, `DELETE /api/v1/devices/{id}` ; `shelfhold admin device-tokens rotate|remove`. Migration 0100 (ligne 0.5) : chaque jeton existant reçoit son appareil ; un jeton dont l'appareil est retiré est refusé.
- **Neutraliseur `xhtml-neutralizer@v2` (L05b)** : un élément retiré du corps laisse un élément inerte (vide, sans attribut) au même rang, de sorte que les positions de lecture d'un EPUB restent stables d'une version à l'autre (ADR-0055) ; version du filtre exposée pour le locator (`content-filter@2`). Les dérivés `@v1` existants se régénèrent par la migration nommée `shelfhold content reneutralize` (aperçu, puis `--confirm`), qui garde l'original et la chaîne `derived_chain` ; rien n'est réécrit sans cette commande.
- **Connexion par OpenID Connect (M5 L03, EF-USR-004)** : avec `SHELFHOLD_OIDC_ISSUER`, `SHELFHOLD_OIDC_CLIENT_ID` (et un secret facultatif), la page de connexion offre un lien vers le fournisseur d'identité ; le mot de passe et les clés d'accès restent. Flux « authorization code » avec PKCE (S256), `state` et `nonce` vérifiés, jeton d'identité signé vérifié (clés lues par le Fetcher et sa garde réseau, `iss`, `aud`, `exp`, `nonce`). Le compte est lié par `(émetteur, sub)` à un compte qui existe déjà : **aucun compte n'est créé par une connexion**, un profil enfant n'est jamais lié. On lie depuis sa propre session fraîche (`POST /api/v1/auth/oidc/link`, action réservée `oidc.link_own`) après une page de confirmation de Shelfhold (« lier l'identité X au compte Y ? », écrite par un `POST` de la session qui a lancé le flux), ou par l'administrateur pour son propre compte ou un membre adulte, jamais un autre administrateur (`PUT /api/v1/profiles/{id}/oidc`, action réservée `oidc.link_account`) ; le titulaire voit ses liens (`GET /api/v1/auth/oidc/identities`) et chaque liaison est à l'audit. La connexion par le fournisseur est suspendue tant que l'avis de restauration est actif, comme les clés d'accès. Une session ouverte par OIDC n'est jamais « fraîche » : une action réservée redemande un mot de passe ou une clé d'accès (le renvoi au fournisseur avec `prompt=login` et `max_age` suit avec L04). Le forward-auth reste refusé sur `/opds`, `/kosync`, `/kobo` et `/lite`. Migration 0101 (ligne 0.5) ; nouvelle dépendance : `Authlib` (et `joserfc`, sa bibliothèque JOSE). Voir `docs/admin/oidc.md`.
- **Images converties pour un client sans le format (M5 L20a)** : une image AVIF ou WebP peut être servie en JPEG ou en PNG, faite une fois par le bac à sable de décodage sans réseau (taille, format et pixels bornés dans l'en-tête avant tout décodage), gardée sous `/data/cache/renditions` par le hash du résultat et effacée avec sa source par `purge --now`. JPEG XL est refusé (pas de décodeur). Un processeur qui envoie des octets hors de l'hôte ne reçoit jamais un fichier tatoué. Migration 0104 (cache régénérable, hors de l'export).
- **KEPUB pour liseuse Kobo (M5 L20b)** : un EPUB exporté se télécharge en KEPUB (`.kepub.epub`, spans `koboSpan`, sommaire et ordre de lecture intacts), par un lien d'acquisition du flux OPDS d'une Œuvre et par la page `/lite` de l'Œuvre. La conversion est faite en Python seul, sans binaire externe, depuis la copie neutralisée (jamais l'original), gardée dans le même cache que les images (`/data/cache/renditions`, par le hash du résultat) et effacée avec sa source par `purge --now`. Le lien n'existe que pour un volume exporté d'une Œuvre que le profil voit et qu'il ne lit pas déjà là où elle a été envoyée ; une Œuvre cachée donne la même réponse « introuvable » qu'une Œuvre absente. Au plus 8 préparations en même temps pour l'instance, 2 par profil, au-delà `429` avec `Retry-After`. Migration 0108 (le cache accepte le type `kepub`).
- **Sélections enregistrées (M5 L21)** : une requête enregistrée (état de lecture, type, étagère, langue, ajout récent), recalculée à chaque lecture dans la portée du profil qui la lit, jamais un résultat figé ; privée au profil, exportée avec lui, une entrée par sélection dans OPDS et un écran dans la bibliothèque. Migration `0105`.

- **Lecture page à page dans la liseuse, OPDS-PSE (M5 L18)** : la page d'une Œuvre du flux OPDS offre un lien `pse:stream` par tome exporté, et chaque page se lit avec le jeton d'appareil (`GET /opds/pse/{tome}/{page}`, pages comptées depuis 0). Le profil est revérifié à chaque page : un enfant ne voit jamais une page d'une Œuvre cachée, ni son existence. Le format suit l'en-tête `Accept` : la page native si l'appli l'accepte, sinon un JPEG ou un PNG (rendus de L20a), sinon `406`. Lecture seule : aucune position n'est écrite.

- **Contenu servi par une route à part (M5 L05a)** : tout octet d'un livre sort par `GET /content/{ticket}/{path}`, sous un ticket signé de dix minutes lié au profil, au support, à la portée et à la session. La visibilité est revérifiée à chaque octet (un plafond abaissé ou une Œuvre reclassée coupent au prochain), jamais l'original, jamais une clé d'API ni un jeton d'appareil ; réponse en `Content-Security-Policy: sandbox`, `nosniff`, `Referrer-Policy: no-referrer`, types par une liste fermée ; tout refus est un seul `404`. Une origine séparée est possible par `SHELFHOLD_CONTENT_ORIGIN` (`docs/admin/origine-du-contenu.md`).
- **Manifeste de publication (M5 L06)** : la liste des pages d'un livre d'images et le *spine* d'un EPUB, lus dans la copie neutralisée ; « Lire un extrait » borne la publication côté serveur ; une liaison `pull` n'est servie que depuis `/store` ou une copie d'arbre lisible.
- **Positions du lecteur (M5 L07)** : un locator versionné (`cfi` et progression pour un EPUB, index de page pour les images), fusionné par `client_ts` borné par l'heure du serveur, historique borné, et un conflit entre deux appareils proposé **une seule fois** (« Reprendre à la page… »). Un extrait n'écrit aucune position et n'est jamais poussé vers Kavita.
- **« Continuer la lecture » sur l'accueil (M5 L14, EF-LEC-008)** : la série en cours de chaque profil, nourrie par Kavita et par le lecteur ; un clic ouvre Kavita (livre exporté) ou le lecteur (copie conservée) ; un enfant ne voit rien d'une Œuvre reclassée.
- **Tourne-page sous 150 ms (M5 L15, ENF-PERF-006)** : banc de référence qui bloque la release en cas de régression de plus de 20 %, et mesure Playwright dans la CI en rapport seul.
- **Application installable, PWA (M5 L16a)** : manifeste et service worker sous la politique de sécurité par empreinte ; aucune réponse d'API en cache par défaut, `/lire` n'est jamais remplacé par la coquille de l'application, `/content/*` n'est jamais mis en cache.
- **Copies hors ligne (M5 L16b, EF-LEC-012)** : « Lire hors ligne » garde une copie par profil (jamais partagée sur un navigateur) ; les positions lues sans réseau sont envoyées au retour avec leur `client_ts` ; à la reconnexion, `?since=` évince toute Œuvre supprimée, purgée ou devenue invisible ; la déconnexion efface les copies du profil. Une copie déjà téléchargée n'est pas révocable à distance (R66, documenté).
- **Redirection par capacités vers `/lite`, couvertures grises, rendu e-ink (M5 L17b)** : l'application envoie vers `/lite` un navigateur qui ne lit pas les modules JavaScript ou dont le script est coupé, **jamais d'après le `User-Agent`** ; les couvertures de `/lite` sont servies en niveaux de gris ; le thème e-ink de l'application est « au mieux ».
- **Flux OPDS 2.0 (M5 L19)** : le même catalogue en JSON à côté de la 1.2, avec les mêmes jetons, les mêmes filtres de profil et aucune entrée absente de la 1.2.
- **Parcours de bout en bout sur l'image de la version (M5 L24)** : les six parcours de la définition de fini (extrait sans export, EPUB piégé, KOReader, `/lite` sans JavaScript, copie hors ligne et éviction, connexion OpenID Connect) jouent sur l'image avec un contrôle d'accessibilité bloquant ; aucun trafic sortant.
- **Documentation et textes (M5 L23)** : pages d'administration sur le lecteur, les appareils, OpenID Connect, `/lite`, l'origine du contenu et les liseuses avec TLS ; gabarit de rapport d'appareil ; causes et actions en français et en anglais pour chaque code ajouté.

### Modifié

- **Kosync (M5 L08, L09)** : les noms de tests de la spécification portent maintenant le comportement livré en M4 (quatre routes, en-têtes, `users/create` fermé, empreinte du fichier exporté, jamais de devinette) ; l'EPUB est traité (voir « Passage d'EPUB »).
- **Dettes de M5 (L22b)** : six entrées « jusqu'à M5 » de l'allowlist de joignabilité sont redatées M6 par écrit, chacune avec sa raison ; les choix « à valider » de M4 sont clos ou redatés dans `docs/decisions/M5.md`.
- **Marque « lu » (relecture de jalon M5)** : un saut à la dernière page dans le lecteur web, ou une position isolée envoyée par la file hors ligne, ne marque plus rien ; seules des pages tournées (petits pas) comptent pour le lecteur web, et la règle par vitesse reste celle de KOReader. Un lecteur qui tourne vite peut donc ne rien marquer.
- **Traçabilité de M5 bloquante (L25)** : le job `traceability` échoue désormais si une exigence de M5 n'a pas de test, comme pour M0 à M4.

### Sécurité

- Le lecteur est une page à part (`/lire`) sous sa propre politique de sécurité : iframe `sandbox` sans `allow-scripts` ni `allow-same-origin`, ressources lues par `blob:`, `font-src`, `media-src` et `frame-src blob:` déclarés ; un script d'un EPUB ne s'exécute jamais (filtre en liste blanche à chaque document, neutraliseur `xhtml-neutralizer@v2`). foliate-js est un sous-module épinglé par commit, importé par un seul adaptateur.
- Jetons d'appareil : secret changé sans réappairer (l'ancien est refusé à la requête suivante), retrait d'un appareil = révocation de tous ses jetons, aucun secret ni `x-auth-key` dans les journaux.
- OpenID Connect : liaison par `(issuer, sub)` à un compte **existant**, aucune création de compte, jamais un profil enfant ; une action réservée exige une session fraîche (`prompt=login`, `max_age`, `auth_time`). La découverte et les clés passent par le Fetcher et sa garde contre les requêtes vers le réseau interne.
- Chaque route neuve (`/content`, `/lite`, OPDS-PSE, OPDS 2.0, sélections, positions, renditions, copies hors ligne) est entrée dans le méta-test des surfaces d'un enfant ; les copies et les renditions sont revérifiées contre la visibilité du profil à chaque service.

### Reporté en M6

Détail et raisons dans `docs/decisions/M5.md` (section de clôture) : relais de scan et audit de Komga ; annulation d'une marque « lu » posée par une traversée d'appareil ; étagère de l'enfant remplie à l'arrivée d'un livre demandé ; « Lire hors ligne » pour un profil qui n'est pas administrateur ; rotation du secret d'un webhook et écran des webhooks ; écran « Même œuvre ? » (EF-BIB-029) ; synchronisation Kobo (EF-INT-012, **conditionnelle** : Kavita la garde tant qu'elle la livre).

### Limites connues

- **Essais sur appareil réel** : KOReader, `/lite` depuis une Kobo et la lecture d'un EPUB sur téléphone ne sont prouvés en CI que par des vecteurs de requêtes et un navigateur sans JavaScript ; le porteur les fait sur la candidate avant la release.
- **Publication du SDK sur PyPI** : le workflow de publication de confiance est prêt et essayé à blanc ; la première publication de `shelfhold-sdk` 2.0.0 est faite par le porteur (compte PyPI).
- **Second registre et miroir (ENF-GOV-004)** : le code est livré (0.4.0), la poussée réelle attend le compte et le secret ; la release part sur GHCR seul.
- **Lecteur EPUB** : exige Safari 16.4 ou plus (héritage de la politique de sécurité par les `blob:`) ; un navigateur plus ancien est refusé par le registre du moteur.
- **Copies hors ligne** : pas de verrou entre onglets (une base orpheline d'un profil est possible, jamais ouverte par un autre profil) ; `/hors-ligne` lit sa liste à l'ouverture seulement.

Migration : oui (0100 à 0108 depuis la 0.4.0), réversible : non (`shelfhold migrate` sauvegarde la base avant de migrer).

## 0.4.0 - 2026-11-18

Clôture de M4 : plusieurs destinations par étagère, synchronisation de la progression avec Kavita et les liseuses, ouverture vers l'écosystème, métadonnées enrichies. Reprend les changements des candidates `0.4.0-rc.1` et `0.4.0-rc.2` (sections ci-dessous). La date est celle de la release.

### Ajouté

- **Dossier natif (L07)** : une destination qui écrit `<série>/Ch.<n> <titre>.cbz` avec `ComicInfo.xml` et `cover.jpg`, à la disposition locale de Mihon ; une racine qui recouvre la source locale de Suwayomi est refusée, dans les deux sens, et revérifiée à chaque cycle.
- **Komga (L08a, L08b)** : un scan de bibliothèque débouncé (jamais un scan par dossier) ; le cloisonnement par âge n'est accordé qu'après l'audit en lecture seule des comptes ; versions antérieures à 1.22.0 refusées.
- **CWA (L09)** : dépôt atomique d'un EPUB par livre dans un dossier d'ingestion, suivi par identifiant ; refusé pour une étagère réservée aux adultes.
- **Plusieurs destinations par étagère (L06a, L06b)** : un fan-out qui lit ses octets dans le magasin ou sur un exemplaire vérifié, refait le rendu par destination (jamais copié d'une destination à l'autre) et choisit le format natif de chacune.
- **Tome assemblé (L10)** : un fichier remplace les chapitres d'un tome ; la progression des chapitres est reportée sur le tome.
- **Progression gardée (L16, L15)** : un renommage, un reclassement ou un changement d'Édition préférée conserve la progression de chaque membre (position approximative marquée comme telle).
- **Collections et listes de lecture (L18a, L18b)** : import CBL, listes par profil, poussée dans Kavita par le compte de service, puis promotion approuvée par l'administrateur.
- **Œuvres liées (L19)** : relations visibles sur les deux fiches, poussées vers les séries liées de Kavita.
- **Migration complète de source (L27)** : numérotation traduite, aucun nouveau téléchargement, historique conservé.
- **Acheter ou emprunter ailleurs (L30)** : états de demande, arrivée appariée à la demande ouverte, propositions de recherche acceptées une à une par l'administrateur.
- **Fournisseurs de métadonnées (L21a)** : Hardcover et Google Books, clés scellées données par `shelfhold meta provider-key`.
- **Thèmes (L32b, L32c, L32d)** : « Console », « Galerie » et « Calme », à côté de « Bibliothèque », choisis par chaque personne ; contraste AA vérifié pour chacun, en clair et en sombre.
- **Format des pages d'image (L53)** : les pages JPEG, PNG, GIF et WebP sont gardées, les autres formats (AVIF, BMP, TIFF, JPEG 2000) sont réencodés une fois, l'original restant dans `/store` ; réglages `page_target_format` (`SHELFHOLD_PAGE_TARGET_FORMAT`) et `page_target_quality` (`SHELFHOLD_PAGE_TARGET_QUALITY`), commande `shelfhold library normalize-pages [--dry-run]`. Une page vide, illisible, trop grande, JXL ou HEIC est refusée avec un code `page.*` et l'archive reste telle que reçue. Aucune migration.
- **Un seul service dans le compose (#309)** : `shelfhold serve --migrate` migre puis sert (refus d'un schéma plus récent, sauvegarde avant migration, un échec ne sert rien) ; `compose.yaml` et `compose.simple.yaml` n'ont plus qu'un service, `start_period` du healthcheck à 10 min. Pour migrer à part : `docker compose run --rm shelfhold shelfhold migrate`.
- **Retrait d'une destination (L34)** : avec ses fichiers ou en détachement complet, en tâches de fond (202 et identifiant de tâche), avec confirmation, sans jamais supprimer la dernière copie.
- **Documentation (L42)** : pages d'administration sur les destinations, la synchronisation et les métriques ; page famille sur la progression ; chaque code d'erreur a sa cause et son action en français et en anglais.
- **Parcours de bout en bout sur l'image (L44)** : étagère vers Kavita et dossier natif, progression dans les deux sens, renommage ; contrat Komga en nightly.
- **Résilience à un retrait de la forge (L41)** : le vérificateur de mises à jour (`SHELFHOLD_UPDATE_CHECK_URL`) est désactivé par défaut, ne bloque rien (un échec n'est qu'une ligne `info`) et n'envoie aucun identifiant de l'instance ; l'adresse de l'index de plugins est un réglage (`SHELFHOLD_PLUGIN_INDEX_URL`, la signature authentifie le contenu) ; le workflow `publish-mirror` pousse `main` et les tags vers le miroir quand `CODEBERG_TOKEN` existe (sans lui, il réussit en le disant) ; le compose de référence nomme les deux images et `GOVERNANCE.md` écrit la procédure de continuité ; `shelfhold update check` lit à la demande le document de version (Fetcher gardé, User-Agent sans version, lecture bornée). ENF-GOV-004 reste ouverte sur la première publication vérifiée du second registre.
- **Adoption d'une bibliothèque étrangère (L36)** : la première page de chaque CBZ adopté est lue dans le bac à sable de décodage (format et taille dans l'aperçu) ; une page ou une archive refusée (image géante, bombe, chemin `..`, lien symbolique) marque le fichier « à vérifier », sans jamais le toucher. Écran « Adopter une bibliothèque » dans les réglages ; section « bac à sable » dans le paquet de diagnostic ; l'aperçu des plans lit ses noms en lot (`BulkParse.for_plan`).
- **Classement en masse avec aperçu (L28)** : dans « À classer », l'administrateur coche les Œuvres (ou fige un filtre), voit un aperçu qui ne classe rien, puis applique : **un seul** travail de la file classe la sélection, vérifiée de nouveau sous verrou ; si une Œuvre choisie a changé entre-temps, rien n'est classé et l'écran le dit. Une Œuvre hors de la sélection n'est jamais touchée, même si la liste a changé. Action réservée « classer » (session administrateur fraîche, jamais une clé, un membre ni un enfant). `POST /api/v1/bulk/rate/preview` et `/bulk/rate/{id}/apply`. Seules les Œuvres jamais classées sont retenues (aussi pour `rate --pending`). Classement par tranches de 100 Œuvres, repris après un arrêt. Le lot « tout classer » de l'écran est remplacé par cette sélection (la ligne de commande `rate --pending` reste).
- **Passer à l'équipe préférée (L35)** : sur la fiche d'une série, « Voir ce qui serait remplacé » prépare un aperçu (chapitres remplacés, bloqués avec leur raison, en attente), puis « Remplacer maintenant » met l'application en file (tâche d'écriture, bail de la bibliothèque) : chaque fichier servi est remplacé au même emplacement par l'équipe préférée, sous intention, avec les gardes de la montée de version (jamais un original irremplaçable ni adopté, jamais un chapitre lu ou un fichier en cours d'opération), puis l'écran de résultat. Action réservée `team.switch` (session admin fraîche, jamais une clé). Un aperçu périmé n'est jamais appliqué ; un arrêt brutal se reprend par le rejeu des intentions.
- **Cibles Komga et CWA, synchro de progression par liaison (L46)** : `shelfhold target add komga|cwa` (et `POST /api/v1/targets/komga|cwa`) créent les destinations que rien ne créait ; la clé de Komga vient d'un fichier, est scellée comme celle de Kavita et n'est jamais relue. `shelfhold target sync-progress <liaison> --on|--off`, `POST /api/v1/destinations/{id}/sync-progress` et la case de l'écran des destinations allument la synchro de progression d'une liaison : action réservée, journalisée, refusée (`destination.sync_unsupported`) pour une destination qui ne garde pas de position de lecture.
- **Import d'une sauvegarde Mihon (L26)** : `shelfhold import tachibk fichier.tachibk` (puis `--apply <id>`) et `POST /api/v1/imports/tachibk`. Le fichier est lu comme hostile (gzip et protobuf décodés à la main dans un sous-processus borné, sans nouvelle dépendance : tailles, profondeur, nombre d'entrées et longueur des textes bornés, refus en entier), prévisualisé sans rien écrire, puis appliqué une fois par l'administrateur (action réservée) : les séries deviennent des éléments en attente dont la source est résolue plus tard (aucune adresse du fichier n'est appelée), leurs chapitres des unités connues, ce que le fichier prouve lu des marqueurs du seul profil choisi, les suivis des indices sans secret. Aucun nom de source n'est lu ni gardé.
- **Listes de lecture importables (L31)** : `shelfhold request --from-list fichier.txt` et un écran d'import ; une ligne par titre, un ISBN si on en a un. Le texte est borné et lu comme non fiable, résolu dans le catalogue seul (aucune recherche dans une source), ce qui est déjà là va sur une étagère de lecture du profil et le reste devient des demandes, décidées sur **un seul écran**. Pour un enfant, c'est une décision parentale (action réservée) : son étagère ne dépasse pas son plafond et chaque demande garde l'âge à l'approbation. Une ligne qui réclame une édition annotée précise porte un avertissement.
- **Événements d'arrivée de Kavita (L37)** : Shelfhold écoute le hub de Kavita avec la clé dédiée et regarde plus tôt quand une série arrive ; un événement n'est jamais une preuve, le polling reste actif et une panne du hub ne coupe que cette écoute. Nouvelle dépendance : `websockets` (BSD-3-Clause, Python pur).
- **Historique d'activité et liste de blocage (L29)** : l'administrateur relit l'historique des événements, bloque un chapitre qu'une source repropose (il est alors ignoré à chaque cycle, sans jamais être débloqué en silence) et le débloque lui-même, avec une ligne d'audit.
- **Stockage et réseau (L29)** : l'espace occupé par étagère et le trafic par source et par jour, compté par le Fetcher après la garde réseau, sans adresse ni chemin.
- **Étagères réservées lues partout (L39, D-P3)** : une Œuvre n'est visible pour un enfant que si au moins une étagère qui la porte lui est ouverte (`allowed_profiles` vide ou la nommant), sur le catalogue, la recherche, l'OPDS, le kosync, les collections et les relations, par une seule fonction.
- **Destination de notification d'un adulte (L39)** : chaque admin ou membre peut sceller une destination Apprise à lui (action réservée, jamais une clé) ; les titres de ses notices vont seulement là, jamais dans le canal partagé. Un enfant n'en a pas.
- **`notify_mode` lu (L39)** : résumé ou immédiat ; un enfant n'a jamais de notification immédiate.
- **Webhooks signés et outbox persistée (L24)** : l'administrateur enregistre une adresse https et reçoit, une seule fois, le secret qui signe chaque envoi (`X-Shelfhold-Signature: t=…,v1=…`). Les événements passent par la vue d'activité du rôle « intégration » (jamais un titre, jamais un événement privé), partent par le Fetcher et sa garde réseau, vérifiée de nouveau à chaque envoi (une adresse privée ou de métadonnées est refusée, une redirection n'est jamais suivie). Les envois en attente sont en base : un arrêt brutal n'en perd aucun, la reprise est exponentielle et chaque envoi garde la même identité. Pendant la dépréciation d'une forme d'événement, l'ancienne et la nouvelle version sont envoyées, 180 jours au plus. Voir `docs/admin/webhooks.md`.

### Modifié

- Une Œuvre ou une Édition rangée sur aucune étagère n'est plus visible pour un enfant (un adulte la voit toujours).
- **Adoption (L48)** : un fichier adopté qui n'annonce aucun âge et rejoint, par son nom, une Édition déjà classée met cette Édition dans « À classer » (suggestion 18+) : un enfant ne voit plus un chapitre que personne n'a regardé.
- **Liaison Komga** : une liaison Komga qui posséderait l'arbre est refusée (`binding.komga_primary_unsupported`, cause et action dans les deux langues) : l'exécuteur n'écrit pas de plan pour un arbre Komga et l'étagère ne recevrait jamais ses fichiers. Komga se lie en destination secondaire — l'arbre écrit par une autre liaison, qu'il indexe — jusqu'à M5.

### Corrigé

- **`shelfhold shelf create` sur une cible Komga ou un dossier natif** : la commande plantait (elle ouvrait le client Kavita pour une cible qui n'en est pas un) ; seule une cible Kavita est liée à une bibliothèque. Un dossier natif se lie et reçoit son dossier ; une cible Komga répond désormais le refus de la ligne « Liaison Komga » ci-dessous. Le dossier vide créé avant un échec de liaison reste, comme avant.
- **Mise à l'abri et événements (L48c, second avis)** : un échec de mise à l'abri d'une copie vers `/store` ne fait plus échouer le travail de nuit (l'événement `unit.safeguard_failed` portait une liste, que le bus refuse : il porte désormais le nombre d'Unités, la raison la plus fréquente et le nombre de raisons) ; un test lit le code et refuse toute charge d'événement littérale que le bus refuserait ; `export_series_id`, `kavita_series_id` et `remote_unit_id` ne sont plus lus comme des séries ou des Unités du catalogue (l'événement n'est plus masqué à tort aux lecteurs plafonnés) ; les événements écrits hors de `publish` (changements de visibilité, fenêtre manquée) passent par la même vérification de charge ; une Édition non notée rejointe par nom à l'adoption est tenue aussi quand une Édition sœur est notée.
- **Résidus de la réponse au contradicteur (L48c)** : une écriture d'un appel précédent n'est réputée faite que si le fichier est encore sur le disque avec les octets écrits (sinon il est réécrit, ou refusé s'il est étranger) ; un âge déclaré par un fichier adopté **sous** la note de l'Édition rejointe compte pour aucun âge (chapitre tenu, 18+ suggéré) ; un échec disque d'une liaison est gardé dans la santé de sa cible ; la rotation des clés ressèle les champs sensibles des instantanés amont et leur clé compte pour le retrait ; `publish` refuse une clé `*_id` que la projection ne lirait pas comme un contenu.
- **Réponse au contradicteur de jalon M4 (L48)** : une migration de source ou un relink vers une sous-source adulte pose la suggestion d'âge de la sous-source (l'Édition quitte l'étagère enfant) ; la reprise de la passe du dossier natif reconnaît ses fichiers après un redémarrage (identité de liaison, plus l'appel) et une liaison en échec est visible dans la santé de sa cible ; un retrait avec suppression des fichiers ne tourne plus pendant une passe qui écrit dans le dossier ; l'écho de kosync après un redémarrage ne marque plus « lu » un chapitre sauté ; une racine en écriture qui est un lien (ou passe par un lien) hors de la bibliothèque est refusée ; l'export d'un profil contient les données personnelles ajoutées en M4 (sans secret), tenu au schéma par un test.
- **Une liseuse retrouve un fichier dès son premier export (L47)** : l'export écrit la ligne `document_alias` du fichier qu'il produit (empreintes KOReader et Kavita comprises), une seule fois par fichier ; avant, `GET /kosync/syncs/progress/{empreinte}` d'un fichier tout juste exporté répondait `{}`. Aucune migration.
- **Suppression d'une étagère (L43)** : les enfants qui voyaient une Œuvre par cette étagère reçoivent l'événement de visibilité ; ils ne la voient plus.

### Retiré

- **Réglage `SHELFHOLD_READING_MAX_PAGES_PER_MINUTE`** : aucun code de production ne le lisait ; la vitesse plausible de lecture garde sa borne de 20 pages par minute dans le code (`DEFAULT_MAX_PAGES_PER_MINUTE`). Le réglage sort de la configuration, de sa référence et du paquet de diagnostic.

### Limites connues

- **Contention de l'API pendant l'export (ENF-PERF-007)** : sur le profil de référence, la liste de la bibliothèque répond **2,3 à 2,5 fois** plus lentement pendant qu'un export de 500 chapitres tourne, parce que l'export est un fil du processus API. Le budget de la spécification reste **×2** (xfail strict au banc `tests/bench/bench_contention.py`) ; une aggravation au-delà de **×3** casse le nightly, et chaque passage enregistre sa mesure. Le fan-out vers le dossier natif (ComicInfo et couverture rendus dans le processus) est mesuré par la même passe. Correctif prévu en M5 : sortir l'export du processus API.
- **Montage lié sous un dossier d'une autre destination (J-FS-2)** : la liaison ne lit pas `/proc/self/mountinfo` ; il faut être root pour monter. Prévu en M5 (L22b).
- **Collections Kavita en double (J-REP-4)** : la passe, l'écouteur du hub et le travail `export.relations` publient sans verrou commun ; deux collections peuvent naître pour une seule. Prévu en M5 (L22b).
- **Ancre kosync après un redémarrage (C3)** : si la progression a changé de chapitre entre le `GET` et le `PUT` qui suit un redémarrage, l'écho n'est pas reconnu et le `PUT` compte comme une position ordinaire (les règles de vitesse et de session le bornent). Prévu en M5.
- **Image de base** : à la date de la version, l'analyse de `python:3.13-slim` signale deux CVE OpenSSL « high » (CVE-2026-107493, CVE-2026-124709) et quelques « medium » sans correctif publié par Debian. Shelfhold n'utilise OpenSSL que par Python (TLS sortant vers les sources et les destinations) ; l'image sera reconstruite dès que Debian publie le correctif (Dependabot suit le digest).

Migration : oui (0065 à 0098 depuis la 0.3.1 ; 0084 à 0098 depuis la 0.4.0-rc.2), réversible : non (`shelfhold migrate` sauvegarde la base avant de migrer, `docs/admin/retour-arriere.md`)

## 0.4.0-rc.2 - 2026-11-16

Candidate de la 0.4.0 : pré-version GitHub `v0.4.0-rc.2` (version du paquet `0.4.0rc2`), sans tag d'image de version. Porte les lots M4 fusionnés depuis la 0.4.0-rc.1.

### Ajouté

- **Relais kosync (L47)** : KOReader envoie et lit sa progression.
- **Collections, listes et état de la synchronisation (L33b)** : un écran pour les collections du foyer et les listes de lecture (ordre, import CBL, lignes non résolues listées), et, pour chaque membre, le dernier tirage, le dernier envoi et l'absence de jeton de la synchronisation avec Kavita.
- **Destinations et compte Kavita (L33a)** : les étagères montrent leurs N destinations et disent la raison d'un refus ; chaque membre lie sa propre clé Kavita, qui n'est jamais réaffichée.
- **Liseuse (L46b)** : écran « Connecter un appareil » pour apparier, lister et révoquer les jetons de liseuse.
- **Progression KOReader → Kavita (L50)** : la progression est relayée à Kavita, y compris par le bloc série ; les chapitres franchis sont poussés « lu » si le mouvement part d'un contact du même appareil depuis moins de 24 h (`reading.relay_max_session_hours`), et une page renvoyée par le serveur ne compte jamais comme une lecture. Un chapitre dont Kavita annonce un autre nombre de pages n'est pas poussé et apparaît dans Santé.
- **Blocs série (L49b)** : tranches (nombre fixe de chapitres par partie) réglables depuis la fiche de série.
- **Suwayomi (L17)** : la lecture marquée est renvoyée à Suwayomi.
- **Catalogue (L23)** : liens officiels « Soutenir l'auteur » avec provenance, sans lien d'affiliation, proposition de mise en pause.
- **Kavita (L14b)** : synchronisation de progression (lecture d'abord, puis écriture dernier-écrit-gagne sur l'horloge serveur, avec le jeton de chaque membre).
- **SDK et destinations (L05, L04, L06a)** : kit de conformité des destinations, exécuteur de plans, fan-out ; interne, sans effet visible encore.

Migration : oui (0078 à 0083)

## 0.4.0-rc.1 - 2026-11-15

Candidate de la 0.4.0 : pré-version GitHub `v0.4.0-rc.1` (version du paquet `0.4.0rc1`), sans tag d'image de version. Porte les lots M4 fusionnés depuis la 0.3.1.

### Ajouté

- **Liseuse** : jetons d'appareil pour liseuses (secret généré, authentification OPDS Basic et kosync, limites de débit, révocation, CLI) ; catalogue OPDS Shelfhold accessible derrière ces jetons ; téléchargement d'une série complète en un seul bloc pour KOReader.
- **Progression de lecture fusionnée** : la position la plus avancée est conservée, l'horloge client est bornée par l'horloge serveur, on ne revient jamais à « non lu » ; la page du volume est projetée sur les unités couvertes. Un chapitre n'est marqué lu qu'après une lecture à vitesse plausible (`reading.max_pages_per_minute`, 20 par défaut), jamais par un saut à la dernière page, et la marque s'annule.
- **Métadonnées** : fournisseur ComicVine optionnel (désactivé par défaut) ; source BnF avec date et correspondances Wikidata optionnelles.
- **SDK et destinations** : déclarations Calibre et Audiobookshelf exprimables sans rupture de contrat.
- **Exploitation** : métriques Prometheus optionnelles, sans titres ni labels utilisateur ; manifeste de fixité BagIt pour l'export complet.
- **Identité** : liaison de compte Kavita par membre (jeton chiffré par utilisateur et destination, vérification, rotation, révocation).

Migration : oui (0065, 0076 et 0077)

## 0.3.1 - 2026-11-15

Correctif de publication, sans changement de comportement : l'image `0.3.0` a été publiée, mais son job `schema-assets` a échoué (deux migrations de M4 n'étaient pas figées) et `release-proofs` a été sauté. Cette version fige ces migrations, ajoute la garde manquante à la CI de PR, et porte les preuves de la 0.3.0.

### Corrigé

- **Une liseuse retrouve un fichier dès son premier export (L47)** : l'export écrit la ligne `document_alias` du fichier qu'il produit (empreintes KOReader et Kavita comprises), dans la transaction qui ferme sa ligne du manifeste, une seule fois par fichier ; une copie octet pour octet n'en reçoit pas, et l'alias suit l'effacement de son document. Avant, `GET /kosync/syncs/progress/{empreinte}` d'un fichier tout juste exporté répondait `{}`. Aucune migration.
- **Migrations figées** : `0064_m4_schema.py` et `0071_provider_quota.py`, déjà livrées dans l'image 0.3.0, entrent dans `tools/published-migrations.toml` avec `since = "0.3"`. `check_patch_migrations.py --tag v0.3.1` passe.
- **Garde en CI de PR** : le job `lint` lance `tools/check_patch_migrations.py` sans `--tag` (donc dans `ci-success`). Une PR qui ajoute une migration la fige elle-même, avec la prochaine mineure (`--freeze 0.4`) ; `docs/releasing.md` et `CONTRIBUTING.md` le décrivent, et un test tient la liste complète.

Migration : non

## 0.3.0 - 2026-11-15

0.3.0 regroupe les jalons M1b, M2 et M3 ; on passe de 0.2.0 à 0.3.0 (elle a d'abord été numérotée 1.0.0, voir la note de renumérotation en tête).

Mise à jour depuis 0.2.0 : les migrations 0013 à 0063 (détail par jalon ci-dessous) s'appliquent au démarrage et ne sont pas réversibles automatiquement. `shelfhold migrate` sauvegarde la base avant de migrer (`/data/backups/pre-migration`) ; un retour à la 0.2.0 passe par cette sauvegarde et par `shelfhold reconcile --adopt-after-restore` (`docs/admin/retour-arriere.md`, `docs/admin/sauvegarde.md`). Version minimale de Kavita : 0.9.1.

Précisions ajoutées avec la 0.3.1 (l'histoire de la 0.3.0 n'est pas réécrite) : l'image `0.3.0` contient aussi les premiers lots de M4 déjà fusionnés sur `main` au moment du tag : L02 (schéma partagé de M4, migration 0064), L03 (contrat de destination 1.4), L13 (empreintes KOReader et Kavita, alias de document), L20 (AniList en lecture seule et MangaUpdates, migration 0071), L38 (sous-chemin Kavita dans le QR de l'appareil) et L40 (navigateur clôturé des tests de bout en bout). Les migrations 0064 et 0071 s'ajoutent donc à 0013 à 0063. Les preuves de la 0.3.0 (SBOM, provenance, rapport de tests) n'ont pas pu être jointes à sa release (`release-proofs` sauté) : elles sont jointes à la 0.3.1.

Migration : oui, réversible : non

### 0.3.0-rc.1 - 2026-11-15

Première candidate de la 0.3.0 : pré-version GitHub `v0.3.0-rc.1` (version du paquet `0.3.0rc1`), sans tag d'image de version (`docs/releasing.md`, « Candidate de version »). Elle porte le contenu de 0.3.0 décrit ici, sans rien y ajouter ; la section `0.3.0` a été datée avec le tag final.

Migration : oui, réversible : non (les migrations 0013 à 0063 de 0.3.0, voir les paragraphes de mise à jour ci-dessus et ci-dessous ; `shelfhold migrate` sauvegarde la base avant de migrer, retour à la 0.2.0 par cette sauvegarde, `docs/admin/retour-arriere.md`).

### M3

Migration : oui (de 0046 à 0063 : 0046, 0047, 0053, 0054, 0055, 0056, 0057, 0059, 0060, 0062 et 0063), réversible : non automatiquement. `shelfhold migrate` sauvegarde la base avant de migrer (`/data/backups/pre-migration`) ; un retour à la 0.2.0 passe par cette sauvegarde (`docs/admin/retour-arriere.md`). Version minimale de Kavita : 0.9.1, inchangée.

Cette section est figée avec la 0.3.0 (2026-11-15).

Migrations de M3 :

- 0046 : schéma M3 (profils du foyer, demandes, notifications, corbeille à trois niveaux, visibilité, vignettes, fenêtres horaires, alias de source, fusion et redirection d'Œuvres).
- 0047 : `contributor.died_for_france` (statut « mort pour la France », +30 ans au droit français).
- 0053 : tables de recherche plein texte (FTS5 unicode61 et trigramme), projection reconstruisible.
- 0054 : `replica.damaged_at` (copie abîmée, jamais comptée ni exportée).
- 0055 : `trash_item.deletion_id` et `snapshot` (restauration d'une suppression), opération `unbin`.
- 0056 : `user.visibility` (profil privé ou partagé au foyer).
- 0057 : ce qu'un accord enregistre sur une demande (Œuvre, Édition, étagère, décideur, âge, arrivée).
- 0059 : `work.created_seq` et `instance.events_purged_through` (jetons `since`).
- 0060 : `tombstone_lost_kid.actor_id` peut prendre un jeton opaque `deleted:` (suppression d'utilisateur).
- 0062 : index partiel sur `metadata_field.value` pour les couvertures.
- 0063 : ce que la feuille « Ajouter » a choisi (volumes, numéro de départ, étagère), écrit avec la demande de suivi (`follow_request.mode`, `from_number`, `shelf_id`).

#### Ajouté

- **Profils du foyer et contrôle parental** (EF-USR-001, EF-USR-005, EF-USR-006, EF-USR-016, EF-USR-018, EF-BIB-055, ENF-SEC-008, ENF-SEC-010) : profils membre et enfant avec plafond d'âge, droit de classer, politique par source (`shelfhold profile add|list|set|remove`), visibilité d'un profil (privé ou partagé au foyer), sources marquées « famille », recherche famille pour les enfants (forme réduite, sources famille seules, résultats non classés masqués, demande possible). Attribution d'un profil enfant à un compte Kavita dédié, audit en lecture seule des comptes Kavita contre le plafond d'âge (`shelfhold profile map-kavita`).
- **Identité et sessions** (EF-USR-002, EF-USR-013, EF-USR-024, ENF-SEC-008) : forward-auth optionnel (désactivé par défaut, CIDR de confiance, secret en temps constant), limitation de débit des routes publiques par adresse réelle, liste et révocation de sessions, réinitialisation du mot de passe par l'administrateur, trousseau de récupération imprimable sans secret, suppression et export d'un utilisateur (cascade, export JSON, audit pseudonymisé), alias de source et migration d'identité en masse avec aperçu à blanc (`shelfhold migrate-ids`).
- **Demandes** (EF-USR-010, EF-SRC-029) : demandes polymorphes (livre, chapitre, série), accord en un geste avec préremplissage, âge requis pour la demande d'un enfant, confirmation de taille, motifs, notification d'arrivée ; écrans « Mes demandes » et « À approuver ».
- **Recherche** (EF-BIB-010, EF-USR-014) : recherche locale (FTS5, trigramme pour le CJK, romanisation des titres japonais par `pykakasi`, noms de contributeurs, tri sans article), recherche fédérée multi-sources, recherche famille pour les profils enfant, rebuild de l'index (`shelfhold search rebuild`).
- **Catalogue** (EF-BIB-028, EF-BIB-054) : déduplication qui ne s'appuie jamais sur le titre seul, édition manuelle qui verrouille le champ, équipe préférée, décalage de numérotation par équipe vérifié avant repli, détection d'une migration Suwayomi proposant « Même œuvre ? », séparation d'une fusion erronée sous 30 jours avec redirections d'Œuvre et recalcul de l'âge et des étagères, fusion d'Éditions avec plan.
- **Bibliothèque et intégrité** (EF-BIB-012, EF-BIB-020, EF-BIB-021, EF-BIB-031) : contrôle d'intégrité des archives (CRC, nombre de pages, empreinte), réacquisition complète d'une Unité, vignettes WebP 160/320/640 adressées par empreinte avec cache privé, suppression à trois niveaux avec aperçu d'impact, corbeille de 30 jours restaurable, dossiers vides retirés après scan, confirmation tapée pour les Unités irremplaçables.
- **Export et destinations** (EF-EXP-030, EF-EXP-036, EF-EXP-037, EF-EXP-041, EF-EXP-062) : étagère choisie par Édition avec défaut selon le type, une Édition par bibliothèque distante, étagères précréées dont « Famille (13+) », relecture du type de bibliothèque Kavita et pause d'étagère, validation du nommage par Kavita avec détection de collision, plans de renommage par lots avec déplacement atomique du dossier de série et avertissement de perte de progression, rapprochement complet (dérive, orphelins, doublons, liens symboliques) et arrivée confirmée par l'événement Kavita avec repli par interrogation, export complet en format ouvert (JSON versionné et arborescence) avec import aller-retour dans une instance neuve, export des suivis en OPML et CSV.
- **Exploitation** (EF-INT-001, EF-INT-002, EF-INT-004, EF-INT-017, EF-INT-021, EF-INT-023, ENF-OPS-009, ENF-PERF-010) : mode maintenance avec fenêtres UTC à travers le changement d'heure, contrôle de la file (pause, reprise, annulation, priorité, rejeu) par API, santé des sources avec erreurs typées et action proposée, Unités irremplaçables, originaux perdus, phrase de passe dans `/data`, métriques locales, matrice d'échec de chaque dépendance, bancs sur le profil de référence.
- **Export ouvert et suivis** (EF-INT-016, EF-INT-027, EF-BIB-053, EF-EXP-049) : `shelfhold export-all` (JSON versionné `shelfhold-export/1` et arbre de fichiers, sans secret ni contenu sous pierre tombale) et `shelfhold import-all` (instance neuve seulement, tout ou rien), export des suivis en OPML ou CSV (`shelfhold follow export`), rejeu quotidien de l'échantillon d'analyse de Kavita après une mise à jour majeure (`docs/reference/format-export.md`).
- **Temps réel et événements** (EF-INT-001, EF-INT-002) : jetons `since` opaques sur la séquence d'événements (retraits et perte de visibilité, jamais pour un élément jamais vu, resynchronisation requise), flux SSE typé avec rejeu par `Last-Event-ID`, battement toutes les 15 secondes, remontée de version.
- **Notifications** (EF-INT-021) : notifications par utilisateur, résumé quotidien par défaut, immédiat pour les demandes arrivées et les pannes de plus d'une heure, heures calmes, regroupement par série.
- **Interface et premiers pas** (EF-UX-005, EF-UX-008, EF-UX-010) : assistant de premier démarrage (compte, liaison Kavita avec clé dédiée expirante, sonde du dossier partagé avec indice YAML, adoption, étagères, sources, juridiction, trousseau et kit de récupération, second administrateur, premier livre), réglages en trois niveaux (essentiel ≤ 15), champs définis par l'environnement grisés avec origine, thème A avec attribut pré-rendu sous CSP par empreinte, navigation selon le rôle, composant d'erreur avec code, cause et action, page d'accueil « Récemment arrivés » et « Mes demandes », Activité lisible, pages Santé et Sources. Accessibilité de l'atelier (navigation au clavier, mouvement réduit, cibles tactiles de 44 px, cartes empilées sous 600 px, action principale collante, axe sur chaque écran).
- **Internationalisation** : catalogue anglais complet avec échec de la CI sur une clé manquante, textes français pour chaque code d'erreur avec cause et action, pluriels ICU, espaces fines insécables, dates au format fr-FR.
- **Documentation** : pages d'administration ajoutées (clients, désinstallation, NAS et énergie, plateformes, secours, suppression d'un profil), `docs/plugins/destination.md`, `kit.md`, `parcours.md`, `docs/famille/README.md`, `docs/reference/api.md` et `format-export.md`, `docs/decisions/M3.md`.
- **Chaîne d'approvisionnement** (ENF-SEC-007 palier M3, ENF-SEC-011, ENF-LEG-011, ENF-DOC-001) : images signées avec cosign (sans clé) sur GHCR et, si le secret `CODEBERG_TOKEN` existe, sur un second registre (`vars.SECOND_REGISTRY`, `codeberg.org/<owner>` par défaut) ; sans le jeton, la CI le dit dans son résumé et réussit ; vérification dans `docs/admin/verifier-les-images.md` ; OpenSSF Scorecard hebdomadaire ; site de documentation Zensical (construit en mode strict, publié sur GitHub Pages à chaque release) ; `SECURITY.md` avec délais (accusé ≤ 7 jours, correctif visé ≤ 90 jours au mieux), versions `X.Y` courante et précédente et avis publiés. ENF-GOV-004 reste ouverte.
- **Variables** : `SHELFHOLD_AUTH_FORWARD_ENABLED`, `SHELFHOLD_AUTH_FORWARD_SECRET`, `SHELFHOLD_HTTP_TRUSTED_PROXIES`, `SHELFHOLD_HTTP_PUBLIC_RATE_PER_MINUTE`, `SHELFHOLD_HTTP_DEVICE_RATE_PER_MINUTE`, `SHELFHOLD_STREAM_MAX_PER_PROFILE` (`docs/reference/config.md`).

#### Modifié

- La recherche et l'activité filtrent par profil à la requête plutôt qu'après coup.

#### Corrigé

- Limitation des fils d'exécution pour le décodage des vignettes.
- Le sondage de santé ne bloque plus les tâches qui écrivent.
- Correction des clés anglaises de la migration d'identité.
- Divers correctifs issus des relectures adversariales (génération, export, bibliothèque).

#### Sécurité

- Forward-auth désactivé par défaut, secret comparé en temps constant, CIDR de confiance.
- Limitation de débit des routes publiques par adresse réelle (proxy de confiance).
- Aucun secret de source ni de profil relu par l'API ni la CLI.
- Un profil enfant ne voit jamais un titre non classé au-delà de son plafond, y compris dans la recherche fédérée.

### M2

Migration : oui (de 0020 à 0040 : 0020, 0021, 0025, 0026, 0027, 0028, 0035, 0037 et 0040 ; les 0013 à 0017 sont celles de M1b), réversible : non automatiquement. `shelfhold migrate` sauvegarde la base avant de migrer (`/data/backups/pre-migration`) ; un retour à la 0.2.0 passe par cette sauvegarde (`docs/admin/retour-arriere.md`). Les migrations 0020 et suivantes sont publiées avec le tag v0.3.0 (`tools/published-migrations.toml`) : à partir de là, une version corrective n'en modifie ni n'en ajoute aucune (ENF-OPS-002). Version minimale de Kavita : 0.9.1, inchangée.

Cette section est figée avec la 0.3.0 (2026-11-15).

Migrations de M2 :

- 0020 : schéma M2 (métadonnées et leurs provenances, caches HTTP, quotas des fournisseurs, entrées d'import, attestations de plugins, trous de série, échantillons de cadence).
- 0021 : `export_upgrade` (remplacement d'un fichier exporté au même chemin).
- 0025 : données : rouvre les suggestions d'âge d'Édition que l'ancien classement avait réglées.
- 0026 : identifiants externes en ajout seul et journal des rattachements.
- 0027 : réglages par source et secrets scellés (`source_secret`).
- 0028 : file des révisions en attente.
- 0035 : une seule demande ouverte par Unité.
- 0037 : `export_record.spine_count` (garde des révisions suspectes).
- 0040 : `source_binding.last_refreshed_at` (dernière demande de rafraîchissement, pour la cadence adaptative).

#### Ajouté

- **Sources natives** (EF-SRC-006, EF-SRC-007, EF-SRC-011, EF-SRC-012, ENF-LEG-003) : source OPDS générique (1.2 et 2.0, OpenSearch, authentification Basic ou clé d'API, règle anti-écho), Project Gutenberg (libre de droits aux États-Unis : catalogue officiel et miroir d'une liste blanche figée, jamais le site), Wikisource (un EPUB par livre, attribution CC BY-SA construite et copiée dans l'EPUB), Standard Ebooks (libre de droits aux États-Unis : une adresse par livre, flux OPDS réservé aux patrons), dossier d'import (CBZ, EPUB, PDF). Chaque source déclare son `terms_url` et ses limites de débit ; voir `docs/admin/sources.md`.
- **Acquisition ponctuelle** : `shelfhold source search`, `source filters`, `source acquire`, `shelfhold acquire <adresse>` (EF-SRC-015, EF-SRC-004).
- **lncrawl en service connecté** (EF-SRC-032, EF-SRC-034) : votre propre instance, un EPUB par tome et par plage de chapitres, politique de tomes des romans (`closed_only`, `rolling_tail`, `whole`), export de `/data/ranged`. Aucun crawler n'est fourni, listé ni suggéré (`docs/admin/lncrawl.md`).
- **Dossier d'import** (EF-SRC-012, EF-INT-009) : `shelfhold import scan [--dry-run] [--purchase]`, `shelfhold import tree <chemin>` (arbre de téléchargements Suwayomi existant, sans retélécharger) ; fichiers protégés refusés avec un message, audio refusé, heuristique de tatouage, retrait seulement après relecture par empreinte.
- **Contenu non fiable** (EF-BIB-051, ENF-SEC-015) : `xhtml-neutralizer@v1` et son corpus d'EPUB piégés, dérivé neutralisé exporté, original gardé dans `/store`, `shelfhold content reneutralize`, PDF non fiable rangé et non exporté (`content.untrusted_pdf`), SVG d'un CBZ non fiable rastérisé dans le worker de décodage (coupable de M2, livré).
- **Fichiers tatoués** (ENF-LEG-009, ADR-0033) : drapeau `watermarked`, aucune réécriture hors de l'OPF, jamais vers une destination `egress = externe`, jamais dans un paquet de diagnostic.
- **Métadonnées** (EF-BIB-008, EF-BIB-013, EF-BIB-003, EF-BIB-037) : contrat `MetadataProvider` du SDK 1.2 avec kit de conformité, fournisseur OpenLibrary (avec User-Agent identifiable, seau à jetons par fournisseur, cache obligatoire, couverture décodée dans le worker), provenance et verrous par champ (`shelfhold meta enrich|lock|unlock`), identifiants externes en ajout seul (`shelfhold edition renumber-id`), rattachement automatique affiché et annulable (`edition attachments|detach|attach-confirm|attach-decline`), fusion d'Éditions (`edition merge`).
- **Droits** (EF-SRC-024, ENF-LEG-008) : pays de l'instance (`instance.jurisdiction`, confirmé par `shelfhold config set`), domaine public calculé sur toutes les contributions, avertissement indicatif jamais bloquant, vocabulaire « libre de droits aux États-Unis » contrôlé par la CI.
- **Suivi multi-sources** (EF-SRC-037, EF-SRC-038, EF-SRC-039, EF-BIB-056) : liaisons classées par Édition, une demande par Unité et par cycle, repli notifié (`source.fallback`) et retour au rang d'origine, mise à niveau tardive vers un meilleur rang, filtres de téléchargement appliqués avant la demande, détection des trous de numérotation (`shelfhold follow gap-ack`), cadence adaptative et `shelfhold follow check <édition>` (coupable de M2, livré).
- **Révisions** (EF-BIB-009, EF-BIB-024, EF-BIB-043, EF-EXP-016) : garde de révision suspecte (`SHELFHOLD_REVISION_MIN_PAGE_RATIO`), file `shelfhold revisions list|apply` avec jeton de lot et `--force-suspect`, mise à niveau au même chemin par le journal d'intentions, ancienne version à la corbeille.
- **Export** (EF-EXP-015) : EPUB vers une bibliothèque Kavita « Livres », âge de série poussé verrouillé avant le premier export, omnibus en série distincte, option lien dur pour un contenu remplaçable sur le même montage (`shelfhold shelf link-mode`, coupable de M2, livré ; jamais pour une Unité irremplaçable ni une copie conservée).
- **Plugins** (EF-SRC-002, EF-SRC-003, EF-SRC-004, EF-SRC-013, EF-EXP-065) : garde des entrées-sorties directes (détecteur), domaines avec suffixes, réglages par source avec secrets et cookies chiffrés un par un, attestation par l'administrateur des valeurs de confiance (`shelfhold plugin attest|withdraw`), références distantes sans secret.
- **Pierres tombales d'Œuvre** (EF-BIB-053, EF-BIB-054) : `shelfhold purge --work`, fusions d'Éditions qui les consultent.
- **Diagnostic** (ENF-LEG-009, EF-BIB-041) : `shelfhold diagnostic bundle --out <fichier.zip>`, paquet fermé par défaut, dernière barrière qui refuse d'écrire si une valeur à protéger s'y trouve, aucun fichier tatoué.
- **Documentation** : `docs/admin/` complété (sources, dossier d'import, lncrawl, métadonnées, domaine public, fichiers tatoués, neutraliseur, révisions, suivi multi-sources, diagnostic), `docs/plugins/source.md` et `metadata-provider.md` avec la liste d'admission (ENF-LEG-003), ADR-0021, ADR-0027, ADR-0035 et ADR-0047 amendées, `docs/decisions/M2.md`.
- Variables : `SHELFHOLD_IMPORT_DIR`, `SHELFHOLD_REVISION_MIN_PAGE_RATIO`, `SHELFHOLD_FOLLOW_FALLBACK_RETURN`, `SHELFHOLD_FOLLOW_CHECK_MIN_S`, `_MAX_S`, `_FINISHED_S`, `SHELFHOLD_METADATA_CONTACT` (`docs/reference/config.md`).

#### Modifié

- Le compose d'exemple passe à l'image `0.4` et documente le dossier d'import ; `/store` est recommandé dès qu'une source non fiable est active (sans lui, l'original d'un EPUB non fiable n'est gardé nulle part).
- **EF-EXP-033 lu contre la définition de fini de 03** (ADR-0027, D1) : aucun âge dans l'OPF d'un EPUB ; l'âge de série est poussé verrouillé par l'API Kavita et n'est visible que dans la bibliothèque adulte.
- Un EPUB `untrusted` n'atteint plus jamais `/library` sous sa forme d'origine : seul son dérivé neutralisé y est rangé.

#### Sécurité

- Un EPUB ou un CBZ reçu d'une source native ou du dossier d'import est traité comme non fiable : neutraliseur avant tout export, entrées SVG rastérisées ou refusées, PDF jamais exporté tant qu'il n'est pas déclaré d'éditeur.
- Aucun secret de source n'est relu par l'API ni la CLI ; il est masqué des journaux, du cache HTTP, des références et du paquet de diagnostic.

### M1b

Migration : oui (migrations 0013 à 0017 pour M1b, plus 0020, 0021, 0025, 0026, 0027, 0028, 0035 et 0037 déjà sur `main`, voir ci-dessous), réversible : non automatiquement. `shelfhold migrate` sauvegarde la base avant de migrer (`/data/backups/pre-migration`) ; un retour à la 0.2.0 passe par cette sauvegarde et par `shelfhold reconcile --adopt-after-restore` avec le service complet (`docs/admin/retour-arriere.md`). Version minimale de Kavita prise en charge : **0.9.1** (ENF-COMP-001) ; les étagères famille la refusent en dessous.

Migrations :

- 0013 : passkeys (`webauthn_credential`), exécutions de sauvegarde (`backup_run`), empreinte d'instance d'un service connecté (`source_config`).
- 0014 : `download_request.visibility` et `requester_user_id` (qui a demandé, qui peut voir).
- 0015 : RP ID de chaque passkey et passkey à l'origine d'une session.
- 0016 : `follow_request` (demandes de suivi approuvées, une par série amont).
- 0017 : `safeguard_backlog` (ce que « Mettre à l'abri » n'a pas pu copier à son dernier passage).

Migrations de M2 que l'image taggée depuis `main` applique aussi (voir « Avant-première M2 ») :

- 0020 : schéma M2 (métadonnées, caches HTTP, quotas, entrées d'import, attestations de plugins, trous de série).
- 0021 : `export_upgrade` (remplacement d'un fichier exporté au même chemin).
- 0025 : données : rouvre les suggestions d'âge d'Édition que l'ancien `rate` avait réglées.
- 0026 : identifiants externes en ajout seul et journal des rattachements.
- 0027 : réglages par source et secrets scellés (`source_secret`).
- 0028 : file des révisions en attente (champ et valeur à pousser vers Kavita).
- 0035 : une seule demande ouverte par Unité.
- 0037 : `export_record.spine_count` (garde des révisions suspectes).

#### Ajouté

- **Rôles, droits et passkeys** (EF-USR-005, EF-USR-016, EF-USR-022, EF-USR-024, EF-USR-025, ENF-SEC-010) : table de vérité exhaustive action x rôle x crédential avec colonne de fraîcheur (`shelfhold access-table`), droit « classer », visibilité de l'activité (un adulte compte comme parent), démasquage audité. Passkeys WebAuthn : connexion sans mot de passe, ré-authentification en un geste, révocation, avertissement si le domaine change ; HTTPS ou `localhost` seulement.
- **Contrôle parental** (EF-BIB-036, EF-BIB-037, EF-BIB-055, EF-EXP-002, EF-EXP-046, EF-EXP-047, EF-EXP-048, EF-EXP-050, EF-EXP-055, EF-USR-015) : étagères famille (plafond sous 18+) sur une bibliothèque Kavita dédiée, retenue des Œuvres non classées, âge effectif (maximum des Éditions, âge d'Édition explicite), `shelfhold rate`, écran « À classer » et vue « À ranger », retrait par plan (`shelfhold shelf withdraw`, jamais automatique), adoption d'une bibliothèque lue par des enfants, âge poussé vers Kavita sur la série et verrouillé (EF-EXP-040).
- **Suwayomi** (EF-SRC-009, EF-SRC-025, EF-SRC-026, EF-SRC-029, EF-SRC-031, EF-SRC-033, EF-SRC-036) : `shelfhold follow` et `unfollow`, catégorie « Shelfhold » exclue du téléchargement automatique, compte de service en `ui_login` (jetons JWT en mémoire, droits minimaux vérifiés), détection d'une réinstallation (`source reconnect`), mode piloté, sonde fonctionnelle (source non chargée) et relance bornée, `series.stale` agrégé, refus guidé quand `excludeUnreadChapters` ou `excludeNotStarted` sont actifs.
- **Sablier** (EF-INT-022, ENF-OPS-011) : port `WakeHook`, réveil de Suwayomi et de Kavita à la demande, sans jamais compter un réveil raté contre une source ni lever la barrière parentale.
- **Copie conservée et « Mettre à l'abri »** (EF-BIB-006, EF-BIB-027, EF-BIB-031, EF-BIB-038, EF-BIB-042, EF-BIB-048) : copie indépendante dans `/store` (clone sinon copie vérifiée, jamais de lien), dérivé canonique déclaré, `store/INDEX.jsonl`, copie avant la disparition de la source, quota et arriéré, purge chez Suwayomi facultative (`shelfhold shelf purge-upstream`).
- **Racines** (EF-EXP-043, EF-EXP-064) : `shelfhold root takeover|reinit|restored`, `store reinit`, `reconcile --rebaseline-inodes` ; la sentinelle est authentifiée et ne recule jamais.
- **Pierres tombales** (EF-BIB-052, EF-BIB-053, EF-BIB-054) : journal chaîné, détection d'une troncature (`tombstone set-aside-journal`), `tombstone rekey`, `tombstone flush`, `secrets import` ; purge étendue à `/store`, à son index, au téléchargement Suwayomi, au désabonnement, aux tâches et notifications, avec `purge --checkpoint`, `--leftovers` et `--kept-ack`.
- **Sauvegarde intégrée** (EF-INT-014, EF-INT-015, EF-INT-027, ENF-OPS-001) : `shelfhold backup run|verify|restore`, chaque nuit, archive entièrement chiffrée (age, scrypt à facteur fixe) dans un dossier distinct, rétention, alerte d'échec ; restauration vers un autre dossier qui révoque sessions et clés d'API ; `shelfhold restore acknowledge` ; compteur d'identité hors base.
- **Exploitation** (EF-INT-017, ENF-OPS-009, ENF-OPS-014, ENF-OPS-016, ENF-PERF-001, ENF-PERF-008, ENF-PERF-009) : fenêtre de maintenance réglable, classes de priorité avec vieillissement, rétention technique (événements 90 jours, audit 1 an), entretien SQLite (`optimize`, point de contrôle, `VACUUM` toutes les 28 jours), bancs de mémoire et de fenêtre sur un profil de référence (135 Mo au repos).
- **Plugins tiers** (EF-SRC-019, ENF-SEC-009) : `shelfhold plugin install|enable|disable|remove|list` ; désactivés par défaut, chargés seulement après une variable d'environnement et une phrase tapée liée aux fichiers installés.
- **Catalogue** (EF-BIB-025, EF-BIB-029, EF-BIB-033, EF-BIB-039, EF-EXP-062) : Série facultative au-dessus de l'Œuvre, rattachement tardif, relations d'Œuvres, `rights` dans le ComicInfo, `shelfhold relink`.
- **Chaîne de livraison** (ENF-SEC-007, ENF-QUAL-007) : SBOM SPDX et attestations de provenance sur chaque plateforme de l'image, analyse Grype, CodeQL, preuves de release en assets, nettoyage planifié des images de PR, outils téléchargés par la CI en cache vérifié par somme de contrôle.
- **Qualité** (ENF-QUAL-006, ENF-OPS-008) : suite de propriétés sur le classement, parcours de bout en bout sur l'image réelle (famille, mise à l'abri, Sablier, sauvegarde et restauration, compte de service, passkey, retour arrière vers la 0.2.0), additions de nuit contre de vrais Kavita et Suwayomi.
- **Documentation d'administration** : `docs/admin/` complété (rôles, famille, « À classer », Suwayomi multi-comptes, purge, copie conservée, retour arrière, restauration), `docs/decisions/M1b.md`.
- Variables : `SHELFHOLD_BACKUP_DIR`, `SHELFHOLD_BACKUP_PASSPHRASE_FILE`, `SHELFHOLD_BACKUP_RETENTION`, `SHELFHOLD_BACKUP_STALE_HOURS`, `SHELFHOLD_WAKE_URL`, `_WAKE_SUWAYOMI`, `_WAKE_KAVITA`, `_WAKE_TIMEOUT_S`, `_WAKE_SESSION_S`, `_WAKE_TOKEN`, `SHELFHOLD_MAINTENANCE_WINDOW_START`, `_END`, `SHELFHOLD_TIMEZONE`, `SHELFHOLD_RETENTION_EVENTS_DAYS`, `SHELFHOLD_RETENTION_AUDIT_DAYS` (`docs/reference/config.md`).

#### Modifié

- **`shelfhold shelf create`** accepte tous les plafonds de l'échelle (`0`, `10+`, `12+`, `13+`, `16+`, `18+`, `X`) ; sous 18+, l'étagère est une étagère famille.
- **Restauration** : toutes les sessions et clés d'API sont révoquées ; la connexion par passkey est refusée tant que `restore acknowledge` n'a pas été fait.
- **Gel de restauration** : un seul état (`FreezeState`) pour les écritures, les tâches et les services.
- **`source.check_mode`** vaut `always_on`, ou `piloted` quand un réveil est configuré.
- Le réglage `shelf.upstream_purge` du plan est `shelf.purge_upstream_after_export` (désactivé par défaut).
- Code réservé aux tests retiré de `src` (environ 255 lignes) ; les méthodes d'`ExportTarget` propres à Kavita sont dépréciées (SDK 1.1).

#### Corrigé

- `shelfhold jobs run` d'une tâche à fenêtre ne s'exécutait jamais (la fenêtre stockée était celle de la nuit suivante).
- Une purge ne laisse plus de titre dans les pages libres de la base ni dans son journal (`secure_delete`, point de contrôle).
- Rejeu du journal des pierres tombales après une restauration, un remontage ou une sortie de racine : l'index suit sans redémarrage.
- `rate` d'une Œuvre ne règle plus les suggestions d'âge plus élevées d'une Édition (migration de données 0025 : les suggestions déjà réglées sont rouvertes).
- Course entre le renouvellement du bail et la vérification de la session d'écriture.

#### Sécurité

- Classer une Œuvre et enregistrer une passkey exigent une authentification de moins de 900 s dans tous les profils (décision du porteur du 2026-11-11).
- Les actions réservées sont refusées à toute clé d'API et à tout jeton, portée `admin` comprise ; la table complète est publiée par `shelfhold access-table`.
- Une restauration ne rend plus valides une session fermée, une clé révoquée ni un mot de passe réinitialisé depuis la sauvegarde.
- Les plugins tiers ne peuvent plus être chargés sans l'accord explicite et vérifié de l'administrateur.

#### Connu

- **Le second registre d'images et le miroir du dépôt sont à venir** (ENF-GOV-004) : reportés en M4 (accord du porteur 2026-11-14). La 0.3.0 est publiée sur GHCR seulement.
- Sur le Suwayomi épinglé, `excludeUnreadChapters` et `excludeNotStarted` sont activés par défaut : `source add` est refusé tant qu'ils ne sont pas désactivés (`docs/admin/suwayomi-multi-comptes.md`).
- Une étagère en mode conservation créée par `POST /api/v1/shelves` n'est pas liée à une bibliothèque Kavita : la lier par la CLI.
- Certains chemins du journal structuré (`fsops.write_atomic`, `export.op_done`) contiennent encore le titre.
- Les migrations M2 listées plus haut ne font pas partie des exigences de M1b.

## [0.2.0] - 2026-11-07 — M1a

Migration : oui (migrations 0002 à 0012, voir ci-dessous), réversible : non automatiquement. `shelfhold migrate` sauvegarde la base avant de migrer (`/data/backups/pre-migration`) ; un retour à 0.1 passe par la restauration de cette sauvegarde (`docs/admin/restauration.md`).

Migrations :

- 0002 : plateforme, identité et garanties de cohérence.
- 0003 : catalogue et acquisition.
- 0004 : stockage, export et lecture (éditions rattachées aux étagères, mode des racines physiques).
- 0005 : `job_view.window_end` et `cursor` (tâches de fenêtre de maintenance).
- 0006 : opération `write` du journal d'intentions ; version de plan en condensé hexadécimal.
- 0007 : un seul ticket de téléchargement ouvert par Variante.
- 0008 : opération `register` pour les destinations en tirage.
- 0009 : `tombstone_lost_kid` (clés de pierres tombales abandonnées).
- 0010 : `export_series.paused_reason` (série en pause par un autre écrivain).
- 0011 : `follow_notice` (ce que le suivi a déjà dit ou attend de l'administrateur, pour ne pas le redire après un redémarrage) et une seule liaison active par série amont (index unique partiel ; sur une base qui en aurait deux, la plus ancienne reste active).
- 0012 : normaliseurs versionnés de la langue d'Édition (`lang@1`) et de l'identifiant amont (`remote_unit_id@1`), et `export_record.resolved_at` (heure d'arrivée dans Kavita).

### Ajouté

- Journaux détaillés à plusieurs niveaux (`docs/admin/journaux.md`) : début et fin de chaque job avec durée et compteurs, décisions du suivi, de l'export, du rapprochement et de la purge, appels à Kavita et à Suwayomi (route sans query string), écritures de fichiers ; contexte lié (`job_id`, `series_id`, `edition_id`, `unit_id`, `target_id`) ; aucun secret ni nom de fichier d'archive non fiable au-dessus de `DEBUG`.
- Pont Suwayomi vers Kavita : service connecté Suwayomi (GraphQL, CBZ, authentification Basic, sous-sources), suivi « toujours actif » avec tickets de téléchargement, classes d'échec et fraîcheur par série, politique d'équipe, filigrane de suivi, rattrapage et demandes par plage.
- Export vers Kavita : client à routes en liste blanche et plage de versions, clé nommée à expiration, nommage Kavita, ComicInfo 2.0 (brouillon 2.1) et empaquetage CBZ, planificateur avec aperçu et application, manifeste, séries exportées, miroir de provenance par racine (format 1.2), réinstallation de Kavita détectée, arrivée par scrutation, propriété des champs et audit d'accès.
- Modèle de catalogue : Œuvres, Éditions, Unités, Variantes et équipes, numérotation versionnée, BCP 47, dates partielles.
- Stockage : mode passage, `unit.json`, `content_hash`, registre des exemplaires et copies indépendantes ; racines physiques avec sentinelle, écritures atomiques et bail par racine ; journal d'intentions, verrous de ressource, plans versionnés (412) et instance unique.
- Adoption d'une bibliothèque Kavita adulte existante sans réécriture (`shelfhold adopt --dry-run`, `--confirm`), appariement avec le suivi Suwayomi, détection de la bascule depuis des scripts, sonde d'écriture avec la correction exacte, détection d'un autre écrivain et rapprochement réduit, rapatriement avant démontage (`adopt --repatriate`) et `detach --restore-upstream`.
- Effacement : `purge --now` avec portées, pierres tombales chiffrées (journal 2.0, registre des `kid`, index d'appartenance), lignes en attente par racine.
- Restauration : époque de restauration, état `restored_behind` en lecture seule, `shelfhold reconcile --adopt-after-restore`.
- API : `POST /api/v1/plans/{id}/apply` répond `202` et `Location: /api/v1/jobs/{id}` (tâche `export.apply`, qui relit les noms à Kavita avant d'écrire), `GET /api/v1/jobs/{id}`, `GET /api/v1/intents`, `POST /api/v1/intents/{id}/resolve` (action réservée `intents.resolve`), `GET|POST /api/v1/editions/{id}/backfill`.
- CLI : `shelfhold intents list|resolve` (règle d'une intention ouverte, ou renoncement saisi deux fois) et `shelfhold backfill --gaps|--all` (estimation, confirmation au-delà de 100 chapitres ou 5 Gio).
- `shelfhold normalize migrate <normaliseur>` (aperçu, puis `--confirm <empreinte>`) : migration explicite d'un normaliseur versionné, qui consulte les pierres tombales (`tombstone.migration_hit`) et ne fusionne rien ; tant qu'aucun normaliseur plus récent n'existe dans le code, il répond « rien à migrer » ; aucun chargement externe. Action réservée `normalize.migrate`.
- Restauration : la suppression que le rejeu du journal propose pour un chapitre irremplaçable exige de retaper son identifiant (`reconcile --adopt-after-restore --confirm-deletion --confirm-unit <identifiant>`).
- Un CBZ dont une entrée n'est pas une image de la liste blanche (SVG, HTML, extension mensongère) est écarté : jamais redemandé, `content.untrusted_entry` émis, aucun échec de contenu compté.
- Exploitation : garde disque avec hystérésis, refus de `/data` sur stockage réseau, arrêt propre, matrice de pannes avec simulateur, états d'attente et commandes de sortie (`shelfhold status`, routes `/api/v1/status` et d'exploitation), notifications Apprise, planificateur Huey avec fenêtre de maintenance, assets de release `schema.sql` et dictionnaire de données, `shelfhold stats` local sans télémétrie.
- Câblage de production : racine de composition partagée par le serveur, la CLI et les tâches ; consommateurs Huey embarqués ; tâches `follow.cycle`, `export.run`, `reconcile.cycle`, `reconcile.hash`, audit d'accès quotidien et `notify.dispatch` ; canaux Apprise sur le bus d'exploitation de tous les éditeurs ; commandes `adopt pair|--pair-auto|set-follow-from|--confirm-migration|--repatriate`, `detach --restore-upstream`, `purge --now` et `probe` avec leurs routes ; enregistrement de l'instance et des racines physiques ; lien de l'étagère avec une bibliothèque Kavita (`shelf create`). Code d'erreur `purge.collateral`.
- Découverte des séries de la bibliothèque Suwayomi (#67, EF-SRC-009) : au début de chaque cycle, chaque série suivie par Suwayomi qui n'a pas de liaison reçoit son Œuvre, son Édition sur l'étagère adulte et sa liaison. Le premier cycle ne demande rien (seuls les chapitres publiés après lui sont récupérés) ; une série sous pierre tombale n'est jamais créée ; une série adoptée en attente d'appariement est laissée à `adopt pair`. Sans étagère adulte, l'événement `series.awaiting_shelf` dit la commande à lancer (`shelf create`).
- Tests de bout en bout : parcours d'installation neuve jusqu'au premier chapitre, redéploiement sans perte et détachement sur l'image, contre des Kavita et Suwayomi simulés ; test de nuit contre de vrais Kavita et Suwayomi, avec une extension Suwayomi de test construite par le dépôt (dépendances vérifiées par somme de contrôle).
- Remédiation de l'audit (L45 à L59) : `SHELFHOLD_UMASK` (défaut `0022`) appliqué aux fichiers de la bibliothèque (EF-EXP-006) ; contributeurs et dates partielles de l'ingestion jusqu'au ComicInfo (L49) ; couverture de série envoyée à Kavita (EF-EXP-045) ; `adopt set-coverage` et couverture `Vol.N`, `adoption_refused` et `coverage_unknown` persistés (L54) ; contrôle vérifié du rapatriement par l'API de Kavita, projection `work.json`, bail versionné, `shelfhold meta rebuild|check` du miroir de provenance (L56) ; golden CBZ, invariants I24 à I42, bornes de couverture, documentation d'exposition publique et de sauvegarde (L57) ; `docs/reference/config.md` généré (EF-INT-024).
- Contrôles de qualité : garde de joignabilité des symboles cités par les tests `req` (liste d'autorisations `tools/production-reachability-allowlist.toml`), diff OpenAPI complet, migrations publiées figées par empreinte (`tools/check_patch_migrations.py`), contrats import-linter en erreur (L58).
- Contrôle de release : une version corrective (X.Y.Z, Z > 0) qui ajouterait une migration, ou modifierait une migration publiée, est refusée par `release.yml` (ENF-OPS-002).
- Configuration sans interface : `config get|set|apply`, `target add`, `source add`, `shelf create`, CLI locale par socket Unix avec `SO_PEERCRED`.
- Authentification locale : administrateur, sessions serveur, CSRF, tentatives limitées, clés d'API hachées, actions réservées avec fraîcheur (`reauth-required`), profil durci facultatif.
- Documentation d'administration : installation sans interface, adoption, migration depuis des scripts, rapatriement, retour arrière, états d'attente, restauration, purge, garde disque, redéploiement, racines physiques, montage `adopt_ro`, exposition publique, budget mémoire et disque, décisions d'exécution de M1a.
- Fermeture du jalon (L60) : `shelfhold edition set-series-name <édition> "<nom>"` (route `POST /api/v1/editions/{id}/series-name`) fixe le nom exporté d'une série dont le nom est déjà pris, soit par une autre série exportée de la même bibliothèque Kavita, soit par une série que Kavita montre et qui vient d'une autre source (d'après la dernière lecture de la liste des séries de la bibliothèque, faite par l'export ; si Kavita ne peut pas être lue, la liste précédente reste) (EF-EXP-032). Le nom est refusé s'il contient un caractère de contrôle, un caractère bidirectionnel, `/` ou `\`, s'il vaut `.`, `..` ou `.shelfhold`, ou s'il est réservé par Windows. L'état d'attente `series_name_collision` figure dans `shelfhold status` avec cette commande, comme `mount_sentinel_missing` (EF-EXP-029, sortie `shelfhold target recheck <cible>`). Les scans de Kavita (vidage différé, relance d'arrivée, contrôle de `adopt --repatriate --check`) demandent la sentinelle de la racine (`require_scan_allowed`) ; un montage `adopt_ro` dédié n'a pas de sentinelle (EF-EXP-060) : son contrôle est que le montage soit là. Les demandes par plage sont câblées dans le suivi (EF-SRC-034) et les fichiers de `/data/ranged` laissés par une transaction non validée sont balayés (plus d'une heure, sans `export_item`).
- Conventions d'API : problèmes RFC 9457 avec catalogue d'erreurs stable, pagination par curseur, idempotence, `If-Match`, réponses 202.

- Exploitation (L52) : une tâche qui échoue est réessayée (3 essais) puis devient `dead_letter` avec l'événement `job.dead_lettered` (sortie `shelfhold jobs list|retry`) ; `reconcile.drift` d'une intention non résolue au démarrage, `secret.undecryptable` d'un trousseau illisible et les événements du miroir passent par le bus d'exploitation et créent leurs notifications ; sonde d'écriture de chaque racine au démarrage (`target.permission_denied` avec la cause et le bloc compose à coller, sans arrêter le démarrage) ; le montage `adopt_ro` figure dans le compose d'exemple ; preuves du kill -9 de 1 000 tâches et du redéploiement en plein export.
- `shelfhold status` complété (L53) : avertissements du trousseau, dont la clé maîtresse dans `/data` (ENF-SEC-005) ; séries silencieuses (`series.stale`, k = 3, plancher de 14 jours, EF-SRC-026 c) ; séries purgées encore présentes dans Suwayomi (`series.tombstoned_upstream`, EF-BIB-053) ; par racine, reflink, lien dur vers `/store` (« non applicable » sans `/store`) et stabilité des inodes, sondés au démarrage sans rien laisser sur la racine (EF-EXP-059) ; âge de la liste `known_bad_versions` (ENF-COMP-001) ; `adoption_refused`, `coverage_unknown` et `restored_behind` listés comme attentes (EF-INT-023, port `AdoptionExit`). Sortie JSON : clés `stale_series`, `tombstoned_upstream`, `capabilities`, `known_bad`. Sans migration.
- Version minimale de Kavita prise en charge : **0.9.1** (ENF-COMP-001). Chaque note de version la rappelle.

### Connu

- Une série d'une sous-source multilingue (`all`) est découverte avec une Édition de langue inconnue (`x-unknown`, état `language_unknown`) : sa langue se donne par `shelfhold edition set-lang`.
- Le paquet de diagnostic n'existe pas (M3) ; `is_diagnostic_excluded` et `redact_source_urls` sont posés pour lui.
- `root takeover|reinit|restored` et `store reinit` n'existent pas (M1b) : une sentinelle durablement absente ou différente se résout en remontant le bon volume, puis `shelfhold target recheck`. `secrets import` n'existe pas (`tombstone accept-lost-keyring` quitte le même état).
- Un service connecté qui déclare `ranged_content` voit ses fichiers de plage gardés sous `/data/ranged/` avec leur couverture ; leur export est de M2 (aucun service de M1a n'a cette capacité : Suwayomi livre un fichier par chapitre).
- Le dossier de téléchargement de Suwayomi (`settings.downloadsPath`) est un chemin de son propre conteneur, et 01 ne prévoit pas de correspondance côté source : il n'est comparé à la bibliothèque (signal de la bascule, EF-EXP-044) que s'il tombe sous une racine que Shelfhold connaît ; vide (valeur par défaut), relatif ou propre à son espace de noms, la bascule est « non vérifiable » et `shelfhold status` le dit. Il n'est lu que lors du rapport de bascule et de l'appariement.
- `detach --restore-upstream` retire la catégorie d'exclusion que Shelfhold a posée et notée (à chaque appariement ou reprise, il note celle qui porte sa marque, la catégorie « Shelfhold », apparue depuis le relevé) ; celle que vous avez ajoutée vous-même reste en place et la commande la liste. Installation d'avant ces notes : seule une catégorie nommée « Shelfhold » est retirée, toute autre est listée sans être retirée.

### Modifié

- Les racines physiques sont relues à chaque appel par `series resume`, `target recheck`, l'aperçu des plans, le constat de `restored_behind` et la garde disque : un `target add` fait pendant que le serveur tourne est connu sans redémarrage (L60).
- `follow.cycle` ne prend plus le bail de `/library` quand il n'a rien à y écrire, et un candidat bloqué par « destination occupée » n'est plus cherché sur le disque à chaque passage (la vérification de la fenêtre de maintenance l'oublie) : aucun réveil de disque à vide (ENF-OPS-014).
- Un 401 de Kavita (clé révoquée) émet `target.unreachable` et désactive la destination, comme la matrice de pannes le prévoit.
- L'image du compose d'exemple passe à l'étiquette `0.2`.
- La session d'administration dure 30 jours glissants par défaut ; 30 minutes d'inactivité et 12 heures au plus dans le profil durci.
- `/healthz` ne montre plus la version aux anonymes ; `/openapi.json` n'est plus public (`GET /api/v1/openapi.json`, authentifié).
- CI : tests découpés en tranches par machine, bancs coupables dans un job à part ; les parcours de bout en bout de l'image sont répartis en shards de moins de 10 minutes (`e2e/shards.py`), tous sur la même image ; l'étiquette OCI `version` de l'image vaut la version du paquet.

### Sécurité

- Risque administrateur accepté à l'ajout d'une destination (`--accept-admin-risk`) tracé dans le journal d'audit ; session « se souvenir de moi » durcie ; routes réservées réelles (L47). Texte amont assaini jusqu'au ComicInfo, plafonds d'archive, dates futures refusées (L45).
- En-têtes de sécurité globaux sur toutes les réponses.
- Garde SSRF du Fetcher avec cibles du réseau local épinglées ; toute adresse IP publique refusée pour une destination. La même règle vaut pour l'adresse de Suwayomi, avant toute requête (ENF-SEC-001, L60) : une IP publique est refusée (adresses IPv6 de transition qui portent une IPv4 publique comprises : 6to4, NAT64, Teredo, IPv4 mappée) ; `http://` est réservé aux noms qui ont l'air locaux (une seule étiquette, `.lan`, `.local`, `.internal`...) et qui ne se résolvent vers aucune adresse publique ; tout autre nom doit être en `https://`. Un nom local qui ne se résout pas est laissé au Fetcher, qui épingle et vérifie les adresses à chaque connexion. L'adresse enregistrée est revérifiée à chaque usage ; refusée, aucun appel n'est envoyé et `shelfhold status` la liste.
- Archives et XML non fiables ouverts par des chemins bornés (liste blanche CBZ, plafonds d'image, décodage dans un processus sans réseau), texte amont assaini.
- Secrets scellés par un trousseau avec clés retirées, rotation reprenable et export age.
- Mots de passe en argon2id, cookies `HttpOnly` et `SameSite=Strict`, en-têtes d'identité de proxy retirés, clés d'API stockées hachées et refusées pour les actions réservées.
- Pierres tombales chiffrées : aucune valeur en clair ni empreinte dans la base ou le journal.

## [0.1.0] - 2026-11-04 — M0 fondations

Migration : oui (schéma initial), réversible : oui

### Ajouté

- Squelette applicatif : monolithe modulaire Python avec contrats d'architecture vérifiés (import-linter), CLI `shelfhold migrate | serve | config show`, configuration par environnement, fichiers de secrets et réglages en base, journaux structurés, sondes `/healthz` et `/readyz`.
- Volumes `/data` et `/store` séparés ; migration initiale avec sauvegarde avant migration, restauration en cas d'échec et verrou d'exclusion.
- Image OCI durcie (utilisateur non privilégié, système de fichiers en lecture seule, épinglage par condensat) pour amd64 et arm64, publiée sur GHCR, avec compose d'exemple.
- CI proportionnée : lint, typage, tests avec seuils de couverture, jeux de fichiers synthétiques, contrôle de noms interdits, traçabilité exigences vers tests.
- Gouvernance et posture légale : licence AGPL-3.0-or-later avec exception de plugin provisoire, SDK sous MIT, DCO, politique de contribution, CRA, portes de décision, registre de pré-mortem, revue de chevauchement.
- Spikes S1 (file de jobs), S2 (front), S4 (RAM et taille d'image) et S5 (contrat Suwayomi) tranchés ; résultats dans `spikes/*/RESULTATS.md`.
- Relevé de départ documentaire générique (`docs/recherche/releve-depart.md`) ; entretiens utilisateurs reportés.
