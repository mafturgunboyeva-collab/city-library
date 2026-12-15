"""The borrow and return functions that run inside a Firestore transaction,
tested with small stand-ins for a transaction and document references."""
import pytest

import firestore


class Snapshot:
    def __init__(self, data):
        self._data = data

    @property
    def exists(self):
        return self._data is not None

    def to_dict(self):
        return dict(self._data)


class Ref:
    def __init__(self, store, doc_id):
        self.store, self.id = store, doc_id

    def get(self, transaction=None):
        assert transaction is not None, "reads must go through the transaction"
        return Snapshot(self.store.get(self.id))


class Collection:
    def __init__(self, store):
        self.store = store

    def document(self, doc_id):
        return Ref(self.store, doc_id)


class Transaction:
    def __init__(self):
        self.writes = []

    def set(self, ref, data):
        self.writes.append(("set", ref.id, data))
        ref.store[ref.id] = dict(data)

    def update(self, ref, data):
        self.writes.append(("update", ref.id, data))
        ref.store[ref.id].update(data)


def setup():
    books = {"b1": {"title": "Dune", "status": "available"}}
    loans = {}
    return books, loans, Ref(books, "b1"), Ref(loans, "l1"), Collection(loans)


def test_borrow_writes_loan_and_book():
    books, loans, book_ref, loan_ref, _ = setup()
    firestore.borrow_in_transaction(Transaction(), book_ref, loan_ref, "Ann", "2026-12-15", "2026-12-29")
    assert books["b1"]["status"] == "borrowed" and books["b1"]["loanId"] == "l1"
    assert loans["l1"]["bookTitle"] == "Dune" and loans["l1"]["returnedDate"] is None


def test_borrow_refuses_borrowed_book_and_writes_nothing():
    books, loans, book_ref, loan_ref, _ = setup()
    books["b1"]["status"] = "borrowed"
    tx = Transaction()
    with pytest.raises(firestore.LoanStateError):
        firestore.borrow_in_transaction(tx, book_ref, loan_ref, "Ann", "2026-12-15", "2026-12-29")
    assert tx.writes == []


def test_book_without_status_counts_as_available():
    books, loans, book_ref, loan_ref, _ = setup()
    del books["b1"]["status"]
    firestore.borrow_in_transaction(Transaction(), book_ref, loan_ref, "Ann", "2026-12-15", "2026-12-29")
    assert books["b1"]["status"] == "borrowed"


def test_missing_book():
    books, loans, _, loan_ref, _ = setup()
    with pytest.raises(firestore.BookNotFound):
        firestore.borrow_in_transaction(Transaction(), Ref(books, "nope"), loan_ref, "Ann", "a", "b")


def test_return_closes_loan():
    books, loans, book_ref, loan_ref, loan_collection = setup()
    firestore.borrow_in_transaction(Transaction(), book_ref, loan_ref, "Ann", "2026-12-15", "2026-12-29")
    firestore.return_in_transaction(Transaction(), book_ref, loan_collection, "2026-12-20")
    assert books["b1"]["status"] == "available" and books["b1"]["borrower"] is None
    assert loans["l1"]["returnedDate"] == "2026-12-20"


def test_return_refuses_available_book():
    books, loans, book_ref, _, loan_collection = setup()
    tx = Transaction()
    with pytest.raises(firestore.LoanStateError):
        firestore.return_in_transaction(tx, book_ref, loan_collection, "2026-12-20")
    assert tx.writes == []


def test_reads_happen_before_writes():
    """Firestore transactions require every read before the first write."""
    books, loans, book_ref, loan_ref, _ = setup()
    order = []
    original_get = Ref.get

    def tracking_get(self, transaction=None):
        order.append("read")
        return original_get(self, transaction)

    class TrackingTx(Transaction):
        def set(self, ref, data):
            order.append("write")
            super().set(ref, data)

        def update(self, ref, data):
            order.append("write")
            super().update(ref, data)

    Ref.get = tracking_get
    try:
        firestore.borrow_in_transaction(TrackingTx(), book_ref, loan_ref, "Ann", "a", "b")
    finally:
        Ref.get = original_get
    assert order[0] == "read" and "read" not in order[1:]


def test_newest_first():
    loans = [{"id": "a", "borrowedDate": "2026-12-01"}, {"id": "b", "borrowedDate": "2026-12-10"}]
    assert [l["id"] for l in firestore._newest_first(loans)] == ["b", "a"]
