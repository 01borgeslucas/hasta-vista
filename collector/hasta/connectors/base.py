from __future__ import annotations

import logging
from typing import Iterator

from ..http import Http
from ..models import Lote

log = logging.getLogger("hasta.conector")


class Conector:
    """Um conector recebe a ficha da fonte (linha do registro) e devolve lotes."""

    nome = "base"
    requer_ip_br = False

    def __init__(self, http: Http, fonte: dict, perfil: dict | None = None, **opcoes):
        self.http = http
        self.fonte = fonte
        self.dominio = fonte["dominio"]
        self.perfil = perfil or {}
        self.opcoes = opcoes
        self.avisos: list[str] = []
        self.prazo: float | None = None  # relógio (time.monotonic) em que a coleta desta fonte deve parar

    def tempo_esgotado(self) -> bool:
        import time
        return self.prazo is not None and time.monotonic() > self.prazo

    def coletar(self) -> Iterator[Lote]:  # pragma: no cover - interface
        raise NotImplementedError

    def avisar(self, msg: str):
        log.info("[%s] %s", self.dominio, msg)
        self.avisos.append(msg)
