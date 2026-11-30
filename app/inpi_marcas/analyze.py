from __future__ import annotations

import re

from inpi_marcas.models import ClassOpinion, ProcessHit, RadicalNote
from inpi_marcas.similarity import is_identical, is_similar, strip_accents

INACTIVE = "inativo"
ACTIVE = "ativo"
PENDING = "pendente"

_INACTIVE_STEMS = (
    "extint",
    "arquivad",
    "indefer",
    "nulid",
    "nulo",
    "cancel",
    "caduc",
    "renuncia",
)


def classify_status(status: str) -> str:
    folded = strip_accents(status or "").lower()
    if any(stem in folded for stem in _INACTIVE_STEMS):
        return INACTIVE
    if "vigor" in folded:
        return ACTIVE
    return PENDING


def belongs_to_class(hit: ProcessHit, nice_class: str) -> bool:
    """A lista do pePI às vezes traz processo de outra classe. Vale a classe Nice do rótulo."""
    numbers = re.findall(r"NCL\(\d+\)\s*(\d+)", hit.class_label or "", flags=re.I)
    if not numbers:
        return False
    wanted = str(int(nice_class))
    return wanted in {str(int(number)) for number in numbers}


def split_hits(
    brand: str,
    hits: list[ProcessHit],
    extra_stems: list[str] | None = None,
) -> tuple[list[ProcessHit], list[ProcessHit]]:
    identical: list[ProcessHit] = []
    similar: list[ProcessHit] = []
    seen: set[str] = set()
    for hit in hits:
        if hit.number in seen:
            continue
        seen.add(hit.number)
        hit.status_kind = classify_status(hit.status)
        if is_identical(brand, hit.name):
            identical.append(hit)
        elif is_similar(brand, hit.name, extra_stems):
            similar.append(hit)
    return identical, similar


def viability(identical: list[ProcessHit], similar: list[ProcessHit]) -> str:
    identical_live = [hit for hit in identical if hit.status_kind != INACTIVE]
    similar_live = [hit for hit in similar if hit.status_kind != INACTIVE]
    if identical_live:
        return "Baixo"
    if len(similar_live) >= 3:
        return "Baixo"
    if similar_live:
        return "Médio"
    return "Alto"


def judge(
    brand: str,
    hits: list[ProcessHit],
    extra_stems: list[str] | None = None,
    truncated: bool = False,
) -> tuple[str, list[ProcessHit], list[ProcessHit], str]:
    identical, similar = split_hits(brand, hits, extra_stems)
    level = viability(identical, similar)
    caveat = ""
    if truncated and level == "Alto":
        level = "Médio"
        caveat = (
            "A busca radical passou do limite de páginas e não foi lida até o fim. "
            "A viabilidade alta foi rebaixada para média até a revisão humana."
        )
    return level, identical, similar, caveat


def rank_key(hit: ProcessHit, relation: str) -> tuple:
    kind_order = {ACTIVE: 0, PENDING: 1, INACTIVE: 2}
    return (kind_order.get(hit.status_kind, 1), 0 if relation == "idêntica" else 1, hit.number)


def citations(
    identical: list[ProcessHit],
    similar: list[ProcessHit],
    limit: int = 6,
) -> list[tuple[str, ProcessHit]]:
    tagged = [("idêntica", hit) for hit in identical] + [("semelhante", hit) for hit in similar]
    tagged.sort(key=lambda item: rank_key(item[1], item[0]))
    return tagged[:limit]


def compose_narrative(opinion: ClassOpinion) -> str:
    live_identical = [hit for hit in opinion.identical if hit.status_kind != INACTIVE]
    live_similar = [hit for hit in opinion.similar if hit.status_kind != INACTIVE]
    inactive = [hit for hit in opinion.identical + opinion.similar if hit.status_kind == INACTIVE]
    title = f"{opinion.brand} ({opinion.nice_class})"
    paragraphs: list[str] = []
    if opinion.viability == "Alto":
        paragraphs.append(
            f"{title}: Não foram encontradas marcas idênticas à que você deseja, "
            "nem anterioridades relevantes, o que torna a viabilidade de um eventual "
            "pedido de registro elevada."
        )
    elif live_identical:
        paragraphs.append(
            f"{title}: Foi localizada marca com o mesmo elemento nominativo em situação "
            f"ativa ou pendente: {_describe(live_identical[0])}. "
            "O termo, isoladamente, encontra obstáculo na classe e a viabilidade fica baixa."
        )
        extras = live_identical[1:4] + live_similar[:3]
        if extras:
            paragraphs.append("Também foram considerados: " + "; ".join(_describe(hit) for hit in extras) + ".")
    elif live_similar:
        paragraphs.append(
            f"{title}: Não foram encontradas marcas idênticas em vigor; entretanto, "
            f"identificamos anterioridade próxima: {_describe(live_similar[0])}."
        )
        extras = live_similar[1:4]
        if extras:
            paragraphs.append(
                "Há outros sinais próximos na mesma classe: "
                + "; ".join(_describe(hit) for hit in extras)
                + "."
            )
        paragraphs.append(
            "A semelhança, sozinha, não encerra o exame do INPI, que também considera "
            "o conjunto fonético, semântico e gráfico. O cenário recomenda cuidado e "
            "admite questionamento de terceiros."
        )
    elif opinion.caveat:
        paragraphs.append(
            f"{title}: Nas páginas lidas não havia anterioridade idêntica ou semelhante em vigor, "
            "mas a busca radical não chegou ao fim. A viabilidade fica média até a revisão."
        )
    else:
        paragraphs.append(
            f"{title}: A régua automática não fechou viabilidade alta. "
            "Vale revisar os processos do anexo antes de orientar o cliente."
        )
    if inactive and opinion.viability == "Alto":
        names = ", ".join(hit.name for hit in inactive[:5])
        paragraphs.append(
            "Apareceram registros já extintos, arquivados ou indeferidos com nome igual "
            f"ou próximo ({names}). Eles não foram tratados como obstáculo atual."
        )
    if opinion.caveat:
        paragraphs.append(opinion.caveat)
    radical_bits = [
        f"{note.term}: {note.total} processos"
        + (" (leitura incompleta)" if note.truncated else "")
        for note in opinion.radicals
    ]
    if radical_bits:
        paragraphs.append(
            f"A busca exata devolveu {opinion.exact_total} processos. "
            "A busca radical devolveu "
            + "; ".join(radical_bits)
            + f". Depois do filtro ficaram {len(opinion.identical)} com o mesmo nome e "
            f"{len(opinion.similar)} semelhantes."
        )
    return "\n\n".join(paragraphs)


def _describe(hit: ProcessHit) -> str:
    parts = [
        f"{hit.name} (processo {hit.number}, {hit.status or 'situação não informada'}, "
        f"titular {hit.owner or 'não informado'})"
    ]
    if hit.specification:
        spec = hit.specification
        if len(spec) > 420:
            spec = spec[:417].rstrip() + "..."
        parts.append(f'para assinalar "{spec}"')
    return ", ".join(parts)


def build_opinion(
    brand: str,
    nice_class: str,
    activity: str,
    exact_hits: list[ProcessHit],
    exact_total: int,
    radical_hits: list[ProcessHit],
    radicals: list[RadicalNote],
    extra_stems: list[str] | None = None,
) -> ClassOpinion:
    truncated = any(note.truncated for note in radicals)
    level, identical, similar, caveat = judge(
        brand,
        list(exact_hits) + list(radical_hits),
        extra_stems,
        truncated,
    )
    opinion = ClassOpinion(
        brand=brand,
        nice_class=nice_class,
        activity=activity,
        viability=level,
        caveat=caveat,
        exact_total=exact_total,
        radicals=radicals,
        identical=identical,
        similar=similar,
    )
    opinion.cited = [hit for _, hit in citations(identical, similar)]
    opinion.narrative = compose_narrative(opinion)
    return opinion
