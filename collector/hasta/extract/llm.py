"""Extração com IA (opcional) para a cauda longa de sites sem conector próprio.

Liga quando existe ANTHROPIC_API_KEY. Só é chamada quando a leitura por regras não achou
o essencial (preço + cidade/UF). O resultado fica em cache pelo hash do texto, então a mesma
página não é paga duas vezes. Modelo padrão: um modelo pequeno e barato (HV_MODELO).
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
from pathlib import Path

import requests

log = logging.getLogger("hasta.llm")
CACHE = Path(os.environ.get("HV_CACHE", Path(__file__).resolve().parents[2] / ".cache")) / "llm"
MODELO = os.environ.get("HV_MODELO", "claude-haiku-5-5")
LIMITE_CHAMADAS = int(os.environ.get("HV_LIMITE_IA", "400"))  # por execução, para controlar custo
_chamadas = 0

PROMPT = """Você lê a página de um lote de leilão de imóvel no Brasil e devolve SÓ um JSON, sem texto fora dele.
Use null quando a página não informar. Não invente. Datas no formato "AAAA-MM-DDTHH:MM" (horário de Brasília).
Campos:
{"titulo": str, "tipo": "Apartamento|Casa|Terreno|Comercial|Galpão|Garagem/Box|Prédio|Rural|Gleba|Outros",
 "uf": "SP", "cidade": str, "bairro": str, "endereco": str, "cep": str,
 "area_privativa_m2": num, "area_total_m2": num, "area_terreno_m2": num, "quartos": int, "vagas": int,
 "avaliacao": num, "pracas": [{"numero": 1, "data": str, "valor": num}],
 "modalidade": "Judicial|Extrajudicial|Venda direta|Venda online|Licitação aberta|Particular",
 "comitente": str, "processo": str, "matricula": str, "ocupacao": "Desocupado|Ocupado|Não informado",
 "aceita_fgts": bool, "aceita_financiamento": bool, "aceita_parcelamento": bool,
 "e_imovel": bool}
"e_imovel" é false se o lote não for imóvel (veículo, máquina, sucata etc.).

PÁGINA:
"""


def disponivel() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY")) and _chamadas < LIMITE_CHAMADAS


def extrair(texto: str, url: str = "") -> dict | None:
    global _chamadas
    texto = re.sub(r"\s+", " ", texto or "")[:12000]
    h = hashlib.sha1((MODELO + texto).encode()).hexdigest()
    arq = CACHE / f"{h}.json"
    if arq.exists():
        return json.loads(arq.read_text(encoding="utf-8"))
    if not disponivel():
        return None
    _chamadas += 1
    try:
        r = requests.post(
            "https://api.anthropic.com/v1/messages",
            headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01", "content-type": "application/json"},
            json={"model": MODELO, "max_tokens": 1200, "messages": [{"role": "user", "content": PROMPT + f"(URL: {url})\n" + texto}]},
            timeout=60,
        )
        r.raise_for_status()
        bruto = "".join(b.get("text", "") for b in r.json().get("content", []))
        m = re.search(r"\{.*\}", bruto, re.S)
        dados = json.loads(m.group()) if m else None
    except (requests.RequestException, json.JSONDecodeError, KeyError) as e:
        log.warning("IA falhou em %s: %s", url, e)
        return None
    CACHE.mkdir(parents=True, exist_ok=True)
    arq.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
    return dados
