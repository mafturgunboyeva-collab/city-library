# Copyright 2026. Part of City Library, based on Google's Bookshelf sample
# (https://github.com/GoogleCloudPlatform/getting-started-python, Apache-2.0).
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0

"""Input checks for every form in the app.

Plain functions only: no Flask and no Google imports, so the rules can be
unit tested on their own. Each validate_* function returns
(clean_data, errors), where errors maps a field name to a message.
"""
import re
from datetime import date, timedelta

TITLE_MAX = 150
AUTHOR_MAX = 100
DESCRIPTION_MAX = 2000
BORROWER_MIN = 2
BORROWER_MAX = 60
LOAN_DAYS_MIN = 1
LOAN_DAYS_MAX = 30
DEFAULT_LOAN_DAYS = 14
ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "gif"}
NAME_PUNCTUATION = {" ", "-", "'", "’"}  # space, hyphen, apostrophe, typographic apostrophe

_YEAR = re.compile(r"^[0-9]{4}$")
_FULL_DATE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
_ISBN13 = re.compile(r"^[0-9]{13}$")
_ISBN10 = re.compile(r"^[0-9]{9}[0-9X]$")


def _text(form, name):
    value = form.get(name) or ""
    return value.strip()


def validate_book(form, today):
    """Check the add/edit book form."""
    errors = {}

    title = _text(form, "title")
    if not title:
        errors["title"] = "Title is required."
    elif len(title) > TITLE_MAX:
        errors["title"] = f"Title can be at most {TITLE_MAX} characters (yours has {len(title)})."

    author = _text(form, "author")
    if not author:
        errors["author"] = "Author is required."
    elif len(author) > AUTHOR_MAX:
        errors["author"] = f"Author can be at most {AUTHOR_MAX} characters (yours has {len(author)})."

    published = _text(form, "publishedDate")
    if published:
        message = _check_published_date(published, today)
        if message:
            errors["publishedDate"] = message

    isbn_raw = _text(form, "isbn")
    isbn = re.sub(r"[\s-]", "", isbn_raw).upper()
    if isbn and not (_ISBN13.match(isbn) or _ISBN10.match(isbn)):
        errors["isbn"] = "ISBN must be 10 or 13 digits (ISBN-10 may end with X)."

    description = _text(form, "description")
    if len(description) > DESCRIPTION_MAX:
        errors["description"] = (f"Description can be at most {DESCRIPTION_MAX} characters "
                                 f"(yours has {len(description)}).")

    data = {
        "title": title,
        "author": author,
        "publishedDate": published,
        "isbn": isbn,
        "description": description,
    }
    return data, errors


def _check_published_date(value, today):
    if _YEAR.match(value):
        year = int(value)
        if year < 1000:
            return "Published year must be a 4-digit year from 1000."
        if year > today.year:
            return "Published date cannot be in the future."
        return None
    if _FULL_DATE.match(value):
        try:
            when = date.fromisoformat(value)
        except ValueError:
            return "Published date is not a real date."
        if when > today:
            return "Published date cannot be in the future."
        return None
    return "Published date must look like 2024 or 2024-05-31."


def validate_image_filename(filename):
    """Return an error message, or None if the file name is acceptable.
    An empty name means no file was chosen, which is fine."""
    if not filename:
        return None
    if "." not in filename:
        return "Cover must be a PNG, JPG or GIF file."
    extension = filename.rsplit(".", 1)[1].lower()
    if extension not in ALLOWED_IMAGE_EXTENSIONS:
        return "Cover must be a PNG, JPG or GIF file."
    return None


def image_extension(filename):
    return filename.rsplit(".", 1)[1].lower()


def validate_loan(form, today):
    """Check the borrow form."""
    errors = {}

    borrower = " ".join(_text(form, "borrower").split())  # collapse repeated spaces
    if len(borrower) < BORROWER_MIN or len(borrower) > BORROWER_MAX:
        errors["borrower"] = f"Borrower name must be {BORROWER_MIN} to {BORROWER_MAX} characters."
    elif not borrower[0].isalpha() or not all(ch.isalpha() or ch in NAME_PUNCTUATION
                                              for ch in borrower):
        errors["borrower"] = "Borrower name can only contain letters, spaces, hyphens and apostrophes."

    days_raw = _text(form, "days")
    days = None
    if not days_raw.isdecimal():
        errors["days"] = f"Loan length must be a whole number from {LOAN_DAYS_MIN} to {LOAN_DAYS_MAX}."
    else:
        days = int(days_raw)
        if not LOAN_DAYS_MIN <= days <= LOAN_DAYS_MAX:
            errors["days"] = f"Loan length must be from {LOAN_DAYS_MIN} to {LOAN_DAYS_MAX} days."

    data = {"borrower": borrower, "days": days}
    if not errors:
        data["borrowedDate"] = today.isoformat()
        data["dueDate"] = (today + timedelta(days=days)).isoformat()
    return data, errors


def is_overdue(due_date, today, returned=False):
    """True when a loan is still open and its due date has passed."""
    return bool(due_date) and not returned and due_date < today.isoformat()
