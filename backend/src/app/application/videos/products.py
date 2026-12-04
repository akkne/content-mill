"""Resolve product folders and individual cards inside the current project's brand."""

from app.domain.video import InvalidVideo


def product_catalog(nodes, versions):
    brands = {n.id for n in nodes if n.parent_id is None and n.name == "Бренд"}
    roots = {
        n.id
        for n in nodes
        if n.parent_id in brands
        and n.kind == "folder"
        and n.name in {"Продукты", "Товары"}
    }
    by_id = {n.id: n for n in nodes}
    entries = {n.id: [] for n in nodes if n.parent_id in roots}
    latest = {}
    for version in versions:
        if (
            version.node_id not in latest
            or version.version > latest[version.node_id].version
        ):
            latest[version.node_id] = version
    for node_id, version in latest.items():
        node = by_id.get(node_id)
        while node and node.id not in entries:
            node = by_id.get(node.parent_id)
        if node:
            entries[node.id].append(version)
    return [
        {"id": str(key), "name": by_id[key].name, "versions": files}
        for key, files in entries.items()
        if files
    ]


def pin_products(settings, nodes, library, materials):
    selected = list(dict.fromkeys(str(i) for i in settings.pop("product_ids", [])))
    if not selected:
        return materials
    catalog = {item["id"]: item for item in product_catalog(nodes, library)}
    if set(selected) - catalog.keys():
        raise InvalidVideo("Выберите товары из базы знаний текущего проекта.")
    products = []
    versions = {v.id: v for v in materials}
    for key in selected:
        item = catalog[key]
        files = []
        for v in item["versions"]:
            versions[v.id] = v
            files.append(
                {
                    "id": str(v.id),
                    "name": v.name,
                    "format": v.format,
                    "version": v.version,
                }
            )
        products.append({"id": key, "name": item["name"], "files": files})
    if len(versions) > 100:
        raise InvalidVideo("Выберите не более 100 файлов для ролика.")
    settings["selected_products"] = products
    return list(versions.values())


def check_product_ad(settings):
    if settings.get("montage_slug") != "product-ugc":
        return
    if not settings.get("selected_products"):
        raise InvalidVideo("Выберите хотя бы один товар из базы знаний.")
    if settings.get("product_photo_id"):
        raise InvalidVideo("Для рекламы выберите фото в папке товара.")
