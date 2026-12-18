"""Modelo único de lote usado por todos os conectores e pelo site."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime

# Vocabulário controlado (o site filtra por estes valores).
TIPOS = [
    "Apartamento", "Casa", "Terreno", "Comercial", "Galpão", "Garagem/Box", "Prédio",
    "Rural", "Gleba", "Área industrial", "Agência", "Área pública", "Outros",
]
MODALIDADES = [
    "Judicial", "Extrajudicial", "Venda direta", "Venda direta online", "Venda online",
    "Licitação aberta", "Leilão SFI", "Comprei PGFN", "Leilão público (governo)", "Particular",
]
OCUPACAO = ["Desocupado", "Ocupado", "Não informado"]


@dataclass
class Praca:
    numero: int                      # 1 = 1º leilão/praça, 2 = 2º…, 0 = praça única / prazo final
    data: datetime | None = None     # encerramento (fuso de Brasília)
    valor: float | None = None       # lance mínimo nesta praça

    def to_dict(self):
        return {"n": self.numero, "data": self.data.isoformat() if self.data else None, "valor": self.valor}


@dataclass
class Lote:
    fonte: str                       # domínio de origem (ex.: megaleiloes.com.br)
    url: str                         # página do lote na origem (onde se dá o lance)
    titulo: str = ""
    tipo: str = "Outros"
    uf: str | None = None
    cidade: str | None = None
    bairro: str | None = None
    endereco: str | None = None
    cep: str | None = None
    area_privativa: float | None = None
    area_total: float | None = None
    area_terreno: float | None = None
    quartos: int | None = None
    vagas: int | None = None
    pracas: list[Praca] = field(default_factory=list)
    avaliacao: float | None = None
    modalidade: str | None = None
    comitente: str | None = None     # quem vende: banco, vara, empresa
    banco: str | None = None         # banco normalizado (Caixa, Itaú…)
    leiloeiro: str | None = None
    processo: str | None = None      # nº CNJ nos judiciais
    matricula: str | None = None
    ocupacao: str = "Não informado"
    aceita_fgts: bool | None = None
    aceita_financiamento: bool | None = None
    aceita_parcelamento: bool | None = None
    divida_iptu: str | None = None   # regra de quem paga (Caixa: "arrematante", "caixa", "caixa_acima_10")
    divida_condominio: str | None = None
    fotos: list[str] = field(default_factory=list)
    edital_url: str | None = None
    matricula_url: str | None = None
    descricao: str | None = None
    lat: float | None = None
    lng: float | None = None
    geo_precisao: str | None = None  # "endereco" | "cidade"
    id_origem: str | None = None
    visto_em: datetime | None = None
    incluido_em: datetime | None = None
    extras: dict = field(default_factory=dict)

    # ---- derivados -------------------------------------------------------
    def proxima_praca(self, agora: datetime) -> Praca | None:
        futuras = [p for p in self.pracas if p.data and p.data >= agora]
        if futuras:
            return min(futuras, key=lambda p: p.data)
        sem_data = [p for p in self.pracas if not p.data]
        return sem_data[0] if sem_data else None

    def lance_minimo(self, agora: datetime) -> float | None:
        p = self.proxima_praca(agora)
        if p and p.valor:
            return p.valor
        valores = [p.valor for p in self.pracas if p.valor]
        return min(valores) if valores else None

    def to_dict(self):
        d = asdict(self)
        d["pracas"] = [p.to_dict() for p in self.pracas]
        for k in ("visto_em", "incluido_em"):
            d[k] = d[k].isoformat() if d[k] else None
        return d
