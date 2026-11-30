from __future__ import annotations

import re

from bs4 import BeautifulSoup

from inpi_marcas.models import ParsedPage, ProcessDetail, ProcessHit


def clean(value: str) -> str:
    text = (value or "").replace("\xa0", " ")
    return re.sub(r"\s+", " ", text).strip()


def nice_number(label: str) -> str | None:
    match = re.search(r"NCL\(\d+\)\s*(\d+)", label or "", flags=re.I)
    if not match:
        return None
    return str(int(match.group(1)))


def _soup(html: str) -> BeautifulSoup:
    return BeautifulSoup(html, "lxml")


def parse_search(html: str) -> ParsedPage:
    document = _soup(html)
    text = clean(document.get_text(" ", strip=True))
    total_match = re.search(r"Foram encontrados\s+(\d+)\s+processos", text, flags=re.I)
    page_match = re.search(r"Mostrando p[áa]gina\s+(\d+)\s+de\s+(\d+)", text, flags=re.I)
    when_match = re.search(r"RESULTADO DA PESQUISA \(([^)]+)\)", text)
    hits: list[ProcessHit] = []
    seen: set[str] = set()
    for link in document.select("a[href*='CodPedido=']"):
        href = link.get("href") or ""
        code_match = re.search(r"CodPedido=(\d+)", href)
        row = link.find_parent("tr")
        if not code_match or row is None:
            continue
        code = code_match.group(1)
        if code in seen:
            continue
        cells = row.find_all("td", recursive=False)
        if len(cells) < 6:
            continue
        if len(cells) >= 8:
            number = clean(cells[0].get_text(" ", strip=True)) or clean(link.get_text())
            priority = clean(cells[1].get_text(" ", strip=True))
            presentation = _presentation(cells[2])
            name = clean(cells[3].get_text(" ", strip=True))
            status = clean(cells[5].get_text(" ", strip=True))
            owner = clean(cells[6].get_text(" ", strip=True))
            class_label = clean(cells[7].get_text(" ", strip=True))
        else:
            number = clean(link.get_text())
            priority = clean(cells[1].get_text(" ", strip=True))
            presentation = ""
            name = clean(cells[2].get_text(" ", strip=True))
            status = clean(cells[3].get_text(" ", strip=True))
            owner = clean(cells[4].get_text(" ", strip=True))
            class_label = clean(cells[5].get_text(" ", strip=True))
        if not number:
            continue
        seen.add(code)
        hits.append(
            ProcessHit(
                number=number,
                priority_date=priority,
                presentation=presentation,
                name=name,
                status=status,
                owner=owner,
                class_label=class_label,
                nice_class=nice_number(class_label),
                cod_pedido=code,
            )
        )
    total = int(total_match.group(1)) if total_match else len(hits)
    page = int(page_match.group(1)) if page_match else 1
    pages = int(page_match.group(2)) if page_match else 1
    when = clean(when_match.group(1)) if when_match else ""
    return ParsedPage(when=when, total=total, page=page, pages=pages, hits=hits)


def parse_detail(html: str) -> ProcessDetail:
    document = _soup(html)
    specifications: list[str] = []
    for block in document.select("div[id^=especificacao]"):
        candidates = [clean(font.get_text(" ", strip=True)) for font in block.find_all("font")]
        candidates = [item for item in candidates if len(item) > 30]
        if candidates:
            specifications.append(max(candidates, key=len))
    nice_classes: list[str] = []
    for table in document.find_all("table"):
        header = clean(table.get_text(" ", strip=True))
        if "Especificação Sub-Classe" in header:
            for row in table.find_all("tr"):
                cells = [clean(cell.get_text(" ", strip=True)) for cell in row.find_all("td")]
                cells = [cell for cell in cells if cell]
                if len(cells) >= 3 and cells[-1] not in specifications:
                    specifications.append(cells[-1])
        if "Classe de Nice" in header or "Especificação Sub-Classe" in header:
            for match in re.findall(r"NCL\(\d+\)\s*\d+", header, flags=re.I):
                label = re.sub(r"\s+", " ", match).upper()
                if label not in nice_classes:
                    nice_classes.append(label)
    owners: list[str] = []
    for cell in document.find_all("td"):
        label = clean(cell.get_text(" ", strip=True))
        if re.fullmatch(r"Titular\(\d+\):?", label):
            sibling = cell.find_next_sibling("td")
            if sibling:
                owner = clean(sibling.get_text(" ", strip=True))
                if owner and owner not in owners:
                    owners.append(owner)
    updated = ""
    updated_match = re.search(
        r"Dados atualizados\s+at[eé]\s+([0-9/]+)",
        document.get_text(" ", strip=True),
        flags=re.I,
    )
    if updated_match:
        updated = updated_match.group(1)
    return ProcessDetail(
        number=_field(document, "Nº do Processo:"),
        name=_field(document, "Marca:"),
        status=_field(document, "Situação:"),
        presentation=_field(document, "Apresentação:"),
        nature=_field(document, "Natureza:"),
        nice_classes=nice_classes,
        specifications=_unique(specifications),
        owners=owners,
        updated_until=updated,
    )


def _field(document: BeautifulSoup, label: str) -> str:
    for node in document.find_all(string=re.compile(rf"^{re.escape(label)}")):
        cell = node.find_parent("td")
        if cell is None:
            continue
        sibling = cell.find_next_sibling("td")
        if sibling is not None:
            return clean(sibling.get_text(" ", strip=True))
    return ""


def _presentation(cell) -> str:
    image = cell.find("img")
    if image is None or not image.get("alt"):
        return ""
    label = clean(image["alt"])
    if label.lower().startswith("marca "):
        label = label[6:]
    return label.strip()


def _unique(items: list[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for item in items:
        if item and item not in seen:
            seen.add(item)
            ordered.append(item)
    return ordered
