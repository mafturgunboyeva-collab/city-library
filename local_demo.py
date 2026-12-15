"""Run City Library on your laptop with no Google Cloud account.

    python local_demo.py        then open http://127.0.0.1:8080

Data is kept in memory with a few sample books and is lost when you stop it.
The tests use the same in-memory store.
"""
import itertools
import os
from datetime import date, timedelta

import firestore
import storage

class FakeStore:
    def __init__(self):
        self.books = {}
        self.loans = {}
        self.ids = itertools.count(1)
        self.uploads = []

    def _copy(self, book_id):
        book = self.books.get(book_id)
        if book is None:
            return None
        data = dict(book, id=book_id)
        data.setdefault("status", "available")
        return data

    # same functions and behaviour as firestore.py
    def list_books(self):
        return sorted((self._copy(i) for i in self.books), key=lambda b: b["title"])

    def read(self, book_id):
        return self._copy(book_id)

    def create(self, data):
        book_id = f"book{next(self.ids)}"
        self.books[book_id] = dict(data, status="available", borrower=None,
                                   borrowedDate=None, dueDate=None, loanId=None)
        return self._copy(book_id)

    def update(self, data, book_id):
        self.books[book_id].update(data)            # merge, like set(merge=True)
        return self._copy(book_id)

    def delete(self, book_id):
        self.books.pop(book_id, None)

    def borrow(self, book_id, borrower, borrowed_date, due_date):
        if book_id not in self.books:
            raise firestore.BookNotFound()
        book = self.books[book_id]
        if book.get("status", "available") == "borrowed":
            raise firestore.LoanStateError("This book is already borrowed.")
        loan_id = f"loan{next(self.ids)}"
        self.loans[loan_id] = {"bookId": book_id, "bookTitle": book["title"], "borrower": borrower,
                               "borrowedDate": borrowed_date, "dueDate": due_date, "returnedDate": None}
        book.update(status="borrowed", borrower=borrower, borrowedDate=borrowed_date,
                    dueDate=due_date, loanId=loan_id)

    def return_book(self, book_id, returned_date):
        if book_id not in self.books:
            raise firestore.BookNotFound()
        book = self.books[book_id]
        if book.get("status", "available") != "borrowed":
            raise firestore.LoanStateError("This book is not borrowed, so it cannot be returned.")
        self.loans[book["loanId"]]["returnedDate"] = returned_date
        book.update(status="available", borrower=None, borrowedDate=None, dueDate=None, loanId=None)

    def list_loans(self):
        return firestore._newest_first(dict(loan, id=i) for i, loan in self.loans.items())

    def loans_for_book(self, book_id):
        return [loan for loan in self.list_loans() if loan["bookId"] == book_id]

    def upload_file(self, data, filename, content_type):
        self.uploads.append(filename)
        return f"https://storage.googleapis.com/test-bucket/covers/{len(self.uploads)}.png"




def install(fake):
    """Point the app's data and upload functions at the in-memory store."""
    for name in ("list_books", "read", "create", "update", "delete", "borrow",
                 "return_book", "list_loans", "loans_for_book"):
        setattr(firestore, name, getattr(fake, name))
    storage.upload_file = fake.upload_file


def seed(fake, today):
    samples = [
        ("Dune", "Frank Herbert", "1965", "9780441172719", "A desert planet, a powerful family and a fight over the most valuable spice in the universe."),
        ("Pride and Prejudice", "Jane Austen", "1813", "", "Elizabeth Bennet and Mr Darcy misjudge each other in a story about manners and marriage."),
        ("Sapiens", "Yuval Noah Harari", "2011", "", "A short history of humankind."),
        ("The Little Prince", "Antoine de Saint-Exup\u00e9ry", "1943", "", ""),
        ("Clean Code", "Robert C. Martin", "2008", "9780132350884", "A handbook of agile software craftsmanship."),
        ("Norwegian Wood", "Haruki Murakami", "1987", "", ""),
    ]
    ids = {}
    for title, author, year, isbn, description in samples:
        book = fake.create({"title": title, "author": author, "publishedDate": year,
                            "isbn": isbn, "description": description})
        ids[title] = book["id"]
    d = lambda n: (today + timedelta(days=n)).isoformat()
    fake.borrow(ids["Dune"], "Maftun Karimova", d(-3), d(11))
    fake.borrow(ids["Sapiens"], "Ali Valiyev", d(-20), d(-6))            # overdue
    fake.borrow(ids["Clean Code"], "Kim Minji", d(-15), d(-1))
    fake.return_book(ids["Clean Code"], d(-2))


if __name__ == "__main__":
    import main
    store = FakeStore()
    install(store)
    seed(store, main.today())
    print("City Library demo running at http://127.0.0.1:8080  (in-memory data, no Google Cloud)")
    main.app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 8080)), debug=False)
