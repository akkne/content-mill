"""Export a working copy or publish an editing catalog to the configured private S3 bucket."""

import argparse
import json
import re
from hashlib import sha256
from io import BytesIO
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

from app.application.videos.product_ad import ProductMix
from app.application.videos.storyboard import FocusScreenTime, ScreenTime
from app.domain.video import EDITING_STYLES
from app.editing_resources import RUNTIME_KEYS
from app.infrastructure.starter_prompts.templates import BLOBS, INDEX, EditingCatalog
from app.infrastructure.storage.s3_documents import S3DocumentStore

INTERNAL = re.compile(
    r"(?:\b(?:docs/|backend/src/|frontend/public/)|github\.com/akkne/content-mill|/Users/|из корня репозитория)",
    re.IGNORECASE,
)


def safe_path(root, name):
    parts = PurePosixPath(name)
    if parts.is_absolute() or ".." in parts.parts or not parts.parts or "\\" in name:
        raise ValueError(f"Недопустимый путь {name}")
    path = (root / parts).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError(f"Файл вне пакета {name}")
    return path


def export(store, folder):
    if folder.exists() and any(folder.iterdir()):
        raise ValueError("Для экспорта нужна пустая папка")
    index = json.loads(store.get(INDEX))
    catalog = EditingCatalog(store, index)
    folder.mkdir(parents=True, exist_ok=True)
    for name in catalog.files:
        path = safe_path(folder, name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(catalog.read(name))
    (folder / "catalog.json").write_text(
        json.dumps(catalog.definition, ensure_ascii=False, indent=2)
    )


TEXT_SUFFIXES = {
    ".md",
    ".py",
    ".json",
    ".txt",
    ".sh",
    ".ass",
    ".srt",
    ".toml",
    ".yaml",
    ".yml",
    ".js",
}


def validate_content(name, data):
    suffix = PurePosixPath(name).suffix.lower()
    if suffix in TEXT_SUFFIXES and INTERNAL.search(data.decode()):
        raise ValueError(f"Внутренняя ссылка в {name}")
    if suffix == ".zip":
        with ZipFile(BytesIO(data)) as archive:
            for item in archive.infolist():
                parts = PurePosixPath(item.filename)
                if parts.is_absolute() or ".." in parts.parts:
                    raise ValueError(f"Файл вне архива: {item.filename}")
                if parts.suffix.lower() in TEXT_SUFFIXES | {".zip"}:
                    validate_content(f"{name}/{item.filename}", archive.read(item))


def installed_files(definition, style):
    files = {
        "Промпты/" + row["name"]: (row["path"], row["id"])
        for row in [*definition.get("shared_documents", ()), *style["documents"]]
    }
    for path in [*definition.get("shared_materials", ()), *style["materials"]]:
        files["Схемы и материалы/" + path.removeprefix("materials/")] = (path, path)
    return files


def record_install_history(definition, prior):
    old = prior["catalog"]
    history = definition["history"]
    for slug, style in definition["styles"].items():
        if slug not in old["styles"]:
            continue
        active = installed_files(definition, style)
        retired = dict(old["styles"][slug].get("retired", {}))
        for name, (path, key) in installed_files(old, old["styles"][slug]).items():
            digests = {prior["files"][path], *history.get(key, ())}
            if name in active:
                new_key = active[name][1]
                history[new_key] = sorted(digests | set(history.get(new_key, ())))
            else:
                retired[name] = sorted(digests | set(retired.get(name, ())))
        style["retired"] = {
            name: v for name, v in retired.items() if name not in active
        }


def publish(store, folder, previous):
    metadata = (folder / "catalog.json").read_bytes()
    validate_content("catalog.json", metadata)
    definition = json.loads(metadata)
    files = {}
    for path in sorted(folder.rglob("*")):
        if not path.is_file() or path == folder / "catalog.json":
            continue
        name = path.relative_to(folder).as_posix()
        data = safe_path(folder, name).read_bytes()
        validate_content(name, data)
        files[name] = sha256(data).hexdigest()
    if "michelin" not in definition["styles"] or not definition["workflow"]:
        raise ValueError("Нужны базовый стиль и порядок этапов MCP")
    required = list(definition["workflow"])
    required.extend(
        [
            "runtime/instructions.json",
            "runtime/reference.ass",
            "fonts/presets.json",
            "examples/tree.json",
        ]
    )
    examples = json.loads((folder / "examples/tree.json").read_bytes())
    required.extend(item["catalog_path"] for item in examples if "catalog_path" in item)
    instructions = json.loads((folder / "runtime/instructions.json").read_bytes())
    if (
        RUNTIME_KEYS - instructions.keys()
        or set(EDITING_STYLES) - instructions["style.directions"].keys()
    ):
        raise ValueError("Неполный комплект инструкций автоматического монтажа")
    shared = definition["shared_documents"]
    common_materials = definition["shared_materials"]
    if not shared or any(not p.startswith("materials/") for p in common_materials):
        raise ValueError("Проверьте общие этапы и пути схем")
    required.extend(common_materials)
    documents = [*definition["general"], *shared]
    if len(definition["workflow"]) != len(documents) or set(definition["workflow"]) != {
        d["path"] for d in documents
    }:
        raise ValueError("В общий процесс должны входить все общие этапы и только они")
    for slug, style in definition["styles"].items():
        if slug != style["slug"] or not style["documents"]:
            raise ValueError(f"Неполное описание стиля {slug}")
        rows = [*shared, *style["documents"]]
        if len({r["name"].casefold() for r in rows}) != len(rows):
            raise ValueError(f"Повтор имени промпта в {slug}")
        if any(not r["path"].startswith(f"styles/{slug}/") for r in style["documents"]):
            raise ValueError(f"У стиля {slug} должны быть собственные инструкции")
        planner = style["planner"]
        schemas = {
            "storyboard": ScreenTime,
            "detail": FocusScreenTime,
            "product-ugc": ProductMix,
        }
        schemas[planner["schema"]].model_validate(
            planner["context"]["default_screen_time_percent"]
        )
        required.extend(
            [style["preview"], *style["originals"].values(), *style["materials"]]
        )
        if any(
            not p.startswith("materials/")
            or not (p.endswith(".schema.json") or p == "materials/editing-runtime.zip")
            for p in [*common_materials, *style["materials"]]
        ):
            raise ValueError(f"Неверный путь материала в {slug}")
        required.extend(row[2] for row in style["samples"])
        documents.extend(style["documents"])
    for paths in definition["references"].values():
        required.extend(paths)
    required.extend(d["path"] for d in documents)
    if missing := set(required) - files.keys():
        raise ValueError(f"Нет файлов в пакете: {sorted(missing)}")
    if previous:
        prior = json.loads(store.get("editing/releases/" + previous + ".json"))
        history = definition.setdefault("history", {})
        for key, values in prior["catalog"].get("history", {}).items():
            history[key] = sorted(set(history.get(key, ())) | set(values))
        for path, digest in prior["files"].items():
            if path in files and files[path] != digest:
                known = history.setdefault(path, [])
                if digest not in known:
                    known.append(digest)
        old_docs = list(prior["catalog"]["general"])
        for style in prior["catalog"]["styles"].values():
            old_docs.extend(style["documents"])
        for row in old_docs:
            known = history.setdefault(row["id"], [])
            digest = prior["files"][row["path"]]
            if digest not in known:
                known.append(digest)
        record_install_history(definition, prior)
    index = json.dumps(
        {"catalog": definition, "files": files}, ensure_ascii=False, sort_keys=True
    ).encode()
    revision = sha256(index).hexdigest()
    for name, digest in files.items():
        key = BLOBS + digest
        body = safe_path(folder, name).read_bytes()
        if sha256(body).hexdigest() != digest:
            raise ValueError(f"Файл изменился во время публикации: {name}")
        store.put(key, body, "application/octet-stream")
        if sha256(store.get(key)).hexdigest() != digest:
            raise ValueError(f"Не прошла проверка S3: {name}")
    store.put("editing/releases/" + revision + ".json", index, "application/json")
    if previous:
        response = store.client.get_object(Bucket=store.bucket, Key=INDEX)
        with response["Body"] as stream:
            if sha256(stream.read()).hexdigest() != previous:
                raise ValueError("Активная версия каталога изменилась")
        condition = {"IfMatch": response["ETag"]}
    else:
        condition = {"IfNoneMatch": "*"}
    store.client.put_object(
        Bucket=store.bucket,
        Key=INDEX,
        Body=index,
        ContentType="application/json",
        **condition,
    )
    if store.get(INDEX) != index:
        raise ValueError("Не прошла проверка опубликованной версии")
    return revision


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    for action in ("export", "publish"):
        cmd = sub.add_parser(action)
        cmd.add_argument("folder", type=Path)
        if action == "publish":
            cmd.add_argument(
                "--previous",
                help="SHA-256 активного каталога. Без него разрешена только первая публикация.",
            )
    sub.add_parser("revision")
    args = parser.parse_args()
    store = S3DocumentStore()
    if args.action == "export":
        export(store, args.folder)
    elif args.action == "revision":
        print(sha256(store.get(INDEX)).hexdigest())
    else:
        print(publish(store, args.folder, args.previous))


if __name__ == "__main__":
    main()
