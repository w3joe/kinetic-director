"""Printable shot list with frame-accurate start times and actual Blender stills."""

from pathlib import Path

from reportlab.lib.colors import HexColor
from reportlab.lib.utils import simpleSplit
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas


def timestamp(seconds):
    return f"{seconds // 60:02}:{seconds % 60:02}"


def publish(folder, shots, style="original"):
    fonts = Path("/usr/share/fonts/truetype/dejavu")
    regular, bold = "Helvetica", "Helvetica-Bold"
    if (fonts / "DejaVuSans.ttf").is_file() and (
        fonts / "DejaVuSans-Bold.ttf"
    ).is_file():
        regular, bold = "Kinetic Sans", "Kinetic Bold"
        pdfmetrics.registerFont(TTFont(regular, str(fonts / "DejaVuSans.ttf")))
        pdfmetrics.registerFont(TTFont(bold, str(fonts / "DejaVuSans-Bold.ttf")))
    width, height = 1000, 820
    pdf = Canvas(
        str(folder / "storyboard.pdf"), pagesize=(width, height), pageCompression=1
    )
    title = next(
        (s["title"] for s in reversed(shots) if s["title"]), shots[0]["chapter"]
    )
    pdf.setTitle(title + " | Kinetic storyboard")
    pdf.setAuthor("Kinetic")
    ink, amber, muted = "#101923", "#A54712", "#536173"

    def text(x, y, content, size=11, face=regular, fill=ink, limit=None):
        if limit:
            while size > 8 and pdfmetrics.stringWidth(content, face, size) > limit:
                size -= 0.5
        pdf.setFont(face, size)
        pdf.setFillColor(HexColor(fill))
        pdf.drawString(x, height - y, content)

    pages = (len(shots) + 3) // 4
    duration = sum(s["seconds"] for s in shots)
    at = 0
    for i, shot in enumerate(shots):
        if i % 4 == 0:
            pdf.setFillColor(HexColor(ink))
            pdf.rect(0, height - 74, width, 74, stroke=0, fill=1)
            label = {"natural": "NATURAL LIGHT", "paper": "PAPER CUT"}.get(
                style, style.upper()
            )
            text(
                30,
                24,
                "KINETIC     /     STORYBOARD     /     " + label,
                10,
                bold,
                "#FFB56A",
            )
            text(30, 55, title, 23, bold, "#FFFFFF", 680)
            text(
                752,
                32,
                f"{len(shots)} SHOTS    /    {timestamp(duration)}    /    24 FPS",
                11,
                bold,
                "#F6F8FA",
            )
            text(
                752,
                53,
                f"PAGE   {1 + i // 4:02}   /   {pages:02}",
                10,
                regular,
                "#CED7E1",
            )
        x = 30 + 478 * (i % 2)
        y = 93 + 361 * ((i % 4) // 2)
        text(
            x,
            y + 10,
            f"{i + 1:02}     {timestamp(at)} – {timestamp(at + shot['seconds'])}",
            11,
            bold,
            amber,
        )
        text(
            x + 136,
            y + 10,
            shot["chapter"],
            12,
            bold,
            ink,
            225 if shot.get("stand_in") else 325,
        )
        pdf.drawImage(
            str(folder / f"shot-{i + 1}.jpg"), x, height - y - 280, 462, 259.875
        )
        meta = f"{shot['location'].upper()}   /   {shot['time'].upper()}      •      {shot['framing'].upper()}   /   {shot['move'].upper()}   /   {shot['lens']} MM"
        text(x, y + 297, meta, 10, bold, muted, 460)
        for line, content in enumerate(simpleSplit(shot["beat"], regular, 11, 462)[:3]):
            text(x, y + 315 + 14 * line, content)
        if shot.get("stand_in"):
            text(x + 370, y + 10, "STAND-IN", 9, bold, amber)
        at += shot["seconds"]
        if i % 4 == 3 or i + 1 == len(shots):
            pdf.showPage()
    pdf.save()
