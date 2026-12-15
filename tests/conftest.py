"""Shared test setup: an in-memory stand-in for Firestore and Cloud Storage,
so the tests need no Google account and no internet."""
import os
import sys
from datetime import date

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import firestore  # noqa: E402
import main  # noqa: E402
import storage  # noqa: E402
from local_demo import FakeStore  # noqa: E402

TODAY = date(2026, 12, 15)


@pytest.fixture
def store(monkeypatch):
    fake = FakeStore()
    for name in ("list_books", "read", "create", "update", "delete", "borrow",
                 "return_book", "list_loans", "loans_for_book"):
        monkeypatch.setattr(firestore, name, getattr(fake, name))
    monkeypatch.setattr(storage, "upload_file", fake.upload_file)
    monkeypatch.setattr(main, "today", lambda: TODAY)
    return fake


@pytest.fixture
def client(store):
    main.app.config["TESTING"] = True
    return main.app.test_client()


@pytest.fixture
def add_book(client, store):
    def _add(title="Dune", author="Frank Herbert", **extra):
        data = {"title": title, "author": author, **extra}
        response = client.post("/books/add", data=data)
        assert response.status_code == 302, response.data
        client.get(response.headers["Location"])     # show the "Added" message, like a browser would
        return response.headers["Location"].rsplit("/", 1)[1]
    return _add
