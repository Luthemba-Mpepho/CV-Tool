"""Compares your CV with a job spec, one requirement at a time.

This is the backup for ai_match.py. It uses rules, not AI: it looks for the important words of each requirement in
your CV, counts your years of work, and compares your level of education.
It can only judge what your CV SAYS, not what you can do.
"""
import re
from datetime import date

# ---------- Word lists you can add to ----------

# Words that say nothing about what the job needs
FILLER = set("""a an the and or of to in on at for with from by as is are be been being will would should can could may
must have has had having you your we our us they their it its this that these those who which what when where while
all any each other others some such both either etc eg ie per plus via into within across between about up out not no
if so than then also well very more most least minimum maximum over under new own good great excellent strong solid
proven demonstrated demonstrable outstanding exceptional ability able skill skills experience experienced knowledge
understanding familiarity familiar proficiency proficient exposure background working work works worked working year
years yrs month months required requirement requirements require requires essential preferred preferably advantage
advantageous desirable bonus nice ideal ideally candidate candidates successful applicant role position job similar
related relevant equivalent field using use used including include includes ensure ensuring provide providing high
level highly effective effectively environment key basic advanced intermediate sound track record passion passionate
attention least one two three four five six seven eight nine ten following necessary appropriate general various
multiple different daily day days time timely responsible responsibility responsibilities company team teams
need needs literate literacy fluent complex answer qualification qualifications tools tool systems system software""".split())

# Different words for the same thing
SAME = [
    "customer client consumer", "phone telephone telephonic call calls", "email e-mail emails",
    "resolve resolution fix solve solving troubleshoot", "issue problem fault query enquiry inquiry ticket incident",
    "sales sell selling", "support assist assistance help helpdesk", "licence license", "matric matriculation",
    "communicate communication", "analyse analyze analysis analytical", "organise organize organisation organisational",
    "supervise lead leadership manage management manager", "train training mentor coach mentoring",
    "chat webchat livechat", "website websites web", "ms microsoft", "administration administrator admin administer",
    "install installation setup", "report reporting reports",
]

# If your CV has the word on the left, it also covers the words on the right
COVERS = {
    "salesforce": "crm", "hubspot": "crm", "zendesk": "crm ticket", "freshdesk": "crm ticket", "zoho": "crm",
    "excel": "microsoft office spreadsheet", "outlook": "microsoft office email", "office": "microsoft",
    "azure": "cloud microsoft", "aws": "cloud", "gcp": "cloud", "cpanel": "hosting linux", "plesk": "hosting",
    "dns": "networking domain", "ubuntu": "linux", "windows": "microsoft", "smartermail": "email",
    "flask": "python web", "django": "python web", "mysql": "sql database", "postgresql": "sql database",
}

LEVELS = [  # lowest to highest
    (1, r"\b(matric|grade 12|nsc|national senior certificate|high school|nqf (?:level )?4)\b"),
    (2, r"\b(n[4-6]|higher certificate|nqf (?:level )?5)\b"),
    (3, r"\b(diploma|nqf (?:level )?6)\b"),
    (4, r"\b(degree|bachelor'?s?|b\.?sc|b\.?com|b\.?tech|b\.?a|nqf (?:level )?7)\b"),
    (5, r"\b(honours|postgraduate|nqf (?:level )?8)\b"),
    (6, r"\b(master'?s?|m\.?sc|mba|phd|doctorate|nqf (?:level )?9)\b"),
]
LEVEL_NAMES = {1: "Matric", 2: "a higher certificate", 3: "a diploma", 4: "a degree", 5: "a postgraduate qualification",
               6: "a master's or higher"}

# Things a CV cannot answer
ASK_YOURSELF = re.compile(r"\b(willing|shifts?|weekends?|overtime|own (car|vehicle|transport|laptop)|reliable (car|vehicle|"
                          r"transport)|citizens?|work permit|criminal|credit (check|record)|clear record|relocate|"
                          r"available (to|from|for)|notice period|standby|public holidays|fibre|internet connection)\b", re.I)

SECTIONS = {  # words in a heading -> which list the lines below it go in
    "nice": r"nice to have|advantage|desirable|preferred|bonus|beneficial",
    "must": r"requirement|qualification|you.?ll need|you need|must have|essential|skills|experience|who you are|"
            r"about you|looking for|what you bring|you bring|you have|criteria|competenc|education|attributes",
    "duties": r"responsibilit|duties|you.?ll do|you will do|your role|the role|key performance|day.to.day|"
              r"job description|what you.?ll be doing|purpose|tasks|job summary|overview",
    "skip": r"about us|about the company|who we are|our company|we offer|benefits|perks|what.?s in it|salary|"
            r"remuneration|package|how to apply|to apply|application|closing date|equal opportunit|disclaimer|location|"
            r"our values|our culture|contact",
}


# ---------- Turning words into something we can compare ----------

def root(word):
    """Cut the ending so 'supporting', 'supports' and 'supported' all count as 'support'."""
    word = word.lower()
    for ending in ("ments", "ment", "ings", "ing", "ions", "ion", "ers", "er", "ies", "ied", "ed", "es", "ly", "e", "y"):
        if word.endswith(ending) and len(word) - len(ending) >= 4:
            word = word[:-len(ending)]
            break
    else:
        if word.endswith("s") and not word.endswith("ss") and len(word) > 3:
            word = word[:-1]
    for ending in ("at", "e"):
        if word.endswith(ending) and len(word) - len(ending) >= 4:
            word = word[:-len(ending)]
    return word


SAME_AS = {root(word): root(group.split()[0]) for group in SAME for word in group.split()}
FILLER_ROOTS = {root(word) for word in FILLER} - {"environ"}


def compare_form(word):
    return SAME_AS.get(root(word), root(word))


def split_words(text):
    text = re.sub(r"['’]s?\b", "", text)
    return [w.rstrip(".") for w in re.findall(r"[A-Z]{2}-\d+|\.?[A-Za-z][A-Za-z0-9+#.]*|\d+[A-Za-z]+", text) if w.rstrip(".")]


def cv_words(cv):
    parts = [cv.get(k, "") for k in ("title", "summary", "skills", "additional", "location")]
    parts += [" ".join(job.values()) for job in cv.get("jobs", [])]
    parts += [" ".join(item.values()) for item in cv.get("education", [])]
    words = {w.lower() for w in split_words("\n".join(parts))}
    for word in list(words):
        words.update(COVERS.get(word, "").split())
    return {compare_form(w) for w in words}


# ---------- Years of work ----------

MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()


def read_date(text, today):
    """'Jan 2020' or '01/2020' or '2020' -> a count of months, so dates can be subtracted."""
    if re.search(r"present|current|now|date|ongoing", text, re.I):
        return today.year * 12 + today.month
    year = re.search(r"(19|20)\d{2}", text)
    if not year:
        return None
    name = re.search(r"\b(" + "|".join(MONTHS) + ")", text, re.I)
    number = re.search(r"\b(\d{1,2})[/.]", text)
    month = MONTHS.index(name[1].lower()) + 1 if name else int(number[1]) if number else 1
    return int(year[0]) * 12 + month


def years_worked(cv, today=None):
    """Add up the jobs. Jobs that overlap are only counted once."""
    today = today or date.today()
    spans = []
    for job in cv.get("jobs", []):
        ends = re.split(r"\s*(?:-|–|—|\bto\b|\buntil\b)\s*", job.get("dates", ""), maxsplit=1)
        if len(ends) == 2:
            start, end = read_date(ends[0], today), read_date(ends[1] or "present", today)
            if start and end and end >= start:
                spans.append((start, end))
    total, last = 0, 0
    for start, end in sorted(spans):
        total += max(0, end - max(start, last))
        last = max(last, end)
    return total / 12


# ---------- Reading the job spec ----------

def read_spec(text):
    """Sort the spec into: must have, nice to have, duties, and things only you can answer."""
    found = {"must": [], "nice": [], "duties": [], "ask": []}
    section, seen = "duties", set()
    for raw in text.splitlines():
        line = raw.strip().lstrip("•●▪◦‣·∙○■➢✓✔*-–\uf0b7 \t").strip()
        if not line:
            continue
        is_bulleted = raw.strip()[0] in "•●▪◦‣·∙○■➢✓✔*-–\uf0b7"
        label, colon, after = line.partition(":")
        heading = label if colon else line
        if not is_bulleted and len(heading.split()) <= 7 and not heading.endswith("."):
            kind = next((k for k, words in SECTIONS.items() if re.search(words, heading, re.I)), None)
            looks_like_heading = (colon and not after.strip()) or line.isupper() or (
                not colon and not re.search(r"\d", line) and (len(line.split()) <= 4 or line.istitle()))
            if kind and looks_like_heading:
                section = kind
                continue
            if kind and colon:  # 'Requirements: Matric, 2 years experience'
                if kind == "skip":
                    continue
                section, line = kind, after.strip()
        if section == "skip":
            continue
        for sentence in re.split(r"(?<=[a-z)][.;])\s+(?=[A-Z])|;\s+", line):
            sentence = sentence.strip(" .;")
            if len(sentence.split()) < 1 or sentence.lower() in seen:
                continue
            seen.add(sentence.lower())
            target = section
            if section != "nice" and re.search(r"\b(advantage(ous)?|nice to have|a plus|bonus|beneficial|desirable|"
                                               r"preferred)\b", sentence, re.I):
                target = "nice"
            elif section == "duties" and re.search(r"\b(\d\+?|one|two|three|four|five) (or more )?years|\bmust have\b|"
                                                   r"\brequired\b|\bmatric\b|\bdiploma\b|\bdegree\b", sentence, re.I):
                target = "must"
            if ASK_YOURSELF.search(sentence):
                target = "ask"
            found[target].append(sentence)
    return found


# ---------- Checking one requirement ----------

NUMBERS = dict(zip("one two three four five six seven eight nine ten".split(), range(1, 11)))


def check(line, words, years, education):
    """Returns 'yes', 'partly' or 'no' plus a short reason. None means there is nothing to check."""
    important, seen = [], set()
    listed = split_words(line)
    for position, word in enumerate(listed):
        form = compare_form(word)
        if root(word) in FILLER_ROOTS or word.lower() in FILLER or len(word) < 2 or form in seen:
            continue
        seen.add(form)
        special = word.isupper() or bool(re.search(r"\d", word)) or (word[0].isupper() and position > 0)
        important.append((word, form in words, special))

    # 'Zendesk, Freshdesk or similar': having one of them is enough
    choice = re.search(r"\bor\b|similar|such as|e\.g|equivalent|/", line, re.I)
    options = [item for item in important if item[2]]
    if choice and len(options) > 1 and any(item[1] for item in options):
        important = [item for item in important if not item[2] or item[1]]

    weight = sum(2 if special else 1 for _, _, special in important)
    share = sum((2 if special else 1) for _, hit, special in important if hit) / weight if weight else None
    have = [word for word, hit, _ in important if hit]
    missing = [word for word, hit, _ in important if not hit]

    # Education
    asked = [level for level, pattern in LEVELS if re.search(pattern, line, re.I)]
    if asked:
        needed = min(asked)
        mine = max([level for level, pattern in LEVELS if re.search(pattern, education, re.I)] or [0])
        if not mine:
            return "no", f"Asks for {LEVEL_NAMES[needed]}. We couldn't find one in your education section."
        if re.search(r"incomplete|in progress|studying|not completed", education, re.I):
            return "partly", "Your CV shows studies that aren't finished yet. Check if they accept that."
        if mine < needed:
            return "no", f"Asks for {LEVEL_NAMES[needed]}. The highest we found in your CV is {LEVEL_NAMES[mine]}."
        if needed > 1 and re.search(r"\b(in|of)\b", line, re.I):
            return "partly", "You have the level they ask for. Check that your subject fits too."
        return "yes", f"Your CV shows {LEVEL_NAMES[mine]}."

    # Years of experience
    number = re.search(r"\b(\d{1,2}|" + "|".join(NUMBERS) + r")\b[^.,;]{0,18}?\b(?:years?|yrs?)\b", line, re.I)
    if number and re.search(r"experience|work|background|role|track", line, re.I):
        needed = NUMBERS.get(number[1].lower()) or int(number[1])
        total = f"{years:.0f}" if years >= 1.5 else f"{years:.1f}"
        if years + 0.1 < needed:
            enough = "partly" if years >= needed * 0.6 else "no"
            return enough, f"Asks for {needed} years. Your job dates add up to about {total}."
        if share is None or share >= 0.6:
            return "yes", f"Your job dates add up to about {total} years."
        return "partly", (f"You have about {total} years of work in total, but we couldn't find: "
                          f"{', '.join(missing[:5])}.")

    if share is None:
        return None
    if share >= 0.6:
        return "yes", "Found in your CV: " + ", ".join(have[:6]) + "."
    if share >= 0.3:
        return "partly", f"Found: {', '.join(have[:4])}. Not found: {', '.join(missing[:5])}."
    return "no", "Not found in your CV: " + ", ".join(missing[:6]) + "."


# ---------- The honest answer ----------

VERDICTS = {
    "good": ("Good match", "Your CV covers most of what they ask for. This one is worth your time."),
    "possible": ("Possible match", "You cover a fair part of it, but there are gaps. Look at them below before you decide."),
    "stretch": ("A stretch for now", "Your CV doesn't show most of what they ask for. That says something about this job "
                "and this CV, not about you. If you've done these things, add them. If not, your time may be better "
                "spent on a closer fit."),
    "unsure": ("Not enough to go on", "We found too few clear requirements to give you a fair answer. "
               "Try pasting the full job spec, including the requirements."),
}


def match_job(cv, spec):
    """Check every requirement with the rules above."""
    words, years = cv_words(cv), years_worked(cv)
    education = " \n".join(" ".join(item.values()) for item in cv.get("education", []))
    education += "\n" + "\n".join(x for x in cv.get("additional", "").splitlines() if re.search(r"matric|grade 12", x, re.I))
    lists = read_spec(spec)
    results = {}
    for name in ("must", "nice", "duties"):
        checked = [(line, check(line, words, years, education)) for line in lists[name]]
        results[name] = [{"text": line, "answer": r[0], "why": r[1]} for line, r in checked if r]

    return build_answer(results, lists["ask"])


def build_answer(results, ask):
    """Count the results and pick the verdict. The AI and the rules both end up here."""
    # Judge on the must-haves. If the spec barely lists any, use the duties as well.
    judged = results["must"] if len(results["must"]) >= 3 else results["must"] + results["duties"]
    counts = {a: sum(item["answer"] == a for item in judged) for a in ("yes", "partly", "no")}
    if len(judged) < 3:
        verdict = "unsure"
    else:
        score = (counts["yes"] + counts["partly"] / 2) / len(judged)
        verdict = "good" if score >= 0.7 else "possible" if score >= 0.45 else "stretch"
    title, message = VERDICTS[verdict]
    return {"verdict": verdict, "title": title, "message": message, "counts": counts, "total": len(judged),
            "groups": [("What they need", results["must"]), ("Nice to have", results["nice"]),
                       ("What you'd be doing", results["duties"])],
            "ask": ask}
