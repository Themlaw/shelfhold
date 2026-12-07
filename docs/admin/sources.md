# Réglages d'une source

Chaque source décrit ses réglages dans son manifeste (`settings_schema`, un petit schéma JSON de
champs plats : texte, nombre, booléen, liste de valeurs). Shelfhold le vérifie au chargement du
plugin et refuse un plugin dont le schéma sort de ce cadre (EF-SRC-013).

## Les sources natives de M2 : conditions, limites et `terms_url`

Chaque source livrée avec Shelfhold déclare dans son manifeste (`sources/<nom>/manifest.json`) l'adresse des
conditions sous lesquelles elle a été admise (`terms_url`), son débit et ce qu'elle suppose sur les droits et sur la
confiance. Une source n'envoie **rien** tant que vous ne l'avez pas ajoutée aux sources actives
(`SHELFHOLD_ACTIVE_SOURCES`) et, pour celles qui en ont besoin, réglée. La liste d'admission que le mainteneur
valide est dans [../plugins/source.md](../plugins/source.md).

| Source | `terms_url` | Débit tenu par Shelfhold | Droits et confiance |
|---|---|---|---|
| `opds` | [cette page](sources.md) : les conditions sont celles du catalogue que vous branchez | 2 requêtes par seconde | `user_supplied`, EPUB non fiables |
| `gutenberg` | `https://www.gutenberg.org/policy/terms_of_use.html` | 1 requête toutes les 5 secondes | libre de droits aux États-Unis, EPUB non fiables |
| `wikisource` | `https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use` | 1 requête par seconde | `licence` (CC BY-SA, attribution obligatoire), EPUB non fiables |
| `standardebooks` | `https://standardebooks.org/about` | 1 requête toutes les 5 secondes | libre de droits aux États-Unis (CC0 pour la production), EPUB non fiables |
| `lncrawl` | `https://github.com/lncrawl/lightnovel-crawler/blob/dev/LICENSE` (la licence du logiciel) | 5 requêtes par seconde vers **votre** instance | contenu non fiable ; les droits sont ceux des textes que votre instance rapporte |
| `import_folder` | [dossier-import.md](dossier-import.md) | aucun réseau (déclaré : 1 fichier par seconde au plus) | `user_supplied`, non fiable, sauf achat déclaré |
| `openlibrary` (métadonnées) | `https://openlibrary.org/developers/api` | 1 requête par seconde, 3 avec `SHELFHOLD_METADATA_CONTACT`, 5000 par jour | données CC0, voir [metadonnees.md](metadonnees.md) |

Conditions communes :

- Les EPUB reçus d'une source native sont **non fiables** : le neutraliseur passe avant tout export
  ([neutraliseur.md](neutraliseur.md)).
- Les règles de domaine ne laissent passer que les adresses que le manifeste déclare ; une redirection hors de
  cette liste est refusée à ce saut.
- Le débit est tenu par Shelfhold pour toute la source, quel que soit le nombre de demandes en cours, et
  `robots.txt` est lu et respecté pour les sources natives (hors lncrawl, qui parle à votre instance).
- Aucune source n'est appelée au démarrage : un ajout ou une recherche part d'un geste de votre part
  (`shelfhold source search <clé> <mots>`, `shelfhold source acquire <clé> <identifiant>`, `shelfhold acquire <adresse>`),
  ou du suivi d'une série que vous avez demandée.
- Gutenberg et Standard Ebooks sont libres de droits aux États-Unis ; pour votre pays, voir
  [domaine-public.md](domaine-public.md).

## Depuis l'écran

**Sources** (`/sources`) liste les types de source, inactifs tant qu'aucune n'est en place, chacun avec
« Voir la source » : il n'y a pas de bouton d'ajout, et `/sources/ajouter` renvoie vers cette liste.
**Suwayomi** (`/sources/suwayomi`) porte sa configuration : l'adresse interne de Docker
(`http://suwayomi:4567` : elle évite le proxy et l'authentification placés devant), le mode de
connexion (aucun, Basic, connexion par l'interface), « Tester la connexion »
(`POST /api/v1/sources/suwayomi/test` : le même regard que l'ajout, sans rien modifier dans Suwayomi),
« Revérifier », « Reconnecter » et la confirmation des droits du compte de service
(`POST /api/v1/sources/suwayomi/confirm-roles`, équivalent de `shelfhold source confirm-roles`, action
réservée). **Catalogue OPDS** (`/sources/opds`) liste les catalogues de l'instance, aussi nombreux qu'on veut, chacun
avec son nom, son adresse, son authentification facultative (aucune, identifiant et mot de passe, clé d'API),
son interrupteur, « Modifier » et « Supprimer » (après confirmation) ; dans la même page, les
bibliothèques libres (Gutenberg et Standard Ebooks, libres de droits aux États-Unis, et Wikisource), chacune
avec un interrupteur, éteint par défaut. Chaque catalogue est une source à part : `opds` pour le premier,
puis `opds-<8 hex>`, avec son mot de passe ou sa clé scellés comme ceux de toute source (jamais renvoyés :
la liste dit seulement s'ils sont enregistrés). L'API : `GET` et `POST /api/v1/sources/opds/catalogues`, `PATCH` et `DELETE /api/v1/sources/opds/catalogues/<clé>`.
Ajouter, modifier, allumer ou éteindre une source est l'admission dont l'administrateur se porte garant :
c'est l'action réservée de l'interrupteur (session administrateur récente, mot de passe redemandé, jamais une
clé d'API) ; supprimer un catalogue est l'action réservée des secrets de source. Un catalogue ajouté est
**éteint** : on lui donne son secret (`PUT /api/v1/sources/<clé>/secrets/<nom>`), puis on l'allume par
`PUT /api/v1/sources/<clé>/active`. Changer l'adresse vers un autre hôte, ou abandonner une façon de
s'identifier, **efface le secret scellé** devenu sans objet : il ne suit jamais l'adresse. Une clé écrite
dans l'adresse (Kavita l'affiche ainsi) est refusée : avec la clé dans le chemin, l'adresse porte `{apiKey}`
à sa place et la clé est un secret à part. La route générique `PATCH /api/v1/sources/<clé>/settings` ne change ni l'adresse ni l'identification d'un catalogue (elle renvoie vers les routes ci-dessus) et n'écrit jamais une clé retirée ; quelle que soit la porte, les secrets scellés sont effacés quand l'adresse change d'hôte. Un chemin `{apiKey}` ne peut ni remonter (`..`) ni répéter la clé. Une installation qui avait gardé la clé en clair dans l'adresse la voit masquée (`{apiKey}`) et le catalogue s'affiche « à régler » : saisissez de nouveau la clé. Une clé de catalogue qui a servi n'est jamais redonnée, même après
une suppression : les livres déjà reçus gardent leur provenance, avec le nom du catalogue tel qu'il était.
Les interrupteurs (bibliothèques libres, catalogues, Suwayomi une fois connecté) gardent leur choix dans les
réglages de la source et le reprennent au démarrage ; un Suwayomi éteint n'est plus interrogé, et modifier
son adresse ne le rallume pas. Une bibliothèque libre dont un réglage obligatoire manque (Gutenberg, libre de droits aux États-Unis, sans
miroir) ne s'allume pas (`source.not_configured`, 409) et s'affiche « à régler », avec un lien vers sa
fiche `/sources/<clé>`. Le journal d'audit nomme la source et le choix : `source.switched` (`<clé>:on` ou
`<clé>:off`), `source.catalogue_added`, `source.catalogue_removed`, `source.secret_cleared`. Un interrupteur
enregistré depuis l'écran **prime** sur `SHELFHOLD_ACTIVE_SOURCES` au démarrage : pour retirer une source par
la configuration, éteignez-la d'abord à l'écran. `GET /api/v1/sources` (administrateur) donne la liste, et les champs
d'une source viennent de `GET /api/v1/sources/<clé>/settings`. Les autres étapes de la première
installation (Kavita, dossier, étagères, trousseau, pays) se font dans l'assistant, d'un seul tenant ;
« Mise en route » ne sert ensuite qu'à les modifier ou à reprendre celles qui ont été passées.

## Valeurs, secrets et cookies

- Une **valeur ordinaire** (langue, taille de page…) se lit et se change librement :
  `shelfhold plugin settings <clé>`, `shelfhold plugin set <clé> lang=en`,
  `GET` et `PATCH /api/v1/sources/<clé>/settings`.
- Un **secret** est un champ marqué `writeOnly: true` ou `format: password`. Il se règle à part,
  lu dans un fichier ou sur l'entrée standard, jamais sur la ligne de commande :
  `shelfhold plugin set-secret <clé> <champ> --secret-file <fichier>`, ou
  `PUT /api/v1/sources/<clé>/secrets/<champ>`.
- Les **cookies** d'une source (un objet JSON nom → valeur) se remplacent d'un bloc :
  `shelfhold plugin set-cookies <clé> --cookies-file <fichier>` (`{}` les efface), ou
  `PUT /api/v1/sources/<clé>/cookies`.

Changer un secret ou des cookies est une **action réservée** (`source.set_secret`) : session fraîche
ou CLI locale, jamais une clé d'API, et une ligne d'audit (`source.secret_set`,
`source.secret_cleared`, `source.cookies_set`) qui nomme la source et le champ, jamais la valeur.

## Ce qui ne relit jamais un secret

Ni l'API ni la CLI ne rendent un secret : elles disent « défini » ou « non défini » et donnent une
**empreinte courte** (8 caractères, calculée avec une clé tirée du trousseau), qui permet de vérifier
qu'une valeur a changé sans la montrer.

Au repos, chaque secret et le pot de cookies sont **chiffrés un par un** dans la table
`source_secret`, avec l'enveloppe du trousseau ([secrets.md](secrets.md)). Les données associées
nomment la source, le champ et une génération qui augmente à chaque écriture : une valeur recopiée
sur une autre source ou un autre champ, ou une ancienne valeur remise en place, ne se déchiffre
pas. Un secret de moins de 8 caractères est refusé : il serait trop court pour être masqué. Une sauvegarde contient ces valeurs chiffrées ; une restauration les relit avec le
trousseau restauré (ou `SHELFHOLD_SECRET_KEY_FILE`).

Dès qu'un secret est déchiffré, Shelfhold l'ajoute à la liste des valeurs à masquer, sous toutes ses
formes (encodée dans une adresse, `nom=valeur`, en-tête `Cookie`). Il n'apparaît donc ni dans les
journaux, ni dans le paquet de diagnostic, ni dans le cache HTTP, ni dans une référence enregistrée,
ni dans une réponse d'erreur de l'API.

## Réglages réservés

Le proxy par source, le solveur anti-robot, l'imitation d'empreinte TLS et le navigateur sans tête
sont **réservés** : aucun plugin ne peut les déclarer en M2. Ils viendront avec la première source
native qui en aura besoin, toujours derrière la même garde contre les requêtes internes.

Le proxy par source sert au **routage réseau du foyer** (passer par la sortie réseau choisie pour
la maison), rien d'autre. Shelfhold ne le présente jamais comme un moyen de joindre un site qui ne
répond pas chez vous, et la documentation est vérifiée en continu sur ce point.

## Project Gutenberg, libre de droits aux États-Unis (catalogue officiel et miroir)

Gutenberg publie des œuvres **libres de droits aux États-Unis**. Ce n'est pas forcément le cas dans
votre pays : voir [domaine-public.md](domaine-public.md). Shelfhold garde la mention « domaine public
aux États-Unis » telle quelle sur l'Édition, calcule l'avertissement pour le pays de l'instance et
n'en fait jamais une affirmation sur votre pays.

La source ne lit **jamais les pages du site**. Elle prend :

- **le catalogue officiel** (un fichier CSV ou RDF des flux officiels, chemin `/cache/epub/feeds/`),
  à l'adresse du réglage `catalog_url`. Il est lu au plus une fois par semaine, avec une requête
  conditionnelle (`ETag` / `If-Modified-Since`) ;
- **les fichiers d'un miroir** de la liste officielle, que vous choisissez : réglage `mirror_url`,
  obligatoire. Un miroir n'est jamais le site lui-même. Une **liste blanche figée**, écrite dans le code
  et non modifiable par un réglage, reconnaît deux miroirs officiels du projet, libre de droits aux États-Unis :
  - `aleph.gutenberg.org`, libre de droits aux États-Unis, cité par le guide officiel comme point rsync ;
    au 2026-11-12 il répond en HTTP, mais son certificat HTTPS ne porte que le nom `aleph.pglaf.org`, donc
    une adresse `https://aleph.gutenberg.org` (libre de droits aux États-Unis) échoue à la vérification TLS : utilisez `http://` ;
  - `gutenberg.pglaf.org`, libre de droits aux États-Unis, en `https://`.

  Le site (`www.gutenberg.org`, `gutenberg.org`, `gutenberg.net`), libre de droits aux États-Unis, et tout
  autre nom sous ces domaines restent refusés comme miroir. Les EPUB restent non fiables dans tous les cas.

Hors cette liste, aucun hôte n'est écrit dans le code : sans ces deux réglages, la source n'est pas configurée
(`source.not_configured`) et n'envoie rien. Les règles de domaine ne laissent passer que ces deux
adresses ; si le catalogue est servi par le site, seul le chemin des flux officiels est ouvert sur cet
hôte, et un miroir qui redirige vers une page du site est refusé à ce saut.

Le rythme est lent et tenu par Shelfhold pour toute la source : une requête toutes les 5 secondes
au plus, quel que soit le nombre de demandes en cours (les lectures de `robots.txt` et chaque saut de
redirection comptent). Les EPUB du miroir sont toujours **non fiables** : ils passent par le
neutralisateur avant tout export, et l'original reste dans `/store`.

Pour l'activer : réglez `catalog_url` et `mirror_url` avec `shelfhold plugin set` sur la clé de la
source, puis ajoutez cette clé aux sources actives. La liste des cibles de canari
(`tools/canary_targets.toml`) est vide et ne vise jamais le site du projet.

## Source OPDS (Kavita, Komga, Calibre-web…)

La source `opds` lit un catalogue OPDS 1.2 (Atom) ou 2.0 (JSON), avec la recherche OpenSearch du catalogue.

- `base_url` : la racine du catalogue, en `http(s)://hôte/…`. Pas d'identifiants dans l'adresse : ils vont dans les secrets. Pour Kavita, la clé fait partie du chemin : `https://kavita.example/api/opds/{apiKey}` avec `auth = api_key_path`.
- `auth` : `none`, `basic` (`username` et le secret `password`), `api_key_header`, `api_key_query` ou `api_key_path` (le secret `api_key`). Les identifiants ne partent que vers l'origine de `base_url`, jamais en suivant un lien ou une redirection vers un autre hôte.
- Seul l'hôte de `base_url` est joignable ; un lien de téléchargement ailleurs n'est pas proposé.
- Les EPUB reçus sont **non fiables** : ils passent par le neutralisateur avant tout export.
- **Si le catalogue est l'instance d'une destination active** (le Kavita où Shelfhold écrit), les réglages affichent « utilisez readback » : Shelfhold ne réimporte jamais ses propres exports. Un fichier qui en est un est rangé comme réplique de l'export, jamais comme nouvelle Variante.

## Wikisource, un EPUB par livre avec son attribution CC BY-SA

La source `wikisource` prend **un livre** (une page de l'espace principal d'un Wikisource) et en
récupère l'EPUB auprès de l'outil d'export du wiki. Elle ne lit jamais une page du wiki : les règles
de domaine ne laissent passer que l'API (`/w/` d'un hôte `*.wikisource.org`) et l'outil d'export,
et toute autre adresse est refusée avant d'envoyer quoi que ce soit.

- Chercher : par titre, dans la langue du réglage `language` (par défaut `fr`) ou du filtre
  « Langue ». Un code qui ne ressemble pas à un code de langue est refusé.
- Coller l'adresse d'un livre (`https://fr.wikisource.org/wiki/Titre`) donne le livre, sans requête.
- Rythme : une requête par seconde au plus pour toute la source, quel que soit le nombre de
  demandes en cours.
- Les EPUB sont toujours **non fiables** : le neutraliseur passe avant tout export, l'original est
  gardé dans `/store`.

Le texte de Wikisource est partagé sous **CC BY-SA** : la licence demande que les contributeurs, la
licence et un lien vers l'origine accompagnent le texte. Shelfhold construit cette attribution
(le lien de la page, la licence, les contributeurs de la page, en nombre borné), la range sur
l'Édition avec sa provenance (la source qui l'a dite) et l'affiche sur la fiche. À l'export, elle est
copiée dans l'EPUB (`dc:rights` et `dc:source`) quand le fichier n'a pas de `dc:rights` ; s'il en a un
qui ne nomme pas la licence, la ligne du livre reste telle quelle et l'attribution est écrite à côté.
Un nom de contributeur qui contient du balisage, un lien ou un saut de ligne n'est pas recopié.

## Standard Ebooks, libre de droits aux États-Unis (une adresse par livre, flux patron)

Standard Ebooks publie des éditions soignées d'œuvres **libres de droits aux États-Unis**, ce qui
n'est pas forcément le cas dans votre pays : voir [domaine-public.md](domaine-public.md). La
production est versée au domaine public (CC0) ; Shelfhold garde la mention « libre de droits aux
États-Unis » telle quelle sur l'Édition et n'en fait jamais une affirmation sur votre pays.

Deux entrées, et pas de troisième :

- **Une adresse par livre.** Coller l'adresse d'un livre (`…/ebooks/auteur/titre`)
  donne le livre, sans requête ; le fichier est le téléchargement de ce livre, une seule requête. Le
  titre vient de l'adresse. Shelfhold ne lit **jamais** une page du site, une liste d'auteurs ou de
  sujets : il ne moissonne pas.
- **Le flux OPDS des patrons.** Le flux complet est réservé aux patrons du projet. Il n'est
  lu que si vous avez réglé `auth` sur `basic` avec votre identifiant de patron (`username`, et le
  mot de passe comme secret : [secrets.md](secrets.md)). Sans cela, aucune requête ne part vers le
  flux, quoi qu'on demande. Le flux est lu par la source OPDS générique ; une recherche lit une page
  de résultats et rend un curseur, elle ne suit jamais la page suivante d'elle-même.

L'identifiant est injecté par l'hôte, vers `standardebooks.org` seulement (aucun réglage ne change
cette origine), et masqué des journaux, du cache, des références et du paquet de diagnostic. Le
rythme est lent (une requête toutes les 5 secondes au plus pour toute la source) et les EPUB sont
toujours **non fiables** : le neutraliseur passe avant tout export, l'original est gardé dans
`/store`. Pour l'activer, ajoutez la clé `standardebooks` aux sources actives.

## lncrawl, en service connecté

La source `lncrawl` n'est pas un site : c'est **votre propre instance** lncrawl, branchée comme un service
connecté (capacités `FOLLOW`, `RANGED_CONTENT` et `SEARCH`). Shelfhold ne parle qu'à l'adresse `base_url` que vous
réglez, avec une clé d'API en secret, et demande un EPUB par tome. Ses conditions sont celles de votre
instance et de ce qu'elle rapporte ; le `terms_url` du manifeste pointe vers la licence du logiciel, pas vers un site.
Aucun crawler n'est fourni, listé ni suggéré. Tout est dans [lncrawl.md](lncrawl.md).

## Où vont les autres sujets

- Suivi de la même série sur plusieurs sources : [suivi-multi-sources.md](suivi-multi-sources.md).
- Métadonnées d'un fournisseur : [metadonnees.md](metadonnees.md).
- Écrire une source ou un fournisseur : [../plugins/source.md](../plugins/source.md) et
  [../plugins/metadata-provider.md](../plugins/metadata-provider.md).
