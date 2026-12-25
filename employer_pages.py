"""The web pages for employer reviews. A 'blueprint' is Flask's way of keeping a group of pages in its own file."""
from flask import Blueprint, abort, current_app, redirect, render_template, request, session, url_for

import reviews
from codes import CodeProblem, check_code, fingerprint, new_code, send_code
from reviews import RATINGS, ReviewProblem
from work_email import EmailProblem, company_domain

pages = Blueprint("employers", __name__, url_prefix="/employers")


def words(field, limit):
    return request.form.get(field, "").strip().replace("\r\n", "\n")[:limit]


@pages.route("")
def home():
    """All reviewed companies, with a search box."""
    search = request.args.get("search", "").strip()[:100]
    return render_template("employers.html", companies=reviews.companies(search), search=search,
                           removed=request.args.get("removed"))


@pages.route("/company/<domain>")
def company(domain):
    found = reviews.company(domain)
    if not found:
        abort(404)
    return render_template("company.html", company=found[0], reviews=found[1], ratings=RATINGS)


@pages.route("/review", methods=["GET", "POST"])
def review():
    """Step 1: say which company and give a work email. We send a code to it."""
    problem = None
    if request.method == "POST":
        email, name = words("email", 200).lower(), " ".join(words("company", 100).split())
        try:
            domain = company_domain(email)
            if not name:
                raise ReviewProblem("Please fill in the company name.")
            person = fingerprint(email)
            emailed = send_code(email, new_code(person), testing=current_app.debug)
            # The first review of a domain sets its name, so everyone's reviews end up together
            session["review"] = {"person": person, "domain": domain, "confirmed": False, "emailed": emailed,
                                 "company": reviews.company_name(domain) or name}
            return redirect(url_for("employers.code"))
        except (CodeProblem, EmailProblem, ReviewProblem) as error:
            problem = error
    return render_template("review_start.html", problem=problem, form=request.form)


@pages.route("/review/code", methods=["GET", "POST"])
def code():
    """Step 2: type in the code."""
    details, problem = session.get("review"), None
    if not details:
        return redirect(url_for("employers.review"))
    if request.method == "POST":
        try:
            if check_code(details["person"], words("code", 20)):
                session["review"] = dict(details, confirmed=True)
                return redirect(url_for("employers.write"))
            problem = "That's not the right code. Please check it and try again."
        except CodeProblem as error:
            problem = error
    return render_template("code.html", problem=problem, emailed=details["emailed"],
                           sent_to=f"your address at {details['domain']}", again=url_for("employers.review"))


@pages.route("/review/write", methods=["GET", "POST"])
def write():
    """Step 3: write the review, with a name or without one."""
    details, problem = session.get("review"), None
    if not details or not details["confirmed"]:
        return redirect(url_for("employers.review"))
    if reviews.has_reviewed(details["person"]):
        session.pop("review")
        return render_template("review_done.html", already=details)
    if request.method == "POST":
        try:
            shown = request.form.get("show") == "name"
            name = " ".join(words("name", 80).split()) if shown else ""
            if shown and not name:
                raise ReviewProblem("Please fill in your name, or choose to stay anonymous.")
            if not request.form.get("honest"):
                raise ReviewProblem("Please tick the box to confirm your review is honest and names nobody.")
            scores = {key: int(request.form.get(key, "0")) if request.form.get(key, "").isdecimal() else 0 for key in RATINGS}
            key = reviews.publish(details["person"], details["domain"], details["company"], scores,
                                  words("good", 1500), words("better", 1500), name,
                                  " ".join(words("job_title", 80).split()) if shown else "")
            session.pop("review")
            return render_template("review_done.html", key=key, details=details)
        except ReviewProblem as error:
            problem = error
    return render_template("review_write.html", details=details, problem=problem, form=request.form, ratings=RATINGS)


@pages.route("/remove", methods=["POST"])
def remove():
    """Remove your own review with the key you got when you wrote it."""
    return redirect(url_for("employers.home", removed="yes" if reviews.remove_review(words("key", 60)) else "no"))
