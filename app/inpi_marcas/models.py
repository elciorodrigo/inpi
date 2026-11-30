from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ProcessHit:
    number: str
    priority_date: str
    presentation: str
    name: str
    status: str
    owner: str
    class_label: str
    nice_class: str | None
    cod_pedido: str
    status_kind: str = ""
    specification: str = ""


@dataclass
class ParsedPage:
    when: str
    total: int
    page: int
    pages: int
    hits: list[ProcessHit]


@dataclass
class ProcessDetail:
    number: str
    name: str
    status: str
    presentation: str
    nature: str
    nice_classes: list[str]
    specifications: list[str]
    owners: list[str]
    updated_until: str

    @property
    def specification(self) -> str:
        return " ".join(part for part in self.specifications if part).strip()


@dataclass
class SearchCapture:
    term: str
    exact: bool
    nice_class: str | None
    total: int
    pages: int
    fetched_pages: int
    truncated: bool
    when: str
    hits: list[ProcessHit]


@dataclass
class ClassRequest:
    number: str
    activity: str


@dataclass
class RadicalNote:
    term: str
    total: int
    pages: int
    fetched_pages: int
    truncated: bool


@dataclass
class ClassOpinion:
    brand: str
    nice_class: str
    activity: str
    viability: str
    caveat: str
    exact_total: int
    radicals: list[RadicalNote]
    identical: list[ProcessHit]
    similar: list[ProcessHit]
    narrative: str = ""
    cited: list[ProcessHit] = field(default_factory=list)


@dataclass
class BrandReport:
    brand: str
    nuclei: list[str]
    classes: list[ClassOpinion]
    other_class_hits: list[ProcessHit]


@dataclass
class Consultation:
    recipient: str
    city: str
    consultant: str
    role: str
    brands: list[BrandReport]
    generated_on: str
