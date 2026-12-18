"""Localização aproximada pelo município (centroide do IBGE).

Base: kelvins/municipios-brasileiros (MIT). Para endereço exato, o pipeline pode
chamar um geocodificador (Nominatim/OSM) com cache — ver geocodificar_endereco().
"""
from __future__ import annotations

import csv
import hashlib
import json
import time
from functools import lru_cache
from pathlib import Path

from .util import chave

DADOS = Path(__file__).parent / "data"
_COD_UF = {}

_APELIDOS = {
    # nome usado nos sites -> nome oficial do IBGE (formas canônicas)
    "embu": "embu das artes", "moji mirim": "mogi mirim", "parati": "paraty",
    "santana do livramento": "santana do livramento", "sao luiz do paraitinga": "sao luiz do paraitinga",
    "brasilia": "brasilia", "guapiranga": "lins", "araguaia": "sao felix do araguaia",
    "trajano de morais": "trajano de moraes", "itapecerica": "itapecerica",
}


@lru_cache(maxsize=1)
def _municipios() -> dict:
    ufs = {}
    with open(DADOS / "estados.csv", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            ufs[r["codigo_uf"]] = r["uf"]
    idx = {}
    with open(DADOS / "municipios.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            uf = ufs.get(r["codigo_uf"])
            idx[(uf, chave(r["nome"]))] = {
                "ibge": r["codigo_ibge"], "nome": r["nome"], "uf": uf,
                "lat": float(r["latitude"]), "lng": float(r["longitude"]),
                "capital": r["capital"] == "1",
            }
    return idx


def municipio(uf: str | None, cidade: str | None) -> dict | None:
    if not cidade:
        return None
    k = chave(cidade)
    k = _APELIDOS.get(k, k)
    idx = _municipios()
    if uf and (uf, k) in idx:
        return idx[(uf, k)]
    if not uf:  # cidade sem UF: aceita só se o nome for único no país
        achados = [v for (u, n), v in idx.items() if n == k]
        return achados[0] if len(achados) == 1 else None
    return None


def nome_oficial(uf: str | None, cidade: str | None) -> str | None:
    m = municipio(uf, cidade)
    return m["nome"] if m else cidade


def ponto_aproximado(uf: str | None, cidade: str | None, semente: str) -> tuple[float, float] | None:
    """Centroide do município com um deslocamento pequeno e estável (até ~1,5 km)
    para que vários lotes da mesma cidade não fiquem empilhados no mapa."""
    m = municipio(uf, cidade)
    if not m:
        return None
    h = hashlib.md5(semente.encode()).digest()
    dx = (h[0] / 255 - 0.5) * 0.028
    dy = (h[1] / 255 - 0.5) * 0.028
    return round(m["lat"] + dy, 5), round(m["lng"] + dx, 5)


# ------------------------------------------------------------- geocodificação opcional
_CACHE = DADOS.parent.parent / ".cache" / "geocode.json"


def geocodificar_endereco(endereco: str, cidade: str, uf: str, http_get=None) -> tuple[float, float] | None:
    """Consulta o Nominatim (OpenStreetMap) respeitando 1 req/s e guardando cache em disco.
    Desligado por padrão no pipeline (opção --geocodificar), pois a política do Nominatim
    pede volume baixo; para volume alto use um servidor próprio ou um serviço pago."""
    if not endereco:
        return None
    _CACHE.parent.mkdir(exist_ok=True)
    cache = json.loads(_CACHE.read_text()) if _CACHE.exists() else {}
    k = f"{endereco}|{cidade}|{uf}"
    if k in cache:
        return tuple(cache[k]) if cache[k] else None
    if http_get is None:
        import requests
        http_get = requests.get
    time.sleep(1.1)
    r = http_get(
        "https://nominatim.openstreetmap.org/search",
        params={"q": f"{endereco}, {cidade}, {uf}, Brasil", "format": "json", "limit": 1, "countrycodes": "br"},
        headers={"User-Agent": "HastaVista/1.0 (agregador de leiloes; contato no README)"},
        timeout=20,
    )
    res = r.json() if r.status_code == 200 else []
    val = (float(res[0]["lat"]), float(res[0]["lon"])) if res else None
    cache[k] = val
    _CACHE.write_text(json.dumps(cache))
    return val
