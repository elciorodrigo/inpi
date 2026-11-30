from __future__ import annotations

import logging
import random
import time
from urllib.parse import urlencode

import requests

from inpi_marcas.models import ProcessDetail, SearchCapture
from inpi_marcas.parse import parse_detail, parse_search

log = logging.getLogger("inpi")

BASE = "https://busca.inpi.gov.br/pePI"
FORM_URL = f"{BASE}/jsp/marcas/Pesquisa_classe_basica.jsp"
LOGIN_URL = f"{BASE}/servlet/LoginController?action=login"
SEARCH_URL = f"{BASE}/servlet/MarcasServletController"

MIN_PAUSE = 1.5
DEFAULT_PAUSE = 2.5
DEFAULT_MAX_PAGES = 3
DEFAULT_PER_PAGE = 100
DEFAULT_MAX_REQUESTS = 40


class InpiError(RuntimeError):
    pass


class InpiBlocked(InpiError):
    """O pePI recusou ou pediu para esperar. Não insistir."""


class InpiBudget(InpiError):
    """A consulta chegou no teto de pedidos definido para proteger o IP."""


def clamp_pause(pause: float) -> float:
    if pause < MIN_PAUSE:
        return MIN_PAUSE
    return pause


def looks_blocked(status: int, html: str) -> bool:
    if status in (403, 429, 503):
        return True
    sample = (html or "")[:4000].lower()
    markers = (
        "acesso negado",
        "access denied",
        "muitas requisi",
        "too many requests",
        "temporarily blocked",
        "bloqueado",
        "tente novamente mais tarde",
    )
    return any(marker in sample for marker in markers)


def form_body(marca: str, exact: bool, nice_class: str | None, per_page: int) -> str:
    fields = {
        "buscaExata": "sim" if exact else "nao",
        "txt": "Pesquisa Exata" if exact else "Pesquisa Radical",
        "marca": marca,
        "classeInter": nice_class or "",
        "registerPerPage": str(per_page),
        "botao": " pesquisar » ",
        "Action": "searchMarca",
        "tipoPesquisa": "BY_MARCA_CLASSIF_BASICA",
    }
    return urlencode(fields, encoding="iso-8859-1", errors="replace")


class InpiClient:
    def __init__(
        self,
        pause: float = DEFAULT_PAUSE,
        max_pages: int = DEFAULT_MAX_PAGES,
        timeout: float = 60,
        per_page: int = DEFAULT_PER_PAGE,
        max_requests: int = DEFAULT_MAX_REQUESTS,
    ):
        if pause < MIN_PAUSE:
            log.warning(
                "Pausa de %ss é curta demais para o pePI. Usando o mínimo de %ss.",
                pause,
                MIN_PAUSE,
            )
        self.pause = clamp_pause(pause)
        self.max_pages = max_pages
        self.timeout = timeout
        self.per_page = per_page
        self.max_requests = max_requests
        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": (
                    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
                ),
                "Accept-Language": "pt-BR,pt;q=0.9",
            }
        )
        self._calls = 0
        self._open = False
        log.info(
            "Ritmo: %.1fs entre pedidos, até %s páginas por busca e %s pedidos nesta consulta.",
            self.pause,
            self.max_pages,
            self.max_requests,
        )

    def open_anonymous(self) -> None:
        log.info("Abrindo sessão anônima no pePI")
        self._get(FORM_URL)
        self._get(LOGIN_URL)
        html = self._get(FORM_URL)
        if "searchMarca" not in html:
            raise InpiError("A pesquisa anônima não abriu o formulário de marcas.")
        self._open = True

    def search(self, term: str, exact: bool, nice_class: str | None) -> SearchCapture:
        if not self._open:
            self.open_anonymous()
        kind = "exata" if exact else "radical"
        log.info("Busca %s de %r na classe %s", kind, term, nice_class or "todas")
        html = self._search_first(term, exact, nice_class)
        if self._is_login(html):
            log.info("Sessão expirou; abrindo de novo")
            self._open = False
            self.open_anonymous()
            html = self._search_first(term, exact, nice_class)
        first = parse_search(html)
        hits = list(first.hits)
        pages = max(first.pages, 1)
        last = min(pages, self.max_pages)
        fetched = 1 if first.total else 0
        truncated = pages > self.max_pages
        for page in range(2, last + 1):
            log.info("  página %s de %s", page, pages)
            try:
                html = self._get(SEARCH_URL, params={"Action": "nextPageMarca", "page": str(page)})
            except InpiBudget:
                log.warning("Limite de pedidos atingido na página %s. A busca segue incompleta.", page)
                truncated = True
                break
            except InpiBlocked:
                raise
            except InpiError as exc:
                log.warning("Página %s não veio (%s). A busca segue incompleta.", page, exc)
                truncated = True
                break
            parsed = parse_search(html)
            hits.extend(parsed.hits)
            fetched = page
        if truncated:
            log.info("  busca incompleta: %s de %s páginas", fetched, pages)
        log.info("  %s processos na base, %s lidos", first.total, len(hits))
        return SearchCapture(
            term=term,
            exact=exact,
            nice_class=nice_class,
            total=first.total,
            pages=pages,
            fetched_pages=fetched,
            truncated=truncated,
            when=first.when,
            hits=self._dedupe(hits),
        )

    def detail(self, cod_pedido: str) -> ProcessDetail | None:
        try:
            html = self._get(SEARCH_URL, params={"Action": "detail", "CodPedido": cod_pedido})
        except InpiBudget:
            log.warning("Limite de pedidos atingido antes da ficha %s.", cod_pedido)
            return None
        if self._is_login(html):
            self._open = False
            self.open_anonymous()
            html = self._get(SEARCH_URL, params={"Action": "detail", "CodPedido": cod_pedido})
        if "Nº do Processo" not in html and "N&#186; do Processo" not in html:
            log.warning("Ficha %s sem dados de processo", cod_pedido)
            return None
        try:
            return parse_detail(html)
        except Exception as exc:
            log.warning("Ficha %s não pôde ser lida: %s", cod_pedido, exc)
            return None

    def _search_first(self, term: str, exact: bool, nice_class: str | None) -> str:
        body = form_body(term, exact, nice_class, self.per_page)
        return self._post(
            SEARCH_URL,
            data=body.encode("ascii"),
            headers={
                "Content-Type": "application/x-www-form-urlencoded",
                "Referer": FORM_URL,
            },
        )

    def _get(self, url: str, params: dict | None = None) -> str:
        return self._request("GET", url, params=params)

    def _post(self, url: str, data: bytes, headers: dict) -> str:
        return self._request("POST", url, data=data, headers=headers)

    def _request(self, method: str, url: str, **kwargs) -> str:
        if self._calls:
            self._wait(self.pause)
        last_error: Exception | None = None
        for attempt in (1, 2):
            if self._calls >= self.max_requests:
                raise InpiBudget(
                    f"Parado em {self.max_requests} pedidos para não sobrecarregar o pePI."
                )
            self._calls += 1
            try:
                response = self.session.request(method, url, timeout=self.timeout, **kwargs)
                response.encoding = "iso-8859-1"
                if looks_blocked(response.status_code, response.text):
                    raise InpiBlocked(
                        "O pePI recusou o acesso (limite ou bloqueio). "
                        "Espere alguns minutos antes de consultar de novo."
                    )
                response.raise_for_status()
                return response.text
            except InpiBlocked:
                raise
            except requests.RequestException as exc:
                last_error = exc
                if attempt == 2:
                    break
                log.warning("Pedido falhou (%s). Nova tentativa em 15s.", exc)
                self._wait(15)
        raise InpiError(f"Falha ao falar com o INPI: {last_error}") from last_error

    def _wait(self, seconds: float) -> None:
        delay = seconds + random.uniform(0, min(0.8, seconds * 0.25))
        log.info("Aguardando %.1fs antes do próximo pedido.", delay)
        time.sleep(delay)

    @staticmethod
    def _is_login(html: str) -> bool:
        return 'name="T_Login"' in html or "Pesquisa anonimamente" in html

    @staticmethod
    def _dedupe(hits):
        seen: set[str] = set()
        ordered = []
        for hit in hits:
            if hit.number in seen:
                continue
            seen.add(hit.number)
            ordered.append(hit)
        return ordered
