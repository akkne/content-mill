# Схема базы данных Content Mill

PostgreSQL хранит учётные записи, проекты, дерево базы знаний и метаданные файлов. Содержимое версий хранится в S3 по ключу `document_versions.storage_key`. Структуру задают [модели SQLAlchemy](../backend/src/app/infrastructure/database/models.py), историю изменений ведёт [Alembic](../backend/src/migrations/versions/).

Таблицы `projects`, `videos`, `knowledge_nodes` и `users` содержат уникальный `public_number` типа BIGINT. Каждая таблица имеет собственную последовательность IDENTITY от 1 до 9 999 999 999. По этому полю интерфейс находит запись для короткого адреса. Первичные и внешние ключи остаются UUID. [Формат публичных ссылок](decisions/0075-public-links.md).

## Связи таблиц

Подписи линий указывают поле внешнего ключа в дочерней таблице. Таблица `login_attempts` хранит попытки входа по `attempt_key` независимо от наличия учётной записи.

```mermaid
erDiagram
    login_attempts
    users ||--o{ auth_sessions : user_id
    auth_sessions ||--o{ access_tokens : session_id
    users ||--o{ library_voices : owner_id
    library_voices |o--o{ knowledge_nodes : library_voice_id
    users ||--o{ projects : owner_id
    projects ||--o| project_contexts : project_id
    projects ||--o{ knowledge_nodes : project_id
    knowledge_nodes |o--o{ knowledge_nodes : parent_id
    knowledge_nodes |o--o{ knowledge_nodes : linked_voice_id
    knowledge_nodes ||--o{ document_versions : node_id
    projects ||--o{ media_uploads : project_id
```

У корневого узла `parent_id` пуст. Поле `linked_voice_id` связывает аватар с папкой голоса. Список `project_contexts.source_version_ids` содержит идентификаторы выбранных версий документов в JSONB. Для этого списка и для полей `media_uploads.parent_id` и `media_uploads.node_id` внешние ключи в БД не заданы.

## Поля и ограничения

PK обозначает первичный ключ, FK — внешний ключ. Типы указаны для PostgreSQL.

### `users`

| Поле | Тип | Допускает NULL | Ключ |
| --- | --- | --- | --- |
| `id` | `uuid` | нет | PK |
| `email` | `varchar(254)` | нет | UNIQUE |
| `display_name` | `text` | нет | — |
| `password_hash` | `text` | нет | — |
| `created_at` | `timestamp with time zone` | нет | — |

### `auth_sessions`

| Поле | Тип | Допускает NULL | Ключ |
| --- | --- | --- | --- |
| `id` | `uuid` | нет | PK |
| `user_id` | `uuid` | нет | FK → `users.id` |
| `family_id` | `uuid` | нет | — |
| `verified_email` | `varchar(254)` | да | — |
| `refresh_hash` | `text` | нет | UNIQUE |
| `expires_at` | `timestamp with time zone` | нет | — |
| `revoked_at` | `timestamp with time zone` | да | — |
| `rotated_at` | `timestamp with time zone` | да | — |
| `created_at` | `timestamp with time zone` | нет | — |

Поле `verified_email` осталось от предыдущей миграции и допускает NULL. Доступ в CRM определяется зарегистрированной почтой пользователя и серверным списком. [Решение о входе](decisions/0071-admin-password-login.md).

Индекс `auth_sessions_family_idx` по полю `family_id`.

### `access_tokens`

| Поле | Тип | Допускает NULL | Ключ |
| --- | --- | --- | --- |
| `token_hash` | `text` | нет | PK |
| `session_id` | `uuid` | нет | FK → `auth_sessions.id` |
| `expires_at` | `timestamp with time zone` | нет | — |

### `login_attempts`

| Поле | Тип | Допускает NULL | Ключ |
| --- | --- | --- | --- |
| `id` | `uuid` | нет | PK |
| `attempt_key` | `text` | нет | — |
| `attempted_at` | `timestamp with time zone` | нет | — |

Индекс `login_attempts_key_idx` по полям `attempt_key, attempted_at`.

### `projects`

| Поле | Тип | Допускает NULL | Ключ |
| --- | --- | --- | --- |
| `id` | `uuid` | нет | PK |
| `owner_id` | `uuid` | нет | FK → `users.id` |
| `name` | `varchar(160)` | нет | — |
| `revision` | `integer` | нет | — |
| `created_at` | `timestamp with time zone` | нет | — |

Индекс `projects_owner_created_idx` по полям `owner_id, created_at, id`.

### `project_contexts`

| Поле | Тип | Допускает NULL | Ключ |
| --- | --- | --- | --- |
| `project_id` | `uuid` | нет | PK, FK → `projects.id` |
| `revision` | `integer` | нет | — |
| `description` | `text` | нет | — |
| `audiences` | `jsonb` | нет | — |
| `products` | `jsonb` | нет | — |
| `facts` | `jsonb` | нет | — |
| `tone_of_voice` | `text` | нет | — |
| `forbidden_terms` | `jsonb` | нет | — |
| `source_version_ids` | `jsonb` | нет | — |

### `knowledge_nodes`

| Поле | Тип | Допускает NULL | Ключ |
| --- | --- | --- | --- |
| `id` | `uuid` | нет | PK |
| `project_id` | `uuid` | нет | FK → `projects.id` |
| `parent_id` | `uuid` | да | FK → `knowledge_nodes.id` |
| `kind` | `varchar(16)` | нет | — |
| `name` | `varchar(160)` | нет | — |
| `revision` | `integer` | нет | — |
| `created_at` | `timestamp with time zone` | нет | — |
| `archived_at` | `timestamp with time zone` | да | — |
| `folder_role` | `varchar(32)` | да | — |
| `description` | `text` | да | — |
| `elevenlabs_voice_id` | `varchar(160)` | да | — |
| `library_voice_id` | `uuid` | да | FK → `library_voices.id` |
| `linked_voice_id` | `uuid` | да | FK → `knowledge_nodes.id` |
| `voice_gender` | `varchar(16)` | да | — |
| `catalog_languages` | `jsonb` | да | — |
| `voice_preview_url` | `text` | да | — |
| `voice_language` | `varchar(80)` | да | — |
| `voice_model` | `varchar(160)` | да | — |

Индекс `knowledge_nodes_project_parent_idx` по полям `project_id, parent_id`.

### `document_versions`

| Поле | Тип | Допускает NULL | Ключ |
| --- | --- | --- | --- |
| `id` | `uuid` | нет | PK |
| `node_id` | `uuid` | нет | FK → `knowledge_nodes.id` |
| `version` | `integer` | нет | — |
| `format` | `varchar(16)` | нет | — |
| `size_bytes` | `integer` | нет | — |
| `sha256` | `varchar(64)` | нет | — |
| `storage_key` | `text` | нет | UNIQUE |
| `search_text` | `text` | да | — |
| `created_at` | `timestamp with time zone` | нет | — |

Уникальный индекс `document_versions_node_version_idx` по полям `node_id, version`.

### `media_uploads`

| Поле | Тип | Допускает NULL | Ключ |
| --- | --- | --- | --- |
| `id` | `uuid` | нет | PK |
| `project_id` | `uuid` | нет | FK → `projects.id` (ON DELETE CASCADE) |
| `parent_id` | `uuid` | да | — |
| `node_id` | `uuid` | да | — |
| `revision` | `integer` | да | — |
| `name` | `varchar(160)` | нет | — |
| `mime_type` | `varchar(64)` | нет | — |
| `size_bytes` | `integer` | нет | — |
| `sha256` | `varchar(64)` | нет | — |
| `expires_at` | `timestamp with time zone` | нет | — |
| `completed_version` | `integer` | да | — |

Индекс `ix_media_uploads_expires_at` по полям `expires_at`.


### library_voices

Столбцы `voice_speed` и `voice_style` типа double precision обязательны. Серверные значения по умолчанию равны 1,1 и 0,4 соответственно. При создании ролика настройки голоса сохраняются в `videos.settings.characters[].voice`.

Личные голоса. Первичный ключ `id` (UUID), владелец `owner_id` (обязательный индексированный FK на users с каскадным удалением), обязательное имя `name` (varchar 160). Необязательные поля: `description` и `voice_preview_url` (text), `elevenlabs_voice_id` и `voice_model` (varchar 160), `voice_gender` (varchar 16), `voice_language` (varchar 80), `catalog_languages` (jsonb). Индекс по knowledge_nodes.library_voice_id используется при чтении назначений.

## Ролики проекта

Таблица `videos` привязана к `projects.id` через индексированный `project_id`. В строке хранятся название, статус, дата создания, текст сценария, подпись и монтажный лист. Поле `settings` содержит параметры мастера, снимок ссылок на выбранные версии базы знаний и время демо-публикации. Объект `settings.production` хранит этап сборки, номер сцены, ID заказа провайдера и сохранённых версий. При ошибке `production.failure` хранит фактический этап и причину, при наличии — HTTP-статус и распознанный код провайдера. `production.stage` задаёт точку продолжения, `production.error` сохраняет совместимость с прежними записями. Поле `ready_at` определяет время следующего этапа или истечения аренды. В прежних демо-записях оно задавало время окончания демонстрации. Удаление проекта каскадно удаляет его ролики.

### Заказы фрагментов ведущего

Таблица `presenter_jobs` использует составной первичный ключ `(project_id, cache_key)`. Удаление проекта каскадное. Ключ заказа вычисляется по изображению, озвученному фрагменту, движку, геометрии и версии параметров. `owner_video` хранит UUID ролика, зарезервировавшего текущую попытку. `status` различает отправку, обработку, ошибку и готовый результат. В JSONB `receipt` находятся попытка, идентификатор провайдера, параметры, длительности, сведения о стоимости, ключ результата и история повторных отправок. [Жизненный цикл выпуска](decisions/0057-reference-reel-edit.md).

## Токен доступа агента

В `project_agent_tokens` первичный ключ `project_id` ограничивает проект одним токеном. `owner_id` ссылается на пользователя, `token_hash` хранит уникальный SHA-256, `expires_at` задаёт срок доступа. Удаление проекта или владельца каскадно удаляет токен.

## Заказы озвучки

В `library_voices.lumean_template_id` хранится UUID повторно используемого шаблона. Таблица `speech_jobs` содержит локальный UUID запроса, внешний ключ на личный голос с каскадным удалением, SHA-256 текста, статус отправки, уникальный UUID внешнего заказа и время создания. Владельца определяет карточка голоса.

Таблица `script_jobs` хранит владельца, проект, модель, бриф, плановое и фактическое начало, статус и результат генерации. Индексы обслуживают очередь по статусу и времени запуска и историю проекта. [Серверная подготовка сценариев](decisions/0013-managed-scripts.md)

Таблица `avatar_workspaces` связывает владельца (первичный ключ owner_id → users.id) с единственным закрытым пространством его личных аватаров (уникальный project_id → projects.id). Папки, содержимое и версии используют существующие knowledge_nodes, document_versions и проектные ключи S3. Проектное назначение создаёт самостоятельную копию. [Решение](decisions/0021-avatar-cast.md).

Поле knowledge_nodes.library_avatar_id ссылается на исходную папку в личной библиотеке. Повторное назначение возвращает уже существующую проектную копию.

## Коммерческие настройки проекта

В projects добавлены sales_mode (unassigned, saas или implementation), package_name и delivery_notes для условий сотрудничества. Поля video_duration и video_style содержат значения для новых роликов. admin_revision защищает от перезаписи одновременных правок. Коммерческие поля доступны через административный API. [Решение 0034](decisions/0034-client-administration.md).

Таблица `owner_setup_links` хранит хеш одноразового приглашения и срок действия. Первичный ключ `user_id` ссылается на владельца в `users`.

## Учёт расходов

Таблица `expenses` сохраняет UUID операции, внешний ключ владельца `owner_id`, необязательные UUID проекта и ролика, время запроса `occurred_at`, этап `activity`, провайдера, модель и номер внешнего заказа. Расходы сохраняются после удаления ролика. JSONB `usage` содержит только числовое потребление. `amount` имеет тип NUMERIC(28,12), `currency` задаёт валюту, `basis` принимает `reported`, `estimated` или `unknown`. Для неизвестной суммы деньги и валюта равны NULL. Индексы поддерживают выборку по дате и владельцу, проекту и ролику. Поле `receipt_due_at` задаёт время фоновой сверки заказа озвучки. Номер заказа уникален в пределах провайдера и владельца.

В `videos` добавлены необязательные TIMESTAMPTZ `generation_started_at` и `generation_finished_at`. Исторические строки сохраняют NULL там, где время не фиксировалось. [Правила учёта](decisions/0066-generation-expenses.md)

## Каталог монтажных шаблонов

В `editing_catalog` пара `(kind, slug)` идентифицирует опубликованный образец. `name` и `english` содержат его русское и английское названия. Для монтажных стилей опубликованы записи `michelin` и `focus`. Для склеек (`transition`) и эффектов (`effect`) поле `source` хранит версию, Python-код и параметры карточки. В `preview` хранится немой MP4 на уличном материале. Для анимаций `source` (JSONB) хранит Python-код и конфигурацию, а `preview` (bytea) хранит MP4. Проектные папки анимаций и стилей используют `knowledge_nodes.name` и `english_name`. Документы сохраняются в `document_versions`. Каждый вызов модели для создания анимации получает запись `expenses` с операцией `animation`, инициатором и проектом.

Для MP3 в личной папке с ролью `music` таблица `knowledge_nodes` хранит длительность `music_duration_ms` и начало по умолчанию `music_start_ms`. У прежних записей оба поля допускают NULL. В `videos.settings.music` ролик закрепляет версию MP3, ключ объекта, начало и громкость. [Личная библиотека музыки](decisions/0088-reel-music.md).
