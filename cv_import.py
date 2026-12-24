"""Reads an existing CV (Word or PDF) and sorts it into the boxes on our form.

It works with simple rules: it looks for headings like "Work Experience" and
for dates like "Jan 2020 - Present". CVs come in every shape, so it will not
always get it right. That is why the person checks the form before saving.
"""
import re

import docx
from docx.table import Table

BULLETS = "•●▪◦‣·∙○■➢✓\uf0b7\uf0a7-–*"

# Words that tell us which part of the CV a heading belongs to
HEADINGS = {
    "summary": ["summary", "professional summary", "career summary", "executive summary", "profile",
                "professional profile", "personal profile", "about me", "about", "objective",
                "career objective", "personal statement"],
    "skills": ["skills", "key skills", "core skills", "technical skills", "skills and abilities",
               "core competencies", "competencies", "areas of expertise", "expertise", "skills summary",
               "technical proficiencies", "skills and tools", "tools and technologies"],
    "jobs": ["experience", "work experience", "professional experience", "employment history",
             "work history", "employment", "career history", "relevant experience", "employment experience"],
    "education": ["education", "qualifications", "education and training", "academic background",
                  "academic qualifications", "educational background", "education and qualifications",
                  "academic history", "tertiary education", "education and certifications"],
    "additional": ["certifications", "certificates", "licences", "licenses", "languages", "references",
                   "interests", "hobbies", "hobbies and interests", "projects", "key projects", "achievements",
                   "awards", "volunteering", "volunteer experience", "training", "courses",
                   "professional development", "certifications and training",
                   "personal details", "personal information", "additional information", "contact",
                   "contact details", "contact information", "publications", "memberships", "leadership",
                   "extracurricular activities", "honours", "recognition"],
}
CONTACT_HEADINGS = ["personal details", "personal information", "contact", "contact details", "contact information"]

EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+\w")
PHONE = re.compile(r"(?<!\d)\+?\(?\d[\d\s()-]{7,16}\d(?!\d)")
ID_NUMBER = re.compile(r"(?<!\d)\d{6} ?\d{4} ?\d{2} ?\d(?!\d)")  # a South African ID: 13 digits
MONTH = r"(?:(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?,?\s+|\d{1,2}[/.]|)"
YEAR = r"(?:19|20)\d{2}"
END = rf"(?:{MONTH}{YEAR}|present|current|now|to date|date|ongoing)"
DATE_RANGE = re.compile(rf"\(?\b{MONTH}{YEAR}\s*(?:-|–|—|\bto\b|\buntil\b)\s*{END}\b\)?", re.I)
DATE_ANY = re.compile(rf"{DATE_RANGE.pattern}|\(?\b{MONTH}{YEAR}\b\)?", re.I)

ROLE_WORDS = re.compile(r"\b(agent|manager|consultant|specialist|assistant|engineer|developer|advis[eo]r|"
                        r"representative|analyst|technician|administrator|coordinator|officer|supervisor|"
                        r"intern|designer|clerk|lead|leader|executive|support|associate|director|teacher|"
                        r"driver|cashier|advocate|founder|owner|mentor|trainee|receptionist|nurse)\b", re.I)
SCHOOL_WORDS = re.compile(r"\b(university|college|school|institute|academy|technikon|tvet|varsity|unisa)\b", re.I)


# ---------- Step 1: get the lines of text out of the file ----------

def read_word(file):
    lines = []

    def add(paragraph):
        style = (paragraph.style.name if paragraph.style is not None else "").lower()
        properties = paragraph._p.pPr
        is_bullet = "list" in style or (properties is not None and properties.numPr is not None)
        for part in paragraph.text.split("\n"):
            if part.strip():
                lines.append(("• " if is_bullet else "") + part.strip())

    def walk(container):
        for block in container.iter_inner_content():
            if isinstance(block, Table):
                seen = set()
                for row in block.rows:
                    for cell in row.cells:
                        if cell._tc not in seen:  # merged cells show up more than once
                            seen.add(cell._tc)
                            walk(cell)
            else:
                add(block)

    document = docx.Document(file)
    header = document.sections[0].header
    if not header.is_linked_to_previous:  # some people put their contact details up here
        walk(header)
    walk(document)
    return lines


def read_pdf(file):
    from pypdf import PdfReader

    lines = []
    for page in PdfReader(file).pages:
        lines += [line.strip() for line in (page.extract_text() or "").splitlines() if line.strip()]
    return lines


# ---------- Step 2: tidy the lines ----------

def is_bullet(line):
    return line[0] in BULLETS and len(line) > 1 and (line[0] not in "-–*" or line[1] == " ")


def clean(line):
    return line.lstrip(BULLETS + " \t").strip()


def tidy(lines, from_pdf=False):
    """Squash odd spaces and re-join sentences that a PDF split over two lines."""
    # In a PDF, a line that runs to the right-hand edge usually carries on below
    lengths = sorted(len(line) for line in lines)
    full_line = lengths[int(len(lengths) * 0.9)] * 0.75 if from_pdf and lengths else 0
    result, last_length = [], 0
    for line in lines:
        line = re.sub(r"[ \xa0]+", " ", line.replace("\u200b", "")).strip()
        if not line:
            continue
        carries_on = (from_pdf and result and last_length > max(full_line, 50)
                      and not re.search(r"[.!?:|@]$|@", result[-1]) and not is_bullet(line)
                      and not find_heading(line)[0] and not DATE_RANGE.search(line + " " + result[-1]))
        last_length = len(line)
        if result and result[-1] in BULLETS:  # a bullet left alone on its own line
            result[-1] += " " + line
        elif carries_on or (result and len(result[-1]) > 50 and line[0].islower() and "@" not in line):
            result[-1] += " " + line
        else:
            result.append(line)
    return result


def find_heading(line):
    text = re.sub(r"[^a-z ]", " ", line.lower().replace("&", " and "))
    text = " ".join(text.split())
    for section, names in HEADINGS.items():
        if text in names:
            return section, text
    # 'Skills and expertise': both halves are headings we know
    halves = text.split(" and ")
    if len(halves) == 2:
        sections = [next((s for s, names in HEADINGS.items() if half in names), None) for half in halves]
        if all(sections):
            return sections[0], text
    return None, text


# ---------- Step 3: sort the lines into boxes ----------

def trim(text):
    text = text.strip(" ,|–—-\t")
    return text if text.count("(") == text.count(")") else text.strip("() ")


def split_parts(text):
    """'Agent | 1-Grid' or 'Agent, 1-Grid' -> ['Agent', '1-Grid']"""
    parts = [trim(p) for p in re.split(r"\s*[|•·\t]\s*|\s+[–—-]\s+|\s{3,}", text)]
    parts = [p for p in parts if p]
    if len(parts) == 1:
        parts = [p.strip() for p in re.split(r",\s+|\s+at\s+", parts[0], maxsplit=1) if p.strip()]
    return parts


def read_entries(lines, date_pattern):
    """Each date starts a new job or qualification. Returns the entries and any lines left over."""
    entries, loose = [], []
    for line in lines:
        target = entries[-1]["rest"] if entries else loose
        match = None if is_bullet(line) and date_pattern is DATE_RANGE else date_pattern.search(line)
        if not match or len(line) > 130:
            target.append(line)
            continue
        parts = split_parts((line[:match.start()] + " | " + line[match.end():]).strip(" |"))
        # 'Sales Consultant — Liberty' on one line, then 'Cape Town, Jan 2022 – Aug 2023' on the next
        above = split_parts(target[-1]) if target and not is_bullet(target[-1]) else []
        if len(parts) >= 2 and len(above) >= 2 and len(target[-1]) <= 90 and not target[-1].endswith(".") \
                and ROLE_WORDS.search(target[-1]) and not ROLE_WORDS.search(" ".join(parts)):
            target.pop()
            parts = above + parts
        # The title and company are often on the lines just above the date
        while len(parts) < 2 and target and not is_bullet(target[-1]) \
                and len(target[-1]) <= 80 and not target[-1].endswith("."):
            if entries and len(target) == 1 and len(entries[-1]["parts"]) < 2:
                break  # that line belongs to the entry before this one
            parts = split_parts(target.pop()) + parts
        entries.append({"parts": parts, "dates": match.group().strip("() "), "rest": []})
    for entry in entries:  # or on the lines just below it
        rest = entry["rest"]
        while len(entry["parts"]) < 2 and rest and not is_bullet(rest[0]) and len(rest[0]) <= 60 \
                and not rest[0].endswith((".", ":")):
            entry["parts"].append(clean(rest.pop(0)))
    return entries, loose


def read_jobs(lines):
    entries, loose = read_entries(lines, DATE_RANGE)
    jobs = []
    for entry in entries:
        first, rest = (entry["parts"] + [""])[0], entry["parts"][1:]
        company = ", ".join(rest)
        if rest and ROLE_WORDS.search(rest[0]) and not ROLE_WORDS.search(first):
            first, company = rest[0], ", ".join([first] + rest[1:])
        duties = [clean(line) for line in entry["rest"]]
        jobs.append({"role": clean(first), "company": company, "dates": entry["dates"],
                     "duties": "\n".join(duties)})
    return jobs, loose


def read_education(lines):
    entries, loose = read_entries(lines, DATE_ANY)
    if not entries:  # no dates at all: treat each line as one qualification
        entries = [{"parts": split_parts(clean(line)), "dates": "", "rest": []} for line in loose]
        loose = []
    education = []
    for entry in entries:
        first, rest = (entry["parts"] + [""])[0], entry["parts"][1:]
        school = ", ".join(rest)
        if rest and SCHOOL_WORDS.search(first) and not SCHOOL_WORDS.search(rest[0]):
            first, school = rest[0], ", ".join([first] + rest[1:])
        education.append({"qualification": clean(first), "school": school, "dates": entry["dates"]})
        loose += entry["rest"]
    return education, loose


def read_top(lines, cv):
    """The top of a CV: name, title and contact details."""
    leftover = []
    # Some PDFs glue the name to the title: 'THANDI NKOSISupport Agent'
    lines = [part for line in lines for part in re.sub(
        r"^([A-Z][A-Z'’-]+(?: [A-Z][A-Z'’-]+)+)(?=[A-Z][a-z])", r"\1\n", line).split("\n")]
    for line in lines:
        # An ID number is the person's choice to share, so it stays on the CV (and isn't a phone number)
        for match in re.findall(r"(?:(?:SA |RSA )?(?:ID|identity)(?: number| no\.?| nr)?\s*:?\s*)?" + ID_NUMBER.pattern, line, re.I):
            leftover.append(f"ID number: {ID_NUMBER.search(match)[0]}")
            line = line.replace(match, "|")
        for label, field in (("email", EMAIL), ("phone", PHONE)):
            match = field.search(line)
            if match:
                cv[label] = cv[label] or match.group().strip()
                line = line.replace(match.group(), "|")
        for part in re.split(r"\s*[|•·\t]\s*|\s{3,}", line):
            part = part.strip(" ,-–")
            label = re.match(r"(?:home |physical |residential )?(address|location|city)\s*:\s*(.+)", part, re.I)
            if label:
                cv["location"] = cv["location"] or label.group(2)
            elif not re.search(r"[a-z]", part, re.I) or re.fullmatch(
                    r"(e-?mail|phone|tel|telephone|cell|mobile|contact|number|contact number|cell number|"
                    r"curriculum vitae|cv|resume|e|t|m|p)(\s+of)?\s*:?", part, re.I):
                continue
            elif re.match(r"(full )?names?\s*:", part, re.I):
                cv["name"] = part.split(":", 1)[1].strip()
            elif not cv["name"] and len(part.split()) <= 5 and not re.search(r"[\d:/,]", part):
                cv["name"] = part.title() if part.isupper() else part
            elif len(part) > 90:
                cv["summary"] = (cv["summary"] + "\n" + part).strip()
            elif not cv["location"] and re.fullmatch(r"[A-Z][\w' ]+,[\w', ]+", part) and not ROLE_WORDS.search(part):
                cv["location"] = part
            elif not cv["title"] and not re.search(r"[:/\d]|\.com|\.co", part):
                cv["title"] = part
            else:
                leftover.append(part)
    return leftover


def sort_lines(lines, from_pdf=False):
    sections = {name: [] for name in HEADINGS}
    top, extra, current = [], [], "top"
    for line in tidy(lines, from_pdf):
        section, heading = find_heading(line)
        if heading in CONTACT_HEADINGS:
            current = "top"
        elif section:
            current = section
            if section == "additional":
                extra.append(line.strip(": ").capitalize() + ":")
        elif current == "top":
            top.append(line)
        elif current == "additional":
            extra.append(clean(line))
        else:
            sections[current].append(line)

    cv = dict.fromkeys(["name", "title", "email", "phone", "location"], "")
    cv["summary"] = ""
    leftover = read_top(top, cv)
    cv["summary"] = "\n".join(filter(None, [cv["summary"]] + [clean(x) for x in sections["summary"]]))
    skills = []
    for line in sections["skills"]:
        line = clean(line)
        parts = [line] if ":" in line else re.split(r"\s*[|•·;\t]\s*|,\s+(?![^(]*\))", line)
        skills += [p.strip(" .") for p in parts if p.strip(" .")]
    cv["skills"] = "\n".join(skills)
    cv["jobs"], loose_jobs = read_jobs(sections["jobs"])
    cv["education"], loose_education = read_education(sections["education"])
    # Nothing gets thrown away: whatever we could not place goes in "Anything else"
    cv["additional"] = "\n".join([clean(x) for x in leftover + loose_jobs + loose_education] + extra)
    return cv


class ImportProblem(Exception):
    """Something the person should be told about, in plain words."""


def import_cv(file, filename):
    """The one function app.py uses: a file goes in, a filled-in CV comes out."""
    kind = filename.lower().rsplit(".", 1)[-1]
    if kind not in ("docx", "pdf"):
        raise ImportProblem("Please choose a Word (.docx) or PDF file. "
                            "For an older .doc file, open it in Word and save it as .docx first.")
    try:
        lines = read_word(file) if kind == "docx" else read_pdf(file)
    except ModuleNotFoundError:
        raise ImportProblem("PDF import needs one more install: python -m pip install pypdf")
    except Exception:
        raise ImportProblem("We couldn't open that file. It may be damaged or locked with a password.")
    if len(" ".join(lines)) < 40:
        raise ImportProblem("We couldn't find any text in that file. If it's a scan or a photo, "
                            "try the Word version, or fill in the form instead.")
    return sort_lines(lines, from_pdf=kind == "pdf")
