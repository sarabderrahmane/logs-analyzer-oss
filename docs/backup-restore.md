# Sauvegarde & restauration

Procédure officielle (audit P1, phase 4.5) pour sauvegarder et restaurer
l'intégralité du `data_dir` : metadata SQLite, sessions DuckDB et
parquets froids.

## Ce qui est sauvegardé

| Donnée | Fichiers | Stratégie |
|---|---|---|
| Metadata (sessions, users, projets, alertes, audit log…) | `metadata.sqlite` | API `sqlite3.backup()` — snapshot transactionnel, sûr même pendant des écritures (WAL) |
| Hits par session | `sessions/*.duckdb` (+ `.wal`) | Copie fichier **validée** : la copie est ouverte en read-only et interrogée ; retry ×3 puis warning si écriture concurrente |
| Stockage froid (lifecycle) | `cold/{session}/{yyyy-mm}.parquet` | Copie simple (fichiers immuables) |

Ne sont **pas** sauvegardés (réingérables / recalculables) : les caches
d'IP ranges, les staging d'upload, les exports générés.

Un `manifest.json` (horodatage, tailles, SHA-256 par fichier) est écrit à
la racine du backup et **vérifié intégralement avant toute restauration**.

## Créer un backup

```bash
# Local
python -m logs_analyzer.services.backup create /backups/2026-07-12

# Docker compose prod
docker compose -f docker-compose.prod.yml exec backend \
  python -m logs_analyzer.services.backup create /app/data/../backups/2026-07-12
```

- La destination doit être vide (ou inexistante).
- Code retour `1` si des warnings ont été émis (copie DuckDB invalide à
  cause d'une ingestion en cours) : **relancer hors fenêtre d'ingestion**.
- Recommandé : cron quotidien hors heures d'ingestion + copie hors hôte
  (rclone/S3) du répertoire produit.

## Restaurer

```bash
# 1. Arrêter l'API et les workers (obligatoire : DuckDB single-writer)
docker compose -f docker-compose.prod.yml stop backend worker

# 2. Restaurer (refuse d'écraser un data_dir non vide sans --force)
python -m logs_analyzer.services.backup restore /backups/2026-07-12 --force

# 3. Redémarrer — les migrations pendantes s'appliquent au boot
docker compose -f docker-compose.prod.yml start backend worker
```

La restauration échoue **avant toute écriture** si un fichier du backup
manque ou si un checksum ne correspond pas au manifest.

## Objectifs & limites

- **RPO** : l'âge du dernier backup complet (quotidien ⇒ ≤ 24 h). Les
  hits ingérés après le backup sont perdus mais réingérables depuis les
  fichiers de logs source.
- **RTO** : temps de copie du backup (quelques minutes pour des dizaines
  de Go) + redémarrage de la stack. Pas de rejeu applicatif nécessaire.
- Une session en cours d'ingestion au moment du backup produit un
  warning et est exclue du backup (relancer, ou réingérer après restore).
- Cohérence croisée : la metadata est snapshotée en premier ; une session
  DuckDB plus récente que sa ligne metadata est bénigne (les compteurs
  sont recalculés depuis DuckDB à la prochaine ingestion — audit P0.3).
