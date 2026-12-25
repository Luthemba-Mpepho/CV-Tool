import json
import uuid
from pathlib import Path

from flask import Flask, abort, redirect, render_template, request, send_file, url_for

import applications
from ai_match import check_job
from ai_tailor import tailor_cv
from cv_export import LAYOUTS, build_pdf, build_word, file_name
from cv_import import ImportProblem, import_cv
from employer_pages import pages as employer_pages
from settings import secret_key

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024  # biggest upload we accept: 5 MB
app.config["SECRET_KEY"] = secret_key()  # signs the cookie that remembers a confirmed work email
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"  # other websites can't send forms in your name
app.register_blueprint(employer_pages)

# Your CV is saved in this file, next to app.py
CV_FILE = Path(__file__).parent / "cv_data.json"

# The simple boxes on the form (one answer each)
SIMPLE_FIELDS = ["name", "title", "email", "phone", "location", "summary", "skills", "additional"]

# The boxes that repeat: one set for each job, one set for each qualification
JOB_FIELDS = ["role", "company", "dates", "duties"]
EDUCATION_FIELDS = ["qualification", "school", "dates"]

# The two kinds of file, and the function that makes each one
BUILDERS = {"docx": build_word, "pdf": build_pdf}

# Pages we have not built yet: web address -> (menu name, what it will do).
# There are none left. Add one here and it shows up in the menu marked "Soon".
COMING_SOON = {}


@app.context_processor
def menu():
    """Give every page the list it needs to draw the left-hand menu."""
    return {"coming_soon": COMING_SOON}


def load_cv():
    """Read the saved CV. If nothing is saved yet, start with a blank one."""
    if CV_FILE.exists():
        return json.loads(CV_FILE.read_text(encoding="utf-8"))
    blank = {field: "" for field in SIMPLE_FIELDS}
    blank["jobs"] = []
    blank["education"] = []
    return blank


def save_cv(cv):
    """Write the CV to the file."""
    CV_FILE.write_text(json.dumps(cv, indent=2, ensure_ascii=False), encoding="utf-8")


def read_group(prefix, fields):
    """Collect repeating boxes, e.g. every job, into a list. Skips empty ones."""
    columns = [request.form.getlist(f"{prefix}_{field}") for field in fields]
    entries = []
    for values in zip(*columns):
        entry = {field: value.strip().replace("\r\n", "\n") for field, value in zip(fields, values)}
        if any(entry.values()):
            entries.append(entry)
    return entries


def short_text(field):
    """One short box from a form, tidied and cut to a sensible length."""
    return " ".join(request.form.get(field, "").split())[:120]


def cv_from_form():
    """Turn the filled-in form back into a CV."""
    cv = {field: request.form.get(field, "").strip().replace("\r\n", "\n") for field in SIMPLE_FIELDS}
    cv["jobs"] = read_group("job", JOB_FIELDS)
    cv["education"] = read_group("edu", EDUCATION_FIELDS)
    return cv


@app.route("/")
def editor():
    """Show the form, filled in with whatever is saved. New here? Go to the start page."""
    if not CV_FILE.exists() and not request.args.get("new"):
        return redirect(url_for("start"))
    return render_template("editor.html", cv=load_cv(), saved=request.args.get("saved"))


@app.route("/start")
def start():
    """Two choices: import a CV you already have, or fill in the form."""
    return render_template("start.html", has_cv=CV_FILE.exists())


@app.route("/import", methods=["POST"])
def import_file():
    """Read the uploaded CV and show it in the form. Nothing is saved until you click Save."""
    file = request.files.get("cv_file")
    try:
        if not file or not file.filename:
            raise ImportProblem("Please choose a file first.")
        cv = import_cv(file.stream, file.filename)
    except ImportProblem as problem:
        return render_template("start.html", has_cv=CV_FILE.exists(), problem=problem), 400
    return render_template("editor.html", cv=cv, imported=True)


@app.errorhandler(413)
def too_big(error):
    """Runs when someone uploads a file over the size limit."""
    problem = "That file is too big. The limit is 5 MB."
    return render_template("start.html", has_cv=CV_FILE.exists(), problem=problem), 413


@app.route("/save", methods=["POST"])
def save():
    """Runs when you click Save."""
    save_cv(cv_from_form())
    return redirect(url_for("editor", saved=1))


@app.route("/job-match", methods=["GET", "POST"])
def job_match():
    """Paste a job spec (GET shows the box, POST checks it) and get an honest answer."""
    if not CV_FILE.exists():
        return render_template("start.html", has_cv=False,
                               problem="Add your CV first, then we can compare it with a job.")
    spec = request.form.get("spec", "").strip()[:20000]
    result, used_ai = check_job(load_cv(), spec) if spec else (None, False)
    return render_template("job_match.html", spec=spec, result=result, used_ai=used_ai)


@app.route("/tailor", methods=["GET", "POST"])
def tailor():
    """Make a copy of the CV for one job. The saved CV is not changed."""
    spec = request.form.get("spec", "").strip()[:20000]
    if not spec or not CV_FILE.exists():
        return redirect(url_for("job_match"))
    result = tailor_cv(load_cv(), spec)
    return render_template("tailor.html", cv=result["cv"], result=result, layouts=LAYOUTS, token=uuid.uuid4().hex)


@app.route("/export/<kind>", methods=["POST"])
def export(kind):
    """Turn what is in the form right now into a Word or PDF file, and add the job to My applications."""
    layout = request.form.get("layout", "standard")
    token = request.form.get("token", "")
    if kind not in BUILDERS or layout not in LAYOUTS or not token:
        abort(404)
    cv = cv_from_form()
    job_title, company = short_text("job_title"), short_text("company")
    file = BUILDERS[kind](cv, layout)
    applications.remember_cv(token, job_title, company, layout, cv)
    return send_file(file, as_attachment=True, download_name=file_name(cv, job_title, kind))


@app.route("/applications")
def my_applications():
    """The list of jobs with the counters on top."""
    return render_template("applications.html", jobs=applications.all_jobs(), counts=applications.count(),
                           statuses=applications.STATUSES)


@app.route("/applications/add", methods=["POST"])
def add_application():
    """Add a job by hand."""
    status = request.form.get("status")
    if status not in applications.STATUSES or not short_text("job_title"):
        abort(400)
    applications.add_job(short_text("job_title"), short_text("company"), status)
    return redirect(url_for("my_applications"))


@app.route("/applications/<int:number>/status", methods=["POST"])
def change_status(number):
    """Runs when you click Applied, Hired or Rejected."""
    status = request.form.get("status")
    if status not in applications.STATUSES:
        abort(400)
    applications.set_status(number, status)
    return redirect(url_for("my_applications", _anchor=f"job-{number}"))


@app.route("/applications/<int:number>/remove", methods=["POST"])
def remove_job(number):
    applications.remove(number)
    return redirect(url_for("my_applications"))


@app.route("/applications/<int:number>/cv/<kind>")
def download_again(number, kind):
    """Download the CV you made for a job again, exactly as it was."""
    found = applications.saved_cv(number)
    if kind not in BUILDERS or not found:
        abort(404)
    cv, job = found
    return send_file(BUILDERS[kind](cv, job["layout"]), as_attachment=True,
                     download_name=file_name(cv, job["job_title"], kind))


@app.route("/<page>")
def coming_soon(page):
    """Placeholder for the menu items we have not built yet."""
    if page not in COMING_SOON:
        abort(404)
    title, description = COMING_SOON[page]
    return render_template("coming_soon.html", page=page, title=title, description=description)


if __name__ == "__main__":
    app.run(debug=True)
