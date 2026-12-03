# Feuille de route

Source : [`docs/spec/03-roadmap-tdd.md`](docs/spec/03-roadmap-tdd.md) (jalons détaillés, tests écrits d'abord, matrice de traçabilité). Statut actuel : **M0 à M6 livrés dans le dépôt.** Les versions ont été renumérotées le 2026-12-03 (table dans [`docs/releasing.md`](docs/releasing.md)) : M1b, M2 et M3 sortent en `v0.3.0`, M4 en `v0.4.0`, M5 dans `v0.6.0` (la `v0.5.0` n'est jamais sortie en finale), M6 en `v0.6.0` ; la `v1.0.0` sera la version issue des tests d'usage ; le test d'utilisabilité ([guide](docs/governance/test-utilisabilite.md)) conditionne l'annonce publique, plus le tag.

Les estimations en heures-homme de la spécification ne s'appliquent pas telles quelles. L'effort est converti en effort estimé et **suivi dans `docs/governance/velocite.md`**.

**Pas de promotion publique avant 1.0.** Règle de coupe : un jalon qui dépasse 150 % de sa boîte d'effort voit ses éléments « coupables » reportés. Les portes de décision P0–P3 sont dans `docs/governance/portes.md`.

| Jalon | Thème | Résultat | Version |
|---|---|---|---|
| M0 | Fondations | Dépôt public, CI proportionnée verte, image amd64+arm64 sur GHCR, squelette (volumes `/data` et `/store`), `docs/dependencies.md`, spikes S1 (file de jobs), S2 (front), S4 (RAM/image), S5 (contrat Suwayomi) tranchés, gouvernance, posture légale et CRA documentées ; porte P0 | `v0.1.0` |
| M1a | Pont minimal Suwayomi vers Kavita | Une bibliothèque Kavita existante est adoptée sans réécriture et reliée au suivi Suwayomi ; un chapitre suivi arrive normalisé dans Kavita ; authentification et clés d'API ; sans interface, configurable par fichier ; bascule avec retour arrière | `v0.2.0` |
| M1b | Pont complet | Contrôle parental par étagère, « À classer », copie conservée et « Mettre à l'abri », Suwayomi piloté avec sonde de santé, sauvegarde intégrée (second registre d'images reporté en M4) | `v0.3.0` |
| M2 | Sources de livres légales | OPDS générique, Gutenberg (libre de droits aux États-Unis) via catalogues et miroirs, Wikisource, Standard Ebooks (libre de droits aux États-Unis), dossier d'import, fournisseur de métadonnées OpenLibrary | `v0.3.0` |
| M3 | Interface d'atelier, puis 1.0 | Assistant de premier lancement, recherche unifiée, étagères, activité, mode famille (précédé de la porte P2, repli « M3-lite »), `SECURITY.md` complet, parcours d'auteur de plugin | `v0.3.0` |
| M4 | Multi-destinations et synchronisation | Dossier natif, Komga, autres destinations, synchronisation de progression, webhooks, autres fournisseurs de métadonnées ; second registre d'images, miroir du dépôt et vérificateur de mises à jour (ENF-GOV-004) ; écrans reportés de M3 (suppression à trois niveaux, « Même œuvre ? » ; les indicateurs de la page Santé passent en « Plus tard »), thèmes B, C et D | `v0.4.0` (candidates `v0.4.0-rc.1` et `-rc.2`) |
| M5 | Lecteur intégré | Lecteur d'images et d'EPUB pour le contenu non exporté et « Lire un extrait » (secondaire à Kavita), OPDS-PSE, OPDS 2.0 et kosync propres, jetons d'appareil enregistrés, OIDC, page légère `/lite` pour liseuses, PWA et copies hors ligne, KEPUB | `v0.6.0` (candidates `v0.5.0-rc.1` et `-rc.2`) |
| M6 | Écosystème | SDK publié sur PyPI (`shelfhold-sdk`, MIT), plugins tiers isolés, index signé, trackers ; relecture juridique de l'exception de plugin avant publication | `v0.6.0` |

Hors planning (« plus tard ») : indicateurs de valeur de la page Santé, migration d’une liaison d’une racine à l’autre (une copie, pas un renommage), moteur YAML, PDF, annotations, Calibre, envoi vers liseuses, autres serveurs de lecture, import V2.

## Critère de sortie commun

À chaque jalon : revue de chevauchement avec Kavita, Komga et Suwayomi (ce qu'ils livrent sort du périmètre), publication de la vélocité, relecture du registre de pré-mortem (`docs/governance/pre-mortem.md`), relecture de `docs/legal/cra.md`.

## Bilan de la V1 (M3 clos)

- **V1 close.** Les 104 exigences de M3 sont couvertes (`tools/traceability.py --milestone M3`) ; M2 et M3 bloquent la CI comme M0, M1a et M1b.
- **Coupes.** Aucun des six éléments coupables de M3 n'a été coupé (ADR-0035, amendement M3). Reportés en M4 : ENF-GOV-004 (second registre, accord écrit du porteur du 2026-11-14, `v0.3.0` signée sur GHCR seul), le client WebSocket de l'événement d'arrivée de Kavita (EF-EXP-034 : polling seul), l'écran de suppression à trois niveaux et l'écran « Même œuvre ? » (à confirmer par le porteur), les indicateurs de valeur de la page Santé, le sélecteur de thèmes. Détail dans `docs/decisions/M3.md`.
- **Coupables de M4 (D-P2).** Au-delà de 353 h d'effort (150 % de la boîte de 235 h), seuls ces trois éléments glissent à M5, sans débat : les thèmes B, C et D avec le sélecteur (~10 h), le plugin ComicVine (~3 h) et le transport WebSocket des événements de Kavita (~4 h, EF-EXP-034). Les thèmes A ne sont jamais coupés ; aucun coupable ne touche à la sécurité, au contrôle parental ni à l'intégrité.
- **Coupables de M5.** Les trois éléments reportés de M4 (thèmes B, C et D avec le sélecteur, plugin ComicVine, transport WebSocket des événements de Kavita, EF-EXP-034) sont les coupables de M5 ; aucun nouveau coupable n'est ajouté. Aucun ne touche à la sécurité, au contrôle parental ni à l'intégrité.
- **Avant l'annonce.** Test d'utilisabilité (D3) et vérifications sur appareils par le porteur, avis du juriste (D4, porte P3) : aucune promotion publique avant.

## Bilan de M4 (clôture, `docs/decisions/M4.md`)

- **Livré.** 47 exigences couvertes (`tools/traceability.py --milestone M4`, bloquant dans la CI depuis la clôture) : dossier natif, Komga, CWA et Kavita, plusieurs destinations par étagère, synchronisation de la progression (Kavita, kosync, Suwayomi), webhooks signés, import `.tachibk`, métadonnées enrichies, thèmes B, C et D. ≈ 80 h d'horloge sur une boîte de 235 h.
- **Coupes.** Aucune : les trois coupables de M4 (thèmes B, C et D, plugin ComicVine, transport du hub de Kavita) sont livrés.
- **Reporté en M5** (écrit dans `docs/decisions/M4.md`, section de L43) : l'écran « Même œuvre ? » (EF-BIB-029), l'audit Komga et le relais de scan appelés par la passe (une liaison familiale vers Komga reste refusée), la garde « chapitre lu » de la montée de version, `plan_migration` des normaliseurs. Les indicateurs de valeur de la page Santé n'ont eu aucune carte en M4 : « Plus tard » (décision du porteur).
- **Encore ouvert à la clôture.** L47 (alias d'export, #348), la lecture réelle dans Kover (D-P5, `[[partial]]` d'EF-EXP-026 inscrit ; repli : conformité OPDS-PSE et KOReader en CI), le second registre et le miroir en direct (ENF-GOV-004, D-P1 : `v0.4.0` signée sur GHCR seul sans jeton), le contradicteur de jalon.

## Bilan de M5 (clôture, `docs/decisions/M5.md`)

- **Livré.** 25 exigences couvertes (`tools/traceability.py --milestone M5`, **bloquant** dans la CI depuis la clôture), 30 cartes, 31 PR de lot : route `/content` et neutraliseur v2, manifeste de publication et positions, lecteur d'images et d'EPUB (foliate-js derrière `ReaderEngine`), « Continuer la lecture », PWA et copies hors ligne, `/lite` sans JavaScript, OPDS-PSE et 2.0, KEPUB, sélections enregistrées, registre d'appareils et rotation, OIDC, passage d'EPUB par kosync. ≈ 49 h d'horloge sur une boîte de 210 h.
- **Coupes.** Aucune : les trois coupables de M5 (OPDS 2.0, KEPUB, sélections enregistrées) sont livrés.
- **Reporté en M6** (écrit dans `docs/decisions/M5.md`, « Reporté en M6 ») : relais de scan et audit de Komga (~4 h), annulation d'une marque « lu » posée par une traversée d'appareil, étagère de l'enfant remplie à l'arrivée d'un livre demandé, « lu ailleurs » en une seule requête et étiquette de « Reprendre » par type de destination, rotation du secret et écran des webhooks, « Lire hors ligne » pour un profil non administrateur, écran « Même œuvre ? » (EF-BIB-029). La synchronisation Kobo (EF-INT-012, Q21) reste **conditionnelle** et non planifiée : à relire dans les notes de version de Kavita à l'entrée de M6.
- **Encore ouvert à la clôture.** Les essais sur appareil réel (KOReader, `/lite` depuis une Kobo, EPUB sur téléphone ; D-P3) et l'« ok » du porteur avant `v0.5.0` ; le contradicteur de jalon ; le second registre et le miroir (ENF-GOV-004, `[[deferred]]`, `v0.5.0` sur GHCR seul sans jeton) ; la revue de chevauchement, faite sans réseau (lecture des notes de version de Kavita, Komga et Suwayomi à compléter).

## Bilan de M6 (clôture, `docs/decisions/M6.md`)

- **Livré.** 16 exigences couvertes (`tools/traceability.py --milestone M6`, **bloquant** dans la CI depuis la clôture), 29 PR de lot et 46 PR fusionnées de #402 à #447 (chiffres de `docs/governance/velocite.md`) : plugins tiers isolés et index signé, SDK 2.0, trackers, synchronisation Kobo minimale, dossier Kobo, caches et quotas, écrans (modules, trackers, webhooks, « Même œuvre ? »), copies hors ligne pour tout profil, annulation d'une marque de lecture, Komga (relais de scan, audit quotidien, preuve fraîche), une seule requête « lu ailleurs ». Les éléments reportés de M5 sont livrés (relais de scan et audit de Komga, annulation d'une marque « lu », étagère de l'enfant remplie à l'arrivée, rotation et écran des webhooks, « Lire hors ligne » pour tout profil, écran « Même œuvre ? »).
- **Coupes.** L17b et L14 (conditionnels). EF-INT-012 (synchronisation Kobo) est déclarée `[[partial]]` : surface minimale livrée (L17a), volet L17b (état de lecture GET/PUT, KEPUB et couvertures en cache, proxy du store) coupé pour M6, conditionnel.
- **Contradicteur de jalon : fait le 2026-11-24** (`docs/decisions/M6.md`, « Clôture : contradicteur de jalon »). Deux défauts élevés (révocation qui ne désactivait pas, secrets hérités d'un autre signataire), cinq moyens (copies hors ligne d'une Édition, autorisation de tracker, signaux et lectures entre plugins, clé en double) et un bogue de l'écran des modules, tous corrigés avant la 0.6.0 (#441 à #446) ; deux contre-relectures (lots A et B) ; cinq remarques basses reportées en 1.3.1.
- **Reporté en M7** : aucun élément nouveau ; les points ouverts de M5 restent ouverts (essais sur appareil réel, second registre et miroir).
- **Encore ouvert à la clôture.** La revue de chevauchement est faite en ligne (`docs/governance/chevauchement-M6.md` : aucune fonction de M6 livrée ailleurs, critère de D-P5 non atteint, Kavita 0.9.2 non publiée). Restent les essais sur appareil réel (D-P3, D-P8 (b) : EF-LEC-009, EF-LEC-010, ENF-COMP-002 en `[[partial]]`) ; le second registre et le miroir (ENF-GOV-004, `[[deferred]]`, `v0.6.0` sur GHCR seul) ; la première publication de `shelfhold-sdk` 2.0.0 sur PyPI (porteur, ENF-SEC-007) ; la relecture juridique de l'exception de plugin avant publication.
