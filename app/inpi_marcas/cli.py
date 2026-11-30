from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from inpi_marcas.client import DEFAULT_MAX_PAGES, DEFAULT_MAX_REQUESTS, DEFAULT_PAUSE, InpiBlocked, InpiClient, InpiError
from inpi_marcas.consult import consultation_to_dict, run_consultation
from inpi_marcas.models import ClassRequest
from inpi_marcas.pdf_report import write_pdf

ROOT = Path(__file__).resolve().parents[2]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Consulta a base pública de marcas do INPI e gera o parecer em PDF.",
        epilog=(
            "Exemplo: python app/consultar.py --destinatario 'Prezada, Sra. Greice' "
            "--marca Mila --classe '25:Roupas, calçados e chapelaria.' "
            "--classe '35:Serviços de comércio, marketing e publicidade.'"
        ),
    )
    parser.add_argument("--destinatario", required=True, help="Saudação, como no modelo do parecer.")
    parser.add_argument("--marca", action="append", required=True, help="Nome pesquisado. Pode repetir.")
    parser.add_argument(
        "--classe",
        action="append",
        required=True,
        help="Classe de Nice, no formato 25 ou 25:descrição da atividade. Pode repetir.",
    )
    parser.add_argument(
        "--radical",
        action="append",
        default=[],
        help="Radical extra, além dos núcleos do nome. Ex.: ANA para a marca ANJO.",
    )
    parser.add_argument("--saida", help="Caminho do PDF. O JSON sai ao lado, com o mesmo nome.")
    parser.add_argument("--consultor", default="Gustavo Silva")
    parser.add_argument("--cargo", default="Consultor Comercial")
    parser.add_argument("--cidade", default="Ribeirão Preto")
    parser.add_argument(
        "--pausa",
        type=float,
        default=DEFAULT_PAUSE,
        help=f"Segundos entre pedidos ao INPI. O mínimo é 1,5. Padrão: {DEFAULT_PAUSE}.",
    )
    parser.add_argument(
        "--max-paginas",
        type=int,
        default=DEFAULT_MAX_PAGES,
        help=f"Páginas por busca. Padrão: {DEFAULT_MAX_PAGES}, para não varrer a base inteira.",
    )
    parser.add_argument(
        "--max-pedidos",
        type=int,
        default=DEFAULT_MAX_REQUESTS,
        help=f"Teto de pedidos HTTP nesta consulta. Padrão: {DEFAULT_MAX_REQUESTS}.",
    )
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    classes = [_parse_class(item) for item in args.classe]
    brands = [item.strip() for item in args.marca if item.strip()]
    if not brands:
        parser.error("Informe ao menos uma marca.")
    output = Path(args.saida) if args.saida else _default_output(brands[0])
    output.parent.mkdir(parents=True, exist_ok=True)
    client = InpiClient(pause=args.pausa, max_pages=args.max_paginas, max_requests=args.max_pedidos)
    try:
        consultation = run_consultation(
            client=client,
            brands=brands,
            classes=classes,
            extra_stems=args.radical,
            recipient=args.destinatario,
            city=args.cidade,
            consultant=args.consultor,
            role=args.cargo,
            today=datetime.now(ZoneInfo("America/Sao_Paulo")),
        )
    except InpiBlocked as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except InpiError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    write_pdf(consultation, str(output))
    json_path = output.with_suffix(".json")
    json_path.write_text(
        json.dumps(consultation_to_dict(consultation), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    for report in consultation.brands:
        for opinion in report.classes:
            print(f"{opinion.brand} / classe {opinion.nice_class}: {opinion.viability}")
    print(f"PDF: {output}")
    print(f"JSON: {json_path}")
    return 0


def _parse_class(raw: str) -> ClassRequest:
    number, _, activity = raw.partition(":")
    number = number.strip()
    if not number.isdigit() or not 1 <= int(number) <= 45:
        raise SystemExit(f"Classe inválida: {raw}")
    return ClassRequest(number=str(int(number)), activity=activity.strip())


def _default_output(brand: str) -> Path:
    slug = "-".join(brand.lower().split()) or "marca"
    return ROOT / "saida" / f"{slug}-busca-marcas.pdf"


if __name__ == "__main__":
    raise SystemExit(main())
