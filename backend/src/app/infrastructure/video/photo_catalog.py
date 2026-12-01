"""Rights-labelled museum records and a browser search of Commons file pages."""

import logging
import os
import re
from concurrent.futures import Future
from contextlib import ExitStack
from html import unescape
from threading import Lock
from time import monotonic
from urllib.parse import quote, urlsplit

import httpx

from app.application.videos.photo_selection import Candidate
from app.application.videos.reference_plan import PhotoSource

AGENT = "ContentMillPhotoEditor/1.0 (https://mill-content.ru)"
COMMONS = "https://commons.wikimedia.org"
MET = "https://collectionapi.metmuseum.org/public/collection"


def commons_media(client, query, media_types=("video", "bitmap")):
    query_words = set(re.findall(r"\w+", query.casefold()))

    def relevance(page):
        title = set(re.findall(r"\w+", page.get("title", "").casefold()))
        return (-len(query_words & title), page.get("index", 0))

    for media in media_types:
        try:
            response = client.get(
                COMMONS + "/w/api.php",
                params={
                    "format": "json",
                    "action": "query",
                    "generator": "search",
                    "gsrsearch": f"{query} filetype:{media}",
                    "gsrnamespace": 6,
                    "gsrlimit": 8,
                    "prop": "imageinfo",
                    "iiprop": "url|mime|size|extmetadata",
                },
            )
            response.raise_for_status()
            pages = response.json().get("query", {}).get("pages", {})
        except (httpx.HTTPError, ValueError):
            continue
        for page in sorted(pages.values(), key=relevance):
            yield from commons_files(page)


def topic_image(client, query):
    """Use the English article's lead photo only when Commons supplies its reuse record."""
    params = {"format": "json", "action": "query", "redirects": 1, "titles": query}
    try:
        response = client.get(
            "https://en.wikipedia.org/w/api.php",
            params={
                **params,
                "prop": "pageimages",
                "piprop": "name",
                "pilicense": "free",
            },
        )
        response.raise_for_status()
        page = next(
            iter(response.json().get("query", {}).get("pages", {}).values()), {}
        )
        if not (filename := page.get("pageimage")):
            return
        response = client.get(
            COMMONS + "/w/api.php",
            params={
                **params,
                "titles": "File:" + filename,
                "prop": "imageinfo",
                "iiprop": "url|mime|size|extmetadata",
            },
        )
        response.raise_for_status()
        for row in response.json().get("query", {}).get("pages", {}).values():
            yield from commons_files(row)
    except (httpx.HTTPError, ValueError):
        return


def commons_files(page):
    for info in page.get("imageinfo", []):
        mime = info.get("mime")
        if (
            mime
            not in {
                "video/mp4",
                "video/webm",
                "video/ogg",
                "image/png",
                "image/jpeg",
                "image/webp",
            }
            or info.get("size", 0) > 24 * 1024 * 1024
        ):
            continue
        meta = {
            key: unescape(re.sub(r"<[^>]*>", " ", str(entry.get("value", "")))).strip()
            for key, entry in info.get("extmetadata", {}).items()
        }
        terms = meta.get("LicenseShortName", "")
        if not re.fullmatch(
            r"Public domain|CC0(?: 1\.0)?|CC BY(?:-SA)? [1-4]\.0",
            terms,
            re.IGNORECASE,
        ):
            continue
        author = meta.get("Artist", "")[:600]
        title = page["title"].removeprefix("File:")[:800]
        evidence = "\n".join(
            filter(
                None,
                [
                    title,
                    meta.get("ImageDescription"),
                    meta.get("DateTimeOriginal"),
                    meta.get("Categories"),
                ],
            )
        )[:12000]
        if author and info.get("url") and info.get("descriptionurl"):
            source = PhotoSource(
                title=title,
                page=info["descriptionurl"],
                author=author,
                terms=terms,
                license_url=meta.get("LicenseUrl", "")[:1500],
                credit=f"{author} · {terms} · Wikimedia Commons",
                evidence=evidence,
            )
            yield Candidate(source, info["url"], evidence, mime=mime)


class EditorialPhotoCatalog:
    def __init__(self):
        self._lookups = {}
        self._lock = Lock()

    def _lookup(self, source, query, load):
        # Share in-flight catalogue requests between scenes. Only public metadata is cached.
        key = (source, " ".join(query.casefold().split()))
        now = monotonic()
        with self._lock:
            self._lookups = {
                k: v
                for k, v in self._lookups.items()
                if not v[1].done() or now - v[0] < 900
            }
            if key in self._lookups:
                _, future = self._lookups[key]
                owner = False
            else:
                if len(self._lookups) >= 64:
                    oldest = next(
                        (k for k, (_, f) in self._lookups.items() if f.done()), None
                    )
                    if oldest is not None:
                        del self._lookups[oldest]
                future = Future()
                self._lookups[key] = (now, future)
                owner = True
        if owner:
            try:
                future.set_result(list(load()))
            except Exception as error:  # noqa: BLE001 - wake all waiters with the original error
                future.set_exception(error)
                with self._lock:
                    self._lookups.pop(key, None)
        return future.result()

    def search(self, query):
        return self._search(query, ("video", "bitmap"))

    def stills(self, query):
        return self._search(query, ("bitmap",))

    def illustrations(self, query):
        return self._search(query, ("bitmap",), broader_topic=True)

    def _search(self, query, media_types, broader_topic=False):
        with httpx.Client(headers={"User-Agent": AGENT}, timeout=10) as client:
            if media_types == ("bitmap",):
                words = query.split()
                phrases = [query]
                if broader_topic:
                    # An old brief may append a pose or a second object to the subject.
                    phrases.extend(
                        " ".join(words[:n]) for n in range(len(words) - 1, 0, -1)
                    )
                for phrase in phrases:
                    candidates = self._lookup(
                        "topic", phrase, lambda q=phrase: topic_image(client, q)
                    )
                    if candidates:
                        yield from candidates
                        break
            for media in media_types:
                yield from self._lookup(
                    media,
                    query,
                    lambda kind=media: commons_media(client, query, (kind,)),
                )
            yield from self._lookup("met", query, lambda: self._museum(client, query))

    def _museum(self, client, query):
        try:
            result = client.get(
                MET + "/v1.1/search",
                params={
                    "q": query,
                    "isPublicDomain": "true",
                    "hasImages": "true",
                    "limit": 6,
                },
            )
            result.raise_for_status()
        except httpx.HTTPError:
            return
        for ident in (result.json().get("objectIDs") or [])[:4]:
            try:
                detail = client.get(f"{MET}/v1/objects/{int(ident)}")
                detail.raise_for_status()
            except httpx.HTTPError:
                continue
            row = detail.json()
            if not (
                row.get("isPublicDomain")
                and row.get("primaryImage")
                and row.get("artistDisplayName")
            ):
                continue
            evidence = "\n".join(
                str(row[k])
                for k in (
                    "title",
                    "objectName",
                    "artistDisplayName",
                    "objectDate",
                    "city",
                    "country",
                    "culture",
                    "medium",
                    "creditLine",
                )
                if row.get(k)
            )
            author = row["artistDisplayName"][:600]
            source = PhotoSource(
                title=row["title"][:800],
                page=row.get("objectURL") or None,
                author=author,
                terms="CC0 · The Metropolitan Museum of Art Open Access",
                license_url="https://creativecommons.org/publicdomain/zero/1.0/",
                credit=(author + " · The Metropolitan Museum of Art · CC0")[:800],
                evidence=evidence[:12000],
            )
            yield Candidate(
                source,
                row["primaryImage"],
                detail.text[:32000],
                row.get("primaryImageSmall", ""),
            )

    def browse(self, query):
        from playwright.sync_api import Error as BrowserError

        try:
            yield from self._lookup(
                "browser", query, lambda: self._commons_candidates(query)
            )
        except BrowserError as error:
            logging.getLogger(__name__).warning(
                "Commons photo search failed (%s)", type(error).__name__
            )

    def _commons_candidates(self, query):
        from playwright.sync_api import TimeoutError as BrowserTimeout
        from playwright.sync_api import sync_playwright

        with sync_playwright() as api, ExitStack() as cleanup:
            browser = api.chromium.launch(
                executable_path=os.getenv("PHOTO_CHROMIUM", "/usr/bin/chromium"),
                headless=True,
                args=["--disable-dev-shm-usage"],
            )
            cleanup.callback(browser.close)
            page = browser.new_page(user_agent=AGENT)
            # Keep the browser on the catalogue and its media CDN.
            hosts = {
                "commons.wikimedia.org",
                "upload.wikimedia.org",
                "thumb.wikimedia.org",
                "www.wikimedia.org",
                "meta.wikimedia.org",
            }
            page.route(
                "**/*",
                lambda route: (
                    route.continue_()
                    if urlsplit(route.request.url).hostname in hosts
                    else route.abort()
                ),
            )
            cleanup.callback(page.unroute_all, behavior="wait")
            page.set_default_timeout(18000)
            page.goto(
                COMMONS + "/wiki/Special:MediaSearch?type=image&search=" + quote(query),
                wait_until="domcontentloaded",
            )
            links = page.locator('a[href*="/wiki/File:"]').evaluate_all(
                "(a) => [...new Set(a.map(x=>x.href.split('#')[0]))]"
            )
            for url in links[:4]:
                if not url.startswith(COMMONS + "/wiki/File:"):
                    continue
                try:
                    response = page.goto(url, wait_until="domcontentloaded")
                except BrowserTimeout:
                    continue
                if not response or not response.ok:
                    continue
                record = page.evaluate("""() => {
                  const text = s => document.querySelector(s)?.innerText?.trim() || '';
                  const cell = id => document.querySelector(id)?.nextElementSibling?.innerText?.trim() || '';
                  const licenses = Array.from(document.querySelectorAll('.licensetpl')).map(el=>({
                    name:el.querySelector('.licensetpl_short')?.textContent.trim(),
                    attribution:el.querySelector('.licensetpl_attr')?.textContent.trim(),
                    url:el.querySelector('.licensetpl_link')?.textContent.trim() || el.querySelector('a[href*="creativecommons.org/"]')?.href || ''
                  }));
                  return {title:text('#firstHeading'),author:cell('#fileinfotpl_aut'),credit:cell('#fileinfotpl_credit'),
                    details:[cell('#fileinfotpl_desc'),cell('#fileinfotpl_date'),cell('#fileinfotpl_src'),text('#fileinfotpl_art_title + td'),text('#mw-normal-catlinks ul')].join(' '),
                    image:document.querySelector('.fullImageLink a')?.href,preview:document.querySelector('.fullImageLink img')?.src,licenses,
                    snapshot:text('#mw-content-text').slice(0,30000)};
                }""")
                for license in record["licenses"]:
                    name = license.get("name") or ""
                    if not re.fullmatch(
                        r"(?:CC (?:BY(?:-SA)? [1-4]\.0|0)|CC0(?: 1\.0)?|Public domain)",
                        name,
                        re.IGNORECASE,
                    ):
                        continue
                    if (
                        not record["image"]
                        or not record["author"]
                        or not record["details"].strip()
                    ):
                        continue
                    author = record["author"][:600]
                    attribution = (
                        license.get("attribution") or record.get("credit") or author
                    )
                    if len(attribution) + len(name) + 24 > 800:
                        continue
                    source = PhotoSource(
                        title=record["title"][:800],
                        page=url,
                        author=author,
                        terms=name,
                        license_url=license["url"][:1500],
                        credit=attribution + " · " + name + " · Wikimedia Commons",
                        evidence=(record["title"] + "\n" + record["details"])[:12000],
                    )
                    yield Candidate(
                        source,
                        record["image"],
                        record["snapshot"],
                        record.get("preview") or "",
                    )
                    break

    def fetch(self, candidate):
        for image_url in (candidate.image, candidate.preview_url):
            url = urlsplit(image_url)
            if url.scheme != "https" or url.hostname not in {
                "images.metmuseum.org",
                "upload.wikimedia.org",
                "thumb.wikimedia.org",
            }:
                continue
            try:
                with httpx.stream(
                    "GET", image_url, headers={"User-Agent": AGENT}, timeout=20
                ) as response:
                    response.raise_for_status()
                    if (
                        int(response.headers.get("content-length", 0))
                        > 24 * 1024 * 1024
                    ):
                        continue
                    data = bytearray()
                    for block in response.iter_bytes(65536):
                        data.extend(block)
                        if len(data) > 24 * 1024 * 1024:
                            break
                    else:
                        return bytes(data)
            except httpx.HTTPError:
                continue
        return b""
