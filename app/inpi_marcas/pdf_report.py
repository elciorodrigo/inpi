from __future__ import annotations

from reportlab.lib import colors
from reportlab.lib.enums import TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    Flowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from inpi_marcas.models import BrandReport, ClassOpinion, Consultation

MESES = (
    "janeiro",
    "fevereiro",
    "março",
    "abril",
    "maio",
    "junho",
    "julho",
    "agosto",
    "setembro",
    "outubro",
    "novembro",
    "dezembro",
)

DISCLAIMER = (
    "Não podemos prever eventuais oposições apresentadas por terceiros e/ou indeferimentos. "
    "Ressalta-se que a decisão final sobre o registro de uma marca é do Examinador do "
    "Escritório de Marcas (INPI). Os resultados acima expressam nossa opinião sobre a "
    "viabilidade do registro e o Examinador pode não concordar com nosso entendimento "
    "devido à subjetividade da matéria e sua discricionariedade no julgamento."
)

CLOSING = (
    "Entendemos que o nome da marca é um elemento crucial para o seu negócio, e estamos "
    "à disposição para ajudar a encontrar a melhor solução. O objetivo é uma marca forte, "
    "segura e alinhada com a visão do negócio."
)


class ViabilityGauge(Flowable):
    def __init__(self, level: str):
        super().__init__()
        self.level = level
        self.width = 150
        self.height = 28

    def draw(self) -> None:
        canvas = self.canv
        palette = [
            colors.HexColor("#c0392b"),
            colors.HexColor("#f4d03f"),
            colors.HexColor("#1e8449"),
        ]
        labels = ["Baixo", "Médio", "Alto"]
        segment = 46
        top = 14
        for index, color in enumerate(palette):
            canvas.setFillColor(color)
            canvas.roundRect(index * (segment + 3), top, segment, 8, 2, fill=1, stroke=0)
        chosen = {"Baixo": 0, "Médio": 1, "Alto": 2}[self.level]
        center = chosen * (segment + 3) + segment / 2
        canvas.setFillColor(colors.HexColor("#1a1a1a"))
        path = canvas.beginPath()
        path.moveTo(center, top + 9)
        path.lineTo(center - 4, top + 15)
        path.lineTo(center + 4, top + 15)
        path.close()
        canvas.drawPath(path, fill=1, stroke=0)
        canvas.setFont("Helvetica", 7)
        canvas.drawCentredString(center, 2, labels[chosen])


def write_pdf(consultation: Consultation, path: str) -> None:
    document = SimpleDocTemplate(
        path,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title="Busca de Marcas",
        author=consultation.consultant,
    )
    styles = _styles()
    story: list = [
        Paragraph("Busca de Marcas", styles["title"]),
        Spacer(1, 4 * mm),
        Paragraph(_xml(consultation.recipient), styles["body"]),
        Spacer(1, 3 * mm),
        Paragraph(_intro(), styles["body"]),
        Spacer(1, 2 * mm),
    ]
    for activity in _activities(consultation):
        story.append(Paragraph("• " + _xml(activity), styles["body"]))
    story.append(Spacer(1, 5 * mm))
    story.append(Paragraph("RESUMO DA PESQUISA", styles["heading"]))
    story.append(Spacer(1, 2 * mm))
    story.append(_summary_table(consultation, styles))
    story.append(Spacer(1, 6 * mm))
    story.append(Paragraph("RESULTADO DAS PESQUISAS", styles["heading"]))
    for report in consultation.brands:
        for opinion in report.classes:
            story.append(Spacer(1, 3 * mm))
            for paragraph in opinion.narrative.split("\n\n"):
                story.append(Paragraph(_xml(paragraph), styles["body"]))
                story.append(Spacer(1, 2 * mm))
        other = _other_classes_text(report)
        if other:
            story.append(Paragraph(_xml(other), styles["body"]))
            story.append(Spacer(1, 2 * mm))
    story.append(Spacer(1, 2 * mm))
    story.append(Paragraph(_xml(CLOSING), styles["body"]))
    story.append(Spacer(1, 2 * mm))
    story.append(Paragraph(_xml(DISCLAIMER), styles["body"]))
    story.append(Spacer(1, 6 * mm))
    story.append(Paragraph(_xml(_date_line(consultation)), styles["body"]))
    story.append(Spacer(1, 6 * mm))
    story.append(Paragraph("Cordialmente,", styles["body"]))
    story.append(Spacer(1, 2 * mm))
    story.append(Paragraph(_xml(consultation.consultant), styles["signature"]))
    story.append(Paragraph(_xml(consultation.role), styles["small"]))
    story.append(Spacer(1, 4 * mm))
    story.append(
        Paragraph(
            "Indicador gerado pela régua automática descrita no plano da ferramenta. "
            "Conferir o anexo e o indicador antes de enviar ao cliente.",
            styles["note"],
        )
    )
    story.append(Spacer(1, 8 * mm))
    story.append(Paragraph("Anexo — processos considerados", styles["heading"]))
    story.append(Spacer(1, 2 * mm))
    story.append(
        Paragraph(
            "A tabela lista as marcas idênticas e as semelhantes que entraram na régua, "
            "até seis por classe, com prioridade para as que estão em vigor ou pendentes.",
            styles["small"],
        )
    )
    for report in consultation.brands:
        for opinion in report.classes:
            story.append(Spacer(1, 4 * mm))
            story.append(_annex_table(opinion, styles))
    document.build(story)


def _summary_table(consultation: Consultation, styles) -> Table:
    header = [
        Paragraph("Marca", styles["th"]),
        Paragraph("Classe", styles["th"]),
        Paragraph("Indicador de viabilidade", styles["th"]),
    ]
    rows = [header]
    for report in consultation.brands:
        for opinion in report.classes:
            rows.append(
                [
                    Paragraph(_xml(opinion.brand), styles["td"]),
                    Paragraph(opinion.nice_class, styles["td"]),
                    ViabilityGauge(opinion.viability),
                ]
            )
    table = Table(rows, colWidths=[55 * mm, 22 * mm, 90 * mm])
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1a365d")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("BACKGROUND", (0, 1), (-1, -1), colors.HexColor("#f7f4ef")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#d9d3c7")),
            ]
        )
    )
    return table


def _annex_table(opinion: ClassOpinion, styles) -> Table:
    identical = {hit.number for hit in opinion.identical}
    header = [
        Paragraph(f"{_xml(opinion.brand)} — classe {opinion.nice_class} — {opinion.viability}", styles["annex_title"])
    ]
    title = Table([header], colWidths=[174 * mm])
    title.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#1a365d")),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    rows = [
        [
            Paragraph(label, styles["th_dark"])
            for label in ("Relação", "Processo", "Marca", "Situação", "Titular")
        ]
    ]
    shown = opinion.cited or (opinion.identical + opinion.similar)[:6]
    if not shown:
        rows.append([Paragraph("Nenhuma anterioridade entrou na régua.", styles["td"]), "", "", "", ""])
    for hit in shown:
        rows.append(
            [
                Paragraph("Idêntica" if hit.number in identical else "Semelhante", styles["td"]),
                Paragraph(hit.number, styles["td"]),
                Paragraph(_xml(hit.name), styles["td"]),
                Paragraph(_xml(hit.status), styles["td"]),
                Paragraph(_xml(hit.owner), styles["td"]),
            ]
        )
    body = Table(rows, colWidths=[24 * mm, 28 * mm, 32 * mm, 48 * mm, 42 * mm])
    body.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#b5d6ad")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#c5c5c5")),
                ("LEFTPADDING", (0, 0), (-1, -1), 3),
                ("RIGHTPADDING", (0, 0), (-1, -1), 3),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ("BACKGROUND", (0, 1), (-1, -1), colors.white),
            ]
        )
    )
    omitted = len(opinion.identical) + len(opinion.similar) - len(shown)
    note = ""
    if omitted > 0:
        note_text = (
            f"A régua considerou {len(opinion.identical)} idênticas e {len(opinion.similar)} semelhantes. "
            f"A tabela mostra {len(shown)}; {omitted} ficaram de fora da lista, mas entraram na contagem."
        )
        note = Paragraph(_xml(note_text), styles["small"])
    wrapper_row = [[title], [Spacer(1, 1 * mm)], [body]]
    if note:
        wrapper_row.append([Spacer(1, 1 * mm)])
        wrapper_row.append([note])
    wrapper = Table(wrapper_row, colWidths=[174 * mm])
    wrapper.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
    return wrapper


def _other_classes_text(report: BrandReport) -> str:
    if not report.other_class_hits:
        return ""
    bits = [
        f"{hit.name}, processo {hit.number}, classe {hit.class_label}, {hit.status}, titular {hit.owner}"
        for hit in report.other_class_hits
    ]
    return (
        f"Fora das classes pesquisadas, a busca exata de {report.brand} encontrou "
        "sinais iguais em vigor. Eles não mudam o indicador da classe pedida, mas podem "
        "motivar questionamento: " + "; ".join(bits) + "."
    )


def _activities(consultation: Consultation) -> list[str]:
    seen: set[str] = set()
    lines: list[str] = []
    for report in consultation.brands:
        for opinion in report.classes:
            if opinion.nice_class in seen:
                continue
            seen.add(opinion.nice_class)
            if opinion.activity:
                lines.append(f"Classe {opinion.nice_class}: {opinion.activity}")
            else:
                lines.append(f"Classe {opinion.nice_class}.")
    return lines


def _intro() -> str:
    return _xml(
        "Com base nas informações fornecidas, realizamos uma análise no banco de dados do INPI, "
        "considerando os aspectos ortográficos e a proximidade do nome, nas seguintes classes:"
    )


def _date_line(consultation: Consultation) -> str:
    year, month, day = consultation.generated_on.split("-")
    month_name = MESES[int(month) - 1]
    return f"{consultation.city}, {int(day)} de {month_name} de {year}"


def _xml(value: str) -> str:
    text = value or ""
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return text.encode("latin-1", "replace").decode("latin-1")


def _styles() -> dict:
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "Titulo",
            parent=base["Title"],
            fontName="Times-Bold",
            fontSize=16,
            textColor=colors.HexColor("#1a365d"),
            alignment=TA_LEFT,
            spaceAfter=0,
        ),
        "heading": ParagraphStyle(
            "Secao",
            parent=base["Heading2"],
            fontName="Times-Bold",
            fontSize=12,
            textColor=colors.HexColor("#1a365d"),
            spaceBefore=0,
            spaceAfter=2,
        ),
        "body": ParagraphStyle(
            "Corpo",
            parent=base["Normal"],
            fontName="Times-Roman",
            fontSize=11,
            leading=15,
            alignment=TA_JUSTIFY,
            textColor=colors.HexColor("#1c1c1c"),
        ),
        "signature": ParagraphStyle(
            "Assinatura",
            parent=base["Normal"],
            fontName="Times-Bold",
            fontSize=11,
            leading=14,
        ),
        "small": ParagraphStyle(
            "Miudo",
            parent=base["Normal"],
            fontName="Times-Roman",
            fontSize=9,
            leading=12,
            textColor=colors.HexColor("#333333"),
        ),
        "note": ParagraphStyle(
            "Nota",
            parent=base["Normal"],
            fontName="Times-Italic",
            fontSize=8,
            leading=11,
            textColor=colors.HexColor("#666666"),
        ),
        "th": ParagraphStyle(
            "Cabecalho",
            parent=base["Normal"],
            fontName="Times-Bold",
            fontSize=9,
            leading=11,
            textColor=colors.white,
        ),
        "th_dark": ParagraphStyle(
            "CabecalhoEscuro",
            parent=base["Normal"],
            fontName="Times-Bold",
            fontSize=8,
            leading=10,
            textColor=colors.HexColor("#1a1a1a"),
        ),
        "td": ParagraphStyle(
            "Celula",
            parent=base["Normal"],
            fontName="Times-Roman",
            fontSize=8,
            leading=10,
            textColor=colors.HexColor("#1c1c1c"),
        ),
        "annex_title": ParagraphStyle(
            "AnexoTitulo",
            parent=base["Normal"],
            fontName="Times-Bold",
            fontSize=9,
            leading=11,
            textColor=colors.white,
        ),
    }
