# Dossier d'import

Le dossier d'import prend vos propres fichiers : CBZ, EPUB et PDF (EF-SRC-012). Chaque fichier est
lu, vérifié, rangé comme une Unité, puis **retiré du dossier seulement quand sa copie rangée a été
relue et reconnue identique** (même empreinte SHA-256). Au moindre doute, il reste où il est.

## Conditions et limites

- `terms_url` : cette page. Les fichiers sont les vôtres : Shelfhold n'interroge aucun site, la source n'ouvre aucune
  connexion (`import_folder`, droits `user_supplied`, non fiable).
- Types pris : CBZ, EPUB et PDF, reconnus à leur contenu. Rythme déclaré : un fichier par seconde au plus.
- Un fichier retiré du dossier l'est seulement après relecture de sa copie rangée par empreinte.

## Dans le compose

Montez un dossier **distinct** de `/library`, `/store` et `/data`, et gardez `/store` : sans lui, l'original d'un EPUB non
fiable n'est gardé nulle part ([neutraliseur.md](neutraliseur.md)). Exemple générique, dans le fichier `compose.yaml`
fourni (adaptez les chemins à votre machine) :

```yaml
    environment:
      SHELFHOLD_IMPORT_DIR: /import
    volumes:
      - ./import:/import          # écriture nécessaire : Shelfhold y retire ce qu'il a rangé
      - ./store:/store            # recommandé pour toute source non fiable
```

## Le mettre en route

Définissez `SHELFHOLD_IMPORT_DIR` : un dossier **distinct** de `/library`, `/store` et `/data` (et
qui n'est ni dedans ni au-dessus), sinon Shelfhold refuse de démarrer. Sans ce réglage, l'import
est éteint. Un passage automatique a lieu toutes les dix minutes ; à la main :

```
shelfhold import scan --dry-run    # liste ce qui est prêt, ne range ni ne retire rien
shelfhold import scan              # range ce qui est prêt
shelfhold import scan --purchase   # prend aussi le sous-dossier achats/ comme un achat déclaré
```

Les fichiers d'une même série deviennent **une Œuvre, une Édition**, et chaque fichier une Unité
(un chapitre, un tome) de cette Édition. L'Édition est rangée par la barrière des nouvelles Éditions
comme tout ce qui arrive (une étagère sous 18+ ne la prend pas tant qu'elle n'est pas classée). Un
fichier qui n'a ni numéro ni dossier de série (un livre seul) reste une Œuvre à lui.

## Comment Shelfhold comprend vos fichiers

Il ne suppose aucune organisation : il lit **le fichier lui-même**, puis **les dossiers**, puis **le
nom**, champ par champ. La première source qui dit quelque chose l'emporte.

| Champ | 1. Dans le fichier | 2. Dans les dossiers | 3. Dans le nom |
|---|---|---|---|
| Série | `ComicInfo.xml` `Series` ; EPUB : `calibre:series` ou collection EPUB 3 | le dossier le plus proche qui n'est ni technique ni un tome | le texte avant le numéro |
| Numéro | `Number` ; EPUB : `calibre:series_index` / `group-position` | `Chapitre 12` en dossier | `Ch. 12`, `Chapter 12`, `c012`, `#12`, `12.5`, plage `3-4` |
| Tome | `Volume` (une année à quatre chiffres n'est pas un tome) | `Volume 2`, `Vol. 02`, `Tome 2`, `T02`, `v2` | `Vol.2`, `v02`, `T2`, `Tome 02` |
| Auteur, résumé, langue, sens de lecture | `Writer`/`Penciller`, `Summary`, `LanguageISO`, `Manga` ; EPUB : `dc:creator`, `dc:description`, `dc:language` ; PDF : `/Author` | | |
| Couverture | la première image (ordre naturel des noms) du premier chapitre ou tome ; EPUB : la couverture déclarée | | |

- Les formes courantes sont reconnues : Kavita (`Série/Série Vol. 01 Ch. 001.cbz`, `Série/Vol. 1/…`),
  Komga (un dossier par série), Suwayomi / Mihon (`[Source]/Série/Scanlator_Chapter N.cbz`, avec ou
  sans dossier de source), Calibre (`Auteur/Titre (id)/Titre - Auteur.epub`), fichiers à plat, ou un
  mélange dans le même dossier.
- Ignorés dans le nom : le groupe (`[Team]` ou `Team_` devant), l'extension, les étiquettes de qualité
  `(Digital)`, `[1080p]` et l'année.
- **Dossiers techniques** : `Specials`, `Extras`, `Downloads`, `Sources`, `manga`, `epub`… ne sont jamais
  un nom de série. Un dossier au-dessus de la série (source, auteur) est un conteneur. Un dossier
  `Specials` ou `Extras` classe son contenu hors de la suite principale.
- **Conflit** (dossier « Punpun », fichier « Goodnight Punpun ») : le fichier gagne, le nom du dossier
  est gardé comme titre alternatif, rien n'est fusionné en silence.
- Un numéro qui n'en est pas un (`Extra`, `1a`) n'est jamais deviné : l'Unité garde son titre, sans
  numéro, et rien n'est perdu.
- Casse, espaces, accents (NFC ou NFD) et ponctuation ne distinguent pas deux séries : `one piece` et
  `One  Piece` ne font qu'une. Deux séries du même titre dont les **auteurs diffèrent** clairement en
  font deux.
- Un fichier de la même série déposé plus tard (un nouveau chapitre) rejoint la série existante. Redéposer
  le même fichier ne crée rien (même empreinte).
- Un numéro déjà pris dans la série est signalé par la règle de numérotation habituelle ; rien n'est écrasé.
- `ComicInfo.xml` et OPF sont lus comme des fichiers hostiles : pas d'entité externe, pas de bombe XML,
  taille bornée ; un fichier illisible est simplement rangé d'après son chemin et son nom.

## Regrouper ce qui a été importé avant

Les fichiers importés avant cette lecture font une Œuvre chacun (« Alpha_Chapter 103 »). Pour les
regrouper en séries :

```
shelfhold import regroup           # MONTRE le plan : séries proposées, œuvres fusionnées. Rien n'est modifié.
shelfhold import regroup --apply   # l'applique
```

La commande relit le chemin d'origine de chaque fichier (gardé dans la base) et ce que le fichier rangé
dit de lui-même. Elle est **réservée** (session administrateur récente, ou la commande locale de l'hôte).

- Une transaction par série : une série est faite en entier ou pas du tout. Interrompue, elle se
  reprend en la relançant ; sans rien à faire, elle ne fait rien.
- Les Unités gardent leur identifiant : positions de lecture, états (lu, favori) et notes les suivent. Les
  indicateurs par lecteur des œuvres fusionnées sont réunis (un favori reste favori).
- Aucun fichier du store n'est touché ; une Unité dont la place est déjà prise dans la série reste où elle
  est et est signalée.
- Un livre seul (sans numéro ni dossier de série) et une série dont l'auteur diffère ne sont pas fusionnés.
- Côté HTTP (écran d'import) : `POST /api/v1/imports/regroup`, corps `{"apply": false}` pour le plan,
  `{"apply": true, "budget_s": 20}` pour appliquer. La réponse donne `remaining` : tant qu'il n'est pas 0, rappelez.

## Ce que Shelfhold refuse, et ce qu'il dit

Un fichier refusé reste en place, intact, et reçoit un message. Rien n'est jamais modifié ni
déverrouillé.

| Cas | Message |
|---|---|
| Fichier protégé (chiffrement du contenu, document de droits, `/Encrypt` dans un PDF) | « Fichier protégé, non pris en charge. » |
| Fichier protégé par une licence de prêt ou d'achat | Message dédié : lisez-le dans l'application de sa licence, empruntez-le en médiathèque ou achetez une version sans protection. |
| Livre audio (reconnu à son contenu, quel que soit son nom) | Refusé tant qu'aucune édition audio n'existe. |
| Type inconnu | Seuls les CBZ, EPUB et PDF sont importés ; le type se lit dans le contenu. |
| Archive piégée, trop volumineuse, PDF qui est aussi une archive | Refusé, avec sa raison. |
| Lien symbolique, lien physique, autre disque monté dans le dossier | Refusé : déposez le fichier lui-même. |
| Nom piégé (`..`, caractère de contrôle ou de direction, espace ou point final, nom trop long) | Renommez le fichier. |
| Deux noms identiques une fois normalisés (accents, majuscules) | Les deux sont refusés : renommez l'un d'eux. |

Un PDF n'est rangé que s'il est **prouvé simple** : il est relu en mode strict dans un processus
isolé (mémoire et temps bornés) et doit s'ouvrir sans erreur, sans chiffrement, sans fichier joint
ni enveloppe d'un fichier protégé. Sinon (PDF abîmé, délai dépassé, doute), il est refusé avec un
message et reste en place : réexportez-le en PDF simple.

L'obfuscation de polices d'un EPUB n'est pas une protection : elle n'est pas refusée comme telle.

## Le retrait d'un fichier rangé

Le fichier n'est pas supprimé sous son nom (un nom peut être repris par une autre version entre
deux instants) : il est d'abord déplacé dans `.shelfhold-removing/`, comparé au fichier qui a été lu
(même disque, même inode), et supprimé seulement s'il est identique. Sinon il est remis en place.
Ce sous-dossier est ignoré par le passage (et verrouillé : deux passages ne se croisent pas) ; ce
qu'un arrêt brutal y laisse est remis dans son sous-dossier d'origine au passage suivant, puis relu comme un fichier ordinaire.

## Un fichier encore en cours d'écriture attend

Un fichier n'est lu que si sa taille et sa date de modification n'ont pas bougé entre deux
passages, et s'il a plus de quelques dizaines de secondes. Un nom en `.part`, `.tmp`,
`.crdownload` ou commençant par un point attend aussi. Rien à faire : il sera repris.

## Confiance, achat et tatouage

- Un import sans autre précision est **non fiable** (`untrusted`) : un EPUB passe par le
  neutraliseur et ne sort que sous sa forme neutralisée ; un PDF est rangé tel quel et **n'est pas
  exporté** (« À ranger », raison `content.untrusted_pdf`).
- Un import **déclaré comme un achat** est `publisher` : le fichier n'est jamais réécrit, et il est
  marqué `watermarked`. Seuls les fichiers du sous-dossier `achats/` peuvent l'être, et seulement
  quand vous lancez `shelfhold import scan --purchase` : le passage automatique les laisse en place
  (message « il n'est pris que si vous déclarez un achat ») au lieu de les prendre comme non
  fiables. Tout le reste du dossier est toujours non fiable.
- Une heuristique (entrées ou métadonnées typiques d'une copie personnalisée) peut aussi poser le
  drapeau `watermarked`. C'est une **suggestion** : elle ne refuse jamais un fichier, elle ne
  dispense jamais un EPUB non fiable du neutraliseur, et elle est toujours dite dans le résultat.
- Un fichier `watermarked` n'entre dans aucun paquet de diagnostic (seuls son empreinte et sa
  taille sont cités) et n'est jamais planifié vers une destination `egress = externe`. Un achat
  tatoué se lit dans le foyer, jamais au-delà.

## Ce qui garde l'original

Un EPUB non fiable est rangé sous forme de dérivé : sans `/store`, l'original ne serait conservé
nulle part. Le fichier reste alors dans le dossier d'import (`import.original_not_kept`) :
configurez `/store` pour que l'import puisse le retirer.

## Le dossier ne doit pas être Shelfhold lui-même

Un dossier d'import qui contient, ou est contenu dans, `/library`, `/store` ou `/data` est refusé :
Shelfhold reprendrait ce qu'il a exporté.

## Importer un arbre de téléchargements Suwayomi existant

`shelfhold import tree <chemin> [--dry-run]` crée les Unités d'un ancien dossier de
téléchargements Suwayomi (`mangas/<source>/<série>/<chapitre>`, un chapitre étant un CBZ ou un
dossier d'images), **sans rien retélécharger**. Donnez le chemin absolu du dossier qui contient
`mangas` (ou `mangas` lui-même).

- L'arbre est **lu seulement** : rien n'y est retiré ni écrit, même pas le sous-dossier de
  quarantaine du dossier d'import. Il reste donc utilisable par Suwayomi.
- Un chapitre est rattaché à la liaison Suwayomi **existante** de sa série, trouvée par le titre.
  Une série sans liaison est ignorée et dite (`import.tree_no_series`) : aucune Œuvre n'est créée
  d'après un nom de dossier, donc une Œuvre purgée ne revient jamais par cette voie. Suivez
  d'abord la série, puis relancez la commande.
- Un chapitre que le suivi connaissait déjà sans fichier reçoit le fichier dans sa propre Variante.
  Un numéro déjà rangé est un doublon : il est ignoré, jamais rangé en double.
- Les pierres tombales s'appliquent : une série ou un contenu purgé est refusé
  (`import.tombstoned`).
- Un dossier d'images est empaqueté en CBZ : les pages sont renommées dans l'ordre de lecture
  d'après ce que leurs octets montrent (jamais d'après leur nom), un seul `ComicInfo.xml` termine
  l'archive, et le résultat passe la liste blanche des CBZ (images reconnues par leurs octets)
  avant tout rangement. Une page qui n'est pas une image refuse tout le chapitre.
- Tout est `untrusted`, comme pour le dossier d'import. Liens symboliques, liens physiques,
  fichiers spéciaux, autre disque, noms piégés et fichiers encore en cours d'écriture sont
  refusés ou mis en attente comme pour le dossier d'import ; un fichier protégé reste en place
  avec son message.

## Une demande « à acheter » ou « à emprunter ailleurs »

Quand une demande ne se trouve nulle part, vous pouvez la mettre de côté : **à acheter** ou **à emprunter
ailleurs**, avec l'adresse de l'édition officielle ou de la médiathèque (une adresse `https` simple : les
identifiants et les paramètres de pistage ou d'affiliation sont retirés). Shelfhold ne prête rien et
n'intègre aucun prêt numérique de fichier protégé : il garde l'adresse, c'est tout.

Quand vous déposez ensuite le fichier dans ce dossier, la demande **arrive** toute seule si le titre
entier est le même (sans tenir compte de la casse, des accents ni de la largeur des caractères : « Élise »
et « ELISE » sont le même titre) ou si l'ISBN est le même (celui des Éditions de l'Œuvre, ou écrit dans le
nom du fichier). La personne qui avait demandé est prévenue ; le message envoyé sur un canal partagé ne
porte jamais le titre. Une demande simplement en attente, annulée, ou d'une autre personne n'est jamais
appariée.

Pour un texte libre ou un ISBN que la bibliothèque ne connaît pas, l'administrateur peut lancer **une**
recherche dans les sources (au plus cinq propositions). Rien n'est appliqué tant que vous n'en acceptez pas
une, puis la demande s'approuve comme les autres. Un profil d'enfant ne déclenche jamais cette recherche.
