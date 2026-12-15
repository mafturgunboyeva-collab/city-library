from datetime import date

import pytest

import validation as v

TODAY = date(2026, 12, 15)
GOOD = {"title": "Dune", "author": "Frank Herbert"}


def book(**changes):
    return v.validate_book({**GOOD, **changes}, TODAY)


def test_valid_minimum_book():
    data, errors = book()
    assert errors == {}
    assert data == {"title": "Dune", "author": "Frank Herbert", "publishedDate": "",
                    "isbn": "", "description": ""}


def test_spaces_are_trimmed():
    data, errors = book(title="  Dune  ")
    assert errors == {} and data["title"] == "Dune"


@pytest.mark.parametrize("field", ["title", "author"])
def test_required_fields(field):
    _, errors = book(**{field: "   "})
    assert field in errors


def test_length_limits():
    assert "title" in book(title="x" * 151)[1]
    assert "title" not in book(title="x" * 150)[1]
    assert "author" in book(author="x" * 101)[1]
    assert "description" in book(description="x" * 2001)[1]
    assert "description" not in book(description="x" * 2000)[1]


@pytest.mark.parametrize("value", ["2024", "2024-02-29", "1851", "2026-12-15"])
def test_published_date_ok(value):
    assert "publishedDate" not in book(publishedDate=value)[1]


@pytest.mark.parametrize("value", ["2027", "2026-12-16", "2023-02-29", "2024-13-01", "24", "May 2024", "0999"])
def test_published_date_bad(value):
    assert "publishedDate" in book(publishedDate=value)[1]


@pytest.mark.parametrize("value,clean", [("978-0-441-17271-9", "9780441172719"),
                                         ("0 441 17271 7", "0441172717"),
                                         ("030640615x", "030640615X")])
def test_isbn_ok(value, clean):
    data, errors = book(isbn=value)
    assert errors == {} and data["isbn"] == clean


@pytest.mark.parametrize("value", ["12345", "97804411727190", "X306406152", "abcdefghij"])
def test_isbn_bad(value):
    assert "isbn" in book(isbn=value)[1]


@pytest.mark.parametrize("name,ok", [("", True), ("cover.png", True), ("COVER.JPG", True),
                                     ("a.gif", True), ("a.jpeg", True), ("notes.pdf", False),
                                     ("image", False), ("evil.png.exe", False)])
def test_image_names(name, ok):
    assert (v.validate_image_filename(name) is None) == ok


def loan(**form):
    return v.validate_loan({"borrower": "Maftun Karimova", "days": "14", **form}, TODAY)


def test_valid_loan():
    data, errors = loan()
    assert errors == {}
    assert data == {"borrower": "Maftun Karimova", "days": 14,
                    "borrowedDate": "2026-12-15", "dueDate": "2026-12-29"}


@pytest.mark.parametrize("name", ["Anne-Marie O'Neil", "김민지", "Jo", "Ana   Lima"])
def test_borrower_names_ok(name):
    assert loan(borrower=name)[1] == {}


@pytest.mark.parametrize("name", ["J", "x" * 61, "R2D2", "Ann!", "-Ann", "   "])
def test_borrower_names_bad(name):
    assert "borrower" in loan(borrower=name)[1]


@pytest.mark.parametrize("days", ["0", "31", "-1", "abc", "", "2.5"])
def test_loan_days_bad(days):
    assert "days" in loan(days=days)[1]


def test_loan_days_edges():
    assert loan(days="1")[0]["dueDate"] == "2026-12-16"
    assert loan(days="30")[0]["dueDate"] == "2027-01-14"


def test_is_overdue():
    assert v.is_overdue("2026-12-14", TODAY)
    assert not v.is_overdue("2026-12-15", TODAY)
    assert not v.is_overdue("2026-12-14", TODAY, returned=True)
    assert not v.is_overdue(None, TODAY)
