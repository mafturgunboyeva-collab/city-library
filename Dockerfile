# Copyright 2019 Google LLC. Changes copyright 2026 for City Library.
# Licensed under the Apache License, Version 2.0.
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . ./

# Cloud Run tells the container which port to use in $PORT.
CMD exec gunicorn --bind :$PORT --workers 1 --threads 8 --timeout 0 main:app
