"""Rights-labelled museum records and a browser search of Commons file pages."""

import logging
import os
import re
from contextlib import ExitStack
from urllib.parse import quote, urlsplit

import httpx

from app.application.videos.photo_selection import Candidate
from app.application.videos.reference_plan import PhotoSource

AGENT = "ContentMillPhotoEditor/1.0 (https://mill-content.ru)"
COMMONS = "https://commons.wikimedia.org"
MET = "https://collectionapi.metmuseum.org/public/collection"


class EditorialPhotoCatalog:
    def search(self, query):
        with httpx.Client(headers={"User-Agent": AGENT}, timeout=12) as client:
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
            for ident in (result.json().get("objectIDs") or [])[:12]:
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
            yield from self._commons_candidates(query)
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
            for url in links[:8]:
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
