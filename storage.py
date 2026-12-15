# Copyright 2019 Google LLC
# Changes copyright 2026 for City Library.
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

"""Cover image upload to Cloud Storage.

The bucket's objects are made readable with an IAM binding during setup
(see README), so this module no longer calls blob.make_public(), which
fails on buckets with uniform bucket-level access.
"""
import os
import uuid

from google.cloud import storage

import validation

_client = None


class StorageConfigError(Exception):
    """GOOGLE_STORAGE_BUCKET is not set."""


def _bucket_name():
    name = os.environ.get("GOOGLE_STORAGE_BUCKET")
    if not name:
        raise StorageConfigError(
            "Cover upload is not set up: the GOOGLE_STORAGE_BUCKET setting is missing.")
    return name


def upload_file(file_bytes, filename, content_type):
    """Upload a cover image and return its public URL.
    The caller must have checked the file name with validation.validate_image_filename."""
    global _client
    bucket_name = _bucket_name()
    object_name = f"covers/{uuid.uuid4().hex}.{validation.image_extension(filename)}"
    if _client is None:
        _client = storage.Client()
    blob = _client.bucket(bucket_name).blob(object_name)
    blob.upload_from_string(file_bytes, content_type=content_type)
    return blob.public_url
