# City Library

A Library Management System built with Python and Flask. It runs on Google Cloud Run, stores books and loans in Firestore, and keeps cover images in Cloud Storage.

## Features

| Feature | What it does |
| --- | --- |
| Book catalogue | Add, view, edit and delete books (title, author, published date, ISBN, description, cover image) |
| Borrow | Lend an available book to a named borrower for 1 to 30 days |
| Return | Mark a borrowed book as returned |
| Loans page | Every loan, newest first, with an Overdue badge for late books |
| Loan history | Each book page lists who borrowed it and when |
| Search and filter | Search by title or author; show All, Available, Borrowed or Overdue |
| Dashboard | Total, available, borrowed and overdue counts at the top of the book list |
| Input validation | Every form is checked in Python (`validation.py`) before anything is saved |
| Error handling | Friendly pages for 404, 405, 413, 500 and 503, including Google Cloud and credential errors |

## Project files

```text
main.py              Flask routes and error handlers
firestore.py         Firestore data layer (Book and Loan collections, transactions)
storage.py           Cover image upload to Cloud Storage
validation.py        All input rules, no Flask or Google imports
local_demo.py        Run the app with in-memory sample data, no Google Cloud needed
templates/           Jinja pages (base, list, view, form, loans, error)
static/              style.css and the no-cover placeholder
tests/               78 pytest tests, no Google account needed
Dockerfile           Container for Cloud Run
requirements.txt     Pinned packages
```

## Run on your laptop without Google Cloud

```bash
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements-dev.txt
python local_demo.py              # open http://127.0.0.1:8080
```

The demo uses in-memory data with six sample books, two loans and one overdue book. Changes are lost when you stop it. Cover upload is simulated.

## Run the tests

```bash
pytest -q
```

The tests replace Firestore and Cloud Storage with in-memory fakes, so they need no Google account and no internet. The borrow and return transaction logic in `firestore.py` is tested directly with stand-in transaction objects.

## Deploy to Google Cloud Run

Needs a Google Cloud project with billing linked, and the `gcloud` CLI signed in. Replace `PROJECT_ID` and `BUCKET` (bucket names are unique worldwide, for example `city-library-covers-yourname`).

```bash
gcloud config set project PROJECT_ID
gcloud services enable run.googleapis.com firestore.googleapis.com storage.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com

# Firestore database in Native mode, Seoul region
gcloud firestore databases create --location=asia-northeast3

# Bucket for cover images, readable by anyone so the pictures show on the site
gcloud storage buckets create gs://BUCKET --location=asia-northeast3 --uniform-bucket-level-access
gcloud storage buckets add-iam-policy-binding gs://BUCKET --member=allUsers --role=roles/storage.objectViewer

# Build and deploy (3 to 5 minutes the first time)
gcloud run deploy city-library --source . --region asia-northeast3 --allow-unauthenticated \
  --set-env-vars GOOGLE_STORAGE_BUCKET=BUCKET,FLASK_SECRET_KEY=$(openssl rand -hex 32)
```

The last command prints the live URL.

If the site shows "The library database is not reachable", give the Cloud Run service account access:

```bash
PROJECT_NUMBER=$(gcloud projects describe PROJECT_ID --format="value(projectNumber)")
SA="serviceAccount:${PROJECT_NUMBER}-compute@developer.gserviceaccount.com"
gcloud projects add-iam-policy-binding PROJECT_ID --member="$SA" --role=roles/datastore.user
gcloud storage buckets add-iam-policy-binding gs://BUCKET --member="$SA" --role=roles/storage.objectAdmin
```

The app is public: anyone with the link can add and lend books. Delete the Cloud Run service after grading (`gcloud run services delete city-library --region asia-northeast3`).

## Changes from the original Bookshelf sample

| Area | Original Bookshelf | City Library |
| --- | --- | --- |
| Purpose | List of books | Library with borrowing, returns and loans |
| Data | One collection, `Book` | `Book` plus `Loan`, with status, borrower and due date |
| Editing | `set(data)` replaced the whole document | `set(data, merge=True)` keeps status and borrower |
| Borrow and return | None | Firestore transactions, so one book cannot be lent twice |
| Delete | GET link, no confirmation | POST only, with confirmation; borrowed books cannot be deleted |
| Validation | Image file type only | Every field checked in `validation.py` |
| Wrong book id | Empty page | 404 page |
| Cloud errors | Plain text 500 | Friendly 503 page, logged |
| Cover upload | `make_public()`, fails on new buckets | Bucket-level read access set during setup |
| Bucket name | Guessed from an unset variable | Required `GOOGLE_STORAGE_BUCKET` setting with a clear error |
| Logging | Crashed locally without credentials | Cloud Logging only on Cloud Run |
| Design | Bootstrap 3, plain list, placekitten images | Bootstrap 5.3, teal theme, card grid, status badges, dashboard |
| Hosting | App Engine `python37` (retired) | Cloud Run with a Dockerfile |
| Tests | Needed a live Google Cloud project | 78 tests with in-memory fakes |
| Local run | Needed Google Cloud | `local_demo.py` with sample data |

## Credits

Based on the Bookshelf sample in Google's [getting-started-python](https://github.com/GoogleCloudPlatform/getting-started-python) repository, licensed under the Apache License 2.0 (see `LICENSE`). Files taken from the sample keep their original copyright notice and are marked as changed.
