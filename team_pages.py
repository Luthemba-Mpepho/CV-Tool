"""The web pages for teammate reviews: your own page, the invite your teammates open, and the one for employers."""
from flask import Blueprint, abort, current_app, g, redirect, render_template, request, session, url_for

import teammates
from accounts import load_cv
from codes import CodeProblem, check_code, fingerprint, new_code, send_code
from teammates import HOW, TeamProblem
from work_email import EmailProblem, company_domain

pages = Blueprint("team", __name__)


def one_line(field, limit=100):
    return " ".join(request.form.get(field, "").split())[:limit]


def paragraph(field, limit):
    return request.form.get(field, "").strip().replace("\r\n", "\n")[:limit]


def name_of(user_id):
    return (load_cv(user_id) or {}).get("name", "")


@pages.after_request
def keep_private(answer):
    """Ask Google and other search engines not to list these pages. They're for people with the link."""
    answer.headers["X-Robots-Tag"] = "noindex"
    return answer


# ---------- Your own page (you need to be logged in) ----------

@pages.route("/teammates", methods=["GET", "POST"])
def home():
    """Your projects and reviews. POST adds a project."""
    problem = None
    if request.method == "POST":
        try:
            teammates.add_project(g.user["id"], one_line("name"), one_line("company"), request.form.get("domain", "")[:200],
                                  paragraph("about", 500))
            return redirect(url_for("team.home"))
        except TeamProblem as error:
            problem = error
    return render_template("teammates.html", problem=problem, form=request.form, name=name_of(g.user["id"]),
                           projects=teammates.projects(g.user["id"]), totals=teammates.totals(g.user["id"]),
                           share=teammates.share_link(g.user["id"]))


@pages.route("/teammates/project/<int:number>/remove", methods=["POST"])
def remove_project(number):
    teammates.remove_project(g.user["id"], number)
    return redirect(url_for("team.home"))


@pages.route("/teammates/review/<int:number>", methods=["POST"])
def show_review(number):
    teammates.show_review(g.user["id"], number, request.form.get("show") == "yes")
    return redirect(url_for("team.home", _anchor=f"review-{number}"))


@pages.route("/teammates/share", methods=["POST"])
def share():
    teammates.share(g.user["id"], request.form.get("on") == "yes")
    return redirect(url_for("team.home"))


# ---------- What a teammate sees (no account needed) ----------

def open_invite(link):
    project = teammates.find_project(link)
    if not project:
        abort(404)
    return project, name_of(project["user_id"]) or "Someone you worked with"


@pages.route("/team/<link>", methods=["GET", "POST"])
def invited(link):
    """Step 1: the invite. They give their work email and we send a code to it."""
    project, name = open_invite(link)
    problem = None
    is_owner = bool(g.user) and g.user["id"] == project["user_id"]
    if request.method == "POST" and not is_owner:
        email = request.form.get("email", "").strip().lower()[:200]
        try:
            if company_domain(email) != project["domain"]:
                raise TeamProblem(f"Please use your work email at {project['company']}. It ends in @{project['domain']}.")
            person = fingerprint("team:" + email)
            emailed = send_code(email, new_code(person), testing=current_app.debug)
            session["team"] = {"link": link, "person": person, "confirmed": False, "emailed": emailed}
            return redirect(url_for("team.code", link=link))
        except (CodeProblem, EmailProblem, TeamProblem) as error:
            problem = error
    return render_template("team_invite.html", project=project, name=name, problem=problem, form=request.form,
                           is_owner=is_owner, removed=request.args.get("removed"))


def current_reviewer(link):
    details = session.get("team")
    return details if details and details["link"] == link else None


@pages.route("/team/<link>/code", methods=["GET", "POST"])
def code(link):
    """Step 2: type in the code."""
    project, _ = open_invite(link)
    details, problem = current_reviewer(link), None
    if not details:
        return redirect(url_for("team.invited", link=link))
    if request.method == "POST":
        try:
            if check_code(details["person"], request.form.get("code", "")[:20]):
                session["team"] = dict(details, confirmed=True)
                return redirect(url_for("team.write", link=link))
            problem = "That's not the right code. Please check it and try again."
        except CodeProblem as error:
            problem = error
    return render_template("code.html", problem=problem, emailed=details["emailed"],
                           sent_to=f"your address at {project['domain']}", again=url_for("team.invited", link=link))


@pages.route("/team/<link>/write", methods=["GET", "POST"])
def write(link):
    """Step 3: the stars and the words."""
    project, name = open_invite(link)
    details, problem = current_reviewer(link), None
    if not details or not details["confirmed"]:
        return redirect(url_for("team.invited", link=link))
    if teammates.has_reviewed(project["id"], details["person"]):
        session.pop("team")
        return render_template("team_done.html", project=project, name=name, key=None)
    if request.method == "POST":
        try:
            named = request.form.get("show") == "name"
            if named and not one_line("name", 80):
                raise TeamProblem("Please fill in your name, or choose not to show it.")
            rating = request.form.get("rating", "")
            key = teammates.add_review(project["id"], details["person"], int(rating) if rating in {*"12345"} else 0,
                                       request.form.get("how"), paragraph("words", 1500), one_line("name", 80) if named else "")
            session.pop("team")
            return render_template("team_done.html", project=project, name=name, key=key)
        except TeamProblem as error:
            problem = error
    return render_template("team_write.html", project=project, name=name, problem=problem, form=request.form, how=HOW)


@pages.route("/team/<link>/remove", methods=["POST"])
def remove_review(link):
    gone = teammates.remove_review(link, request.form.get("key", "")[:60])
    return redirect(url_for("team.invited", link=link, removed="yes" if gone else "no"))


# ---------- What an employer sees (no account needed) ----------

@pages.route("/reviews-of/<link>")
def shared(link):
    user_id = teammates.shared_by(link)
    if not user_id:
        abort(404)
    return render_template("team_shared.html", name=name_of(user_id) or "This person",
                           projects=teammates.projects(user_id, only_shown=True), totals=teammates.totals(user_id))
