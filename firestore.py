# Copyright 2019 Google LLC
# Changes copyright 2026 for City Library (borrowing, returns, loans).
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

"""Firestore data layer.

Collections:
  Book  one document per book (status "available" or "borrowed")
  Loan  one document per borrowing, with returnedDate set on return
"""
from google.cloud import firestore
from google.cloud.firestore_v1.base_query import FieldFilter

BOOKS = "Book"
LOANS = "Loan"

_client = None


class BookNotFound(Exception):
    """The book id does not exist."""


class LoanStateError(Exception):
    """Borrowing a borrowed book, or returning an available one."""


def _db():
    global _client
    if _client is None:
        _client = firestore.Client()
    return _client


def document_to_dict(doc):
    if not doc.exists:
        return None
    data = doc.to_dict()
    data["id"] = doc.id
    data.setdefault("status", "available")   # books made before borrowing existed
    return data


# ---------- books ----------

def list_books():
    """Every book, ordered by title. The project holds well under 200 books,
    so the whole list is loaded and search, filters and counts run on it."""
    docs = _db().collection(BOOKS).order_by("title").stream()
    return [document_to_dict(doc) for doc in docs]


def read(book_id):
    return document_to_dict(_db().collection(BOOKS).document(book_id).get())


def create(data):
    ref = _db().collection(BOOKS).document()
    record = dict(data)
    record.update({
        "status": "available",
        "borrower": None,
        "borrowedDate": None,
        "dueDate": None,
        "loanId": None,
        "createdAt": firestore.SERVER_TIMESTAMP,
    })
    ref.set(record)
    return read(ref.id)


def update(data, book_id):
    """merge=True changes only the fields given, so editing a book never
    wipes its status or borrower (the original sample replaced the whole
    document)."""
    ref = _db().collection(BOOKS).document(book_id)
    ref.set(data, merge=True)
    return read(book_id)


def delete(book_id):
    _db().collection(BOOKS).document(book_id).delete()


# ---------- loans ----------

def borrow_in_transaction(transaction, book_ref, loan_ref, borrower, borrowed_date, due_date):
    """Runs inside a Firestore transaction. Reads the current status first,
    so two people cannot borrow the same book at once."""
    snapshot = book_ref.get(transaction=transaction)
    if not snapshot.exists:
        raise BookNotFound()
    book = snapshot.to_dict()
    if book.get("status", "available") == "borrowed":
        raise LoanStateError("This book is already borrowed.")
    transaction.set(loan_ref, {
        "bookId": book_ref.id,
        "bookTitle": book.get("title", ""),
        "borrower": borrower,
        "borrowedDate": borrowed_date,
        "dueDate": due_date,
        "returnedDate": None,
        "createdAt": firestore.SERVER_TIMESTAMP,
    })
    transaction.update(book_ref, {
        "status": "borrowed",
        "borrower": borrower,
        "borrowedDate": borrowed_date,
        "dueDate": due_date,
        "loanId": loan_ref.id,
    })


def return_in_transaction(transaction, book_ref, loans, returned_date):
    """Runs inside a Firestore transaction. `loans` is the Loan collection."""
    snapshot = book_ref.get(transaction=transaction)
    if not snapshot.exists:
        raise BookNotFound()
    book = snapshot.to_dict()
    if book.get("status", "available") != "borrowed":
        raise LoanStateError("This book is not borrowed, so it cannot be returned.")
    transaction.update(book_ref, {
        "status": "available",
        "borrower": None,
        "borrowedDate": None,
        "dueDate": None,
        "loanId": None,
    })
    if book.get("loanId"):
        transaction.update(loans.document(book["loanId"]), {"returnedDate": returned_date})


def borrow(book_id, borrower, borrowed_date, due_date):
    db = _db()
    book_ref = db.collection(BOOKS).document(book_id)
    loan_ref = db.collection(LOANS).document()
    run = firestore.transactional(borrow_in_transaction)
    run(db.transaction(), book_ref, loan_ref, borrower, borrowed_date, due_date)


def return_book(book_id, returned_date):
    db = _db()
    book_ref = db.collection(BOOKS).document(book_id)
    run = firestore.transactional(return_in_transaction)
    run(db.transaction(), book_ref, db.collection(LOANS), returned_date)


def _loan_dict(doc):
    data = doc.to_dict()
    data["id"] = doc.id
    return data


def _newest_first(loans):
    return sorted(loans, key=lambda loan: (loan.get("borrowedDate") or "", loan["id"]), reverse=True)


def list_loans():
    return _newest_first(_loan_dict(doc) for doc in _db().collection(LOANS).stream())


def loans_for_book(book_id):
    query = _db().collection(LOANS).where(filter=FieldFilter("bookId", "==", book_id))
    return _newest_first(_loan_dict(doc) for doc in query.stream())
