"""Transfer pinned media into a native OpenMotion template and export its revision."""

import json
import math
import mimetypes
import shutil
from html import escape
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID

import httpx

from app.application.videos.production import ProductionError, Timeline
from app.domain.motion import DEFAULT_STYLE
from app.infrastructure.starter_prompts.legacy_motion import motion_guide
from app.infrastructure.video.video_edit import ffmpeg, track_info


def clip_tag(kind, name, src, start, length, track, extra=""):
    return (
        f'<{kind} id="{name}" class="clip" data-start="{start / 1000:g}" '
        f'data-duration="{length / 1000:g}" data-track-index="{track}" '
        f'src="{escape(src, quote=True)}" {extra}></{kind}>'
    )


def composition(
    style,
    title,
    layout,
    timeline,
    duration,
    paths,
    source,
    reel_format=None,
    insert=True,
    outro=None,
    overlays=None,
):
    """Reuse the guide's actual renderer, palette and keyframes."""
    w, h = source["width"], source["height"]
    guide_seconds = source["durationSeconds"]
    seconds = min(duration, guide_seconds)
    if layout == "split":
        seconds = duration
    if layout == "intro":
        seconds = min(seconds, 4)
    start = 0
    if reel_format:
        start = 0 if layout == "intro" else round(duration * 0.4, 3)
        seconds = min(guide_seconds, 3, duration - start)
    layers = []
    elapsed = 0
    for index, cut in enumerate(timeline.cuts):
        length = cut.end_ms - cut.start_ms
        scene = f"scene-{cut.scene}"
        offset = f'data-media-start="{cut.start_ms / 1000:g}"'
        layers.append(
            clip_tag(
                "video",
                f"shot-{index}",
                paths[scene],
                elapsed,
                length,
                0,
                offset + " muted playsinline",
            )
        )
        if scene + "-audio" in paths:
            layers.append(
                clip_tag(
                    "audio",
                    f"voice-{index}",
                    paths[scene + "-audio"],
                    elapsed,
                    length,
                    1,
                    offset,
                )
            )
        elapsed += length
    if timeline.music:
        cue = timeline.music
        layers.append(
            clip_tag(
                "audio",
                "music",
                paths["music"],
                0,
                duration * 1000,
                2,
                f'data-volume="{10 ** (cue.gain_db / 20):.5f}" data-media-start="{cue.start_ms / 1000:g}"',
            )
        )
    if timeline.photo_cutaway:
        cue = timeline.photo_cutaway
        layers.append(
            clip_tag(
                "img",
                "product",
                paths["product"],
                cue.start_ms,
                cue.end_ms - cue.start_ms,
                3,
            )
        )
    for i, card in enumerate(timeline.photo_cards):
        layers.append(
            clip_tag(
                "img",
                f"photo-{i}",
                paths[str(card.version_id)],
                card.start_ms,
                card.end_ms - card.start_ms,
                4,
            )
        )
    if insert:
        layers.append(
            f'<div class="clip" id="guide" data-composition-id="guide" data-start="{start}" data-duration="{seconds}" data-track-index="5" data-width="{w}" data-height="{h}"><canvas width="{w}" height="{h}"></canvas></div>'
        )
    animation_keys = [
        f'window.__timelines.main.set("#shot-0",{{scale:{1.10 if i % 2 == 0 else 1},transformOrigin:"50% 40%"}},{at_ms / 1000:g});'
        for i, at_ms in enumerate(timeline.reframe_ms)
    ]
    for i, (start_ms, end_ms, position, frames) in enumerate(overlays or []):
        rows = math.ceil(frames / 8)
        sprite = f"overlay-{i}"
        layers.append(
            f'<div id="{sprite}" class="clip overlay {position}" data-start="{start_ms / 1000:g}" data-duration="{(end_ms - start_ms) / 1000:g}" data-track-index="5" '
            f'style="background-image:url(&quot;{escape(paths[sprite], quote=True)}&quot;);background-size:800% {rows * 100}%;background-repeat:no-repeat"></div>'
        )
        if sprite + "-audio" in paths:
            layers.append(
                clip_tag(
                    "audio",
                    f"foley-{i}",
                    paths[sprite + "-audio"],
                    start_ms,
                    end_ms - start_ms,
                    7,
                    'data-volume="0.12589"',
                )
            )
        if position == "white-cutaway":
            for at_ms, color, shadow in [
                (start_ms, "#182238", "none"),
                (end_ms, "white", ""),
            ]:
                animation_keys.append(
                    f'window.__timelines.main.set(".caption,.caption b",{{color:"{color}",textShadow:"{shadow}"}},{at_ms / 1000:g});'
                )
        for frame in range(frames):
            x = (frame % 8) * 100 / 7
            y = (frame // 8) * 100 / max(1, rows - 1)
            animation_keys.append(
                f'window.__timelines.main.set("#{sprite}",{{backgroundPosition:"{x:.6f}% {y:.6f}%"}},{start_ms / 1000 + frame / 24:.6f});'
            )
    for i, cue in enumerate(timeline.subtitles):
        caption = escape(cue.text)
        if overlays is not None and cue.emphasis and cue.emphasis in cue.text:
            before, accent, after = cue.text.partition(cue.emphasis)
            caption = f"{escape(before)}<b>{escape(accent)}</b>{escape(after)}"
        layers.append(
            f'<div class="clip caption" id="caption-{i}" data-start="{cue.start_ms / 1000:g}" data-duration="{(cue.end_ms - cue.start_ms) / 1000:g}" data-track-index="6">{caption}</div>'
        )
    for i, graphic in enumerate(timeline.graphics):
        for j, beat in enumerate(graphic.beats):
            end = (
                graphic.beats[j + 1].at_ms
                if j + 1 < len(graphic.beats)
                else graphic.end_ms
            )
            layers.append(
                f'<div class="clip fact" id="fact-{i}-{j}" data-start="{beat.at_ms / 1000:g}" data-duration="{(end - beat.at_ms) / 1000:g}" data-track-index="{7 + i}">{escape(beat.label)}</div>'
            )
    outro_timeline = ""
    if outro:
        length = min(3, duration, outro["duration"])
        layers.append(
            f'<div class="clip" id="outro" data-composition-id="outro" data-start="{duration - length}" data-duration="{length}" data-track-index="16" data-width="1000" data-height="600"><canvas width="1000" height="600"></canvas></div>'
        )
        outro_timeline = f',outro:gsap.timeline({{paused:true}}).to(endClock,{{time:{length},duration:{length},ease:"none",onUpdate:()=>window.outroDemo.renderAt(endClock.time)}},0)'
    guide_scripts = (
        '<script src="demos/data.js"></script><script src="demos/common.js"></script><script src="demos/scene.js"></script>'
        if insert
        else ""
    )
    params = json.dumps(
        {"title": title[:60], "accent": style["accent"]}, ensure_ascii=False
    ).replace("<", "\\u003c")
    guide_timeline = (
        f',guide:gsap.timeline({{paused:true}}).to(clock,{{time:{seconds},duration:{seconds},ease:"none",onUpdate:draw}},0)'
        if insert
        else ""
    )
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
*{{box-sizing:border-box}}body{{margin:0;background:#17191e;color:white;font:700 44px/1.12 Arial,sans-serif}}
main{{width:720px;height:1280px;position:relative;overflow:hidden}}video,img{{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}}
#outro{{position:absolute;left:5%;width:90%;height:32%;top:47%;overflow:hidden;border-radius:22px}}
#guide{{position:absolute;left:5%;width:90%;top:54%;height:32%;overflow:hidden;border-radius:22px}}
canvas{{width:100%;height:100%;object-fit:contain}}
.split video{{height:56%}}.split #guide{{left:0;top:56%;height:44%;width:100%;border-radius:0}}
.intro #guide{{inset:0;width:100%;height:100%;background:#17191e;border-radius:0}}
.caption,.fact{{position:absolute;text-align:center;left:6%;right:6%;bottom:7%;text-shadow:0 2px 9px black;background:#13151cce;border-radius:10px;padding:8px}}
.overlay{{position:absolute;top:38%;width:47%;aspect-ratio:9/16;overflow:hidden;z-index:5}}
.overlay.left{{left:4%}}.overlay.right{{right:4%}}.overlay.center{{left:26.5%}}
.overlay.white-cutaway{{inset:0;width:100%;height:100%;background-color:white;aspect-ratio:auto}}
.overlay.wide-center,.overlay.wide-left,.overlay.wide-right{{top:52%;width:84%;aspect-ratio:5/3}}
.overlay.wide-center{{left:8%}}.overlay.wide-left{{left:2%}}.overlay.wide-right{{right:2%}}
.talking-head .caption{{z-index:6;bottom:11%;font:500 36px/1.16 Arial,sans-serif;background:none;text-shadow:0 2px 4px #000,0 0 12px #000;padding:0 16px}}
.talking-head:has(.wide-center,.wide-left,.wide-right) .caption{{font:600 40px/1.1 Arial,sans-serif;text-shadow:0 2px 3px #000,0 0 8px #172a38,0 0 14px #172a38}}
.talking-head .caption b{{color:#d3ecff;font-weight:700}}
.fact{{bottom:auto;top:8%;font-size:50px;color:{style["accent"]}}}
.reel-story .caption{{left:8%;right:8%;bottom:11%;background:#111b24da;border-radius:0;border-left:6px solid #e7bc76;padding:16px 20px;text-align:left;font-family:Georgia,serif}}
.reel-steps .caption{{left:7%;right:7%;bottom:11%;text-align:left;background:#f8efda;color:#162b31;text-shadow:none;border-radius:16px;padding:18px 24px;border-top:8px solid #ef744b}}
.reel-pulse .caption{{bottom:13%;background:#e9fb55;color:#151515;text-transform:uppercase;font-weight:900;text-shadow:none;border-radius:2px;transform:rotate(-2deg)}}
</style></head><body data-mode="sequence"><main class="{layout if insert else ""} {reel_format or ""} {"talking-head" if overlays is not None else ""}" data-composition-id="main" data-start="0" data-duration="{duration}" data-width="720" data-height="1280" data-fps="24">
{"".join(layers)}</main><script src="assets/gsap.min.js"></script>{guide_scripts}{'<script src="demos/cm-outro.js"></script>' if outro else ""}
<script>const clock={{time:0}},endClock={{time:0}};const draw=()=>{{window.motionDemo.setParams({params});window.motionDemo.renderAt(clock.time % ({guide_seconds}+0.001))}};
window.__timelines={{main:gsap.timeline({{paused:true}}){guide_timeline}{outro_timeline}}};
{f'window.__timelines.main.set("video",{{height:"100%"}},0).set("video",{{height:"56%"}},{start}).set("video",{{height:"100%"}},{start + seconds});' if insert and reel_format and layout == "split" else ""}
{"".join(animation_keys)}{"draw();" if insert else ""}</script></body></html>"""


class OpenMotion:
    def __init__(self, url: str, inbox: Path = Path("/motion-inbox")):
        self.url = url.rstrip("/")
        self.inbox = inbox

    def call(self, name, **arguments):
        # Studio accepts loopback Host / Origin; the Compose network is private.
        origin = "http://127.0.0.1:" + str(urlsplit(self.url).port or 4173)
        r = httpx.post(
            self.url + "/motion-api/phase1/call",
            headers={"Host": urlsplit(origin).netloc, "Origin": origin},
            json={"name": "openmotion_" + name, "arguments": arguments},
            timeout=180,
        )
        r.raise_for_status()
        return r.json()

    def submit(
        self,
        video_id: UUID,
        title,
        template,
        layout,
        clips,
        timeline: Timeline,
        duration,
        music,
        photo,
        cards,
        reel_format=None,
        outro_template=None,
        overlays=None,
    ):
        style = motion_guide("styles", template or DEFAULT_STYLE)
        if style is None:
            raise KeyError(template or DEFAULT_STYLE)
        key = "cm-" + str(video_id)
        project = self.call(
            "create_project",
            requestId=key,
            projectType="template",
            templateId=style["id"],
            title=title[:60],
            requirements="Content Mill · " + title,
            guideDraft={"title": title[:60], "accent": style["accent"]},
        )
        pid = project["projectId"]
        folder = self.inbox / key
        folder.mkdir(parents=True, exist_ok=True)
        files = {}

        def add(name, extension, data):
            path = folder / (name + extension)
            path.write_bytes(data)
            files[name] = path

        try:
            for i, clip in enumerate(clips, 1):
                name = f"scene-{i}"
                add(name, ".mp4", clip)
                audio = folder / (name + ".m4a")
                tracks, origin = track_info(files[name])
                if "audio" in tracks:
                    delay = max(
                        0,
                        round(
                            1000
                            * (
                                float(tracks["audio"].get("start_time", origin))
                                - origin
                            )
                        ),
                    )
                    ffmpeg(
                        folder,
                        [
                            "-y",
                            "-f",
                            "mov",
                            "-i",
                            files[name].name,
                            "-vn",
                            "-af",
                            f"adelay={delay}:all=1",
                            "-c:a",
                            "aac",
                            audio.name,
                        ],
                    )
                    files[name + "-audio"] = audio
            overlay_tracks = []
            for i, (start, end, position, data) in enumerate(overlays or []):
                name = f"overlay-{i}"
                source = folder / f"{name}.webm"
                source.write_bytes(data)
                # Studio can decode video into opaque intermediates. Import lossless
                # RGBA frames as one atlas and seek them on the project clock.
                frames = round((end - start) * 24 / 1000)
                rows = math.ceil(frames / 8)
                files[name] = folder / (name + ".png")
                ffmpeg(
                    folder,
                    [
                        "-y",
                        "-c:v",
                        "libvpx-vp9",
                        "-i",
                        source.name,
                        "-vf",
                        f"format=rgba,tpad=stop_mode=clone:stop_duration=0.1,trim=end_frame={frames},tile=8x{rows}:color=black@0",
                        "-frames:v",
                        "1",
                        files[name].name,
                    ],
                )
                tracks, _ = track_info(source, "matroska")
                if "audio" in tracks:
                    audio = folder / (name + ".m4a")
                    ffmpeg(
                        folder,
                        [
                            "-y",
                            "-f",
                            "matroska",
                            "-i",
                            source.name,
                            "-vn",
                            "-c:a",
                            "aac",
                            audio.name,
                        ],
                    )
                    files[name + "-audio"] = audio
                overlay_tracks.append((start, end, position, frames))
            if music:
                add("music", mimetypes.guess_extension(music[0]) or ".mp3", music[1])
            for name, data in ([("product", photo)] if photo else []) + list(
                cards.items()
            ):
                ext = (
                    ".png"
                    if data.startswith(b"\x89PNG")
                    else ".webp"
                    if data.startswith(b"RIFF")
                    else ".jpg"
                )
                add(str(name), ext, data)
            result = self.call(
                "import_assets",
                projectId=pid,
                requestId=key + "-media",
                items=[
                    {"itemId": n, "sourcePath": str(p), "name": p.name}
                    for n, p in files.items()
                ],
            )
            if result["status"] != "completed":
                raise ValueError("OpenMotion asset import failed")
            paths = {i["itemId"]: i["path"] for i in result["items"]}
        finally:
            shutil.rmtree(folder, ignore_errors=True)
        outro = motion_guide("styles", outro_template)
        files_to_edit = []
        if outro:
            files_to_edit.append(
                {
                    "path": "demos/cm-outro.js",
                    "content": self.outro_script(outro, title),
                }
            )
        html = composition(
            style,
            title,
            layout,
            timeline,
            duration,
            paths,
            project["source"],
            reel_format,
            bool(template),
            outro,
            overlay_tracks if overlays is not None else None,
        )
        rev = result["version"]
        saved = self.call(
            "edit_project",
            projectId=pid,
            requestId=key + "-edit",
            expectedRevision=rev["revision"],
            expectedVersionId=rev["versionId"],
            files=[*files_to_edit, {"path": "index.html", "content": html}],
        )
        audio = (
            "required"
            if any(k.endswith("-audio") or k == "music" for k in paths)
            else "optional"
        )
        job = self.call(
            "export_request",
            projectId=pid,
            requestId=key + "-export",
            expectedRevision=saved["revision"],
            versionId=saved["version"]["versionId"],
            audio=audio,
        )
        return {
            "project": pid,
            "job": job["job"]["id"],
            "version": saved["version"]["versionId"],
            "revision": saved["revision"],
            "audio": audio,
        }

    def outro_script(self, style, title):
        """Keep the second guide's drawing state and canvas separate from the first."""
        base = f"{self.url}/api/template-source/{style['id']}/demos/"
        scripts = []
        with httpx.Client(timeout=30) as client:
            for name in ("data.js", "common.js", "scene.js"):
                response = client.get(
                    base + name,
                    headers={
                        "Host": "127.0.0.1:" + str(urlsplit(self.url).port or 4173)
                    },
                )
                response.raise_for_status()
                scripts.append(response.text)
        params = json.dumps({"title": title[:60], "accent": style["accent"]})
        return "\n".join(
            [
                "(()=>{const window={};const document={body:globalThis.document.body,querySelector:s=>globalThis.document.querySelector('#outro '+s),createElement:s=>globalThis.document.createElement(s)};",
                *scripts,
                f"globalThis.outroDemo=window.motionDemo;globalThis.outroDemo.setParams({params});}})();",
            ]
        )

    def retry(self, receipt):
        result = self.call(
            "export_request",
            projectId=receipt["project"],
            requestId="retry-" + receipt["job"],
            versionId=receipt["version"],
            expectedRevision=receipt["revision"],
            audio=receipt["audio"],
        )
        return {**receipt, "job": result["job"]["id"]}

    def collect(self, receipt):
        job = self.call(
            "get_project", projectId=receipt["project"], exportJobId=receipt["job"]
        )["exportJob"]
        if job["state"] in ("failed", "cancelled"):
            raise ProductionError("render_failed", terminal=True)
        if job["state"] != "completed":
            return None
        if job["verification"]["status"] != "passed":
            raise ValueError("OpenMotion export failed verification")
        url = urlsplit(job["downloadUrl"])
        r = httpx.get(
            self.url + url.path + ("?" + url.query if url.query else ""),
            headers={"Host": url.netloc},
            timeout=120,
        )
        r.raise_for_status()
        return r.content
