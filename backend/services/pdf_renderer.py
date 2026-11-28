"""ShootingScript → 촬영 대본 PDF (reportlab).

- 한글 폰트: backend/assets/fonts/NanumGothic (OFL) 번들 → Docker(Linux)에서도 깨지지 않음.
- 이미지: /media/... URL을 storage.frame_url_to_path로 안전하게 로컬 경로로 변환 (media 루트 밖 접근 차단).
"""

from __future__ import annotations

import io
import os
from pathlib import Path
from typing import Optional
from xml.sax.saxutils import escape

from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Image,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from backend.schemas.shooting_script import ShootingScript, ShootingScriptScene
from backend.services.storage import frame_url_to_path

FONT_DIR = Path(__file__).resolve().parents[1] / "assets" / "fonts"
FONT_REGULAR = "OnconcKR"
FONT_BOLD = "OnconcKR-Bold"

PRIMARY = colors.HexColor("#4f46e5")
INK = colors.HexColor("#1f2937")
MUTED = colors.HexColor("#6b7280")
SOFT_BG = colors.HexColor("#f3f4f6")
NARRATION_BG = colors.HexColor("#eef2ff")
RISK = colors.HexColor("#b91c1c")
RISK_BG = colors.HexColor("#fef2f2")
BORDER = colors.HexColor("#d1d5db")

RISK_LABEL = {"safe": "안전", "caution": "주의", "warning": "경고", "danger": "위험"}

_fonts_registered = False


def _find_font(candidates: list[Optional[str]]) -> Optional[Path]:
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return Path(candidate)
    return None


def _register_fonts() -> None:
    global _fonts_registered
    if _fonts_registered:
        return
    regular = _find_font([
        os.getenv("ONCONC_PDF_FONT_PATH"),
        str(FONT_DIR / "NanumGothic-Regular.ttf"),
        "C:/Windows/Fonts/malgun.ttf",
        "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
    ])
    if regular is None:
        raise RuntimeError("PDF용 한글 폰트를 찾을 수 없습니다. backend/assets/fonts 또는 ONCONC_PDF_FONT_PATH를 확인하세요.")
    bold = _find_font([
        os.getenv("ONCONC_PDF_FONT_BOLD_PATH"),
        str(FONT_DIR / "NanumGothic-Bold.ttf"),
        "C:/Windows/Fonts/malgunbd.ttf",
        "/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf",
    ]) or regular
    pdfmetrics.registerFont(TTFont(FONT_REGULAR, str(regular)))
    pdfmetrics.registerFont(TTFont(FONT_BOLD, str(bold)))
    pdfmetrics.registerFontFamily(FONT_REGULAR, normal=FONT_REGULAR, bold=FONT_BOLD, italic=FONT_REGULAR, boldItalic=FONT_BOLD)
    _fonts_registered = True


def _styles() -> dict[str, ParagraphStyle]:
    base = dict(fontName=FONT_REGULAR, textColor=INK, alignment=TA_LEFT, wordWrap="CJK")

    def style(name: str, **kw) -> ParagraphStyle:
        return ParagraphStyle(name, **{**base, **kw})

    return {
        "title": style("title", fontName=FONT_BOLD, fontSize=20, leading=27),
        "subtitle": style("subtitle", fontSize=10.5, leading=16, textColor=MUTED),
        "h2": style("h2", fontName=FONT_BOLD, fontSize=13, leading=18, spaceBefore=6, spaceAfter=6),
        "body": style("body", fontSize=9.5, leading=14.5),
        "small": style("small", fontSize=8, leading=11, textColor=MUTED),
        "label": style("label", fontName=FONT_BOLD, fontSize=8, leading=11, textColor=PRIMARY),
        "scene_head": style("scene_head", fontName=FONT_BOLD, fontSize=11, leading=15),
        "narration": style("narration", fontSize=10.5, leading=16),
        "caption": style("caption", fontName=FONT_BOLD, fontSize=11, leading=15, textColor=PRIMARY),
        "risk": style("risk", fontSize=8.5, leading=12.5, textColor=RISK),
    }


def _p(text: str, style: ParagraphStyle) -> Paragraph:
    return Paragraph(escape(text or "").replace("\n", "<br/>"), style)


def _scene_image(scene: ShootingScriptScene, width: float, styles: dict[str, ParagraphStyle]):
    path = frame_url_to_path(scene.keyframe_url or "")
    if path is None:
        box = Table([[_p("키프레임 없음", styles["small"])]], colWidths=[width], rowHeights=[width * 9 / 16])
        box.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), SOFT_BG),
            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ]))
        return box
    with PILImage.open(path) as img:
        w, h = img.size
    height = width * (h / w if w else 9 / 16)
    return Image(str(path), width=width, height=min(height, width * 1.2))


def _scene_card(scene: ShootingScriptScene, styles: dict[str, ParagraphStyle], content_width: float) -> KeepTogether:
    card_padding = 9
    inner_width = content_width - 2 * card_padding
    img_w = inner_width * 0.36
    text_w = inner_width - img_w - 6 * mm

    head = f"SCENE {scene.scene_no:02d}  ·  {scene.time_range}"
    if scene.section_title:
        head += f"  ·  {scene.section_title}"

    image_cell = [_scene_image(scene, img_w, styles)]
    src = scene.keyframe_label or scene.source_timecode
    if src:
        image_cell.append(_p(f"원본 근거 {src}", styles["small"]))

    text_cell: list = [_p("행동강령", styles["label"])]
    for action in scene.action_guide or ["원본 촬영안 참고"]:
        text_cell.append(_p(f"•  {action}", styles["body"]))
    text_cell.append(Spacer(1, 2.5 * mm))

    narration_box = Table(
        [[_p("멘트", styles["label"])], [_p(scene.narration, styles["narration"])]],
        colWidths=[text_w],
    )
    narration_box.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), NARRATION_BG),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, 0), 6),
        ("BOTTOMPADDING", (0, -1), (-1, -1), 7),
    ]))
    text_cell.append(narration_box)
    text_cell.append(Spacer(1, 2.5 * mm))
    text_cell.append(_p("화면 자막", styles["label"]))
    text_cell.append(_p(f"“{scene.caption}”", styles["caption"]))
    if scene.risk_note:
        text_cell.append(Spacer(1, 2 * mm))
        risk_box = Table([[_p(f"주의  {scene.risk_note}", styles["risk"])]], colWidths=[text_w])
        risk_box.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), RISK_BG),
            ("LEFTPADDING", (0, 0), (-1, -1), 7),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        text_cell.append(risk_box)
    if scene.citations:
        text_cell.append(Spacer(1, 1.5 * mm))
        text_cell.append(_p("근거: " + " · ".join(scene.citations), styles["small"]))

    body = Table([[image_cell, text_cell]], colWidths=[img_w + 6 * mm, text_w])
    body.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (0, 0), 6 * mm),
        ("RIGHTPADDING", (1, 0), (1, 0), 0),
    ]))

    card = Table([[_p(head, styles["scene_head"])], [body]], colWidths=[content_width])
    card.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0.6, BORDER),
        ("LINEBELOW", (0, 0), (-1, 0), 0.6, BORDER),
        ("BACKGROUND", (0, 0), (-1, 0), SOFT_BG),
        ("LEFTPADDING", (0, 0), (-1, -1), 9),
        ("RIGHTPADDING", (0, 0), (-1, -1), 9),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    return KeepTogether([card, Spacer(1, 5 * mm)])


def _bullet_box(title: str, items: list[str], styles: dict[str, ParagraphStyle], width: float, accent=PRIMARY, bg=SOFT_BG) -> Table:
    rows = [[_p(title, ParagraphStyle("bx", parent=styles["label"], textColor=accent))]]
    rows += [[_p(f"•  {item}", styles["body"])] for item in items]
    box = Table(rows, colWidths=[width])
    box.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), bg),
        ("LEFTPADDING", (0, 0), (-1, -1), 9),
        ("RIGHTPADDING", (0, 0), (-1, -1), 9),
        ("TOPPADDING", (0, 0), (-1, 0), 8),
        ("BOTTOMPADDING", (0, -1), (-1, -1), 8),
    ]))
    return box


def render_shooting_script_pdf(script: ShootingScript) -> bytes:
    """촬영 대본을 A4 PDF bytes로 렌더링합니다."""
    _register_fonts()
    styles = _styles()
    buffer = io.BytesIO()
    margin = 16 * mm
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=margin,
        rightMargin=margin,
        topMargin=15 * mm,
        bottomMargin=16 * mm,
        title=script.title,
        author="VibeCast · Shooting Script Agent",
    )
    width = A4[0] - 2 * margin

    story: list = [
        _p("VibeCast · 촬영 대본", styles["label"]),
        Spacer(1, 2 * mm),
        _p(script.title, styles["title"]),
        Spacer(1, 2 * mm),
        _p(script.concept_summary, styles["subtitle"]),
        Spacer(1, 5 * mm),
    ]

    meta = [
        ("카테고리 · 주제", f"{script.category}{' · ' + script.user_topic if script.user_topic else ''}"),
        ("참고 원본 영상", f"{script.video_title or '확인 불가'}{' (' + script.channel_name + ')' if script.channel_name else ''}"),
        ("분량", f"{script.target_length_sec}초 · {len(script.scenes)}개 장면"),
        ("나락감지 등급", RISK_LABEL.get(script.risk_level or "", "결과 없음")),
    ]
    meta_table = Table(
        [[_p(k, styles["small"]), _p(v, styles["body"])] for k, v in meta],
        colWidths=[32 * mm, width - 32 * mm],
    )
    meta_table.setStyle(TableStyle([
        ("LINEBELOW", (0, 0), (-1, -2), 0.4, BORDER),
        ("BOX", (0, 0), (-1, -1), 0.6, BORDER),
        ("BACKGROUND", (0, 0), (0, -1), SOFT_BG),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story += [meta_table, Spacer(1, 5 * mm)]

    if script.avoid_expressions:
        story += [
            _bullet_box("나락감지 반영 · 이 표현은 피하세요", script.avoid_expressions, styles, width, accent=RISK, bg=RISK_BG),
            Spacer(1, 6 * mm),
        ]

    story.append(_p("장면별 촬영 대본", styles["h2"]))
    for scene in script.scenes:
        story.append(_scene_card(scene, styles, width))

    if script.pre_shoot_checklist:
        story += [
            Spacer(1, 2 * mm),
            KeepTogether([_bullet_box("촬영 전 체크리스트", script.pre_shoot_checklist, styles, width)]),
        ]

    if script.references:
        story += [
            Spacer(1, 4 * mm),
            KeepTogether([_bullet_box("참고 논문 (연구 맥락이 다를 수 있어 방향 참고용으로만 사용)", script.references, styles, width, accent=MUTED)]),
        ]

    footer_note = (
        "예시 생성본: AI 생성에 실패해 기본 규칙으로 만든 대본입니다."
        if script.is_mock
        else f"AI 생성 대본 ({script.model_used}) · 원본 대사를 복사하지 않고 구조만 참고했습니다. 조회수·성과를 보장하지 않습니다."
    )

    def _on_page(canvas, document) -> None:
        canvas.saveState()
        canvas.setFont(FONT_REGULAR, 7.5)
        canvas.setFillColor(MUTED)
        canvas.drawString(margin, 9 * mm, footer_note)
        canvas.drawRightString(A4[0] - margin, 9 * mm, f"{document.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=_on_page, onLaterPages=_on_page)
    return buffer.getvalue()
