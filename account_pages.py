"""The web pages for signing up, logging in and looking after your account."""
import time

from flask import Blueprint, current_app, g, redirect, render_template, request, session, url_for

import accounts
from accounts import AccountProblem
from codes import CodeProblem, check_code, fingerprint, new_code, send_code
from settings import anyone_can_join

pages = Blueprint("account", __name__)

# Everyone can open these without logging in. Every other page needs an account.
OPEN = {"account.login", "account.join", "account.forgot", "account.code", "account.password", "static",
        "team.invited", "team.code", "team.write", "team.remove_review", "team.shared", "privacy"}


@pages.before_app_request
def who_is_this():
    """Runs before every page: finds out who is logged in, and sends everyone else to the login page."""
    login = session.get("login")
    g.user = accounts.find_user(login["id"], login["key"]) if login else None
    # Employer reviews are public once the site is. While it's invite-only, you need an account to see them.
    g.reviews_open = bool(g.user) or anyone_can_join()
    is_open = request.endpoint in OPEN or (request.blueprint == "employers" and g.reviews_open)
    if not g.user and not is_open:
        return redirect(url_for("account.login"))


def start_login(user):
    session.clear()  # nothing from before the login carries over
    session.permanent = True
    session["login"] = {"id": user["id"], "key": user["login_key"]}


@pages.route("/login", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(url_for("editor"))
    problem = None
    if request.method == "POST":
        try:
            start_login(accounts.log_in(request.form.get("email", ""), request.form.get("password", "")))
            return redirect(url_for("editor"))
        except AccountProblem as error:
            problem = error
    return render_template("login.html", problem=problem, form=request.form)


def ask_for_email(new):
    """Step 1 of both signing up and choosing a new password: send a code to the email address."""
    problem = None
    if request.method == "POST":
        try:
            email = accounts.clean_email(request.form.get("email", ""))
            accounts.check_invited(email)
            emailed = send_code(email, new_code(fingerprint("account:" + email)), testing=current_app.debug)
            session["joining"] = {"email": email, "confirmed": 0, "emailed": emailed}
            return redirect(url_for("account.code"))
        except (AccountProblem, CodeProblem) as error:
            problem = error
    return render_template("join.html", new=new, problem=problem, form=request.form)


@pages.route("/join", methods=["GET", "POST"])
def join():
    return ask_for_email(new=True)


@pages.route("/forgot", methods=["GET", "POST"])
def forgot():
    return ask_for_email(new=False)


@pages.route("/join/code", methods=["GET", "POST"])
def code():
    """Step 2: type in the code."""
    joining, problem = session.get("joining"), None
    if not joining:
        return redirect(url_for("account.join"))
    if request.method == "POST":
        try:
            if check_code(fingerprint("account:" + joining["email"]), request.form.get("code", "")[:20]):
                session["joining"] = dict(joining, confirmed=int(time.time()))
                return redirect(url_for("account.password"))
            problem = "That's not the right code. Please check it and try again."
        except CodeProblem as error:
            problem = error
    return render_template("code.html", problem=problem, emailed=joining["emailed"], sent_to=joining["email"],
                           again=url_for("account.join"))


@pages.route("/join/password", methods=["GET", "POST"])
def password():
    """Step 3: choose a password. This makes the account, or updates the one that's already there."""
    joining, problem = session.get("joining"), None
    # Confirming your email counts for 15 minutes, so an old page can't be used to change a password later
    if not joining or time.time() - joining["confirmed"] > 15 * 60:
        return redirect(url_for("account.join"))
    if request.method == "POST":
        try:
            start_login(accounts.set_password(joining["email"], request.form.get("password", "")))
            return redirect(url_for("editor"))
        except AccountProblem as error:
            problem = error
    return render_template("password.html", problem=problem, email=joining["email"], shortest=accounts.SHORTEST)


@pages.route("/logout", methods=["POST"])
def logout():
    session.clear()
    answer = redirect(url_for("account.login"))
    answer.headers["Clear-Site-Data"] = '"cache"'  # so the next person on this computer can't press Back
    return answer


@pages.route("/account", methods=["GET", "POST"])
def account():
    """See your account, or delete it."""
    problem = None
    if request.method == "POST":
        try:
            accounts.delete_account(g.user, request.form.get("password", ""))
            session.clear()
            return render_template("login.html", deleted=True, form={})
        except AccountProblem as error:
            problem = error
    return render_template("account.html", problem=problem)
