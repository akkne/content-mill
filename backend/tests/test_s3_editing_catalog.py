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


def test_release_remembers_stock_versions_after_reorganizing_styles():
    from app.editing_catalog import record_install_history

    old = {"path": "prompts/focus.md", "name": "Scenes", "id": "focus"}
    new = {"path": "prompts/scenes.md", "name": "Scenes", "id": "scenes"}
    path = "materials/study.mp4"
    prev = {
        "files": {old["path"]: "original", path: "video"},
        "catalog": {"styles": {"focus": {"documents": [old], "materials": [path]}}},
    }
    catalog = {
        "styles": {"focus": {"documents": [], "materials": []}},
        "shared_documents": [new],
        "history": {"focus": ["earlier"]},
    }
    record_install_history(catalog, prev)
    assert catalog["history"]["scenes"] == ["earlier", "original"]
    assert catalog["styles"]["focus"]["retired"] == {
        "Схемы и материалы/study.mp4": ["video"]
    }
