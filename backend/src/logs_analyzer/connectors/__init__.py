"""T-B-57 — Connecteurs de log sources distantes.

Chaque connecteur implémente :func:`pull_new_objects` qui prend une
config en clair (déchiffrée par :mod:`services.source_registry`) et un
cursor opaque, et retourne ``(local_files, new_cursor)``.

Le cursor est opaque côté caller — c'est le connecteur qui décide de
son format. Pour S3 on stocke le dernier ``key`` LexOrdered ingéré ; pour
SFTP / HTTP ce serait un ``last_modified`` ; etc.
"""
