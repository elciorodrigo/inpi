from __future__ import annotations

import re
import unicodedata

STOPWORDS = {
    "DE",
    "DA",
    "DO",
    "DAS",
    "DOS",
    "E",
    "COM",
    "PARA",
    "EM",
    "NA",
    "NO",
    "NAS",
    "NOS",
    "THE",
    "AND",
    "OF",
    "LTDA",
    "ME",
    "EPP",
    "SA",
    "S.A",
}


def strip_accents(value: str) -> str:
    normalized = unicodedata.normalize("NFD", value)
    return "".join(char for char in normalized if unicodedata.category(char) != "Mn")


def normalize_mark(value: str) -> str:
    text = strip_accents(value or "").upper()
    text = text.replace("&", " E ")
    text = re.sub(r"[^A-Z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def collapse_repeats(value: str) -> str:
    collapsed: list[str] = []
    for char in value:
        if not collapsed or collapsed[-1] != char:
            collapsed.append(char)
    return "".join(collapsed)


def levenshtein(left: str, right: str) -> int:
    if left == right:
        return 0
    if not left:
        return len(right)
    if not right:
        return len(left)
    previous = list(range(len(right) + 1))
    for i, left_char in enumerate(left, start=1):
        current = [i]
        for j, right_char in enumerate(right, start=1):
            insert_cost = current[j - 1] + 1
            delete_cost = previous[j] + 1
            replace_cost = previous[j - 1] + (left_char != right_char)
            current.append(min(insert_cost, delete_cost, replace_cost))
        previous = current
    return previous[-1]


def tokens(value: str) -> list[str]:
    return [
        token
        for token in normalize_mark(value).split()
        if token not in STOPWORDS and len(token) >= 3
    ]


def nuclei(brand: str) -> list[str]:
    """Tokens curtos do nome, os que distinguem a marca do ramo.

    Em "Promov Empilhadeiras" o núcleo é PROMOV. Em "Capitão Dalí", DALI.
    A palavra longa de atividade não entra na busca radical, para a pesquisa
    não virar uma lista de todo o segmento.
    """
    brand_tokens = tokens(brand)
    if not brand_tokens:
        whole = normalize_mark(brand)
        return [whole] if whole else []
    shortest = min(len(token) for token in brand_tokens)
    return [token for token in brand_tokens if len(token) <= shortest + 1]


def is_identical(brand: str, found: str) -> bool:
    left = normalize_mark(brand)
    right = normalize_mark(found)
    return bool(left) and left == right


def is_close_token(nucleus: str, token: str) -> bool:
    left = collapse_repeats(nucleus)
    right = collapse_repeats(token)
    if not left or not right:
        return False
    if abs(len(left) - len(right)) > 1:
        return False
    if levenshtein(left, right) > 1:
        return False
    # A troca no meio da palavra ("MIRA" e "MILA") não é variante.
    # Vale a letra a mais no fim, ou a diferença na última letra.
    shorter = min(len(left), len(right))
    return _common_prefix(left, right) >= shorter - 1


def _common_prefix(left: str, right: str) -> int:
    count = 0
    for left_char, right_char in zip(left, right):
        if left_char != right_char:
            break
        count += 1
    return count


def is_similar(brand: str, found: str, extra_stems: list[str] | None = None) -> bool:
    if is_identical(brand, found):
        return False
    stems = list(nuclei(brand))
    for stem in extra_stems or []:
        normalized = normalize_mark(stem)
        if normalized and normalized not in stems:
            stems.append(normalized)
    found_tokens = tokens(found) or normalize_mark(found).split()
    return any(
        is_close_token(stem, token)
        for stem in stems
        if stem
        for token in found_tokens
    )
