"""Portas de leitura do `context`: um contrato por fonte (arquivo + schema -> dataclass).

Nenhuma porta importa outra factory. Qualquer problema de formato vira `Leitura(ok=False)`
com aviso, nunca traceback para o usuário.
"""
