"""Foto com várias pessoas: quem é quem, marcado à mão no Estúdio (09/12/2026)."""

import json
import uuid
from io import BytesIO
from types import SimpleNamespace

from PIL import Image

from app import storage
from app.models import Asset
from app.services import book_profile
from app.workers.handlers import master_book
from tests.conftest import _db

AUTHORIZATION = {"guardian_consent": True, "consent_version": "2026-10-29"}


def _image():
    data = BytesIO()
    Image.new("RGB", (40, 60), "blue").save(data, format="JPEG")
    return data.getvalue()


def test_clean_photo_people_keeps_only_valid_marks():
    raw = json.dumps(
        [
            {"name": "  Matteo ", "x": 0.21, "y": 0.4},
            {"name": "Tata", "x": 0.7, "y": 0.35},
            {"name": "matteo", "x": 0.5, "y": 0.5},
            {"name": "", "x": 0.5, "y": 0.5},
            {"name": "Fora", "x": 1.4, "y": 0.5},
            {"name": "Sem posição"},
            "texto",
        ]
    )
    assert book_profile.clean_photo_people(raw) == [
        {"name": "Matteo", "x": 0.21, "y": 0.4},
        {"name": "Tata", "x": 0.7, "y": 0.35},
    ]
    assert book_profile.clean_photo_people("não é json") == []
    assert book_profile.clean_photo_people("") == []


def test_manifest_without_marks_is_unchanged():
    project = SimpleNamespace(child_name="Matteo", extra_characters=[])
    before = [
        {"index": 0, "name": "Matteo", "role": "original_photo"},
        {"index": 1, "name": "Matteo", "role": "original_photo"},
    ]
    assert book_profile.photo_manifest(project, [b"a", b"b"]) == before
    assert book_profile.photo_manifest(project, [b"a", b"b"], [[], []]) == before


def test_manifest_names_each_person_of_a_group_photo_by_position():
    project = SimpleNamespace(
        child_name="Matteo",
        extra_characters=[{"name": "Meme", "storage_key": "k"}],
    )
    people = [[], [{"name": "Matteo", "x": 0.2, "y": 0.5}, {"name": "Tata", "x": 0.8, "y": 0.3}]]
    manifest = book_profile.photo_manifest(project, [b"a", b"b", b"extra"], people)
    assert manifest[0] == {"index": 0, "name": "Matteo", "role": "original_photo"}
    group = manifest[1]
    assert group["role"] == "group_photo"
    assert group["name"] == "Matteo, Tata"
    assert group["people"][0] == {
        "name": "Matteo",
        "position": "left side, middle of the photo (x 20%, y 50%)",
    }
    assert group["people"][1]["position"].startswith("right side, top")
    assert "Never swap faces" in group["rule"]
    assert manifest[2] == {"index": 2, "name": "Meme", "role": "original_photo"}


def test_upload_stores_marks_and_generation_reads_them_in_photo_order(auth_client, monkeypatch):
    monkeypatch.setattr(storage, "put_bytes", lambda *args: None)
    pid = auth_client.post("/v1/projects", json={}).json()["id"]
    single = auth_client.post(
        f"/v1/projects/{pid}/photo",
        data=AUTHORIZATION,
        files={"file": ("a.jpg", _image(), "image/jpeg")},
    )
    marks = [{"name": "Matteo", "x": 0.25, "y": 0.4}, {"name": "Tata", "x": 0.75, "y": 0.4}]
    group = auth_client.post(
        f"/v1/projects/{pid}/photo",
        data={**AUTHORIZATION, "people": json.dumps(marks)},
        files={"file": ("b.jpg", _image(), "image/jpeg")},
    )
    assert single.status_code == 201, single.text
    assert group.status_code == 201, group.text
    db = _db(auth_client)
    try:
        asset = db.get(Asset, uuid.UUID(group.json()["asset_id"]))
        assert asset.meta["people"] == marks
        assert "people" not in db.get(Asset, uuid.UUID(single.json()["asset_id"])).meta
        project = asset.project
        assert master_book._photo_people(db, project) == [[], marks]
    finally:
        db.close()
