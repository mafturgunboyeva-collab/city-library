import io


def test_empty_list(client):
    page = client.get("/")
    assert page.status_code == 200
    assert b"No books found." in page.data


def test_add_valid_book(client, store, add_book):
    book_id = add_book(title="Dune", author="Frank Herbert", isbn="978-0-441-17271-9")
    assert store.books[book_id]["isbn"] == "9780441172719"
    assert store.books[book_id]["status"] == "available"
    page = client.get(f"/books/{book_id}")
    assert b"Dune" in page.data and b"Available" in page.data


def test_add_invalid_book_saves_nothing(client, store):
    page = client.post("/books/add", data={"title": "", "author": "Someone", "isbn": "12345"})
    assert page.status_code == 400
    assert store.books == {}
    assert b"Title is required." in page.data
    assert b"ISBN must be 10 or 13 digits" in page.data
    assert b'value="Someone"' in page.data          # user's input kept


def test_cover_upload(client, store):
    data = {"title": "Dune", "author": "Frank Herbert",
            "image": (io.BytesIO(b"fake image"), "dune.png")}
    response = client.post("/books/add", data=data, content_type="multipart/form-data")
    assert response.status_code == 302
    book = next(iter(store.books.values()))
    assert book["imageUrl"].startswith("https://storage.googleapis.com/")


def test_wrong_cover_type_refused(client, store):
    data = {"title": "Dune", "author": "Frank Herbert",
            "image": (io.BytesIO(b"%PDF"), "dune.pdf")}
    response = client.post("/books/add", data=data, content_type="multipart/form-data")
    assert response.status_code == 400
    assert store.books == {} and store.uploads == []


def test_cover_too_large(client, store):
    big = io.BytesIO(b"0" * (8 * 1024 * 1024 + 1))
    response = client.post("/books/add", data={"title": "A", "author": "B", "image": (big, "a.png")},
                           content_type="multipart/form-data")
    assert response.status_code == 413
    assert b"at most 8 MB" in response.data


def test_edit_keeps_borrow_status(client, store, add_book):
    book_id = add_book()
    client.post(f"/books/{book_id}/borrow", data={"borrower": "Maftun", "days": "14"})
    response = client.post(f"/books/{book_id}/edit", data={"title": "Dune Messiah", "author": "Frank Herbert"})
    assert response.status_code == 302
    book = store.books[book_id]
    assert book["title"] == "Dune Messiah"
    assert book["status"] == "borrowed" and book["borrower"] == "Maftun"


def test_edit_invalid_keeps_old_data(client, store, add_book):
    book_id = add_book()
    response = client.post(f"/books/{book_id}/edit", data={"title": "", "author": "X"})
    assert response.status_code == 400
    assert store.books[book_id]["title"] == "Dune"


def test_borrow_and_return(client, store, add_book):
    book_id = add_book()
    response = client.post(f"/books/{book_id}/borrow", data={"borrower": "Maftun Karimova", "days": "14"})
    assert response.status_code == 302
    book = store.books[book_id]
    assert book["status"] == "borrowed" and book["dueDate"] == "2026-12-29"
    loan = store.loans[book["loanId"]]
    assert loan["borrower"] == "Maftun Karimova" and loan["returnedDate"] is None

    page = client.get(f"/books/{book_id}")
    assert b"Mark as returned" in page.data and b"Borrowed" in page.data

    client.post(f"/books/{book_id}/return")
    assert store.books[book_id]["status"] == "available"
    assert loan["returnedDate"] == "2026-12-15"


def test_borrow_twice_refused(client, store, add_book):
    book_id = add_book()
    client.post(f"/books/{book_id}/borrow", data={"borrower": "Maftun", "days": "7"})
    page = client.post(f"/books/{book_id}/borrow", data={"borrower": "Someone Else", "days": "7"},
                       follow_redirects=True)
    assert b"already borrowed" in page.data
    assert store.books[book_id]["borrower"] == "Maftun"
    assert len(store.loans) == 1


def test_borrow_invalid_form(client, store, add_book):
    book_id = add_book()
    page = client.post(f"/books/{book_id}/borrow", data={"borrower": "R2D2", "days": "40"})
    assert page.status_code == 400
    assert b"only contain letters" in page.data and b"from 1 to 30" in page.data
    assert store.books[book_id]["status"] == "available"


def test_return_twice_refused(client, store, add_book):
    book_id = add_book()
    page = client.post(f"/books/{book_id}/return", follow_redirects=True)
    assert b"not borrowed" in page.data


def test_delete_needs_post(client, store, add_book):
    book_id = add_book()
    assert client.get(f"/books/{book_id}/delete").status_code == 405
    assert book_id in store.books


def test_delete_confirm_then_delete(client, store, add_book):
    book_id = add_book()
    page = client.get(f"/books/{book_id}?confirm_delete=1")
    assert b"Yes, delete" in page.data
    response = client.post(f"/books/{book_id}/delete")
    assert response.status_code == 302 and book_id not in store.books


def test_delete_borrowed_refused(client, store, add_book):
    book_id = add_book()
    client.post(f"/books/{book_id}/borrow", data={"borrower": "Maftun", "days": "7"})
    page = client.post(f"/books/{book_id}/delete", follow_redirects=True)
    assert b"Return it before deleting it" in page.data
    assert book_id in store.books


def test_unknown_book_404(client):
    for url in ("/books/nope", "/books/nope/edit", "/books/..", "/books/a%20b"):
        page = client.get(url)
        assert page.status_code == 404, url
        assert b"Back to books" in page.data
    assert client.post("/books/nope/borrow", data={"borrower": "Ann", "days": "3"}).status_code == 404


def test_overdue_on_loans_page_and_dashboard(client, store, add_book):
    book_id = add_book()
    store.borrow(book_id, "Late Reader", "2026-11-01", "2026-11-15")   # due a month ago
    page = client.get("/loans")
    assert b"Late Reader" in page.data and b"Overdue" in page.data
    home = client.get("/").data.decode()
    assert '<div class="stat-value text-danger">1</div>' in home
    assert client.get("/?status=overdue").data.count(b"book-card") == 1
    assert client.get("/?status=available").data.count(b"book-card") == 0


def test_search_and_filter(client, store, add_book):
    add_book(title="Dune", author="Frank Herbert")
    add_book(title="Emma", author="Jane Austen")
    page = client.get("/?q=austen").data
    assert b"Emma" in page and b"Dune" not in page
    page = client.get("/?q=DUNE").data
    assert b"Dune" in page and b"Emma" not in page
    assert client.get("/?status=banana").status_code == 200


def test_cloud_error_gives_503(client, store, monkeypatch):
    from google.api_core.exceptions import ServiceUnavailable
    import firestore

    def broken():
        raise ServiceUnavailable("down")
    monkeypatch.setattr(firestore, "list_books", broken)
    page = client.get("/")
    assert page.status_code == 503
    assert b"not reachable" in page.data


def test_missing_credentials_gives_503(client, store, monkeypatch):
    from google.auth.exceptions import DefaultCredentialsError
    import firestore

    def no_credentials():
        raise DefaultCredentialsError("no credentials")
    monkeypatch.setattr(firestore, "list_books", no_credentials)
    page = client.get("/")
    assert page.status_code == 503
    assert b"not reachable" in page.data
