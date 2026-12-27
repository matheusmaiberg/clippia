"""Busca externa de B-roll por provedor (clip.cafe primeiro).

Fronteira: cada provedor devolve `Candidate`s (candidates.py); o comando e o
download consomem esse schema sem conhecer o site. TikTok/Shorts entram como
adaptadores novos realizando a mesma fronteira.
"""
from .cli import buscar, cmd_asset_search  # noqa: F401
from .candidates import Candidate  # noqa: F401
