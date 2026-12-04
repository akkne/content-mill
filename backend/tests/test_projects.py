import json
import os
from base64 import b64decode
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from uuid import UUID, uuid4
from zipfile import ZipFile

import pytest
from alembic import command
from alembic.config import Config
from app.application.knowledge.service import KnowledgeService
from app.container import auth_service, knowledge_service
from app.domain.knowledge import DocumentStorageError
from app.editing_resources import editing_text
from app.infrastructure.database.models import (
    AccessTokenModel,
    AvatarWorkspaceModel,
    DocumentVersionModel,
    KnowledgeNodeModel,
    ProjectAgentTokenModel,
    ProjectContextModel,
    ProjectModel,
    RefreshSessionModel,
    UserModel,
    VideoModel,
)
from app.infrastructure.database.session import session_factory
from app.infrastructure.database.transactions.knowledge import (
    SqlAlchemyKnowledgeUnitOfWork,
)
from app.infrastructure.examples.library import example_entries
from app.infrastructure.storage.s3_documents import S3DocumentStore
from app.main import app
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import delete, select, update


@pytest.fixture(scope="session")
def migrated_database():
    if not os.getenv("DATABASE_URL"):
        pytest.skip("DATABASE_URL is required")
    config = Config(str(Path(__file__).parents[1] / "src" / "alembic.ini"))
    command.upgrade(config, "head")


@pytest.fixture
def login(migrated_database, monkeypatch, catalog_objects):
    objects = catalog_objects.copy()
    monkeypatch.setattr(
        S3DocumentStore,
        "put",
        lambda self, key, body, mime: objects.update({key: body}),
    )
    monkeypatch.setattr(S3DocumentStore, "get", lambda self, key: objects[key])
    monkeypatch.setattr(
        S3DocumentStore, "iter_bytes", lambda self, key: iter((objects[key],))
    )
    monkeypatch.setattr(
        S3DocumentStore, "delete", lambda self, key: objects.pop(key, None)
    )
    users = []

    def create(*, admin: bool = False) -> dict[str, str]:
        email = f"project-{uuid4()}@example.test"
        user = auth_service().create_or_reset_user(
            email, "Project tester", "password-12345"
        )
        users.append(user.id)
        if admin:
            from app import owner

            monkeypatch.setattr(owner, "ADMIN_EMAILS", owner.ADMIN_EMAILS | {email})
        with TestClient(app) as client:
            pair = client.post(
                "/api/v1/auth/login",
                json={"email": email, "password": "password-12345"},
            ).json()
        return {"Authorization": f"Bearer {pair['access_token']}"}

    yield create
    with session_factory()() as session:
        for user_id in users:
            project_ids = select(ProjectModel.id).where(
                ProjectModel.owner_id == user_id
            )
            node_ids = select(KnowledgeNodeModel.id).where(
                KnowledgeNodeModel.project_id.in_(project_ids)
            )
            session.execute(
                delete(DocumentVersionModel).where(
                    DocumentVersionModel.node_id.in_(node_ids)
                )
            )
            session.execute(
                delete(KnowledgeNodeModel).where(
                    KnowledgeNodeModel.project_id.in_(project_ids)
                )
            )
            session.execute(
                delete(ProjectContextModel).where(
                    ProjectContextModel.project_id.in_(project_ids)
                )
            )
            session.execute(
                delete(AvatarWorkspaceModel).where(
                    AvatarWorkspaceModel.owner_id == user_id
                )
            )
            session.execute(
                delete(ProjectModel).where(ProjectModel.owner_id == user_id)
            )
            sessions = select(RefreshSessionModel.id).where(
                RefreshSessionModel.user_id == user_id
            )
            session.execute(
                delete(AccessTokenModel).where(
                    AccessTokenModel.session_id.in_(sessions)
                )
            )
            session.execute(
                delete(RefreshSessionModel).where(
                    RefreshSessionModel.user_id == user_id
                )
            )
            session.execute(delete(UserModel).where(UserModel.id == user_id))
        session.commit()


def test_projects_context_owner_and_revisions(login):
    owner = login()
    stranger = login()
    with TestClient(app) as client:
        created = client.post(
            "/api/v1/projects", json={"name": "  Brand  "}, headers=owner
        )
        assert created.status_code == 201
        project = created.json()
        project_id = project["id"]
        assert project["name"] == "Brand"
        assert (
            client.get("/api/v1/projects", headers=owner).json()["items"][0]["id"]
            == project_id
        )
        second_id = client.post(
            "/api/v1/projects", json={"name": "Second"}, headers=owner
        ).json()["id"]
        first_page = client.get("/api/v1/projects?limit=1", headers=owner).json()
        next_page = client.get(
            f"/api/v1/projects?limit=1&cursor={first_page['next_cursor']}",
            headers=owner,
        ).json()
        assert {first_page["items"][0]["id"], next_page["items"][0]["id"]} == {
            project_id,
            second_id,
        }
        assert next_page["next_cursor"] is None
        assert client.get("/api/v1/projects", headers=stranger).json()["items"] == []
        assert (
            client.get(f"/api/v1/projects/{project_id}", headers=stranger).status_code
            == 404
        )
        assert (
            client.get(
                f"/api/v1/projects/{project_id}/context", headers=stranger
            ).status_code
            == 404
        )
        assert {
            item["id"]
            for item in client.get("/api/v1/me", headers=owner).json()["projects"]
        } == {project_id, second_id}

        path = f"/api/v1/projects/{project_id}/context"
        assert client.get(path, headers=owner).json()["revision"] == 1
        assert client.put(path, json={}, headers=owner).status_code == 428
        payload = {
            "description": "Client profile",
            "audiences": ["Creators"],
            "products": [{"name": "Course", "description": "Video"}],
            "facts": [{"text": "Founded in 2020", "source_url": "https://example.com"}],
            "tone_of_voice": "Clear",
            "forbidden_terms": ["hype"],
            "source_version_ids": [],
        }
        headers = {**owner, "If-Match": "1"}
        saved = client.put(path, json=payload, headers=headers)
        assert saved.status_code == 200
        assert saved.json()["revision"] == 2
        assert saved.json()["products"] == payload["products"]
        assert client.get(path, headers=owner).json()["description"] == "Client profile"
        assert client.put(path, json=payload, headers=headers).status_code == 409
        assert (
            client.put(
                path, json=payload, headers={**stranger, "If-Match": "2"}
            ).status_code
            == 404
        )
        assert (
            client.put(
                path,
                json={**payload, "source_version_ids": [str(uuid4())]},
                headers={**owner, "If-Match": "2"},
            ).status_code
            == 422
        )

        changes = {"products": [], "description": "Updated"}
        patched = client.patch(path, json=changes, headers={**owner, "If-Match": "2"})
        assert patched.status_code == 200
        assert patched.json() == {**saved.json(), **changes, "revision": 3}
        assert client.patch(path, json=changes, headers=headers).status_code == 409

        rename = client.patch(
            f"/api/v1/projects/{project_id}", json={"name": "New name"}, headers=headers
        )
        assert rename.status_code == 200
        assert rename.json()["revision"] == 2
        assert (
            client.patch(
                f"/api/v1/projects/{project_id}", json={"name": "Old"}, headers=headers
            ).status_code
            == 409
        )


def test_folder_zip_contains_current_subtree(login):
    owner, stranger = login(), login()
    with TestClient(app) as client:
        project = client.post(
            "/api/v1/projects", json={"name": "База/знаний"}, headers=owner
        ).json()["id"]
        base = f"/api/v1/projects/{project}/nodes"
        sample = client.post(
            f"/api/v1/projects/{project}/files/examples", headers=owner
        ).json()["items"]
        image = next(n for n in sample if n["kind"] == "image")
        folder = next(n for n in sample if n["id"] == image["parent_id"])
        prefix = folder["name"] + "/"

        def create(name, kind):
            response = client.post(
                base,
                headers=owner,
                json={"parent_id": folder["id"], "kind": kind, "name": name},
            )
            assert response.status_code == 201
            return response.json()["id"]

        empty = create("Пусто", "folder")
        doc = create("Текст.md", "document")
        create("Вопрос?.txt", "document")
        create("Вопрос*.txt", "document")
        removed = create("Убран", "folder")
        assert (
            client.delete(
                f"{base}/{removed}", headers={**owner, "If-Match": "1"}
            ).status_code
            == 204
        )
        for revision, content in enumerate(["старая", "новая"], 1):
            assert (
                client.put(
                    f"{base}/{doc}/content",
                    headers={**owner, "If-Match": str(revision)},
                    json={"content": content, "format": "markdown"},
                ).status_code
                == 200
            )

        url = f"{base}/download-zip"
        params = {"folder_id": folder["id"]}
        assert client.get(url, params=params, headers=stranger).status_code == 404
        assert (
            client.get(url, params={"folder_id": doc}, headers=owner).status_code == 404
        )
        assert (
            client.get(url, params={"folder_id": removed}, headers=owner).status_code
            == 404
        )
        response = client.get(url, params=params, headers=owner)
        assert response.status_code == 200
        assert response.headers["content-type"] == "application/zip"
        assert len(response.content) == int(response.headers["content-length"])
        with ZipFile(BytesIO(response.content)) as archive:
            assert archive.testzip() is None
            assert all(name.startswith(prefix) for name in archive.namelist())
            assert archive.read(prefix + "Текст.md").decode() == "новая"
            assert archive.read(prefix + image["name"]) == next(
                entry.content
                for entry in example_entries()
                if entry.name == image["name"]
            )
            assert archive.getinfo(prefix + "Пусто/").is_dir()
            assert archive.read(prefix + "Вопрос_.txt") == b""
            assert archive.read(prefix + "Вопрос_ (2).txt") == b""
            assert prefix + "Убран/" not in archive.namelist()

        response = client.get(url, params={"folder_id": empty}, headers=owner)
        with ZipFile(BytesIO(response.content)) as archive:
            assert archive.namelist() == ["Пусто/"]
        response = client.get(url, headers=owner)
        with ZipFile(BytesIO(response.content)) as archive:
            assert archive.testzip() is None
            assert all(name.startswith("База_знаний/") for name in archive.namelist())
            assert any(name.endswith("/Текст.md") for name in archive.namelist())


def test_knowledge_tree_owner_moves_and_archive(login):
    owner = login()
    stranger = login()
    with TestClient(app) as client:
        project_id = client.post(
            "/api/v1/projects", json={"name": "Knowledge"}, headers=owner
        ).json()["id"]
        base = f"/api/v1/projects/{project_id}/nodes"
        assert client.get(base, headers=stranger).status_code == 404
        assert (
            client.post(
                base, json={"name": "Wrong", "kind": "folder"}, headers=stranger
            ).status_code
            == 404
        )
        initial = client.get(f"{base}/tree", headers=owner).json()["items"]
        assert {node["name"] for node in initial} >= {
            "Бренд",
            "Аватары",
            "Референсы",
            "Промпты",
        }
        brand = client.post(
            base, json={"name": "Client", "kind": "folder"}, headers=owner
        )
        assert brand.status_code == 201
        brand_id = brand.json()["id"]
        assert brand.json()["revision"] == 1
        products = client.post(
            base,
            json={"name": "Products", "kind": "folder", "parent_id": brand_id},
            headers=owner,
        )
        assert products.status_code == 201
        products_id = products.json()["id"]
        assert (
            client.get(f"{base}?parent_id={brand_id}", headers=owner).json()["items"][
                0
            ]["id"]
            == products_id
        )
        assert (
            len(client.get(f"{base}/tree", headers=owner).json()["items"])
            == len(initial) + 2
        )
        assert (
            client.post(
                base, json={"name": "client", "kind": "folder"}, headers=owner
            ).status_code
            == 409
        )
        other_project = client.post(
            "/api/v1/projects", json={"name": "Other"}, headers=owner
        ).json()["id"]
        assert (
            client.post(
                f"/api/v1/projects/{other_project}/nodes",
                json={"name": "Cross project", "kind": "folder", "parent_id": brand_id},
                headers=owner,
            ).status_code
            == 422
        )
        assert (
            client.patch(
                f"{base}/{brand_id}", json={"name": "Brand 2"}, headers=owner
            ).status_code
            == 428
        )
        renamed = client.patch(
            f"{base}/{brand_id}",
            json={"name": "Brand 2"},
            headers={**owner, "If-Match": "1"},
        )
        assert renamed.status_code == 200
        assert renamed.json()["revision"] == 2
        assert (
            client.patch(
                f"{base}/{brand_id}",
                json={"name": "Old"},
                headers={**owner, "If-Match": "1"},
            ).status_code
            == 409
        )
        assert (
            client.post(
                f"{base}/{brand_id}/move",
                json={"new_parent_id": products_id},
                headers={**owner, "If-Match": "2"},
            ).status_code
            == 422
        )
        moved = client.post(
            f"{base}/{products_id}/move",
            json={"new_parent_id": None},
            headers={**owner, "If-Match": "1"},
        )
        assert moved.status_code == 200
        assert moved.json()["parent_id"] is None
        archived_child = client.post(
            base,
            json={"name": "Rules", "kind": "folder", "parent_id": brand_id},
            headers=owner,
        ).json()["id"]
        assert (
            client.delete(
                f"{base}/{brand_id}", headers={**stranger, "If-Match": "2"}
            ).status_code
            == 404
        )
        assert (
            client.delete(
                f"{base}/{brand_id}", headers={**owner, "If-Match": "2"}
            ).status_code
            == 204
        )
        assert client.get(f"{base}/{brand_id}", headers=owner).status_code == 404
        assert client.get(f"{base}/{archived_child}", headers=owner).status_code == 404
        assert client.get(f"{base}/{products_id}", headers=owner).status_code == 200


@pytest.fixture
def video_model(monkeypatch):
    class Model:
        def generate(self, instructions, text, images):
            data = json.loads(text)
            assert "scene_count" not in data
            assert set(data["output_schema"]["properties"]) == {
                "script",
                "caption",
                "beats",
            }
            script = (
                data["title"]
                + " "
                + " ".join(m.get("text", "")[:300] for m in data["materials"])
            )
            return json.dumps(
                {
                    "script": script,
                    "caption": "Подпись к ролику",
                    "beats": [
                        {
                            "text": script,
                            "anchor": data["title"],
                            "display_numbers": [],
                            "fact_source": "бриф",
                            "suggested_format": "presenter",
                            "visual_intent": "Ведущий задаёт вопрос",
                        }
                    ],
                }
            )

    monkeypatch.setattr(
        "app.container.text_models",
        lambda: ({"fake": Model(), "codex:gpt-6.2-astra": Model()}, "fake"),
    )


def test_text_document_versions_and_access(login, video_model, monkeypatch):
    class MemoryStore:
        def __init__(self):
            self.objects = {}

        def put(self, key, content, content_type):
            assert key not in self.objects
            self.objects[key] = content

        def get(self, key):
            return (
                self.objects[key] if key in self.objects else S3DocumentStore().get(key)
            )

        def delete(self, key):
            self.objects.pop(key, None)

    store = MemoryStore()
    from app.container import agent_files

    files = agent_files()
    files.store = store
    monkeypatch.setattr("app.container.agent_files", lambda: files)
    app.dependency_overrides[knowledge_service] = lambda: KnowledgeService(
        SqlAlchemyKnowledgeUnitOfWork, store
    )
    try:
        owner = login()
        stranger = login()
        with TestClient(app) as client:
            project_id = client.post(
                "/api/v1/projects", json={"name": "Documents"}, headers=owner
            ).json()["id"]
            base = f"/api/v1/projects/{project_id}/nodes"
            document = client.post(
                base, json={"name": "Voice.md", "kind": "document"}, headers=owner
            ).json()
            path = f"{base}/{document['id']}/content"
            empty = client.get(path, headers=owner)
            assert empty.json()["version"] == 0
            assert empty.json()["content"] == ""
            assert (
                client.put(
                    path, json={"content": "First", "format": "markdown"}, headers=owner
                ).status_code
                == 428
            )
            original_text = (
                "Первый вариант озвучивания" + " " * 220 + "обязательный финал"
            )
            first = client.put(
                path,
                json={"content": original_text, "format": "markdown"},
                headers={**owner, "If-Match": "1"},
            )
            assert first.status_code == 200
            assert first.json()["version"] == 1
            assert first.json()["revision"] == 2
            assert (
                client.put(
                    path,
                    json={"content": "stale", "format": "plain"},
                    headers={**owner, "If-Match": "1"},
                ).status_code
                == 409
            )
            second = client.put(
                path,
                json={"content": "RevisedVoiceTake", "format": "plain"},
                headers={**owner, "If-Match": "2"},
            )
            assert second.json()["version"] == 2
            assert (
                client.get(f"{path}?version=1", headers=owner).json()["content"]
                == original_text
            )
            assert (
                client.get(path, headers=owner).json()["content"] == "RevisedVoiceTake"
            )
            assert [
                item["id"]
                for item in client.get(
                    f"/api/v1/projects/{project_id}/search?q=RevisedVoiceTake",
                    headers=owner,
                ).json()["items"]
            ] == [document["id"]]
            assert (
                client.get(
                    f"/api/v1/projects/{project_id}/search?q=Первый вариант озвучивания",
                    headers=owner,
                ).json()["items"]
                == []
            )
            assert (
                client.get(
                    f"/api/v1/projects/{project_id}/search?q=%25_", headers=owner
                ).json()["items"]
                == []
            )
            assert [
                item["id"]
                for item in client.get(
                    f"/api/v1/projects/{project_id}/search?q=Voice", headers=owner
                ).json()["items"]
            ] == [document["id"]]
            versions = client.get(
                f"{base}/{document['id']}/versions", headers=owner
            ).json()["items"]
            assert [item["version"] for item in versions] == [2, 1]
            assert "storage_key" not in versions[0]
            assert len(store.objects) == 2
            with session_factory()() as session:
                session.execute(
                    update(DocumentVersionModel)
                    .where(DocumentVersionModel.id == versions[0]["id"])
                    .values(search_text=None)
                )
                session.commit()
            assert [
                item["id"]
                for item in client.get(
                    f"/api/v1/projects/{project_id}/search?q=RevisedVoiceTake",
                    headers=owner,
                ).json()["items"]
            ] == [document["id"]]
            context_path = f"/api/v1/projects/{project_id}/context"
            linked = client.put(
                context_path,
                json={
                    "description": "From document",
                    "source_version_ids": [versions[0]["id"]],
                },
                headers={**owner, "If-Match": "1"},
            )
            assert linked.status_code == 200
            assert linked.json()["source_version_ids"] == [versions[0]["id"]]
            video_path = f"/api/v1/projects/{project_id}/videos"
            choices = client.get(video_path + "/options", headers=owner).json()[
                "sources"
            ]
            assert [s["id"] for s in choices if s["selected"]] == [versions[0]["id"]]
            payload = {"title": "Из базы знаний", "sources": [versions[1]["id"]]}
            draft = client.post(video_path, headers=owner, json=payload)
            assert draft.status_code == 201
            assert "обязательный финал" in draft.json()["script"]
            assert draft.json()["settings"]["sources"][0]["version"] == 1
            assert client.get(context_path, headers=owner).json()[
                "source_version_ids"
            ] == [versions[0]["id"]]
            other_project = client.post(
                "/api/v1/projects", json={"name": "Other sources"}, headers=stranger
            ).json()["id"]
            assert (
                client.put(
                    f"/api/v1/projects/{other_project}/context",
                    json={"source_version_ids": [versions[0]["id"]]},
                    headers={**stranger, "If-Match": "1"},
                ).status_code
                == 422
            )
            assert client.get(path, headers=stranger).status_code == 404
            assert (
                client.get(
                    f"/api/v1/projects/{project_id}/search?q=Voice", headers=stranger
                ).status_code
                == 404
            )
            assert (
                client.get(
                    f"{base}/{document['id']}/versions", headers=stranger
                ).status_code
                == 404
            )
            assert (
                client.delete(
                    f"{base}/{document['id']}", headers={**owner, "If-Match": "3"}
                ).status_code
                == 204
            )
            assert (
                client.get(
                    f"/api/v1/projects/{project_id}/search?q=Voice", headers=owner
                ).json()["items"]
                == []
            )
    finally:
        app.dependency_overrides.pop(knowledge_service, None)


def test_media_upload_version_visibility_and_voice(login):

    class Store:
        def __init__(self):
            self.objects = {}

        def upload_url(self, key, mime, size):
            return key

        def read_upload(self, key, size):
            return self.objects[key][: size + 1]

        def put(self, key, content, mime):
            self.objects[key] = content

        def delete(self, key):
            self.objects.pop(key, None)

        def download_url(self, key):
            return key

    store = Store()
    service = KnowledgeService(SqlAlchemyKnowledgeUnitOfWork, store)
    app.dependency_overrides[knowledge_service] = lambda: service
    try:
        owner, stranger = login(), login()
        with TestClient(app) as client:
            project = client.post(
                "/api/v1/projects", json={"name": "Media"}, headers=owner
            ).json()["id"]
            base = f"/api/v1/projects/{project}"
            data = (
                Path(__file__).parents[2]
                / "frontend-mvp/assets/knowledge/sample-audio.m4a"
            ).read_bytes()
            payload = {
                "name": "voice.m4a",
                "mime_type": "audio/mp4",
                "size_bytes": len(data),
                "sha256": sha256(data).hexdigest(),
            }

            def start(headers, **changes):
                return client.post(
                    f"{base}/files/uploads", json=payload | changes, headers=headers
                )

            def complete(upload, headers):
                return client.post(
                    f"{base}/files/uploads/{upload['upload_id']}/complete",
                    headers=headers,
                )

            assert start(stranger).status_code == 404
            upload = start(owner).json()
            store.objects[upload["upload_url"]] = b"wrong"
            assert complete(upload, owner).status_code == 422
            assert not any(
                n["name"] == "voice.m4a"
                for n in client.get(f"{base}/nodes/tree", headers=owner).json()["items"]
            )
            store.objects[upload["upload_url"]] = data
            assert complete(upload, stranger).status_code == 404
            saved = complete(upload, owner).json()
            assert complete(upload, owner).json() == saved
            node = saved["node"]
            path = f"{base}/nodes/{node['id']}"
            assert node["kind"] == "audio"
            assert client.get(path + "/download", headers=stranger).status_code == 404
            assert client.get(path + "/content", headers=owner).status_code == 404
            assert start(owner, node_id=node["id"]).status_code == 428
            headers = owner | {"If-Match": str(node["revision"])}
            second = start(headers, node_id=node["id"]).json()
            store.objects[second["upload_url"]] = data
            saved2 = complete(second, owner).json()
            assert saved2["version"]["version"] == 2
            assert start(headers, node_id=node["id"]).status_code == 409
            old = client.get(path + "/download?version=1", headers=owner).json()
            latest = client.get(path + "/download", headers=owner).json()
            assert latest["url"] != old["url"]
            assert store.objects[old["url"]] == data
            rev = saved2["node"]["revision"]
            retired = client.patch(
                path + "/voice",
                json={"name": "Анна", "language": "ru", "model": "example"},
                headers=owner | {"If-Match": str(rev)},
            )
            assert retired.status_code == 404
            assert (
                client.delete(path, headers=owner | {"If-Match": str(rev)}).status_code
                == 204
            )
            assert client.get(path + "/download", headers=owner).status_code == 404
    finally:
        app.dependency_overrides.pop(knowledge_service, None)


def test_project_creation_rolls_back_partial_prompt_set(login, monkeypatch):
    owner = login()
    stored = set()

    def fail_second_write(self, key, content, mime):
        stored.add(key)
        if len(stored) == 2:
            raise DocumentStorageError

    monkeypatch.setattr(S3DocumentStore, "put", fail_second_write)
    monkeypatch.setattr(
        S3DocumentStore, "delete", lambda self, key: stored.discard(key)
    )
    with TestClient(app, headers=owner) as client:
        response = client.post("/api/v1/projects", json={"name": "Проба"})
        assert response.status_code == 503
        assert not stored
        assert client.get("/api/v1/projects").json()["items"] == []


def test_product_card_enters_video_picker_and_preserves_ownership(login):
    owner, other = login(), login()
    with TestClient(app, headers=owner) as client:
        project = client.post("/api/v1/projects", json={"name": "Products"}).json()[
            "id"
        ]
        base = f"/api/v1/projects/{project}"
        nodes = client.get(base + "/nodes/tree").json()["items"]
        root = next(n for n in nodes if n["name"] == "Товары")
        endpoint = base + "/nodes/products"
        body = {"parent_id": root["id"], "name": "Bottle", "description": "Blue bottle"}
        assert client.post(endpoint, headers=other, json=body).status_code == 404
        assert (
            client.post(
                endpoint, json=body | {"parent_id": root["parent_id"]}
            ).status_code
            == 422
        )
        assert (
            client.post(endpoint, json=body | {"description": " "}).status_code == 422
        )
        response = client.post(endpoint, json=body)
        assert response.status_code == 201
        folder, description, photos = (
            response.json()[key] for key in ("folder", "description", "photos")
        )
        assert folder["parent_id"] == root["id"]
        assert photos["parent_id"] == description["parent_id"] == folder["id"]
        assert photos["folder_role"] == "photos"
        content = client.get(base + f"/nodes/{description['id']}/content").json()
        assert content["version"] == 1 and content["content"] == "Blue bottle"
        options = client.get(base + "/videos/options").json()["knowledge_products"]
        assert (
            len(options) == 1
            and options[0]["id"] == folder["id"]
            and len(options[0]["versions"]) == 1
        )
        assert client.post(endpoint, json=body | {"name": "bottle"}).status_code == 409


def test_starter_folders_and_reusable_voice(login, video_model):
    owner = login()
    with TestClient(app, headers=owner) as client:
        project = client.post("/api/v1/projects", json={"name": "Студия"}).json()
        base = f"/api/v1/projects/{project['id']}/nodes"
        tree = client.get(f"{base}/tree").json()["items"]
        documents = [
            n
            for n in tree
            if n["kind"] == "document" and n["name"] != "Описание аватара.md"
        ]
        assert len(documents) == 4
        for node in documents:
            saved = client.get(f"{base}/{node['id']}/content").json()
            assert saved["version"] == 1 and saved["content"].startswith("# ")
        by_name = {node["name"]: node for node in tree}

        def children(parent):
            return {n["name"] for n in tree if n["parent_id"] == by_name[parent]["id"]}

        assert not children("Монтаж")
        assert children("Бренд") == {"Товары", "Формат", "Правила бренда"}
        assert not children("Голоса")
        assert "Описание аватара.md" in children("Основной аватар")
        assert not children("Товары")
        assert children("Материалы") == {"Аудио", "Видео", "Изображения"}
        assert children("Промпты") == {"Бриф и источники", "Сценарий и хуки", "Голос"}
        install = f"/api/v1/projects/{project['id']}/montage/michelin"
        folder_id = client.post(install).json()["id"]
        assert client.post(install).json()["id"] == folder_id
        tree = client.get(f"{base}/tree").json()["items"]
        packed = {n["name"]: n for n in tree if n["parent_id"] == folder_id}
        assert {n["name"] for n in packed.values() if n["kind"] != "folder"} == {
            "Пример.mp4",
            "Готовые работы.md",
        }
        prompts = {
            n["name"]: n for n in tree if n["parent_id"] == packed["Промпты"]["id"]
        }
        assert {"Монтажный лист.md", "Правила стиля.md"} <= prompts.keys()
        assert not {"Подготовка речи.md", "Сценарий и реплики.md"} & prompts.keys()
        prompt = prompts["Монтажный лист.md"]
        moved = client.post(
            f"{base}/{prompt['id']}/move",
            headers={"If-Match": str(prompt["revision"])},
            json={"new_parent_id": folder_id},
        )
        moved.raise_for_status()
        prompt = moved.json()
        client.put(
            f"{base}/{prompt['id']}/content",
            headers={"If-Match": str(prompt["revision"])},
            json={"format": "markdown", "content": "Мой монтаж"},
        ).raise_for_status()
        client.post(install).raise_for_status()
        tree = client.get(f"{base}/tree").json()["items"]
        restored = next(n for n in tree if n["id"] == prompt["id"])
        assert restored["parent_id"] == packed["Промпты"]["id"]
        assert (
            client.get(f"{base}/{prompt['id']}/content").json()["content"]
            == "Мой монтаж"
        )
        foreign = client.post(
            "/api/v1/projects", json={"name": "Второй проект"}
        ).json()["id"]
        assert (
            client.post(
                f"/api/v1/projects/{foreign}/videos",
                json={"title": "Тест", "montage_folder_id": folder_id},
            ).status_code
            == 422
        )

        def folder(parent, name):
            return client.post(
                base, json={"parent_id": parent, "kind": "folder", "name": name}
            )

        assert folder(by_name["Голоса"]["id"], "Алиса").status_code == 422
        personal = client.post(
            "/api/v1/voices", json={"name": "Алиса", "voice_id": "voice-42"}
        ).json()
        voice = client.patch(
            f"/api/v1/voices/{personal['id']}/projects", json={"add": [project["id"]]}
        ).json()[0]
        videos = f"/api/v1/projects/{project['id']}/videos"
        assert client.get(videos + "/options").json()["voices"] == {
            personal["id"]: "Алиса"
        }
        assert (
            client.post(videos, json={"title": "Тест", "voice": "random"}).status_code
            == 422
        )
        recording = client.post(
            videos, json={"title": "Тест", "voice": personal["id"]}
        ).json()
        assert recording["settings"]["library_voice_id"] == personal["id"]
        profile = {
            "voice_gender": "female",
            "description": "Спокойный тембр",
            "voice_language": "русский",
            "voice_model": "eleven_multilingual_v2",
            "elevenlabs_voice_id": "voice-42",
        }
        saved = client.patch(f"/api/v1/voices/{personal['id']}", json=profile)
        assert saved.status_code == 200
        assert all(saved.json()[key] == value for key, value in profile.items())
        assert (
            client.get(f"{base}/{voice['id']}").json()["description"]
            == profile["description"]
        )
        avatar = folder(by_name["Аватары"]["id"], "Ведущая").json()
        sections = client.get(base, params={"parent_id": avatar["id"]}).json()["items"]
        assert {n["name"] for n in sections} == children("Основной аватар")
        wardrobe = next(n for n in sections if n["folder_role"] == "wardrobe")
        assert folder(wardrobe["id"], "Белая рубашка").status_code == 201
        assert folder(wardrobe["id"], "белая рубашка").status_code == 409
        avatar_url = f"{base}/{avatar['id']}/profile"
        data = {"linked_voice_id": voice["id"]}
        assert (
            client.put(avatar_url, json=data, headers={"If-Match": "1"}).json()[
                "linked_voice_id"
            ]
            == voice["id"]
        )
        assert (
            client.put(avatar_url, json=data, headers={"If-Match": "1"}).status_code
            == 409
        )
        other = client.post("/api/v1/projects", json={"name": "Другой"}).json()
        other_base = f"/api/v1/projects/{other['id']}/nodes"
        other_avatar = next(
            n
            for n in client.get(f"{other_base}/tree").json()["items"]
            if n["folder_role"] == "avatar"
        )
        assert (
            client.put(
                f"{other_base}/{other_avatar['id']}/profile",
                json=data,
                headers={"If-Match": "1"},
            ).status_code
            == 422
        )
        assert (
            client.delete(
                f"{base}/{voice['id']}", headers={"If-Match": "2"}
            ).status_code
            == 204
        )
        assert client.get(f"{base}/{avatar['id']}").json()["linked_voice_id"] is None


def test_voice_catalog_and_manual_import(login):
    import httpx
    from app.application.voices.library import VoiceLibrary
    from app.container import voice_catalog, voice_library
    from app.infrastructure.database.repositories.voice_library import SqlVoiceLibrary
    from app.infrastructure.providers.speech.elevenlabs import ElevenLabsCatalog

    calls = []

    def lookup(request):
        calls.append(request)
        assert request.headers["xi-api-key"] == "test"
        return httpx.Response(
            200,
            json={
                "voices": [
                    {
                        "voice_id": "one",
                        "name": "Anna",
                        "labels": {"gender": "female", "language": "ru"},
                        "preview_url": "https://example.test/demo.mp3",
                    }
                ],
                "has_more": not request.url.params.get("voice_ids"),
                "next_page_token": "page2",
            },
        )

    owner, stranger = login(), login()
    with (
        httpx.Client(transport=httpx.MockTransport(lookup)) as provider,
        TestClient(app, headers=owner) as client,
    ):
        catalog = ElevenLabsCatalog("test", provider)
        app.dependency_overrides[voice_catalog] = lambda: catalog
        app.dependency_overrides[voice_library] = lambda: VoiceLibrary(
            SqlVoiceLibrary(), catalog
        )
        try:
            project = client.post("/api/v1/projects", json={"name": "Каталог"}).json()
            path = "/api/v1/voices"
            assert client.get(path, headers=stranger).json() == []
            assert not calls
            params = {
                "query": "Anna",
                "language": "ru",
                "gender": "female",
                "cursor": "p",
            }
            page = client.get(path + "/catalog", params=params).json()
            assert page["next_cursor"] == "page2"
            assert page["items"][0]["languages"] == ["ru"]
            assert dict(calls[0].url.params) == {
                "page_size": "20",
                "include_total_count": "false",
                "search": "Anna",
                "language": "ru",
                "gender": "female",
                "next_page_token": "p",
            }
            assert client.get(path + "/catalog", params=params).json() == page
            assert len(calls) == 1
            data = {"name": "Анна", "voice_id": "one", "from_catalog": True}
            saved = client.post(path, json=data).json()
            assert saved["voice_gender"] == "female"
            assert saved["elevenlabs_voice_id"] == "one"
            assert saved["voice_preview_url"] == "https://example.test/demo.mp3"
            assert calls[-1].url.params["voice_ids"] == "one"
            assert client.get(path, headers=stranger).json() == []
            membership = f"{path}/{saved['id']}/projects"
            other = client.post("/api/v1/projects", json={"name": "Другой"}).json()[
                "id"
            ]
            foreign = client.post(
                "/api/v1/projects", headers=stranger, json={"name": "Чужой"}
            ).json()["id"]
            assert (
                client.patch(
                    membership, headers=stranger, json={"add": [project["id"]]}
                ).status_code
                == 404
            )
            assert (
                client.patch(membership, json={"add": [other, foreign]}).status_code
                == 404
            )
            assert client.get(path).json()[0]["project_ids"] == []
            ids = [project["id"], other]
            first = client.patch(membership, json={"add": ids}).json()
            assert len(first) == 2
            assert client.patch(membership, json={"add": ids}).json() == first
            assert set(client.get(path).json()[0]["project_ids"]) == set(ids)
            assert client.patch(membership, json={"remove": ids}).status_code == 200
            assert client.get(path).json()[0]["project_ids"] == []
            restored = client.patch(membership, json={"add": ids}).json()
            assert [n["id"] for n in restored] == [n["id"] for n in first]
            assert (
                client.post(path, json=data | {"voice_id": "missing"}).status_code
                == 404
            )
            app.dependency_overrides[voice_catalog] = lambda: ElevenLabsCatalog(
                "", provider
            )
            assert client.get(path + "/catalog").status_code == 503
            manual = client.post(
                path, json={"name": "Свой", "voice_id": "two", "gender": "male"}
            )
            assert manual.status_code == 201
            assert manual.json()["voice_gender"] == "male"
        finally:
            app.dependency_overrides.pop(voice_catalog)
            app.dependency_overrides.pop(voice_library)


def test_project_video_lifecycle(login, video_model, monkeypatch):
    from types import SimpleNamespace

    from app.application.videos.production import ProductionError
    from app.container import video_production

    # Drive each checkpoint explicitly, without external billing or sleeps.
    worker = video_production()
    monkeypatch.setattr(
        "app.lifespan.video_production", lambda: SimpleNamespace(run_next=lambda: False)
    )
    shot = {
        key: "test"
        for key in (
            "composition",
            "cast_and_wardrobe",
            "cut",
            "image_prompt",
            "video_prompt",
        )
    }
    shot["reference_ids"] = []
    shot["utterances"] = [
        {
            "speaker": "Анна",
            "delivery": "on_screen",
            "text": "Привет!",
            "start_ms": 500,
            "end_ms": 4000,
        }
    ]
    shot["video_prompt"] = "Анна говорит в кадре: Привет!"

    def storyboard(instructions, text, images, materials):
        data = json.loads(text)
        assert (
            data["editing_direction"]
            == editing_text("style.directions")["Детали товара"]
        )
        assert "prompt_guides" not in data and data["script"] == "Авторский сценарий"
        assert [m["origin"] for m in data["materials"]] == ["user"]
        assert [entry[0] for entry in materials] == [source_id]
        assert data["edit_notes"] == [] and data["source_duration_ms"] == 10000
        return json.dumps(
            {
                "scenes": [
                    shot | {"keep_ms": 7000},
                    shot | {"keep_ms": 8000, "continuity_scene": 1},
                ]
            }
        )

    def edit(instructions, text, images, clips, materials):
        assert len(images) == len(clips) == 2
        data = json.loads(text)
        assert (
            data["editing_direction"]
            == editing_text("style.directions")["Детали товара"]
        )
        frames = data["first_frames"]
        source, *frame_inputs = list(materials)
        assert source[0] == source_id and source[1] == "markdown" and source[2]
        assert [f["name"] for f in frames] == ["scene-01.png", "scene-02.png"]
        assert frame_inputs == [
            (f["version_id"], "image/png", b"test frame") for f in frames
        ]
        return json.dumps(
            {
                "cuts": [
                    {"scene": i, "start_ms": 0, "end_ms": length}
                    for i, length in [(1, 7000), (2, 8000)]
                ]
            }
        )

    class Clips:
        submitted = 0

        def submit(self, prompt, frame, request_id):
            assert f"0–{7 + self.submitted}s" in prompt
            self.submitted += 1
            return "saved-request"

        def collect(self, operation):
            assert operation == "saved-request"
            return b"test clip"

    worker.model = SimpleNamespace(generate_storyboard=storyboard, generate_edit=edit)
    worker.frames = SimpleNamespace(
        submit=lambda prompt, refs: "frame-id", collect=lambda op: b"test frame"
    )
    worker.preview = SimpleNamespace(render=lambda data, fmt: b"jpeg")
    worker.clips = Clips()
    worker.editor = SimpleNamespace(
        inspect=lambda data: (8000, "jpeg"), render=lambda *args: b"final"
    )

    owner, stranger = login(), login()
    with TestClient(app) as client:
        project = client.post(
            "/api/v1/projects", headers=owner, json={"name": "Студия"}
        ).json()["id"]
        base = f"/api/v1/projects/{project}/videos"
        assert client.get(base, headers=stranger).status_code == 404
        assert (
            client.post(
                base, headers=owner, json={"title": "Тест", "sources": [str(uuid4())]}
            ).status_code
            == 422
        )
        options = client.get(base + "/options", headers=owner).json()
        assert 40 in options["options"]["duration"]
        assert options["options"]["editing_style"] == ["Монтаж по озвучке"]
        assert (
            client.post(
                base, headers=owner, json={"title": "Тест", "editing_style": "?"}
            ).status_code
            == 422
        )
        draft = client.post(
            base, headers=owner, json={"title": "Обзор", "duration": 40}
        ).json()
        assert draft["settings"]["editing_style"] == "Монтаж по озвучке"
        assert draft["settings"]["duration"] == 40
        source_id = options["sources"][0]["id"]
        video = client.post(
            base,
            headers=owner,
            json={
                "title": "Тест сборки",
                "duration": 15,
                "editing_style": "Детали товара",
                "sources": [source_id],
            },
        ).json()
        # This lifecycle exercises recovery of an eight-second draft from before the new format.
        assert video["settings"]["edit_profile"] == "edit"
        with session_factory().begin() as session:
            stored = session.get(VideoModel, UUID(video["id"]))
            stored.settings = {
                k: v
                for k, v in stored.settings.items()
                if k
                not in {"edit_profile", "post_lipsync", "narration_first", "narrator"}
            }
            stored.settings = {
                **stored.settings,
                "sources": [
                    s for s in stored.settings["sources"] if s["id"] == source_id
                ],
                "production": {"stage": "storyboard"},
                "editing_style": "Детали товара",
            }
        assert video["journal"] == []
        assert video["caption"] == "Подпись к ролику"
        path = f"{base}/{video['id']}"
        assert (
            client.get(
                base, params={"q": "сборки", "status": "draft"}, headers=owner
            ).json()["items"][0]["id"]
            == video["id"]
        )
        assert client.get(path, headers=stranger).status_code == 404

        def act(action, value=""):
            return client.post(
                path + "/actions",
                headers=owner,
                json={"action": action, "value": value},
            )

        assert (
            act("script", "Авторский сценарий").json()["script"] == "Авторский сценарий"
        )
        monkeypatch.delenv("POLZA_API_KEY", raising=False)
        assert act("assemble").status_code == 503
        monkeypatch.setenv("POLZA_API_KEY", "test")
        monkeypatch.delenv("HEYGEN_API_KEY", raising=False)
        assert act("assemble").status_code == 503
        monkeypatch.setenv("HEYGEN_API_KEY", "test")
        assert act("assemble").json()["status"] == "generating"
        assert act("assemble").status_code == 422
        assert worker.run_next()  # Copy the pinned document to the production folder.
        assert worker.run_next()

        def unavailable(prompt, refs):
            raise ProductionError("polza_balance")

        monkeypatch.setattr(worker.frames, "submit", unavailable)
        assert worker.run_next()
        assert client.get(path, headers=owner).json()["status"] == "failed"
        assert act("assemble").json()["status"] == "generating"

        def disconnected(prompt, refs):
            raise ProductionError(
                "order_unconfirmed", model="google/gemini-nano-banana-2.1"
            )

        monkeypatch.setattr(worker.frames, "submit", disconnected)
        assert worker.run_next()
        assert act("assemble").status_code == 422
        assert act("assemble", "new_order").json()["status"] == "generating"
        monkeypatch.setattr(worker.frames, "submit", lambda prompt, refs: "frame-id")

        def make_stage_due():
            with session_factory().begin() as session:
                session.execute(
                    update(VideoModel)
                    .where(VideoModel.id == video["id"])
                    .values(ready_at=datetime.now(UTC))
                )

        assert worker.run_next()  # Provider accepted the first frame order.
        make_stage_due()

        def missing_asset(operation):
            assert operation == "frame-id"
            raise ValueError("Missing asset URL")

        with monkeypatch.context() as failure:
            failure.setattr(worker.frames, "collect", missing_asset)
            assert worker.run_next()
        stopped = client.get(path, headers=owner).json()["settings"]["production"]
        assert stopped["failure"] == {
            "stage": "collect_frame",
            "reason": "invalid_response",
        }
        resumed = act("assemble").json()["settings"]["production"]
        assert "failure" not in resumed
        assert (
            resumed["stage"] == "collect_frame" and resumed["operation"] == "frame-id"
        )
        for _ in range(8):
            make_stage_due()
            assert worker.run_next()

        def storage_outage(*args):
            raise DocumentStorageError("temporary outage")

        with monkeypatch.context() as failure:
            failure.setattr(worker.store, "put", storage_outage)
            assert worker.run_next()
        failed = client.get(path, headers=owner).json()
        assert failed["status"] == "failed"
        assert failed["settings"]["production"]["stage"] == "render"
        assert "final.mp4" not in failed["settings"]["production"]["files"]
        assert act("assemble").json()["status"] == "generating"
        assert worker.run_next()
        result = client.get(path, headers=owner).json()
        assert result["status"] == "ready"
        assert result["generation_finished_at"] >= result["generation_started_at"]
        files = result["settings"]["production"]["files"]
        assert result["journal"] == ["0–7 · test", "7–15 · test"]
        assert len(files) == 10 and "final.mp4" in files
        request = json.loads(
            worker.read(UUID(project), files["edit-request.json"]["version"])[1]
        )
        assert request["input"]["clip_versions"] == [
            files[f"scene-{i:02}.mp4"]["version"] for i in (1, 2)
        ]
        assert worker.read(UUID(project), files["final.mp4"]["version"])[1] == b"final"
        assert worker.clips.submitted == 2
        assert act("schedule", "2000-01-01T00:00:00Z").status_code == 422
        assert act("publish").json()["status"] == "published"
        assert client.get(path, headers=owner).json()["settings"]["publication"]
        assert act("duplicate").json()["status"] == "draft"
        assert act("delete").status_code == 200
        assert client.get(path, headers=owner).status_code == 404


def test_project_mcp_tools_and_scope(login, monkeypatch):
    owner, stranger, admin = login(), login(), login(admin=True)
    with TestClient(app, base_url="http://localhost") as client:

        def create(headers):
            pid = client.post(
                "/api/v1/projects", headers=headers, json={"name": "Студия"}
            ).json()["id"]
            return f"/api/v1/projects/{pid}"

        project = create(owner)
        other = create(stranger)
        endpoint = project + "/mcp-token"
        for method in (client.post, client.delete):
            assert method(endpoint, headers=owner).status_code == 403
            assert method(endpoint, headers=stranger).status_code == 403
        assert (
            client.post(endpoint, params={"ttl_hours": 721}, headers=admin).status_code
            == 422
        )
        assert (
            client.post(
                f"/api/v1/projects/{uuid4()}/mcp-token", headers=admin
            ).status_code
            == 404
        )

        def issue(path):
            response = client.post(
                path + "/mcp-token", headers=admin, params={"ttl_hours": 720}
            )
            assert response.status_code == 201
            expires = datetime.fromisoformat(response.json()["expires_at"])
            assert (
                timedelta(days=29) < expires - datetime.now(UTC) <= timedelta(days=30)
            )
            return {
                "Authorization": "Bearer " + response.json()["token"],
                "Accept": "application/json, text/event-stream",
            }

        token = issue(project)

        def rpc(headers, method, params):
            return client.post(
                "/mcp",
                headers=headers,
                json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
            )

        def call(headers, name, **args):
            return rpc(headers, "tools/call", {"name": name, "arguments": args}).json()[
                "result"
            ]

        assert client.get("/api/v1/me", headers=token).status_code == 401
        assert rpc(owner, "tools/list", {}).status_code == 401
        assert (
            rpc(
                token,
                "initialize",
                {
                    "protocolVersion": "2025-11-25",
                    "capabilities": {},
                    "clientInfo": {"name": "test", "version": "1"},
                },
            ).status_code
            == 200
        )
        assert {
            item["name"]
            for item in rpc(token, "tools/list", {}).json()["result"]["tools"]
        } == {"find_assets", "read_document", "preview_asset", "get_montage_workflow"}
        workflow = call(token, "get_montage_workflow")["content"][0]["text"]
        from app.infrastructure.starter_prompts.templates import load_catalog

        assert workflow.startswith(load_catalog().workflow())
        assert "Схемы и материалы" in workflow
        reply = call(token, "find_assets", query="Промпты", limit=1)
        assert not reply["isError"], reply
        result = reply["structuredContent"]
        assert result["next_offset"] == 1
        asset = result["items"][0]
        assert asset["path"].startswith("Промпты/")
        vid = asset["version_id"]
        text = call(token, "read_document", version_id=vid, limit=8)[
            "structuredContent"
        ]
        assert len(text["text"]) == 8 and text["next_offset"] == 8
        from app.infrastructure.database.models import DocumentVersionModel

        with session_factory().begin() as session:
            assert session.get(DocumentVersionModel, UUID(vid)).search_text is None
        match = call(token, "find_assets", query=text["text"], limit=1)
        assert not match["isError"] and match["structuredContent"]["items"]
        assert call(issue(other), "read_document", version_id=vid)["isError"]
        project_id = UUID(project.rsplit("/", 1)[1])
        user_id = UUID(client.get("/api/v1/me", headers=owner).json()["id"])
        knowledge_service().import_examples(project_id, user_id, example_entries())
        for kind in ("image", "video"):
            row = call(token, "find_assets", kind=kind)["structuredContent"]["items"][0]
            block = call(token, "preview_asset", version_id=row["version_id"])[
                "content"
            ][0]
            assert block["type"] == "image" and block["mimeType"] == "image/jpeg"
            assert max(Image.open(BytesIO(b64decode(block["data"]))).size) <= 768
        installed = client.post(f"{project}/montage/focus", headers=owner)
        installed.raise_for_status()
        styled = call(
            token, "get_montage_workflow", template_folder=installed.json()["id"]
        )
        styled_text = styled["content"][0]["text"]
        assert not styled.get("isError") and "visual.reuse_scene" in styled_text
        assert (
            load_catalog().starter_prompts()[0].content.decode().strip() in styled_text
        )
        assert (
            "Пример.mp4" not in styled_text and "motion_samples.mp4" not in styled_text
        )
        replacement = issue(project)
        assert rpc(token, "tools/list", {}).status_code == 401
        assert client.delete(endpoint, headers=admin).status_code == 204
        assert rpc(replacement, "tools/list", {}).status_code == 401
        expired = issue(project)
        with session_factory()() as session:
            session.execute(
                update(ProjectAgentTokenModel)
                .where(ProjectAgentTokenModel.project_id == project_id)
                .values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
            )
            session.commit()
        assert rpc(expired, "tools/list", {}).status_code == 401


def test_lumean_speech_lifecycle(login):
    import httpx
    from app.application.voices.speech import SpeechService
    from app.container import speech_service
    from app.infrastructure.database.repositories.speech import SqlSpeechRepository
    from app.infrastructure.providers.speech.lumean import LumeanElevenLabs

    template, order, request = uuid4(), uuid4(), uuid4()
    calls = []

    def upstream(req):
        import json

        path = req.url.path.rsplit("/", 1)[-1]
        body = json.loads(req.content) if req.content else {}
        assert req.headers["X-API-KEY"] == "test"
        calls.append(path)
        if path == "templates":
            assert body["config"]["tts_settings"]["voice_id"] == "my-voice"
            data = {"id": str(template)}
        elif path == "orders":
            settings = body["config_override"]["tts_settings"]["voice_settings"]
            assert (settings["speed"], settings["style"]) == (0.92, 0.65)
            assert body["template_id"] == str(template) and body["name"] == str(request)
            data = {"id": str(order)}
        elif path == str(order):
            data = {"status": "completed", "result": {"files": ["final.mp3"]}}
        elif path == "url":
            assert body["path"] == "final.mp3"
            data = {"url": "https://example.test/final.mp3"}
        else:
            pytest.fail(path)
        return httpx.Response(200, json={"success": True, "data": data})

    owner, other = login(), login()
    with (
        httpx.Client(transport=httpx.MockTransport(upstream)) as provider,
        TestClient(app) as client,
    ):
        service = SpeechService(
            SqlSpeechRepository(), LumeanElevenLabs("test", provider)
        )
        app.dependency_overrides[speech_service] = lambda: service
        try:
            voice = client.post(
                "/api/v1/voices",
                headers=owner,
                json={
                    "name": "Диктор",
                    "voice_id": "my-voice",
                    "voice_speed": 0.92,
                    "voice_style": 0.65,
                },
            ).json()["id"]
            path = f"/api/v1/voices/{voice}/speech"
            payload = {"text": "Привет", "request_id": str(request)}
            assert client.post(path, headers=other, json=payload).status_code == 404
            for _ in range(2):
                assert client.post(path, headers=owner, json=payload).status_code == 202
            assert (
                client.post(
                    path, headers=owner, json={**payload, "text": "Другой текст"}
                ).status_code
                == 409
            )
            assert client.get(path, headers=owner).json() == [str(request)]
            assert (
                client.get(path + "/" + str(request), headers=other).status_code == 404
            )
            assert client.get(path + "/" + str(request), headers=owner).json() == {
                "status": "completed",
                "url": "https://example.test/final.mp3",
            }
            assert calls == ["templates", "orders", str(order), "url"]
        finally:
            app.dependency_overrides.pop(speech_service)


@pytest.mark.parametrize("provider", ["codex", "claude"])
def test_managed_script_runs_without_mcp(login, monkeypatch, provider):
    import httpx
    from app.container import script_writer
    from app.infrastructure.database.models import ScriptJobModel

    owner, stranger = login(), login()
    key = "OPENAI_API_KEY" if provider == "codex" else "ANTHROPIC_API_KEY"
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("CONTENT_MILL_SCRIPT_MODEL", raising=False)
    monkeypatch.setenv("CONTENT_MILL_SCRIPT_PROVIDER", "")
    calls = []
    foreign_version = uuid4()

    def respond(url, *, headers, json, timeout):
        calls.append(json)
        if len(calls) == 1:
            import json as codec

            message = json.get("input", json.get("messages"))[0]["content"][0]["text"]
            catalog = codec.loads(message)["catalog"]
            output = codec.dumps(
                {
                    "query": "",
                    "versions": [str(foreign_version), str(catalog[0]["version_id"])],
                }
            )
        else:
            output = "Готовый сценарий тестового ролика"
            assert "materials" in str(json) and str(foreign_version) not in str(json)
            assert "version_id" in str(json)
        if provider == "codex":
            assert url == "https://api.openai.com/v1/responses"
            body = {
                "status": "completed",
                "output": [
                    {
                        "type": "message",
                        "content": [{"type": "output_text", "text": output}],
                    }
                ],
            }
        else:
            assert url == "https://api.anthropic.com/v1/messages"
            body = {
                "stop_reason": "end_turn",
                "content": [{"type": "text", "text": output}],
            }
        return httpx.Response(200, json=body, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", respond)
    client = TestClient(app)
    project = client.post(
        "/api/v1/projects", headers=owner, json={"name": "Сценарии"}
    ).json()["id"]
    path = f"/api/v1/projects/{project}/scripts"
    brief = {"brief": "Покажи преимущества продукта"}
    assert client.post(path, headers=owner, json=brief).status_code == 503
    monkeypatch.setenv(key, "test-only")
    assert client.post(path, headers=stranger, json=brief).status_code == 404
    assert client.get(path, headers=stranger).status_code == 404
    later = datetime.now(UTC) + timedelta(hours=1)
    scheduled = client.post(
        path, headers=owner, json={**brief, "run_at": later.isoformat()}
    )
    assert scheduled.status_code == 202
    assert not script_writer().run_next()
    assert (
        client.delete(path + "/" + scheduled.json()["id"], headers=owner).status_code
        == 204
    )
    queued = client.post(path, headers=owner, json=brief)
    assert queued.status_code == 202
    assert client.post(path, headers=owner, json=brief).status_code == 409
    assert script_writer().run_next()
    job = client.get(path, headers=owner).json()["items"][0]
    assert (
        job["status"] == "done" and job["result"] == "Готовый сценарий тестового ролика"
    )
    assert len(calls) == 2
    assert not script_writer().run_next()
    with session_factory()() as session:
        assert session.get(ScriptJobModel, UUID(job["id"])).model == job["model"]
        assert session.get(ProjectAgentTokenModel, UUID(project)) is None


@pytest.mark.parametrize("missing_folders", [False, True])
def test_avatar_library_project_snapshot_and_voice(login, video_model, missing_folders):
    owner, other = login(), login()
    with TestClient(app, headers=owner) as client:
        personal = client.post("/api/v1/avatars/workspace").json()["project_id"]
        assert client.get("/api/v1/projects").json()["items"] == []
        project = client.post("/api/v1/projects", json={"name": "Shoot"}).json()["id"]
        if missing_folders:
            destination = f"/api/v1/projects/{project}/nodes"
            for folder in client.get(destination + "/tree").json()["items"]:
                if folder["folder_role"] in {"avatars", "voices"}:
                    client.delete(
                        f"{destination}/{folder['id']}",
                        headers={"If-Match": str(folder["revision"])},
                    ).raise_for_status()
        base = f"/api/v1/projects/{personal}/nodes"
        root = next(
            n
            for n in client.get(base + "/tree").json()["items"]
            if n["folder_role"] == "avatars"
        )
        avatar = client.post(
            base, json={"parent_id": root["id"], "name": "Анна", "kind": "folder"}
        ).json()
        doc = next(
            n
            for n in client.get(base + "/tree").json()["items"]
            if n["kind"] == "document"
        )
        assert client.put(
            f"{base}/{doc['id']}/content",
            headers={"If-Match": "1"},
            json={"content": "Портрет Анны", "format": "markdown"},
        ).is_success
        voice = client.post(
            "/api/v1/voices",
            json={
                "name": "Voice A",
                "voice_id": "external-a",
                "model": "eleven_multilingual_v2",
            },
        ).json()
        linked = client.patch(
            f"/api/v1/voices/{voice['id']}/projects", json={"add": [personal]}
        ).json()[0]
        client.put(
            f"{base}/{avatar['id']}/profile",
            headers={"If-Match": "1"},
            json={"linked_voice_id": linked["id"]},
        ).raise_for_status()
        assign = f"/api/v1/avatars/{avatar['id']}/projects/{project}"
        assert client.post(assign, headers=other).status_code == 404
        assigned = client.post(assign).json()["node_id"]
        assert client.post(assign).json()["node_id"] == assigned
        assert client.post("/api/v1/avatars/workspace").json()["assignments"] == {
            avatar["id"]: [project]
        }
        videos = f"/api/v1/projects/{project}/videos"
        options = client.get(videos + "/options").json()
        character = next(a for a in options["avatars"] if a["id"] == assigned)
        assert character["default_voice_id"] == options["cast_voices"][0]["id"]
        assert client.get("/api/v1/voices").json()[0]["project_ids"] == [project]
        body = {
            "title": "Бриф",
            "characters": [
                {"character_id": assigned, "voice_id": character["default_voice_id"]}
            ],
        }
        assert (voice["voice_speed"], voice["voice_style"]) == (1.1, 0.4)
        fields = {
            "description": "",
            "voice_language": "",
            "voice_gender": None,
            "voice_model": "eleven_multilingual_v2",
            "elevenlabs_voice_id": "external-a",
        }
        url = "/api/v1/voices/" + voice["id"]
        assert client.patch(url, json={**fields, "voice_speed": 1.3}).status_code == 422
        assert (
            client.patch(url, json={**fields, "voice_style": -0.01}).status_code == 422
        )
        client.patch(
            url, json={**fields, "voice_speed": 0.95, "voice_style": 0}
        ).raise_for_status()
        saved = client.patch(url, json=fields).json()
        assert (saved["voice_speed"], saved["voice_style"]) == (0.95, 0)
        result = client.post(videos, json=body)
        result.raise_for_status()
        settings = result.json()["settings"]
        cast = settings["characters"][0]
        assert (
            cast["display_name"] == "Анна"
            and cast["voice"]["elevenlabs_voice_id"] == "external-a"
        )
        assert (cast["voice"]["speed"], cast["voice"]["style"]) == (0.95, 0)
        assert cast["files"] == []
        assert all(s["format"] == "markdown" for s in settings["sources"])
        # Upload after assignment, with no media in the project snapshot.
        from contextlib import ExitStack

        from app.application.knowledge.seed_documents import create_entry
        from app.application.videos.cast import avatar_references
        from app.container import video_production
        from app.domain.knowledge import ExampleEntry

        worker = video_production()
        with worker.work() as work, ExitStack() as cleanup:
            tree = work.knowledge.list(UUID(personal))
            for folder_name in ("Лицо крупным планом", "Разрешения"):
                folder = next(
                    n
                    for n in tree
                    if n.parent_id == UUID(avatar["id"]) and n.name == folder_name
                )
                create_entry(
                    UUID(personal),
                    folder.id,
                    ExampleEntry(
                        "photo", None, "photo.jpg", "image", b"photo", "image/jpeg"
                    ),
                    work.knowledge,
                    worker.store,
                    cleanup,
                )
            work.commit()
            cleanup.pop_all()
        with worker.work() as work:
            refs = avatar_references(work, UUID(project), [cast])
        assert [(r["role"], r["workspace"], r["character_id"]) for r in refs] == [
            ("face_reference", personal, assigned)
        ]
        assert worker.read(UUID(personal), refs[0]["id"]) == ("image/jpeg", b"photo")
        assert (
            client.post(
                videos,
                json={"title": "Other", "characters": [{"character_id": avatar["id"]}]},
            ).status_code
            == 422
        )
        client.post(
            videos + "/" + result.json()["id"] + "/actions", json={"action": "delete"}
        ).raise_for_status()


def test_admin_client_settings_are_private_and_seed_new_videos(
    login, video_model, monkeypatch
):
    admin, customer = login(admin=True), login()
    with TestClient(app) as client:
        me = "/api/v1/me"
        base = "/api/v1/admin/clients"
        name = "Studio " + str(uuid4())
        project = client.post(
            "/api/v1/projects", headers=customer, json={"name": name}
        ).json()["id"]
        path = "/api/v1/projects/" + project
        assert client.get(me, headers=admin).json()["is_admin"]
        assert not client.get(me, headers=customer).json().get("is_admin")
        assert client.get(base).status_code == 401
        assert client.get(base, headers=customer).status_code == 403

        def listed(mode=None):
            params = {"q": name}
            if mode:
                params["mode"] = mode
            return client.get(base, params=params, headers=admin).json()

        row = listed()["items"][0]
        assert row["id"] == project and row["sales_mode"] == "unassigned"
        settings = {
            "sales_mode": "implementation",
            "package_name": "Запуск",
            "delivery_notes": "Внутренний бриф",
            "video_duration": 40,
            "video_style": "Детали товара",
            "revision": row["admin_revision"],
        }
        assert (
            client.put(
                base + "/" + project, headers=customer, json=settings
            ).status_code
            == 403
        )
        assert (
            client.put(
                base + "/" + project,
                headers=admin,
                json={**settings, "video_duration": 999},
            ).status_code
            == 422
        )
        assert (
            client.put(base + "/" + project, headers=admin, json=settings).status_code
            == 204
        )
        assert (
            client.put(base + "/" + project, headers=admin, json=settings).status_code
            == 409
        )
        assert listed("saas")["items"] == []
        updated = listed("implementation")
        assert updated["totals"] == {"implementation": 1}
        assert updated["items"][0]["delivery_notes"] == settings["delivery_notes"]
        options = client.get(path + "/videos/options", headers=customer).json()
        assert options["defaults"] == {
            "duration": 40,
            "editing_style": "Монтаж по озвучке",
        }
        assert (
            "Внутренний бриф"
            not in str(options) + client.get(path, headers=customer).text
        )
        for payload, secs in [
            ({"title": "Авто"}, 40),
            (
                {"title": "Свой", "duration": 20, "editing_style": "Динамичный"},
                20,
            ),
        ]:
            draft = client.post(path + "/videos", headers=customer, json=payload)
            assert draft.status_code == 201
            params = draft.json()["settings"]
            assert (params["duration"], params["editing_style"]) == (
                secs,
                "Монтаж по озвучке",
            )
        assert listed()["items"][0]["video_count"] == 2
        assert (
            client.put(
                base + "/" + project,
                headers=admin,
                json={
                    **settings,
                    "revision": row["admin_revision"] + 1,
                    "sales_mode": "saas",
                },
            ).status_code
            == 204
        )
        assert listed("saas")["items"][0]["id"] == project


def test_single_edit_catalog(login):
    owner = login()
    with TestClient(app, headers=owner) as client:
        assert client.get("/api/v1/motion/styles").json() == []
        assert [r["id"] for r in client.get("/api/v1/motion/reels").json()] == ["edit"]


def add_narrator(client, project):
    voice = client.post(
        "/api/v1/voices", json={"name": "Рассказчик", "voice_id": "narrator-test"}
    ).json()
    return client.patch(
        f"/api/v1/voices/{voice['id']}/projects", json={"add": [project]}
    ).json()[0]["id"]


def test_reference_review_precedes_storyboard_and_survives_retry(
    login, video_model, monkeypatch
):
    from unittest.mock import Mock

    from app.container import video_production

    owner = login()
    worker = video_production()
    worker.model = Mock()
    monkeypatch.setattr(
        "app.lifespan.video_production", lambda: Mock(run_next=lambda: False)
    )
    monkeypatch.setenv("POLZA_API_KEY", "test")
    monkeypatch.setenv("HEYGEN_API_KEY", "test")
    with TestClient(app, headers=owner) as client:
        project = client.post("/api/v1/projects", json={"name": "Референсы"}).json()[
            "id"
        ]
        user = client.get("/api/v1/me").json()["id"]
        knowledge_service().import_examples(
            UUID(project), UUID(user), example_entries()
        )
        base = f"/api/v1/projects/{project}/videos"
        sources = client.get(base + "/options").json()["sources"]
        visuals = [
            next(s["id"] for s in sources if s["format"] == fmt)
            for fmt in ("image/png", "video/mp4")
        ]
        draft = client.post(
            base, json={"title": "Цвет и движение", "duration": 15, "sources": visuals}
        ).json()
        path = f"{base}/{draft['id']}"
        script = "Камера приближается к детали."
        client.post(
            path + "/actions", json={"action": "script", "value": script}
        ).raise_for_status()

        # Continue a saved production from before the single workflow rollout.
        with session_factory().begin() as session:
            saved = session.get(VideoModel, UUID(draft["id"]))
            saved.settings = {
                **saved.settings,
                "edit_profile": None,
                "production": {"stage": "narration"},
                "short_shots": True,
                "sources": [v for v in saved.settings["sources"] if v["id"] in visuals],
            }
        narrator = add_narrator(client, project)

        def resume():
            return client.post(
                path + "/actions", json={"action": "assemble", "value": narrator}
            ).json()["settings"]["production"]["stage"]

        reviews = []

        def review(instructions, text, images, materials):
            data = json.loads(text)
            ((version, fmt, original),) = materials
            assert data["script"] == script and original
            assert data["source"]["id"] == version
            times = data["sample_times_ms"]
            if fmt.startswith("video/"):
                assert 1 < len(times) == len(images) <= 6 and times == sorted(
                    set(times)
                )
                assert len(set(images)) > 1
            else:
                assert times == [] and len(images) == 1
            for image in images:
                assert Image.open(BytesIO(b64decode(image))).format == "JPEG"
            reviews.append(version)
            return json.dumps(
                {
                    "appearance": "Цвет и композиция",
                    "observed_motion": None,
                    "script_application": "Крупный план детали",
                }
            )

        assert resume() == "narration"
        from app.application.videos.reel_media import Word
        from app.infrastructure.video.video_edit import wav_bytes

        worker.speech = Mock()
        worker.speech.submit_line.return_value = "one-order"
        audio = wav_bytes(bytes(15001 * 48))
        worker.speech.collect_line.return_value = audio
        worker.editor = Mock()
        worker.editor.narration_track.return_value = (audio, 15001)
        assert worker.run_next()
        assert worker.speech.submit_line.call_args.args[1] == script
        with session_factory().begin() as session:
            session.get(VideoModel, UUID(draft["id"])).ready_at = datetime.now(UTC)
        assert worker.run_next()
        words = [
            Word(text=w, start_ms=i * 3000 + 50, end_ms=(i + 1) * 3000)
            for i, w in enumerate(script.split())
        ]
        worker.reel_media = Mock()
        worker.reel_media.transcribe.return_value = words

        def align(instructions, text, images, materials):
            payload = json.loads(text)
            assert payload["duration_ms"] == 15001
            assert list(materials) == [(payload["audio_version"], "audio/wav", audio)]
            return json.dumps({"intervals": [w.model_dump() for w in words]})

        worker.timing_model = Mock()
        worker.timing_model.generate_storyboard.side_effect = align
        assert worker.run_next()
        worker.speech.submit_line.assert_called_once()
        worker.model.generate_storyboard.side_effect = review
        assert worker.run_next()
        worker.model.generate_storyboard.side_effect = ValueError("Invalid review")
        assert worker.run_next()
        assert client.get(path).json()["status"] == "failed"
        assert resume() == "reference_analysis"
        worker.model.generate_storyboard.side_effect = review
        assert worker.run_next()
        assert sorted(reviews) == sorted(visuals)
        state = client.get(path).json()["settings"]["production"]
        assert state["stage"] == "storyboard"
        assert set(state["inputs"]) == set(visuals)

        def storyboard(instructions, text, images, originals):
            data = json.loads(text)
            assert data["script"] == script and data["duration_ms"] == 15001
            assert data["narration_words"] == [w.model_dump() for w in words]
            assert {n["version_id"] for n in data["reference_analysis"]} == set(visuals)
            assert all(
                n["script_application"] == "Крупный план детали"
                for n in data["reference_analysis"]
            )
            shot = {
                "keep_ms": 3750,
                "label": "Деталь",
                "composition": "Крупный план",
                "cast_and_wardrobe": "Товар",
                "cut": "На движении",
                "image_prompt": "Деталь в центре",
                "video_prompt": "Камера приближается",
                "utterances": [],
                "reference_ids": visuals,
            }
            return json.dumps(
                {
                    "scenes": [
                        dict(
                            shot, keep_ms=3751 if i == 3 else 3750, camera_setup=camera
                        )
                        for i, camera in enumerate(["wide", "profile"] * 2)
                    ]
                }
            )

        worker.model.generate_storyboard.side_effect = storyboard
        assert worker.run_next()
        assert client.get(path).json()["settings"]["production"]["stage"] == "frame"


def test_assembly_opens_one_video_before_script_generation(
    login, video_model, monkeypatch
):
    from types import SimpleNamespace

    from app.container import video_production
    from app.domain.video import VideoTextUnavailable

    worker = video_production()
    monkeypatch.setattr(
        "app.lifespan.video_production", lambda: SimpleNamespace(run_next=lambda: False)
    )
    monkeypatch.setenv("POLZA_API_KEY", "test")
    monkeypatch.setenv("HEYGEN_API_KEY", "test")
    owner = login()
    calls = []
    prepare = worker.script_generator.prepare

    def prepare_script(*args):
        calls.append(args[1])
        if len(calls) == 1:
            raise VideoTextUnavailable() from TimeoutError()
        return prepare(*args)

    monkeypatch.setattr(worker.script_generator, "prepare", prepare_script)
    with TestClient(app, headers=owner) as client:
        project = client.post("/api/v1/projects", json={"name": "Мастер"}).json()["id"]
        base = f"/api/v1/projects/{project}/videos"
        knowledge_service().import_examples(
            UUID(project),
            UUID(client.get("/api/v1/me").json()["id"]),
            example_entries(),
        )
        source = next(
            s["id"]
            for s in client.get(base + "/options").json()["sources"]
            if s["format"].startswith("image/")
        )
        payload = {
            "title": "Обзор",
            "assemble": True,
            "sources": [source],
            "presenter_photo_id": source,
            "creation_id": str(uuid4()),
            "narrator_id": add_narrator(client, project),
        }
        response = client.post(base, json=payload)
        assert response.status_code == 201
        path = f"{base}/{response.json()['id']}"
        item = client.get(path).json()
        assert item["generation_started_at"] and item["generation_finished_at"] is None
        assert item["status"] == "generating" and item["script"] == ""
        assert item["settings"]["production"]["stage"] == "script"
        assert client.post(base, json=payload).json()["id"] == item["id"]
        assert len(client.get(base).json()["items"]) == 1
        assert calls == []
        assert worker.run_next()
        failed = client.get(path).json()
        assert failed["settings"]["production"]["failure"] == {
            "stage": "script",
            "reason": "timeout",
        }
        assert failed["status"] == "failed"
        assert failed["generation_finished_at"] >= item["generation_started_at"]
        client.post(path + "/actions", json={"action": "assemble"}).raise_for_status()
        assert worker.run_next()
        prepared = client.get(path).json()
        assert prepared["generation_finished_at"] is None
        assert prepared["generation_started_at"] == item["generation_started_at"]
        assert prepared["settings"]["production"]["stage"] == "narration"
        assert prepared["script"] and prepared["caption"] and not prepared["journal"]
        assert calls == ["Обзор", "Обзор"]


@pytest.mark.parametrize("use_avatar", [False, True])
def test_reference_edit_preview_approval_and_reusable_presenter_windows(
    login, video_model, monkeypatch, use_avatar
):
    from unittest.mock import Mock
    from zipfile import ZipFile

    from app.application.videos.reel_media import Word
    from app.container import video_production
    from app.infrastructure.video.video_edit import wav_bytes

    worker = video_production()
    monkeypatch.setattr(
        "app.lifespan.video_production", lambda: Mock(run_next=lambda: False)
    )
    monkeypatch.setenv("HEYGEN_API_KEY", "fixture")
    monkeypatch.setenv("LUMEAN_API_KEY", "fixture")
    worker.model = Mock()
    worker.timing_model = Mock()
    worker.speech = Mock()
    worker.lipsync = Mock()
    worker.reference_renderer = Mock()
    worker.reference_renderer.animation_files.return_value = [
        ("preview.mp4", "video", "video/mp4", b"preview"),
        ("layer.mov", "file", "video/quicktime", b"layer"),
    ]
    worker.reference_renderer.portrait.return_value = b"normalized image"
    worker.reference_renderer.render.return_value = (b"rendered", {})
    worker.reference_renderer.preview.return_value = b"preview"
    worker.lipsync.submit.side_effect = ["face-1", "face-2", "face-3", "face-4"]
    worker.lipsync.collect.return_value = b"avatar"
    worker.precision = Mock()
    worker.precision.submit.side_effect = ["sync-1", "sync-2", "sync-3", "sync-4"]
    worker.precision.collect.return_value = b"aligned"
    monkeypatch.setattr(worker.editor, "inspect", lambda *args, **kwargs: (1000, None))
    words = [
        Word(text="Ёлки", start_ms=i * 1000, end_ms=i * 1000 + 500) for i in range(20)
    ]
    script = " ".join(w.text for w in words)
    audio = wav_bytes(bytes(i % 251 for i in range(20000 * 48)))
    worker.speech.submit_line.return_value = "single"
    worker.speech.collect_line.return_value = audio
    monkeypatch.setattr(worker.editor, "narration_track", lambda data: (data, 20000))
    worker.reel_media = Mock()
    worker.reel_media.transcribe.return_value = words
    worker.timing_model.generate_storyboard.return_value = json.dumps(
        {"intervals": [w.model_dump() for w in words]}
    )
    worker.model.generate_storyboard.return_value = json.dumps(
        {
            "appearance": "портрет",
            "observed_motion": None,
            "script_application": "ведущий",
        }
    )

    def graphic_reply(instruction, text, images, *media):
        payload = json.loads(text)
        if "templates" in payload:
            return json.dumps(
                {
                    "template_id": None,
                    "example_ids": payload["available_style_examples"][:2],
                    "reason": "Original mechanism",
                }
            )
        if "sample_frames" in payload:
            assert len(images) == 4 + len(payload["style_examples"])
            return json.dumps(
                {
                    "approved": True,
                    "matches_style": True,
                    "observation": "The object rises",
                }
            )
        assert len(images) == len(payload["style_examples"]) == 2
        return json.dumps(
            {
                "name": "Рост дерева",
                "english": "Growing tree",
                "code": "def draw_frame(image, frame, frames, result_frame, params): pass",
                "config": {"description": "Высота дерева", "params": {}},
            }
        )

    worker.model.generate.side_effect = graphic_reply
    worker.model.generate_edit.side_effect = graphic_reply
    monkeypatch.setattr(
        worker.preview,
        "render",
        lambda *args, **kwargs: f"frame-{kwargs.get('at_ms', 0)}".encode(),
    )
    worker.model.generate_word_plan.return_value = json.dumps(
        {
            "target_percent": {"presenter": 20, "photo": 0, "chart": 25, "insert": 55},
            "mix_reason": "Условный расчёт и два уточнения",
            "scenes": [
                {
                    "direction": "Раскрыть условие на опорном слове",
                    "start_word": i,
                    "result_word": i if i in (0, 6, 13, 19) else i + 1,
                    "source": "Условный пример",
                    "visual": {"kind": "face"}
                    if i in (0, 6, 13, 19)
                    else {
                        "kind": "motion_brief",
                        "category": "chart" if i in (1, 3) else "insert",
                        "subject": "Дерево",
                        "opening": "Саженец",
                        "action": "Растёт",
                        "result": "Полная крона",
                    },
                }
                for i in (0, 1, 3, 6, 7, 10, 13, 14, 16, 19)
            ],
            "captions": [{"first": i, "last": i + 1} for i in range(0, 20, 2)],
        }
    )

    def prepare(scope, title, settings, context, sources):
        settings["script_beats"] = [
            {
                "text": script,
                "anchor": "Ёлки",
                "fact_source": "Условный пример",
                "display_numbers": [],
            }
        ]
        return script, "Подпись", []

    monkeypatch.setattr(worker.script_generator, "prepare", prepare)
    with TestClient(app, headers=login()) as client:
        project = client.post("/api/v1/projects", json={"name": "Пилот"}).json()["id"]
        knowledge_service().import_examples(
            UUID(project),
            UUID(client.get("/api/v1/me").json()["id"]),
            example_entries(),
        )
        base = f"/api/v1/projects/{project}/videos"
        sources = client.get(base + "/options").json()["sources"]
        photo = next(s["id"] for s in sources if s["format"] == "image/png")
        if use_avatar:
            with worker.work() as work:
                nodes = work.knowledge.list(UUID(project))
                face_folder = next(n for n in nodes if n.name == "Лицо крупным планом")
                node = work.knowledge.get(
                    UUID(project),
                    UUID(next(s["node_id"] for s in sources if s["id"] == photo)),
                )
                work.knowledge.change(
                    UUID(project), node.id, node.revision, parent_id=face_folder.id
                )
                work.commit()
            worker.frames = Mock()
            worker.frames.submit.return_value = "office-order"
            worker.frames.collect.return_value = b"office"
            worker.reference_renderer.office_photo.return_value = b"office png"
        payload = {
            "title": "Пилот",
            "duration": 20,
            "sources": [photo],
            "presenter_photo_id": photo,
            "narrator_id": add_narrator(client, project),
            "assemble": True,
        }
        assert client.post(
            base, json={**payload, "presenter_photo_id": None, "edit_profile": "story"}
        ).is_error

        def advance(video_id, target):
            path = f"{base}/{video_id}"
            for _ in range(60):
                item = client.get(path).json()
                state = item["settings"]["production"]
                if state["stage"] == target:
                    return state
                assert item["status"] == "generating", state
                with session_factory().begin() as session:
                    session.get(VideoModel, video_id).ready_at = datetime.now(UTC)
                assert worker.run_next()
            pytest.fail(f"Did not reach {target}")

        for reused in (False, True):
            result = client.post(base, json={**payload, "edit_profile": "numbers"})
            result.raise_for_status()
            video_id = UUID(result.json()["id"])
            path = f"{base}/{video_id}"
            state = advance(video_id, "reference_approve")
            if use_avatar:
                worker.frames.submit.assert_called_once()
                assert (
                    worker.frames.submit.call_args.args[0]
                    == worker.read(UUID(project), state["office"]["prompt"])[1].decode()
                )
                assert (
                    worker.reference_renderer.render.call_args.args[2][
                        "presenter-office"
                    ]
                    == b"office png"
                )
                with worker.work() as work:
                    asset = work.agent.asset(
                        UUID(project), UUID(state["office"]["photo"])
                    )
                    saved = work.knowledge.get(UUID(project), asset[2].node_id)
                    parent = work.knowledge.get(UUID(project), saved.parent_id)
                    assert (
                        parent.name == "Сгенерированные фотографии"
                        and parent.parent_id == face_folder.parent_id
                    )
                    assert saved.description.startswith(
                        "office-approved" if reused else "office-candidate"
                    )
            assert "edit-draft.mp4" in state["files"]
            item = client.get(path).json()
            assert item["settings"]["edit_profile"] == "edit"
            context = json.loads(worker.model.generate_word_plan.call_args.args[1])
            assert context["word_columns"][2:] == ["start_frame", "end_frame"]
            assert "animation_catalog" not in context
            assert "template_id" not in json.dumps(context["schema"])
            assert "Задание на движение.md" not in context["project_directions"]
            assert "files" not in context["editing_catalog"]
            assert "Проверка рендера.md" not in context["project_directions"]
            assert (
                context["editorial_context"]["default_screen_time_percent"]["photo"]
                == 50
            )
            assert "Персонажи и сцены.md" in context["project_directions"]
            assert item["settings"]["post_lipsync"] is True
            assert "reel_format" not in item["settings"]
            assert not any(
                name.startswith(("reference-", "scene-")) for name in state["files"]
            )
            assert worker.lipsync.submit.call_count == (4 if reused else 0)
            assert client.post(
                path + "/actions", json={"action": "script", "value": "Другой текст"}
            ).is_error
            client.post(
                path + "/actions", json={"action": "assemble"}
            ).raise_for_status()
            if not reused:
                advance(video_id, "reference_precision")
                assert worker.run_next()
                worker.precision.collect.side_effect = TimeoutError()
                with session_factory().begin() as session:
                    session.get(VideoModel, video_id).ready_at = datetime.now(UTC)
                assert worker.run_next()
                interrupted = client.get(path).json()
                assert interrupted["status"] == "failed"
                assert interrupted["settings"]["production"]["operation"] == "sync-1"
                client.post(
                    path + "/actions", json={"action": "assemble"}
                ).raise_for_status()
                worker.precision.collect.side_effect = None
            state = advance(video_id, "done")
            tree = client.get(f"/api/v1/projects/{project}/nodes/tree").json()["items"]
            index = next(n for n in tree if n["folder_role"] == "montage_works")
            index_text = client.get(
                f"/api/v1/projects/{project}/nodes/{index['id']}/content"
            ).json()["content"]
            outputs = next(
                n
                for n in tree
                if n["folder_role"] == "montage_outputs"
                and n["parent_id"] == index["parent_id"]
            )
            final = next(
                n
                for n in tree
                if n["parent_id"] == outputs["id"]
                and n["id"] == state["montage_output_node"]
            )
            from zoneinfo import ZoneInfo

            date = (
                datetime.fromisoformat(item["created_at"])
                .astimezone(ZoneInfo("Europe/Moscow"))
                .strftime("%d%m%y")
            )
            name = f"Пилот {date}" + (" (2)" if reused else "")
            assert next(n["name"] for n in tree if n["id"] == state["folder"]) == name
            assert final["kind"] == "video" and final["name"] == name + ".mp4"
            assert index_text.count(f"/files/{final['public_id']}/1)") == 1
            versions_url = f"/api/v1/projects/{project}/nodes/{{}}/versions"
            original = client.get(
                versions_url.format(state["files"]["final.mp4"]["node"])
            ).json()["items"][0]
            assert (
                client.get(versions_url.format(final["id"])).json()["items"][0][
                    "sha256"
                ]
                == original["sha256"]
            )
            assert index_text.count("/files/") == (2 if reused else 1)
            assert {
                "edit-plan.json",
                "edit-assets.zip",
                "final.mp4",
                "validation.json",
                "preview.mp4",
            } <= set(state["files"])
            assert len(state["face_jobs"]) == 4
            assert all(r["reused"] == reused for r in state["face_jobs"].values())
            _, archive = worker.read(
                UUID(project), state["files"]["edit-assets.zip"]["version"]
            )
            with ZipFile(BytesIO(archive)) as z:
                assert len(json.loads(z.read("assets.json"))["faces"]) == 4
                assert z.read("narration.wav") == audio
                board = json.loads(z.read("storyboard.json"))
                assert board["target_percent"] == board["actual_percent"]
                assert board["format_frames"] == {
                    "presenter": 120,
                    "photo": 0,
                    "chart": 150,
                    "insert": 330,
                }
                assert board["scenes"][1]["executor"] == "motion_agent"
                assert board["scenes"][1]["visual"]["kind"] == "motion_brief"
                assert board["scenes"][1]["visual"]["category"] == "chart"
            assert (
                worker.lipsync.submit.call_count
                == worker.precision.submit.call_count
                == 4
            )
            assert all(r["reused"] == reused for r in state["precision_jobs"].values())
            for sync, avatar in zip(
                worker.precision.submit.call_args_list,
                worker.lipsync.submit.call_args_list,
                strict=True,
            ):
                assert sync.args[:2] == (b"avatar", avatar.args[1])
            faces = worker.reference_renderer.render.call_args.args[3]
            assert all(data == b"aligned" for data, offset in faces.values())
        assert worker.speech.submit_line.call_count == 2


def test_expense_attribution_receipts_and_account_boundaries(login, monkeypatch):
    from app.application.expenses.scope import expense_scope
    from app.infrastructure.database.models import ExpenseModel
    from app.infrastructure.providers.metering import (
        accept_media,
        begin_media,
        reported_price,
        settle_media,
    )
    from app.infrastructure.providers.text.astra_script import AstraCli

    owner, other = login(), login()
    video = uuid4()
    with TestClient(app, headers=owner) as client:
        user = UUID(client.get("/api/v1/me").json()["id"])
        project = UUID(
            client.post("/api/v1/projects", json={"name": "Costs"}).json()["id"]
        )

        def run(command, payload, folder, env, **opts):
            assert "--json" in command
            (folder / "result.txt").write_text("result")
            return json.dumps(
                {
                    "type": "turn.completed",
                    "usage": {
                        "input_tokens": 10000,
                        "cached_input_tokens": 4000,
                        "output_tokens": 2000,
                    },
                }
            )

        monkeypatch.setattr(
            "app.infrastructure.providers.text.codex_script.run_cli", run
        )
        with expense_scope("script", project=project, video=video):
            assert AstraCli("test").generate("instructions", "script", []) == "result"
        with expense_scope("reel_motion_score", project=project, video=video):
            model = "google/gemini-nano-banana-2.1"
            key = begin_media("polza", model, "orders", 1)
            accept_media(key, model, "order-01", 1)
            for _ in range(2):
                settle_media(
                    "polza",
                    "order-01",
                    {"status": "completed"},
                    reported_price("2.85", "RUB"),
                )
        with expense_scope("speech", owner=user):
            begin_media("lumean", "eleven_multilingual_v2", "characters", 125)
        report = client.get("/api/v1/expenses").json()
        totals = {row["currency"]: row for row in report["totals"]}
        assert {k: v["count"] for k, v in totals.items()} == {
            "RUB": 1,
            "USD": 1,
            None: 1,
        }
        assert float(totals["RUB"]["amount"]) == 2.85
        assert float(totals["USD"]["amount"]) == 0.1296
        assert {r["activity"] for r in report["activities"]} == {
            "script",
            "speech",
            "reel_motion_score",
        }
        assert len(client.get(f"/api/v1/expenses?video={video}").json()["items"]) == 2
        assert (
            client.get(f"/api/v1/expenses?project={project}", headers=other).json()[
                "totals"
            ]
            == []
        )
        assert client.get("/api/v1/admin/expenses", headers=other).status_code == 403
        administrator = login(admin=True)
        assert (
            client.get(
                f"/api/v1/admin/expenses?owner={user}", headers=administrator
            ).json()["totals"]
            == report["totals"]
        )
        with session_factory().begin() as session:
            session.execute(
                update(ExpenseModel)
                .where(ExpenseModel.owner_id == user)
                .values(occurred_at=datetime(2026, 11, 28, 21, 0, tzinfo=UTC))
            )
        assert (
            len(
                client.get("/api/v1/expenses?start=2026-11-29&end=2026-11-29").json()[
                    "items"
                ]
            )
            == 3
        )
        assert client.get("/api/v1/expenses?end=2026-11-28").json()["items"] == []


def test_receipt_is_settled_after_closing_voice_library(login, monkeypatch):
    from app.application.expenses.scope import expense_scope
    from app.container import reconcile_speech_expense, voice_catalog
    from app.infrastructure.database.models import ExpenseModel
    from app.infrastructure.providers.metering import accept_media, begin_media
    from app.infrastructure.providers.speech.lumean import LumeanElevenLabs

    with TestClient(app, headers=login()) as client:
        user = UUID(client.get("/api/v1/me").json()["id"])
        model = "eleven_multilingual_v2"
        order = uuid4()
        with expense_scope("speech", owner=user):
            key = begin_media("lumean", model, "characters", 125)
            accept_media(key, model, order, 125, reconcile=True)
        with session_factory().begin() as session:
            session.get(ExpenseModel, key).receipt_due_at = datetime.now(UTC)
        receipt = {
            "status": "completed",
            "price_formatted": "1.25",
            "tokens_from_quota": 10,
        }
        monkeypatch.setattr(
            LumeanElevenLabs, "_request", lambda self, method, path: receipt
        )
        monkeypatch.setenv("LUMEAN_API_KEY", "test")
        quote = {}
        monkeypatch.setattr(LumeanElevenLabs, "usd_quote", lambda self: quote.copy())
        assert reconcile_speech_expense()
        assert not reconcile_speech_expense()
        item = client.get("/api/v1/expenses").json()["items"][0]
        assert item["usage"] == {"characters": "125", "tokens_from_quota": 10}
        assert item["currency"] == "LMC" and float(item["amount"]) == 1.25
        quote.update(usd_per_lumcoin="0.12174", usd_rate_at="2026-11-29T17:00:00Z")
        assert reconcile_speech_expense()
        assert not reconcile_speech_expense()
        quote["usd_per_lumcoin"] = "0.22"
        with expense_scope("speech", owner=user):
            voice_catalog().order_receipt(order)
        report = client.get("/api/v1/expenses").json()
        item = report["items"][0]
        assert item["currency"] == "USD" and float(item["amount"]) == 0.152175
        assert item["usage"]["usd_per_lumcoin"] == "0.12174"
        assert item["basis"] == "estimated"
        assert len(report["totals"]) == 1 and report["totals"][0]["estimates"] == 1
        assert float(report["days"][0]["amount"]) == 0.152175
        assert float(report["activities"][0]["amount"]) == 0.152175


def test_crm_user_project_library_boundaries(login):
    admin, client_user, empty_user = login(admin=True), login(), login()
    with TestClient(app) as client:
        owner = client.get("/api/v1/me", headers=client_user).json()["id"]
        empty = client.get("/api/v1/me", headers=empty_user).json()["id"]
        project = client.post(
            "/api/v1/projects", headers=client_user, json={"name": "CRM studio"}
        ).json()["id"]
        prefix = "/api/v1/admin/users"
        user_path = f"{prefix}/{owner}"
        library = f"{user_path}/projects/{project}"
        assert client.get(prefix, headers=client_user).status_code == 403
        assert client.get(user_path, headers=admin).json()["items"][0]["id"] == project
        assert client.get(f"{prefix}/{empty}", headers=admin).json()["items"] == []
        assert (
            client.get(
                f"{prefix}/{empty}/projects/{project}", headers=admin
            ).status_code
            == 404
        )
        items = client.get(library, headers=admin).json()["nodes"]
        node = next(n["id"] for n in items if n["kind"] == "document")
        preview = library + "/nodes/" + node
        assert "content" in client.get(preview, headers=admin).json()
        assert client.get(preview, headers=client_user).status_code == 403
        assert (
            client.get(
                f"{prefix}/{empty}/projects/{project}/nodes/{node}", headers=admin
            ).status_code
            == 404
        )
        assert (
            client.get(
                f"/api/v1/projects/{project}/nodes/tree", headers=admin
            ).status_code
            == 404
        )


def test_animation_library_versions_and_order_scope(login, video_model, monkeypatch):
    from app.infrastructure.animations.presets import preset_source

    monkeypatch.setattr(
        "app.infrastructure.animations.renderer.render_animation",
        lambda *args, **kwargs: (b"sample", b"layer"),
    )
    with TestClient(app, headers=login()) as client:
        project = client.post("/api/v1/projects", json={"name": "Анимации"}).json()[
            "id"
        ]
        base = f"/api/v1/projects/{project}"
        second = client.post("/api/v1/projects", json={"name": "Другой проект"}).json()[
            "id"
        ]
        style = client.post(base + "/montage/michelin").json()["id"]
        source = {"name": "Календарь", **preset_source("calendar").model_dump()}
        saved = client.post(base + "/animations", json=source)
        saved.raise_for_status()
        identifier = saved.json()["id"]
        path = base + "/animations/" + identifier
        before = client.get(path).json()
        assert before["code"] == source["code"]
        assert (
            client.get(f"/api/v1/projects/{second}/animations/{identifier}").status_code
            == 404
        )
        client.put(
            path + "/style", json={"style": style, "enabled": True}
        ).raise_for_status()
        video = client.post(
            base + "/videos",
            json={"title": "Первый выпуск", "montage_folder_id": style},
        )
        video.raise_for_status()
        snapshot = video.json()["settings"]["animation_catalog"][identifier]
        assert snapshot["versions"] == before["versions"]
        source["config"]["params"]["last"] = 13
        edited = {**source, "identifier": identifier, "versions": before["versions"]}
        client.post(base + "/animations", json=edited).raise_for_status()
        assert client.post(base + "/animations", json=edited).status_code == 409
        assert client.get(path).json()["config"]["params"]["last"] == 13
        assert snapshot["config"]["params"]["last"] == 27
        client.put(
            path + "/style", json={"style": style, "enabled": False}
        ).raise_for_status()
        assert client.get(base + "/animations").json()["items"][0]["styles"] == []


def test_generated_animation_titles_and_per_attempt_expenses(login, monkeypatch):
    from app.container import animation_library
    from app.infrastructure.database.models import ExpenseModel
    from app.infrastructure.providers.text.astra_script import AstraCli

    service = animation_library()
    service.model = AstraCli("test")
    monkeypatch.setattr(service, "render", lambda *args: (b"preview", None))
    app.dependency_overrides[animation_library] = lambda: service
    try:
        owner, other = login(), login()
        with TestClient(app, headers=owner) as client:
            who = UUID(client.get("/api/v1/me").json()["id"])
            project = client.post(
                "/api/v1/projects", json={"name": "Templates"}
            ).json()["id"]
            base = f"/api/v1/projects/{project}/animations"
            sample = client.get("/api/v1/animations").json()[0]
            sample.update(name="Кольцо прогресса", english="Progress Ring")
            replies = iter([{**sample, "english": ""}, sample])

            def generate(command, payload, folder, env, **kwargs):
                (folder / "result.txt").write_text(json.dumps(next(replies)))
                return json.dumps(
                    {
                        "type": "turn.completed",
                        "usage": {"input_tokens": 1000, "output_tokens": 200},
                    }
                )

            monkeypatch.setattr(
                "app.infrastructure.providers.text.codex_script.run_cli", generate
            )
            brief = {"prompt": "Плавно заполни кольцо и покажи долю выполненного плана"}
            assert (
                client.post(base + "/generate", json=brief, headers=other).status_code
                == 404
            )
            draft = client.post(base + "/generate", json=brief)
            draft.raise_for_status()
            generated = draft.json()
            assert (generated["name"], generated["english"]) == (
                "Кольцо прогресса",
                "Progress Ring",
            )
            saved = client.post(base, json=generated)
            saved.raise_for_status()
            detail = client.get(base + "/" + saved.json()["id"]).json()
            assert (
                detail["english"] == generated["english"]
                and detail["name"] == generated["name"]
            )
            with session_factory()() as session:
                charges = session.scalars(
                    select(ExpenseModel).where(ExpenseModel.project_id == UUID(project))
                ).all()
                assert len(charges) == 2
                assert all(
                    c.owner_id == who
                    and c.activity == "animation"
                    and c.amount > 0
                    and c.usage["output_tokens"] == 200
                    for c in charges
                )
    finally:
        app.dependency_overrides.pop(animation_library, None)


def test_animation_reference_analysis_and_preset_context(login, monkeypatch):
    from app.application.expenses.scope import current_expense
    from app.container import animation_library

    service = animation_library()
    sample = service.preset("ring")
    generated = {**sample, "name": "Кольцо прогресса", "english": "Progress Ring"}
    calls = []

    class Model:
        def generate(self, instructions, text, images):
            scope = current_expense.get()
            calls.append((scope, text, images))
            return (
                "A thin lime ring."
                if scope.activity == "animation_reference"
                else json.dumps(generated)
            )

    service.model = Model()
    monkeypatch.setattr(service.agents, "preview", lambda scope, ref: b"pixels")
    monkeypatch.setattr(service, "render", lambda *args: (b"mp4", None))
    owner, other = login(), login()
    app.dependency_overrides[animation_library] = lambda: service
    try:
        with TestClient(app, headers=owner) as client:
            uid = UUID(client.get("/api/v1/me").json()["id"])
            pid = client.post("/api/v1/projects", json={"name": "References"}).json()[
                "id"
            ]
            path = f"/api/v1/projects/{pid}/animations"
            ref = {"reference": str(uuid4()), "language": "en"}
            assert (
                client.post(path + "/analyze", json=ref, headers=other).status_code
                == 404
            )
            description = client.post(path + "/analyze", json=ref).json()["description"]
            assert (
                len(calls) == 1
                and calls[0][0].owner == uid
                and calls[0][0].project == UUID(pid)
            )
            assert calls[0][1:] == ("en", ["cGl4ZWxz"])
            client.post(
                path + "/generate",
                json={
                    "reference": ref["reference"],
                    "prompt": "Draw a ring",
                    "analysis": description,
                },
            ).raise_for_status()
            assert json.loads(calls[-1][1])["reference_appearance"] == description
            assert calls[-1][2] == calls[0][2]
            client.post(
                path + "/generate", json={"preset": "ring", "prompt": "Show the share"}
            ).raise_for_status()
            assert json.loads(calls[-1][1])["style_reference"]["code"] == sample["code"]
            assert calls[-1][2] == []
    finally:
        app.dependency_overrides.pop(animation_library, None)


def test_public_link_lookup_is_typed_and_owner_scoped(login):
    import re

    owner, stranger, admin = login(), login(), login(admin=True)
    with TestClient(app, headers=owner) as client:
        project = client.post("/api/v1/projects", json={"name": "Links"}).json()
        path = f"/api/v1/projects/{project['id']}/nodes"
        node = client.post(path, json={"name": "Folder", "kind": "folder"}).json()
        endpoint = "/api/v1/public-links"
        groups = {
            "project": [project["id"], project["public_id"]],
            "node": [node["id"]],
        }
        expected = {
            "project": [{"id": project["id"], "code": project["public_id"]}],
            "node": [
                {"id": node["id"], "code": node["public_id"], "project": project["id"]}
            ],
        }
        assert re.fullmatch(r"p-[0-9]{6,10}", project["public_id"])
        assert re.fullmatch(r"n-[0-9]{6,10}", node["public_id"])
        assert client.post(endpoint, json=groups).json() == expected
        assert client.post(endpoint, json=groups, headers=admin).json() == expected
        assert client.post(endpoint, json=groups, headers=stranger).json() == {
            "project": [],
            "node": [],
        }
        assert client.post(endpoint, json={"project": [node["public_id"]]}).json() == {
            "project": []
        }
        client.delete(
            path + "/" + node["id"], headers={"If-Match": "1"}
        ).raise_for_status()
        assert client.post(endpoint, json={"node": [node["public_id"]]}).json() == {
            "node": []
        }


def test_video_output_name_uses_moscow_date_and_fits_knowledge_node():
    from app.application.videos.output_names import video_output_name

    time = datetime(2026, 11, 29, 21, 30, tzinfo=UTC)
    assert video_output_name(" / ", time, []) == "Ролик 301126"
    assert (
        video_output_name("Обзор / камеры", time, ["обзор камеры 301126.mp4"], ".mp4")
        == "Обзор камеры 301126 (2).mp4"
    )
    first = video_output_name("Я" * 180, time, [], ".mp4")
    second = video_output_name("Я" * 180, time, [first], ".mp4")
    assert len(first) == len(second) == 160
    assert second.endswith(" 301126 (2).mp4")


def test_focus_catalog_and_separate_project_copies(login):
    owner = login()
    with TestClient(app, headers=owner) as client:
        project = client.post("/api/v1/projects", json={"name": "Print Studio"}).json()[
            "id"
        ]
        catalog = {row["slug"]: row for row in client.get("/api/v1/montage").json()}
        assert catalog["focus"]["english_title"] == "Fast reel edit with photo inserts"
        base = f"/api/v1/projects/{project}"
        folders = {
            slug: client.post(f"{base}/montage/{slug}").json()["id"]
            for slug in ("michelin", "focus")
        }
        assert folders["michelin"] != folders["focus"]
        assert client.post(f"{base}/montage/focus").json()["id"] == folders["focus"]
        nodes = client.get(f"{base}/nodes/tree").json()["items"]
        for slug, folder in folders.items():
            children = {n["name"]: n for n in nodes if n["parent_id"] == folder}
            docs = {
                n["name"]: n
                for n in nodes
                if n["parent_id"] == children["Промпты"]["id"]
            }
            prompt = client.get(
                f"{base}/nodes/{docs['Правила стиля.md']['id']}/content"
            ).json()
            assert ("visual.reuse_scene" in prompt["content"]) == (slug == "focus")
            assert {n["name"] for n in children.values() if n["kind"] != "folder"} == {
                "Пример.mp4",
                "Готовые работы.md",
            }


def test_transition_library_serves_python_photos_and_seekable_previews(
    login, published_release
):
    from app.application.videos.storyboard import DirectedScene
    from app.infrastructure.editing.transitions import EFFECTS

    with TestClient(app, headers=login()) as client:
        transitions = {"push_fast", "push_slow", "registered_reveal"}
        effects = {
            "focus_dim",
            "focus_marker",
            "focus_outline",
            "route_trace",
            "book_parallax",
        }
        for library, expected in (
            ("transitions", set(EFFECTS) | transitions),
            ("effects", effects | {"black_window"}),
        ):
            base = f"/api/v1/{library}"
            rows = client.get(base).json()
            assert {row["slug"] for row in rows} == expected
            for row in rows:
                slug = row["slug"]
                response = client.get(
                    f"{base}/{slug}/preview", headers={"Range": "bytes=0-15"}
                )
                assert response.status_code == 206 and b"ftyp" in response.content
                if slug in transitions | effects:
                    assert (
                        row["version"] == 2
                        and row["poster"] == f"/{library}/{slug}-v2.webp"
                    )
                    assert (
                        DirectedScene.model_validate(row["storyboard_call"]).visual.kind
                        == "photo"
                    )
                    compile(row["code"], slug + ".py", "exec")
                elif slug != "black_window":
                    assert row["version"] == 3 and "def draw_frame" in row["code"]
                assert ("optics_code" in row) == (slug in {"zoom_in", "zoom_out"})
            for slug in ("caption_accent", "year_counter"):
                assert client.get(f"{base}/{slug}/preview").status_code == 404
        for name in ("rocket", "hubble"):
            assert (
                client.get("/api/v1/transitions/photos/" + name).headers["content-type"]
                == "image/jpeg"
            )
        assert client.get("/api/v1/transitions/nonexistent/preview").status_code == 404


def test_subtitles_belong_to_style_and_pin_font_versions(login, video_model):
    from app.domain.subtitles import FONT_FILES

    with TestClient(app, headers=login()) as client:
        project = client.post("/api/v1/projects", json={"name": "Subtitles"}).json()[
            "id"
        ]
        base = f"/api/v1/projects/{project}"
        ids = {
            slug: client.post(f"{base}/montage/{slug}").json()["id"]
            for slug in ("focus", "michelin")
        }
        path = f"{base}/montage/{ids['focus']}/subtitles"
        catalog = client.get("/api/v1/subtitles").json()
        assert len(catalog) == len({row["accent"] for row in catalog}) == 30
        preset = next(p for p in catalog if p["preset"] == "inter")
        style = {k: v for k, v in preset.items() if k != "family"} | {"finish": "depth"}
        style.update(
            font_size=86,
            weight=450,
            alignment="right",
            placement="bottom",
            tracking=4,
            stroke_color="#571722",
            stroke_width=6,
            stroke_position="center",
            shadow="on",
            shadow_angle=-30,
            shadow_opacity=65,
            background=True,
        )
        change = {"style": style, "version": 1}
        assert client.put(path, json=change).json() == {"version": 2}
        assert client.put(path, json=change).status_code == 409
        rows = {r["id"]: r for r in client.get(base + "/subtitles").json()}
        assert rows[ids["focus"]]["style"] == style
        assert rows[ids["michelin"]]["style"]["preset"] == "michelin"
        for language in ("ru", "en"):
            preview = client.get(
                "/api/v1/subtitles/preview", params=style | {"language": language}
            )
            preview.raise_for_status()
            image = Image.open(BytesIO(preview.content))
            assert image.size == (1080, 260)
        assert (
            client.get(
                "/api/v1/subtitles/preview", params={"preset": "../font"}
            ).status_code
            == 422
        )
        order = client.post(
            base + "/videos",
            json={"title": "Caption test", "montage_folder_id": ids["focus"]},
        ).json()
        pinned = order["settings"]["subtitles"]
        tree = client.get(base + "/nodes/tree").json()["items"]
        subtitles = next(
            n
            for n in tree
            if n["parent_id"] == ids["focus"] and n["name"] == "Субтитры"
        )
        assert {n["name"] for n in tree if n["parent_id"] == subtitles["id"]} == {
            FONT_FILES["inter"],
            "licenses.txt",
            "style.json",
        }
        for kind, route in (
            ("transition", "transitions"),
            ("effect", "effects"),
            ("animation", "animations"),
        ):
            items = (
                order["settings"]["animation_catalog"]
                if kind == "animation"
                else order["settings"]["editing_catalog"][kind]
            )
            assert set(items) == {
                row["slug"] for row in client.get("/api/v1/" + route).json()
            }
        assert pinned["style"] == style
        assert set(pinned["files"]) == {FONT_FILES["inter"], "licenses.txt"}
        assert (
            client.put(
                path, json={"style": {"preset": "roboto"}, "version": 2}
            ).status_code
            == 200
        )
        assert (
            client.get(base + "/videos/" + order["id"]).json()["settings"]["subtitles"]
            == pinned
        )


def test_personal_music_cue_and_reel_snapshot(login, monkeypatch):
    from io import BytesIO

    import av
    import numpy as np
    from app.application.videos.text import VideoTextGenerator

    # An actual MP3 exercises the decoded duration and the standard media upload.
    data = BytesIO()
    with av.open(data, "w", format="mp3") as media:
        stream = media.add_stream("libmp3lame", rate=44100)
        frame = av.AudioFrame.from_ndarray(
            np.zeros((1, 44100), dtype=np.int16), format="s16", layout="mono"
        )
        frame.sample_rate = 44100
        for packet in (*stream.encode(frame), *stream.encode(None)):
            media.mux(packet)
    body = data.getvalue()
    monkeypatch.setattr(S3DocumentStore, "upload_url", lambda *args: "test://upload")
    monkeypatch.setattr(S3DocumentStore, "read_upload", lambda *args: body)
    monkeypatch.setattr(VideoTextGenerator, "prepare", lambda *args: ("script", "", []))
    owner, stranger = login(), login()
    with TestClient(app) as client:

        def library(headers):
            return client.post("/api/v1/music/workspace", headers=headers).json()

        def project(headers):
            return client.post(
                "/api/v1/projects", headers=headers, json={"name": "Music"}
            ).json()["id"]

        workspace = library(owner)
        base = f"/api/v1/projects/{workspace['project']}/files/uploads"
        upload = client.post(
            base,
            headers=owner,
            json={
                "parent_id": workspace["folder"],
                "name": "track.mp3",
                "size_bytes": len(body),
                "sha256": sha256(body).hexdigest(),
                "mime_type": "audio/mpeg",
            },
        ).json()
        assert (
            client.post(
                f"{base}/{upload['upload_id']}/complete", headers=owner
            ).status_code
            == 200
        )
        (track,) = library(owner)["tracks"]
        assert track["duration_ms"] == 1000
        assert library(stranger)["tracks"] == []
        start_url = f"/api/v1/music/{track['id']}/start"
        cue = {"revision": track["revision"], "start_ms": 500}
        assert client.put(start_url, json=cue, headers=stranger).status_code == 404
        assert (
            client.put(
                start_url, json=cue | {"start_ms": 1000}, headers=owner
            ).status_code
            == 422
        )
        assert client.put(start_url, json=cue, headers=owner).status_code == 204
        assert client.put(start_url, json=cue, headers=owner).status_code == 409
        request = {
            "title": "Music test",
            "music": {"track_id": track["id"], "version_id": track["version_id"]},
        }
        videos = f"/api/v1/projects/{project(owner)}/videos"
        other = f"/api/v1/projects/{project(stranger)}/videos"
        assert client.post(other, json=request, headers=stranger).status_code == 422
        default = client.post(videos, json=request, headers=owner)
        assert default.status_code == 201
        mix = default.json()["settings"]["music"]
        assert (mix["start_ms"], mix["volume"]) == (500, workspace["default_volume"])
        request["music"].update(start_ms=0, volume=0)
        override = client.post(videos, json=request, headers=owner).json()["settings"][
            "music"
        ]
        assert (override["start_ms"], override["volume"]) == (0, 0)
        assert library(owner)["tracks"][0]["start_ms"] == 500


def test_stop_generation_and_retry_preserve_stage_and_order(
    login, video_model, monkeypatch
):
    from app.container import video_production

    monkeypatch.setattr(
        "app.application.videos.production.VideoProduction.run_next", lambda self: False
    )
    with TestClient(app, headers=login()) as client:
        project = client.post("/api/v1/projects", json={"name": "Stop test"}).json()[
            "id"
        ]
        base = f"/api/v1/projects/{project}/videos"
        saved = client.post(base, json={"title": "Stop test"}).json()
        identifier = UUID(saved["id"])
        path = base + "/" + str(identifier)
        production = video_production()
        with production.work() as work:
            video = work.videos.get(UUID(project), identifier, lock=True)
            video.status = "generating"
            video.settings["production"] = {"stage": "reference_plan", "claim": "old"}
            work.videos.save(video)
            work.commit()
        for _ in range(2):
            stopped = client.post(path + "/actions", json={"action": "stop"}).json()
            assert stopped["status"] == "stopped" and stopped["ready_at"] is None
        retry = client.post(path + "/actions", json={"action": "assemble"}).json()
        assert retry["status"] == "generating" and retry["settings"]["production"] == {
            "stage": "reference_plan"
        }
        production.save_step(video, "old", [], 0)
        assert client.get(path).json()["status"] == "generating"
        with production.work() as work:
            video = work.videos.get(UUID(project), identifier, lock=True)
            video.settings["production"] = {"stage": "frame", "claim": "submit"}
            work.videos.save(video)
            work.commit()
        pending = client.post(path + "/actions", json={"action": "stop"}).json()
        assert pending["settings"]["production"]["stop_requested"]
        video.settings["production"].update(stage="collect_frame", operation="order-1")
        production.save_step(video, "submit", [], 10)
        state = client.get(path).json()
        assert state["status"] == "stopped"
        assert state["settings"]["production"] == {
            "stage": "collect_frame",
            "operation": "order-1",
        }
        retry = client.post(path + "/actions", json={"action": "assemble"}).json()
        assert retry["settings"]["production"] == state["settings"]["production"]
