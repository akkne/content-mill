import secrets
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from uuid import UUID

from app.application.agents.ports import AgentScope, PreviewRenderer
from app.application.knowledge.ports import DocumentStore
from app.application.projects.ports import ProjectUnitOfWorkFactory
from app.domain.knowledge import DocumentVersion, InvalidNodeOperation, NodeNotFound
from app.domain.project import ProjectNotFound


class AgentFiles:
    def __init__(
        self,
        work: ProjectUnitOfWorkFactory,
        store: DocumentStore,
        renderer: PreviewRenderer,
    ):
        self.work = work
        self.store = store
        self.renderer = renderer

    def issue(self, project_id: UUID, ttl_hours: int = 1) -> dict:
        if not 1 <= ttl_hours <= 720:
            raise ValueError("TTL must be between 1 and 720 hours")
        token = "cm_mcp_" + secrets.token_urlsafe(32)
        expires = datetime.now(UTC) + timedelta(hours=ttl_hours)
        with self.work() as work:
            scope = work.agent.scope(project_id)
            if scope is None:
                raise ProjectNotFound
            work.agent.replace_token(scope, sha256(token.encode()).hexdigest(), expires)
            work.commit()
        return {"token": token, "expires_at": expires}

    def revoke(self, project_id: UUID) -> None:
        with self.work() as work:
            scope = work.agent.scope(project_id)
            if scope is None:
                raise ProjectNotFound
            work.agent.revoke(scope)
            work.commit()

    def resolve(self, token: str) -> AgentScope | None:
        if not token.startswith("cm_mcp_") or len(token) != 50:
            return None
        with self.work() as work:
            return work.agent.resolve(
                sha256(token.encode()).hexdigest(), datetime.now(UTC)
            )

    def find(
        self,
        scope: AgentScope,
        query: str,
        kind: str | None,
        folder_id: UUID | None,
        character_id: UUID | None,
        offset: int,
        limit: int,
    ) -> dict:
        query = query.strip()
        rows = []
        cursor = 0 if query else offset
        skip = offset if query else 0
        batch = max(limit + 1, 50)
        with self.work() as work:
            while len(rows) <= limit:
                candidates = work.agent.find(
                    scope.project_id,
                    query,
                    kind,
                    folder_id,
                    character_id,
                    cursor,
                    batch,
                )
                for row in candidates:
                    key = row.pop("search_key", None)
                    digest = row.pop("search_sha", None)
                    if key:
                        content = self.store.get(key)
                        if sha256(content).hexdigest() != digest:
                            raise InvalidNodeOperation(
                                "Контрольная сумма файла не совпала"
                            )
                        if query.casefold() not in content.decode().casefold():
                            continue
                    if skip:
                        skip -= 1
                    else:
                        rows.append(row)
                        if len(rows) > limit:
                            break
                if len(candidates) < batch:
                    break
                cursor += batch
        return {
            "items": rows[:limit],
            "next_offset": offset + limit if len(rows) > limit else None,
        }

    def _asset(self, scope: AgentScope, version_id: UUID):
        with self.work() as work:
            result = work.agent.asset(scope.project_id, version_id)
        if result is None:
            raise NodeNotFound("Версия файла не найдена")
        return result

    def _content(self, version: DocumentVersion) -> bytes:
        content = self.store.get(version.storage_key)
        if sha256(content).hexdigest() != version.sha256:
            raise InvalidNodeOperation("Контрольная сумма файла не совпала")
        return content

    def read(
        self, scope: AgentScope, version_id: UUID, offset: int, limit: int
    ) -> dict:
        name, kind, version = self._asset(scope, version_id)
        if kind != "document":
            raise InvalidNodeOperation("Выберите текстовый документ")
        text = self._content(version).decode("utf-8")
        return {
            "name": name,
            "version_id": str(version_id),
            "text": text[offset : offset + limit],
            "next_offset": offset + limit if offset + limit < len(text) else None,
        }

    def preview(self, scope: AgentScope, version_id: UUID) -> dict | bytes:
        name, kind, version = self._asset(scope, version_id)
        if kind not in {"image", "video"}:
            return {
                "name": name,
                "version_id": str(version_id),
                "format": version.format,
                "size_bytes": version.size_bytes,
                "preview_available": False,
            }
        return self.renderer.render(self._content(version), version.format)
