"""Logs Analyzer — service standalone d'analyse de logs SEO.

Inspiration : Botify, OnCrawl, JetOctopus. Pattern : un fichier de logs
uploadé crée une "session" indépendante avec son propre stockage DuckDB.
Une session peut être créée et explorée sans dépendre d'un audit externe.
"""

__version__ = "0.5.0"
