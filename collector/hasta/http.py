"""Cliente HTTP educado: respeita robots.txt, limita a velocidade por domínio, repete
em falhas temporárias, guarda cache em disco e (opcionalmente) renderiza JavaScript.

Variáveis de ambiente:
  HV_USER_AGENT   identificação do robô (padrão abaixo)
  HV_PROXY_BR     proxy com IP brasileiro para fontes que bloqueiam o exterior (ex.: Caixa)
  HV_IGNORAR_ROBOTS=1  só para testes locais; nunca em produção
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

import requests
from protego import Protego
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

log = logging.getLogger("hasta.http")
UA = os.environ.get(
    "HV_USER_AGENT",
    "Mozilla/5.0 (compatible; HastaVistaBot/1.0; agregador de leiloes de imoveis; +https://github.com/hasta-vista)",
)
# Navegadores abertos ao mesmo tempo (cada Chromium pesa ~300 MB; a máquina da coleta é pequena).
_NAVEGADORES = threading.BoundedSemaphore(int(os.environ.get("HV_NAVEGADORES", "3")))
ROBO = "HastaVistaBot"  # nome do robô no User-agent, usado para as regras do robots.txt
CACHE = Path(os.environ.get("HV_CACHE", Path(__file__).resolve().parents[1] / ".cache" / "http"))


class Bloqueado(Exception):
    """robots.txt proíbe ou o site recusou (403/429 persistente)."""


class Http:
    def __init__(self, intervalo: float = 1.5, timeout: int = 30, cache_horas: float = 20, proxy_br: bool = False):
        self.intervalo = intervalo
        self.timeout = timeout
        self.cache_horas = cache_horas
        self.s = requests.Session()
        retry = Retry(total=3, backoff_factor=1.5, status_forcelist=[500, 502, 503, 504], allowed_methods=["GET", "HEAD", "POST"])
        self.s.mount("https://", HTTPAdapter(max_retries=retry, pool_maxsize=16))
        self.s.mount("http://", HTTPAdapter(max_retries=retry, pool_maxsize=16))
        self.s.headers.update({"User-Agent": UA, "Accept-Language": "pt-BR,pt;q=0.9"})
        self.proxy_br = bool(proxy_br and os.environ.get("HV_PROXY_BR"))
        if self.proxy_br:
            self.s.proxies = {"http": os.environ["HV_PROXY_BR"], "https": os.environ["HV_PROXY_BR"]}
        self._ultimo: dict[str, float] = {}
        self._robots: dict[str, Protego | None] = {}
        self._atraso: dict[str, float] = {}  # Crawl-delay pedido pelo site
        self._trava = threading.Lock()
        self._navegador = None
        CACHE.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------ regras do site
    def permitido(self, url: str) -> bool:
        """Consulta o robots.txt do site. Usa o Protego, que entende curingas (* e $) do jeito do
        Google em qualquer versão do Python (o urllib.robotparser do 3.12 ignora os curingas)."""
        if os.environ.get("HV_IGNORAR_ROBOTS") == "1":
            return True
        p = urlparse(url)
        base = f"{p.scheme}://{p.netloc}"
        if base not in self._robots:
            rp = None
            try:
                r = self.s.get(base + "/robots.txt", timeout=15)
                if r.status_code < 400:
                    rp = Protego.parse(r.text)
                    atraso = rp.crawl_delay(ROBO)
                    if atraso:
                        self._atraso[p.netloc] = min(float(atraso), 30.0)
            except requests.RequestException:
                rp = None  # sem robots.txt acessível: tudo permitido
            self._robots[base] = rp
        rp = self._robots[base]
        return True if rp is None else rp.can_fetch(url, ROBO)

    def _esperar(self, host: str):
        with self._trava:
            falta = self._ultimo.get(host, 0) + max(self.intervalo, self._atraso.get(host, 0)) - time.monotonic()
            if falta > 0:
                time.sleep(falta)
            self._ultimo[host] = time.monotonic()

    # ------------------------------------------------------------------ cache
    def _arq_cache(self, url: str, extra: str = "") -> Path:
        h = hashlib.sha1((url + extra).encode()).hexdigest()
        return CACHE / h[:2] / f"{h}.json"

    def _do_cache(self, arq: Path):
        if self.cache_horas and arq.exists() and time.time() - arq.stat().st_mtime < self.cache_horas * 3600:
            return json.loads(arq.read_text(encoding="utf-8"))
        return None

    # ------------------------------------------------------------------ pedidos
    def get(self, url: str, params: dict | None = None, json_: bool = False, cache: bool = True, **kw):
        if url.startswith("http://"):
            # quase todos os sites atendem em https; tenta primeiro assim e só cai para http se falhar
            try:
                return self.get("https://" + url[7:], params, json_, cache, **kw)
            except (requests.exceptions.SSLError, requests.exceptions.ConnectionError):
                pass
        req = requests.Request("GET", url, params=params).prepare()
        alvo = req.url
        arq = self._arq_cache(alvo)
        if cache and (c := self._do_cache(arq)) is not None:
            return c["corpo"] if not json_ else json.loads(c["corpo"])
        if not self.permitido(alvo):
            raise Bloqueado(f"robots.txt não permite {alvo}")
        self._esperar(urlparse(alvo).netloc)
        r = self.s.get(alvo, timeout=self.timeout, **kw)
        if r.status_code in (403, 429):
            raise Bloqueado(f"{r.status_code} em {alvo}")
        r.raise_for_status()
        if not r.encoding or r.encoding.lower() == "iso-8859-1":
            r.encoding = r.apparent_encoding or "utf-8"
        corpo = r.text
        if cache:
            arq.parent.mkdir(parents=True, exist_ok=True)
            arq.write_text(json.dumps({"url": alvo, "corpo": corpo, "final": r.url}), encoding="utf-8")
        return json.loads(corpo) if json_ else corpo

    def bytes(self, url: str) -> bytes:
        if not self.permitido(url):
            raise Bloqueado(f"robots.txt não permite {url}")
        self._esperar(urlparse(url).netloc)
        r = self.s.get(url, timeout=self.timeout)
        if r.status_code in (403, 429):
            raise Bloqueado(f"{r.status_code} em {url}")
        r.raise_for_status()
        return r.content

    def _abrir_navegador(self):
        if self._navegador is None:
            from playwright.sync_api import sync_playwright
            self._pw = sync_playwright().start()
            args = {"proxy": {"server": os.environ["HV_PROXY_BR"]}} if self.proxy_br else {}
            exe = os.environ.get("HV_CHROME")
            if exe:
                args["executable_path"] = exe
            self._navegador = self._pw.chromium.launch(**args)
        return self._navegador

    def renderizar(self, url: str, esperar_ms: int = 2500) -> str:
        """Abre a página num Chromium headless (Playwright) para sites feitos só em JavaScript."""
        return self.capturar(url, esperar_ms=esperar_ms)["html"]

    def capturar(self, url: str, esperar_ms: int = 3000, clicar: str | None = None, rolar: int = 0,
                 max_json: int = 60, clicar_vezes: int = 1) -> dict:
        """Abre a página no navegador e devolve o HTML final e as respostas JSON que a página
        recebeu (as APIs que sites em JavaScript usam por trás). `clicar` é uma expressão regular
        com o nome de um botão a clicar (ex.: "pesquisar|buscar"); `rolar` rola a página N vezes."""
        arq = self._arq_cache(url, f"#cap|{clicar}|{rolar}|{clicar_vezes}")
        if (c := self._do_cache(arq)) is not None:
            return {"url": url, "html": c["corpo"], "jsons": c.get("jsons", [])}
        if not self.permitido(url):
            raise Bloqueado(f"robots.txt não permite {url}")
        import re as _re
        with _NAVEGADORES:
            return self._capturar(url, arq, esperar_ms, clicar, rolar, max_json, _re, clicar_vezes)

    def _capturar(self, url, arq, esperar_ms, clicar, rolar, max_json, _re, clicar_vezes=1) -> dict:
        nav = self._abrir_navegador()
        self._esperar(urlparse(url).netloc)
        pg = nav.new_page(user_agent=UA, locale="pt-BR")
        respostas = []
        # Só pedidos já terminados: ler o corpo de uma conexão que fica aberta (long polling do
        # Firebase, chats, SSE) travaria a coleta para sempre.
        pg.on("requestfinished", lambda q: respostas.append(q) if q.resource_type in ("xhr", "fetch") else None)
        casa = urlparse(url).netloc

        def _rota(route):
            # O navegador também respeita o robots.txt do site: chamadas do próprio site a caminhos
            # proibidos (ex.: /ajax-lote*) são canceladas.
            alvo = route.request.url
            if urlparse(alvo).netloc == casa and not self.permitido(alvo):
                return route.abort()
            return route.continue_()

        pg.route("**/*", _rota)
        try:
            resp = pg.goto(url, wait_until="domcontentloaded", timeout=self.timeout * 1000)
            if resp is not None and resp.status in (401, 403, 429):
                raise Bloqueado(f"{resp.status} em {url}")
            pg.wait_for_timeout(esperar_ms)
            if clicar:
                for _ in range(max(1, clicar_vezes)):
                    try:
                        pg.keyboard.press("Escape")  # fecha avisos/modais que cobrem a página
                        alvo = pg.get_by_role("button", name=_re.compile(clicar, _re.I))
                        if not alvo.count():
                            alvo = pg.get_by_text(_re.compile(clicar, _re.I))
                        if not alvo.count():
                            break
                        alvo.first.click(force=True, timeout=5000)
                        pg.wait_for_timeout(min(esperar_ms, 3000))
                    except Exception:  # noqa: BLE001 - botão sumiu ou não clicável: segue com o que já carregou
                        break
            for _ in range(rolar):
                pg.mouse.wheel(0, 5000)
                pg.wait_for_timeout(900)
            html = pg.content()
            jsons = []
            for q in respostas:
                if len(jsons) >= max_json:
                    break
                try:
                    r = q.response()
                    if r is not None and "json" in (r.headers.get("content-type") or "") and r.status < 400:
                        jsons.append({"url": r.url, "dados": r.json()})
                except Exception:  # noqa: BLE001 - corpo indisponível ou não é JSON válido
                    continue
        finally:
            pg.close()
        arq.parent.mkdir(parents=True, exist_ok=True)
        arq.write_text(json.dumps({"url": url, "corpo": html, "jsons": jsons}), encoding="utf-8")
        return {"url": url, "html": html, "jsons": jsons}

    def fechar(self):
        if self._navegador:
            self._navegador.close()
            self._pw.stop()
            self._navegador = None
