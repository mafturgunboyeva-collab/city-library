# Copyright 2019 Google LLC
# Changes copyright 2026 for City Library (borrowing, returns, loans,
# search, validation, error pages, new design).
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import logging
import os
import re
import secrets
from datetime import date

from flask import Flask, abort, flash, redirect, render_template, request, url_for
from google.api_core.exceptions import GoogleAPICallError
from google.auth.exceptions import GoogleAuthError

import firestore
import storage
import validation

app = Flask(__name__)
# Flask signs session cookies (used for flash messages) with SECRET_KEY.
# Set FLASK_SECRET_KEY on Cloud Run; locally a random key is fine.
app.config.update(
    SECRET_KEY=os.environ.get("FLASK_SECRET_KEY") or secrets.token_hex(32),
    MAX_CONTENT_LENGTH=8 * 1024 * 1024,
)

ON_CLOUD_RUN = bool(os.environ.get("K_SERVICE"))   # Cloud Run sets K_SERVICE

logging.basicConfig(level=logging.INFO)
if ON_CLOUD_RUN:
    # Only on Cloud Run: locally this would crash without Google credentials.
    try:
        import google.cloud.logging
        google.cloud.logging.Client().setup_logging()
    except Exception:  # logging must never stop the app from starting
        logging.exception("Could not set up Cloud Logging")

STATUS_FILTERS = ("all", "available", "borrowed", "overdue")
_DOC_ID = re.compile(r"^[A-Za-z0-9_-]{1,100}$")


def today():
    """Wrapped so tests can pin the date."""
    return date.today()


def load_book(book_id):
    if not _DOC_ID.match(book_id):
        abort(404)
    book = firestore.read(book_id)
    if book is None:
        abort(404)
    return book


def mark_overdue(book, now):
    book["overdue"] = (book.get("status") == "borrowed"
                       and validation.is_overdue(book.get("dueDate"), now))
    return book


# ---------- pages ----------

@app.route("/")
def list_books():
    now = today()
    query = (request.args.get("q") or "").strip()
    status = request.args.get("status", "all")
    if status not in STATUS_FILTERS:
        status = "all"

    books = [mark_overdue(book, now) for book in firestore.list_books()]
    counts = {
        "total": len(books),
        "available": sum(book["status"] != "borrowed" for book in books),
        "borrowed": sum(book["status"] == "borrowed" for book in books),
        "overdue": sum(book["overdue"] for book in books),
    }

    if query:
        needle = query.lower()
        books = [book for book in books
                 if needle in book.get("title", "").lower() or needle in book.get("author", "").lower()]
    if status == "available":
        books = [book for book in books if book["status"] != "borrowed"]
    elif status == "borrowed":
        books = [book for book in books if book["status"] == "borrowed"]
    elif status == "overdue":
        books = [book for book in books if book["overdue"]]

    return render_template("list.html", books=books, counts=counts, query=query,
                           status=status, active="books")


@app.route("/books/<book_id>")
def view(book_id):
    book = mark_overdue(load_book(book_id), today())
    return render_view(book)


def render_view(book, loan_values=None, loan_errors=None, status_code=200):
    now = today()
    loans = firestore.loans_for_book(book["id"])
    for loan in loans:
        loan["overdue"] = validation.is_overdue(loan.get("dueDate"), now, bool(loan.get("returnedDate")))
    return render_template(
        "view.html", book=book, loans=loans,
        loan_values=loan_values or {"days": str(validation.DEFAULT_LOAN_DAYS)},
        loan_errors=loan_errors or {},
        confirm_delete=request.args.get("confirm_delete") == "1",
        active="books",
    ), status_code


def save_book_form(book=None):
    """Shared by add and edit. Returns a response."""
    data, errors = validation.validate_book(request.form, today())
    image = request.files.get("image")
    has_image = bool(image and image.filename)
    if has_image:
        message = validation.validate_image_filename(image.filename)
        if message:
            errors["image"] = message

    action = "Edit" if book else "Add"
    if errors:
        flash("Please fix the highlighted fields.", "danger")
        return render_template("form.html", action=action, book=book or {},
                               values=request.form, errors=errors, active="add"), 400

    if has_image:
        try:
            data["imageUrl"] = storage.upload_file(image.read(), image.filename, image.content_type)
        except storage.StorageConfigError as err:
            errors["image"] = str(err)
            return render_template("form.html", action=action, book=book or {},
                                   values=request.form, errors=errors, active="add"), 503

    if book:
        saved = firestore.update(data, book["id"])
        flash(f"Saved changes to “{saved['title']}”.", "success")
    else:
        saved = firestore.create(data)
        flash(f"Added “{saved['title']}” to the library.", "success")
    return redirect(url_for("view", book_id=saved["id"]))


@app.route("/books/add", methods=["GET", "POST"])
def add():
    if request.method == "POST":
        return save_book_form()
    return render_template("form.html", action="Add", book={}, values={}, errors={}, active="add")


@app.route("/books/<book_id>/edit", methods=["GET", "POST"])
def edit(book_id):
    book = load_book(book_id)
    if request.method == "POST":
        return save_book_form(book)
    return render_template("form.html", action="Edit", book=book, values=book, errors={}, active="books")


@app.post("/books/<book_id>/delete")
def delete(book_id):
    book = load_book(book_id)
    if book["status"] == "borrowed":
        flash("This book is borrowed. Return it before deleting it.", "danger")
        return redirect(url_for("view", book_id=book_id))
    firestore.delete(book_id)
    flash(f"Deleted “{book['title']}”.", "success")
    return redirect(url_for("list_books"))


@app.post("/books/<book_id>/borrow")
def borrow(book_id):
    book = mark_overdue(load_book(book_id), today())
    data, errors = validation.validate_loan(request.form, today())
    if errors:
        flash("Please fix the borrowing form.", "danger")
        return render_view(book, loan_values=request.form, loan_errors=errors, status_code=400)
    try:
        firestore.borrow(book_id, data["borrower"], data["borrowedDate"], data["dueDate"])
    except firestore.BookNotFound:
        abort(404)
    except firestore.LoanStateError as err:
        flash(str(err), "danger")
        return redirect(url_for("view", book_id=book_id))
    flash(f"Lent to {data['borrower']}. Due back {data['dueDate']}.", "success")
    return redirect(url_for("view", book_id=book_id))


@app.post("/books/<book_id>/return")
def return_book(book_id):
    load_book(book_id)
    try:
        firestore.return_book(book_id, today().isoformat())
    except firestore.BookNotFound:
        abort(404)
    except firestore.LoanStateError as err:
        flash(str(err), "danger")
        return redirect(url_for("view", book_id=book_id))
    flash("Book returned. It is available again.", "success")
    return redirect(url_for("view", book_id=book_id))


@app.route("/loans")
def loans():
    now = today()
    all_loans = firestore.list_loans()
    for loan in all_loans:
        loan["overdue"] = validation.is_overdue(loan.get("dueDate"), now, bool(loan.get("returnedDate")))
    return render_template("loans.html", loans=all_loans, active="loans")


# ---------- error pages ----------

def error_page(code, title, message):
    return render_template("error.html", code=code, title=title, message=message, active=None), code


@app.errorhandler(404)
def not_found(err):
    return error_page(404, "Page not found", "That book or page does not exist. It may have been deleted.")


@app.errorhandler(405)
def method_not_allowed(err):
    return error_page(405, "Not allowed", "That action has to be done with the buttons on the page.")


@app.errorhandler(413)
def too_large(err):
    return error_page(413, "File too large", "Cover images can be at most 8 MB.")


@app.errorhandler(GoogleAPICallError)
@app.errorhandler(GoogleAuthError)   # missing or invalid Google credentials
def cloud_error(err):
    logging.error("Google Cloud error: %s", err)
    return error_page(503, "Service unavailable",
                      "The library database is not reachable right now. Please try again in a minute.")


@app.errorhandler(500)
def server_error(err):
    if ON_CLOUD_RUN:
        try:
            from google.cloud import error_reporting
            error_reporting.Client().report_exception(
                http_context=error_reporting.build_flask_context(request))
        except Exception:
            logging.exception("Could not send the error to Error Reporting")
    return error_page(500, "Something went wrong",
                      "An unexpected error happened on our side. It has been logged.")


# Used only when running locally. On Cloud Run, gunicorn runs the app.
if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 8080)), debug=True)
