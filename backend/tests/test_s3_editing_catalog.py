import pytest
from app.domain.knowledge import DocumentStorageError
from app.infrastructure.starter_prompts.templates import BLOBS, load_catalog
from app.infrastructure.storage.s3_documents import S3DocumentStore
from app.presentation.http.routers.animations import video_response


def test_catalog_reads_s3_and_checks_integrity(monkeypatch, catalog_objects, tmp_path):
    monkeypatch.chdir(tmp_path)
    catalog = load_catalog()
    template = catalog.template("focus")
    assert template.documents() and template.preview()
    result = video_response(template.preview(), "bytes=0-15")
    assert result.status_code == 206 and result.body == template.preview()[:16]
    assert all(catalog.read(path) for path in template.material_paths())
    path = template.style["documents"][0]["path"]
    objects = {**catalog_objects, BLOBS + catalog.files[path]: b"bad"}
    monkeypatch.setattr(S3DocumentStore, "get", lambda self, key: objects[key])
    with pytest.raises(DocumentStorageError):
        template.documents()
