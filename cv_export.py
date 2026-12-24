"""Turns a CV into a Word or PDF file.

One simple column with real headings and no tables or pictures, because many companies use
software to read CVs and it struggles with anything fancier.
"""
import re
import unicodedata
from io import BytesIO
from xml.sax.saxutils import escape

import docx
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor

# The layouts people can choose from. The first one is the one we recommend.
# To add another, copy a block and change it: the page and both file types pick it up.
LAYOUTS = {
    "standard": {
        "name": "Standard", "recommended": True,
        "about": "Summary, skills, then your newest job first. The order recruiters expect.",
        "order": ["Summary", "Skills", "Work experience", "Education"],
        "colour": "2C5870", "font": "Calibri", "pdf_font": "Helvetica", "centred": False, "size": 1.0,
    },
    "work": {
        "name": "Work first",
        "about": "Your jobs come before your skills. Good if your last job is close to this one.",
        "order": ["Summary", "Work experience", "Skills", "Education"],
        "colour": "2F6B57", "font": "Calibri", "pdf_font": "Helvetica", "centred": False, "size": 1.0,
    },
    "graduate": {
        "name": "Education first",
        "about": "Your studies come first. Good for students, graduates and first jobs.",
        "order": ["Summary", "Education", "Skills", "Work experience"],
        "colour": "3F4A86", "font": "Calibri", "pdf_font": "Helvetica", "centred": True, "size": 1.0,
    },
    "compact": {
        "name": "Compact",
        "about": "The standard order in smaller type and less space. Good for a long work history.",
        "order": ["Summary", "Skills", "Work experience", "Education"],
        "colour": "22323D", "font": "Cambria", "pdf_font": "Times", "centred": False, "size": 0.91,
    },
}


def file_name(cv, job_title, kind):
    """'Thandi Nkosi CV - Support Agent.docx'"""
    name = f"{cv['name']} CV" + (f" - {job_title}" if job_title else "")
    return (re.sub(r"[^\w .-]", " ", name).strip()[:100] or "CV").replace("  ", " ") + "." + kind


def layout(cv, look):
    """Put the CV in the chosen order, so Word and PDF always match. Each piece is (kind, text, right-hand text)."""
    top = [("name", cv["name"], "")]
    if cv["title"]:
        top.append(("title", cv["title"], ""))
    contact = " | ".join(x for x in (cv["location"], cv["phone"], cv["email"]) if x)
    if contact:
        top.append(("contact", contact, ""))

    parts = {"Summary": [("text", line, "") for line in cv["summary"].splitlines() if line.strip()]}

    skills = [line.strip() for line in cv["skills"].splitlines() if line.strip()]
    parts["Skills"] = [("skill", line, "") for line in skills if ":" in line]
    short = [line for line in skills if ":" not in line]
    if short:
        parts["Skills"].append(("text", " • ".join(short), ""))

    parts["Work experience"] = []
    for job in cv["jobs"]:
        parts["Work experience"].append(("entry", job["role"] or job["company"], job["dates"]))
        if job["role"] and job["company"]:
            parts["Work experience"].append(("company", job["company"], ""))
        parts["Work experience"] += [("bullet", x.strip(), "") for x in job["duties"].splitlines() if x.strip()]

    parts["Education"] = []
    for item in cv["education"]:
        parts["Education"].append(("entry", item["qualification"] or item["school"], item["dates"]))
        if item["qualification"] and item["school"]:
            parts["Education"].append(("company", item["school"], ""))

    pieces = top
    for name in look["order"]:
        if parts[name]:
            pieces += [("heading", name, "")] + parts[name]

    # In 'Anything else', a line ending in a colon starts a new section
    extras = {"Additional information": []}
    current = "Additional information"
    for line in (x.strip() for x in cv["additional"].splitlines() if x.strip()):
        if line.endswith(":"):
            current = line.rstrip(": ")
            extras.setdefault(current, [])
        else:
            extras[current].append(("bullet", line, ""))
    if not any("reference" in name.lower() for name, lines in extras.items() if lines):
        extras["References"] = [("text", "Available on request", "")]

    def place(name):  # certificates straight after education, references right at the end
        return 0 if re.search("certif|licen", name, re.I) else 2 if re.search("reference", name, re.I) else 1
    for name in sorted(extras, key=place):
        if extras[name]:
            pieces += [("heading", name, "")] + extras[name]

    def tidy(text):
        return re.sub(r"[\x00-\x08\x0b-\x1f]", "", text)
    return [(kind, tidy(text), tidy(right)) for kind, text, right in pieces]


def build_word(cv, choice="standard"):
    look = LAYOUTS[choice]
    size_by, gap_by = look["size"], look["size"] ** 4  # Compact shrinks the gaps more than the letters
    document = docx.Document()
    page = document.sections[0]
    page.page_width, page.page_height = Mm(210), Mm(297)  # A4
    page.left_margin = page.right_margin = Mm(20)
    page.top_margin = page.bottom_margin = Mm(18)
    document.core_properties.title, document.core_properties.author = f"{cv['name']} CV", cv["name"]

    def style(name, size, before=0, after=0, bold=False, colour="22323D"):
        s = document.styles[name]
        s.font.name, s.font.size, s.font.bold = look["font"], Pt(round(size * size_by * 2) / 2), bold
        s.font.color.rgb = RGBColor.from_string(colour)
        fonts = s.element.get_or_add_rPr().get_or_add_rFonts()
        for theme in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"):
            fonts.attrib.pop(qn(f"w:{theme}"), None)
        s.paragraph_format.space_before, s.paragraph_format.space_after = Pt(before * gap_by), Pt(after * gap_by)
        s.paragraph_format.line_spacing = 1.08 if size_by == 1 else 1.0
        return s

    style("Normal", 11, after=4)
    style("List Bullet", 11, after=2)
    style("Heading 1", 13, before=14, after=5, bold=True, colour=look["colour"]).paragraph_format.keep_with_next = True
    style("Heading 2", 11.5, before=8, bold=True).paragraph_format.keep_with_next = True
    title = style("Title", 24, bold=True, colour=look["colour"])
    old_line = title.element.pPr.find(qn("w:pBdr"))  # Word's own Title style has a line under it
    if old_line is not None:
        title.element.pPr.remove(old_line)

    for kind, text, right in layout(cv, look):
        if kind == "name":
            p = document.add_paragraph(text, "Title")
        elif kind == "heading":
            p = document.add_paragraph(text, "Heading 1")
            borders, line = OxmlElement("w:pBdr"), OxmlElement("w:bottom")
            for key, value in (("val", "single"), ("sz", "6"), ("space", "2"), ("color", "B9CBD5")):
                line.set(qn(f"w:{key}"), value)
            borders.append(line)
            p._p.get_or_add_pPr().insert_element_before(borders, "w:shd", "w:tabs", "w:spacing", "w:ind", "w:jc", "w:rPr")
        elif kind == "entry":
            p = document.add_paragraph(text, "Heading 2")
            if right:
                p.paragraph_format.tab_stops.add_tab_stop(Mm(170), WD_TAB_ALIGNMENT.RIGHT)
                dates = p.add_run("\t" + right)
                dates.bold, dates.font.size = False, Pt(10.5 * size_by)
        elif kind == "bullet":
            document.add_paragraph(text, "List Bullet")
        elif kind == "skill":
            label, _, rest = text.partition(":")
            p = document.add_paragraph()
            p.add_run(label + ":").bold = True
            p.add_run(rest)
        else:  # title, contact, company, text
            p = document.add_paragraph()
            run = p.add_run(text)
            if kind == "title":
                run.font.size = Pt(13 * size_by)
            if kind == "company":
                run.italic = True
                p.paragraph_format.space_after = Pt(3)
                p.paragraph_format.keep_with_next = True
        if look["centred"] and kind in ("name", "title", "contact"):
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    file = BytesIO()
    document.save(file)
    file.seek(0)
    return file


def build_pdf(cv, choice="standard"):
    from reportlab.lib.colors import HexColor
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Table

    look = LAYOUTS[choice]
    size_by, gap_by = look["size"], look["size"] ** 4
    plain, bold, italic = {"Helvetica": ("Helvetica", "Helvetica-Bold", "Helvetica-Oblique"),
                           "Times": ("Times-Roman", "Times-Bold", "Times-Italic")}[look["pdf_font"]]
    if look["pdf_font"] == "Times":
        size_by *= 1.05  # Times letters look smaller than Helvetica at the same size

    def safe(text):
        """The built-in PDF fonts only know Western letters, so swap the rest for the closest match."""
        good = ""
        for letter in text:
            try:
                letter.encode("cp1252")
                good += letter
            except UnicodeEncodeError:
                good += unicodedata.normalize("NFKD", letter).encode("ascii", "ignore").decode()
        return escape(good)

    def style(size, before=0, after=0, font=plain, colour="#22323D", **more):
        size, before, after = size * size_by, before * gap_by, after * gap_by
        return ParagraphStyle("s", fontName=font, fontSize=size, leading=size * (1.35 if gap_by == 1 else 1.22), spaceBefore=before,
                              spaceAfter=after, textColor=HexColor(colour), **more)

    colour, middle = "#" + look["colour"], 1 if look["centred"] else 0
    styles = {
        "name": style(22, after=2, font=bold, colour=colour, alignment=middle),
        "title": style(12, after=3, alignment=middle), "contact": style(10, after=4, alignment=middle),
        "text": style(10.5, after=4), "skill": style(10.5, after=3),
        "heading": style(12.5, before=12, font=bold, colour=colour, keepWithNext=1),
        "entry": style(11, before=7, font=bold, keepWithNext=1),
        "dates": style(10, alignment=2),
        "company": style(10.5, after=3, font=italic, keepWithNext=1),
        "bullet": style(10.5, after=2, leftIndent=12, bulletIndent=2),
    }
    story = []
    for kind, text, right in layout(cv, look):
        if kind == "entry" and right:
            row = Table([[Paragraph(safe(text), styles["entry"]), Paragraph(safe(right), styles["dates"])]],
                        colWidths=[115 * mm, 55 * mm], spaceBefore=7 * gap_by, hAlign="LEFT")
            row.setStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                          ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                          ("VALIGN", (0, 0), (-1, -1), "TOP")])
            row.keepWithNext = 1
            story.append(row)
        elif kind == "skill":
            label, _, rest = text.partition(":")
            story.append(Paragraph(f"<b>{safe(label)}:</b>{safe(rest)}", styles[kind]))
        else:
            story.append(Paragraph(safe(text), styles[kind], bulletText="•" if kind == "bullet" else None))
        if kind == "heading":
            line = HRFlowable(width="100%", thickness=0.7, color=HexColor("#B9CBD5"), spaceBefore=2, spaceAfter=5)
            line.keepWithNext = 1
            story.append(line)
    file = BytesIO()
    SimpleDocTemplate(file, pagesize=A4, leftMargin=20 * mm - 6, rightMargin=20 * mm - 6, topMargin=16 * mm,
                      bottomMargin=16 * mm, title=f"{cv['name']} CV", author=cv["name"]).build(story)
    file.seek(0)
    return file
