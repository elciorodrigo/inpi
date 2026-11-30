from __future__ import annotations

import logging
from datetime import datetime

from inpi_marcas.analyze import belongs_to_class, build_opinion, classify_status, compose_narrative
from inpi_marcas.client import InpiClient
from inpi_marcas.models import (
    BrandReport,
    ClassOpinion,
    ClassRequest,
    Consultation,
    ProcessHit,
    RadicalNote,
)
from inpi_marcas.similarity import is_identical, normalize_mark, nuclei

log = logging.getLogger("inpi")


def run_consultation(
    client: InpiClient,
    brands: list[str],
    classes: list[ClassRequest],
    extra_stems: list[str],
    recipient: str,
    city: str,
    consultant: str,
    role: str,
    today: datetime | None = None,
) -> Consultation:
    client.open_anonymous()
    requested = {item.number for item in classes}
    stems_extra = [normalize_mark(stem) for stem in extra_stems if normalize_mark(stem)]
    reports: list[BrandReport] = []
    for brand in brands:
        brand_nuclei = nuclei(brand)
        log.info("Marca %s — núcleos %s", brand, ", ".join(brand_nuclei) or "(nenhum)")
        broad = client.search(brand, exact=True, nice_class=None)
        other = _other_classes(brand, broad.hits, requested)
        opinions: list[ClassOpinion] = []
        for item in classes:
            exact = client.search(brand, exact=True, nice_class=item.number)
            notes: list[RadicalNote] = []
            radical_hits: list[ProcessHit] = []
            for term in _unique(brand_nuclei + stems_extra):
                captured = client.search(term, exact=False, nice_class=item.number)
                radical_hits.extend(captured.hits)
                notes.append(
                    RadicalNote(
                        term=term,
                        total=captured.total,
                        pages=captured.pages,
                        fetched_pages=captured.fetched_pages,
                        truncated=captured.truncated,
                    )
                )
            exact_hits = [hit for hit in exact.hits if belongs_to_class(hit, item.number)]
            radical_hits = [hit for hit in radical_hits if belongs_to_class(hit, item.number)]
            opinions.append(
                build_opinion(
                    brand=brand,
                    nice_class=item.number,
                    activity=item.activity,
                    exact_hits=exact_hits,
                    exact_total=len(exact_hits),
                    radical_hits=radical_hits,
                    radicals=notes,
                    extra_stems=stems_extra,
                )
            )
        _fill_specifications(client, opinions)
        reports.append(
            BrandReport(
                brand=brand,
                nuclei=brand_nuclei,
                classes=opinions,
                other_class_hits=other,
            )
        )
    moment = today or datetime.now()
    return Consultation(
        recipient=recipient,
        city=city,
        consultant=consultant,
        role=role,
        brands=reports,
        generated_on=moment.date().isoformat(),
    )


def consultation_to_dict(consultation: Consultation) -> dict:
    return {
        "destinatario": consultation.recipient,
        "cidade": consultation.city,
        "consultor": consultation.consultant,
        "cargo": consultation.role,
        "data": consultation.generated_on,
        "marcas": [
            {
                "marca": report.brand,
                "nucleos": report.nuclei,
                "outras_classes": [_hit_dict(hit) for hit in report.other_class_hits],
                "classes": [_opinion_dict(opinion) for opinion in report.classes],
            }
            for report in consultation.brands
        ],
    }


def _fill_specifications(client: InpiClient, opinions: list[ClassOpinion]) -> None:
    codes: list[str] = []
    hits_by_code: dict[str, list[ProcessHit]] = {}
    for opinion in opinions:
        for hit in opinion.cited:
            hits_by_code.setdefault(hit.cod_pedido, []).append(hit)
            if hit.cod_pedido not in codes:
                codes.append(hit.cod_pedido)
    log.info("Lendo %s fichas para citar a especificação", len(codes))
    for code in codes:
        detail = client.detail(code)
        if detail is None or not detail.specification:
            continue
        for hit in hits_by_code.get(code, []):
            hit.specification = detail.specification
    for opinion in opinions:
        opinion.narrative = compose_narrative(opinion)


def _other_classes(brand: str, hits: list[ProcessHit], requested: set[str]) -> list[ProcessHit]:
    found: list[ProcessHit] = []
    seen: set[str] = set()
    for hit in hits:
        if hit.number in seen or not is_identical(brand, hit.name):
            continue
        hit.status_kind = classify_status(hit.status)
        if hit.status_kind != "ativo":
            continue
        if hit.nice_class and hit.nice_class in requested:
            continue
        seen.add(hit.number)
        found.append(hit)
    return found[:8]


def _unique(items: list[str]) -> list[str]:
    ordered: list[str] = []
    for item in items:
        if item and item not in ordered:
            ordered.append(item)
    return ordered


def _hit_dict(hit: ProcessHit) -> dict:
    return {
        "processo": hit.number,
        "prioridade": hit.priority_date,
        "apresentacao": hit.presentation,
        "marca": hit.name,
        "situacao": hit.status,
        "situacao_grupo": hit.status_kind,
        "titular": hit.owner,
        "classe": hit.class_label,
        "classe_nice": hit.nice_class,
        "cod_pedido": hit.cod_pedido,
        "especificacao": hit.specification,
    }


def _opinion_dict(opinion: ClassOpinion) -> dict:
    return {
        "classe": opinion.nice_class,
        "atividade": opinion.activity,
        "viabilidade": opinion.viability,
        "ressalva": opinion.caveat,
        "total_exata": opinion.exact_total,
        "radicais": [
            {
                "termo": note.term,
                "total": note.total,
                "paginas": note.pages,
                "paginas_lidas": note.fetched_pages,
                "incompleta": note.truncated,
            }
            for note in opinion.radicals
        ],
        "identicas": [_hit_dict(hit) for hit in opinion.identical],
        "semelhantes": [_hit_dict(hit) for hit in opinion.similar],
        "parecer": opinion.narrative,
    }
