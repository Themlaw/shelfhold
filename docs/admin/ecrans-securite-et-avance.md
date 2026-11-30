# Écrans Sécurité et Avancé

Deux écrans de **Réglages** sont réservés à l'administrateur. Un membre y lit un refus qui le
renvoie aux réglages ; un enfant, une phrase qui l'invite à demander à un parent. Le serveur refuse
de toute façon chaque requête à un autre rôle et à une clé d'API.

## Sécurité (`/reglages/securite`)

- **Sauvegarde** : réglage vu par le serveur (dossier, phrase de passe), dernière sauvegarde
  réussie, prochaine prévue, sauvegardes gardées, avertissements en phrases, « Sauvegarder
  maintenant », et « Vérifier » sur chaque sauvegarde du dossier. Sans réglage, l'écran donne les
  lignes du fichier compose à ajouter. Détails et règles : [sauvegarde.md](sauvegarde.md).
- **Trousseau** : l'état (`secrets status`) en phrases, et l'export protégé par une phrase de passe.
  Détails : [secrets.md](secrets.md).
- **Pays de référence** : la liste des pays par leur nom ; l'écran dit si le pays est à confirmer.
  Détails : [domaine-public.md](domaine-public.md).

## Avancé (`/reglages/avance`)

- Liens vers **Modules** ([index.md](index.md)), **Webhooks** ([webhooks.md](webhooks.md)),
  **Clés d'API**, le **diagnostic** de la page Santé et les **Sources**.
- **Mise à jour** : « Chercher une mise à jour » fait `shelfhold update check`
  (`POST /api/v1/update/check`), seulement quand on le demande. Sans `SHELFHOLD_UPDATE_CHECK_URL`,
  aucune connexion ne part et l'écran dit comment l'activer (voir
  [../configuration.md](../configuration.md)). Rien n'est installé d'ici : la mise à jour reste
  `docker compose pull` puis `docker compose up -d`, après une sauvegarde.
- **File des tâches** : les tâches abandonnées, avec « Relancer » (`POST /api/v1/jobs/{id}/retry`,
  `jobs retry` ; une tâche qui applique une action réservée redemande le mot de passe), et les
  travaux périodiques (`GET /api/v1/schedule`) avec « Lancer maintenant » (`POST /api/v1/jobs/run`,
  `jobs run` : la tâche démarre au prochain passage du serveur, dans la minute). Sans tâche
  abandonnée, l'écran le dit et renvoie à la file en cours.
- **Réglages, un par un** : chaque clé de `config list` avec un libellé et une phrase d'aide,
  groupées (l'instance, les sources, les contrôles avant envoi, la correspondance des chemins), avec
  le contrôle qui convient (choix, nombre, liste, interrupteur). Une valeur impossible est refusée
  avant l'envoi ; le serveur a le dernier mot. Un réglage fixé par l'environnement ou par la version
  est grisé, avec son origine ; un secret n'est jamais affiché. Les réglages d'expert restent repliés.

Ce qui n'a pas d'écran, volontairement, est listé dans
[ligne-de-commande-seulement.md](ligne-de-commande-seulement.md).
