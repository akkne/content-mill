"""Рендер примеров: python motion_templates.py reel.mp4
Свои сцены: python motion_templates.py reel.mp4 --scenes scenes.json
Вход — массив объектов с kind, frames и полями из DEMO. 30 кадров/с.
Зависимости: Python 3.10+, Pillow, FFmpeg с libx264. Кадры без звука.
Для другого шрифта задайте REEL_BOLD_FONT и REEL_ITALIC_FONT (пути TTF).
"""
import argparse
from functools import lru_cache
import json
import math
import os
from pathlib import Path
import subprocess
import tempfile

from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1920, 30
BG, PAPER, INK = "#070808", "#F5F4EE", "#151718"
ACCENT, RED, GRID = "#E5FF51", "#DB3349", "#494B50"

DEMO = [
    dict(kind="share", frames=59, percent=10, caption="Доля компании"),
    dict(kind="calendar", frames=75, header="АПРЕЛЬ 1976", first=1, last=12, caption="Двенадцать дней"),
    dict(kind="money", frames=82, first=800, last=400_000_000_000, prefix="$", caption="Сумма из референса"),
    dict(kind="paths", frames=91, caption1="Угадать момент", caption2="Удержать долю",
         path1=[.22,.25,.23,.34,.32,.46,.42,.58,.55,.72,.68,.9,.95,.68,.51,.3,.15,.06],
         path2=[.08,.13,.21,.23,.35,.42,.45,.57,.65,.68,.81,.88,.9,.9]),
    dict(kind="age", frames=64, first=0, last=84, units=["год","года","лет"]),
    dict(kind="orders", frames=110, samples=5, minutes=10, hours=10),
]


def unit(x):
    return min(1.0, max(0.0, x))


def ease_out(x):
    return 1 - (1 - unit(x)) ** 3


@lru_cache(maxsize=128)
def font(size, italic=False):
    override = os.getenv("REEL_ITALIC_FONT" if italic else "REEL_BOLD_FONT")
    candidates = [override] if override else [
        "/System/Library/Fonts/Supplemental/" + ("Georgia Italic.ttf" if italic else "Arial Bold.ttf"),
        "DejaVuSerif-Italic.ttf" if italic else "DejaVuSans-Bold.ttf",
    ]
    for name in candidates:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    raise RuntimeError("Укажите пути к TTF с кириллицей через REEL_BOLD_FONT и REEL_ITALIC_FONT")


def label(draw, xy, value, size, color, italic=False, max_width=950):
    value = str(value)
    face = font(size, italic)
    while draw.textlength(value, font=face) > max_width and size > 12:
        size -= 2
        face = font(size, italic)
    draw.text(xy, value, font=face, anchor="mm", fill=color)


def caption(draw, s):
    label(draw, (W//2, 1340), s, 53, ACCENT, True)


def share(im, draw, p, s):
    fraction = s["percent"]/100
    if not 0 <= fraction <= 1:
        raise ValueError("percent должен быть от 0 до 100")
    if fraction in (0,1):
        draw.ellipse((142,297,938,1093),fill=ACCENT if fraction else "#2D2E31")
        caption(draw, f'{s["percent"]}% · {s["caption"]}')
        return
    arc = 360*fraction
    center, radius = (540, 695), 398
    bounds = (142, 297, 938, 1093)
    draw.pieslice(bounds, -90+arc, -90+arc + max(.01, (360-arc)*ease_out(p/.22)), fill="#2D2E31")
    show = unit((p-.18)/.12)
    if show:
        mid = math.radians(-90+arc/2)
        offset = 80*ease_out((p-.30)/.20)
        dx, dy = offset*math.cos(mid), offset*math.sin(mid)
        x,y=center
        draw.pieslice((x+dx-radius,y+dy-radius,x+dx+radius,y+dy+radius),
                      -90,-90+arc*show,fill=ACCENT)
    caption(draw, f'{s["percent"]}% · {s["caption"]}')


def calendar_page(header, number):
    page=Image.new("RGBA",(800,840))
    d=ImageDraw.Draw(page)
    d.rounded_rectangle((0,0,799,839),48,fill=PAPER)
    d.rounded_rectangle((0,0,799,198),48,fill="#BD1930")
    d.rectangle((0,145,799,198),fill="#BD1930")
    label(d,(400,100),header,62,"white",max_width=740)
    label(d,(400,503),number,380,INK,max_width=740)
    return page


def calendar(im, draw, p, s):
    first,last=s["first"],s["last"]
    if last < first:
        raise ValueError("Дни календаря должны идти вперёд")
    step=unit((p-.10)/.66)*(last-first)
    n=first+math.floor(step)
    base=calendar_page(s["header"],n)
    im.paste(base,(140,316),base)
    frac=step%1
    if n<last and frac>.02:
        nxt=calendar_page(s["header"],n+1)
        im.paste(nxt,(140,316),nxt)
        top=base.rotate(13*frac,Image.Resampling.BICUBIC,expand=True)
        top.putalpha(top.getchannel("A").point(lambda a: round(a*(1-frac))))
        im.paste(top,(140-round(105*frac),316-round(586*frac**1.6)),top)
    caption(draw,s["caption"])


def money(im, draw, p, s):
    start,end=s["first"],s["last"]
    if min(start,end)<=0:
        raise ValueError("Для логарифмического роста суммы должны быть положительными")
    t=unit((p-.04)/.74)
    number=round(math.exp(math.log(start)+(math.log(end)-math.log(start))*t**1.85))
    if t==1:
        number=end
    text=s.get("prefix","")+f"{number:,}".replace(","," ")
    label(draw,(540,728),text,182,ACCENT)
    caption(draw,s["caption"])


def points_at(values, progress):
    if len(values)<2 or not all(0<=v<=1 for v in values):
        raise ValueError("Каждая траектория содержит не меньше двух точек от 0 до 1")
    stop=unit(progress)*(len(values)-1)
    whole=int(stop)
    def xy(i,v):
        return (72+936*i/(len(values)-1),1055-720*v)
    pts=[xy(i,v) for i,v in enumerate(values[:whole+1])]
    if whole+1<len(values):
        v=values[whole]+(values[whole+1]-values[whole])*(stop-whole)
        pts.append(xy(stop,v))
    return pts


def paths(im, draw, p, s):
    for i in range(5):
        x=72+i*234
        draw.line((x,335,x,1055),fill=GRID,width=2)
    for i in range(6):
        y=335+i*144
        draw.line((72,y,1008,y),fill=GRID,width=2)
    second=p>=.755
    t=(p-.755)/.22 if second else p/.71
    pts=points_at(s["path2"] if second else s["path1"],t)
    if second and len(pts)>1:
        draw.polygon([(pts[0][0],1055)]+pts+[(pts[-1][0],1055)],fill="#373D20")
    if len(pts)>1:
        draw.line(pts,fill=ACCENT if second else RED,width=8,joint="curve")
    x,y=pts[-1]
    draw.ellipse((x-10,y-10,x+10,y+10),fill=PAPER)
    caption(draw,s["caption2"] if second else s["caption1"])


def age(im, draw, p, s):
    value=round(s["first"]+(s["last"]-s["first"])*unit((p-.06)/.43))
    label(draw,(540,840),value,320,INK)
    one, few, many = s["units"]
    ending = abs(value) % 10
    if 11 <= abs(value) % 100 <= 14:
        word = many
    elif ending == 1:
        word = one
    elif 2 <= ending <= 4:
        word = few
    else:
        word = many
    label(draw,(540,1070),word.upper(),70,"#666765")


def orders(im, draw, p, s):
    samples,minutes,hours=s["samples"],s["minutes"],s["hours"]
    if samples<=0 or minutes<=0 or hours<=0:
        raise ValueError("Количество, минуты и часы должны быть положительными")
    per_hour=samples*60/minutes
    label(draw,(540,492),"ПРИМЕР РАСЧЁТА",48,PAPER)
    if p<.32:
        count=round(samples*ease_out(p/.23))
        label(draw,(540,765),f"{count:g}",282,ACCENT)
        caption(draw,f"заказов за {minutes:g} минут")
    elif p<.64:
        label(draw,(540,765),f"{samples:g} × {60/minutes:g} = {per_hour:g}",155,ACCENT)
        caption(draw,"за один час")
    else:
        label(draw,(540,765),f"{per_hour:g} × {hours:g} = {per_hour*hours:g}",155,ACCENT)
        caption(draw,"если темп сохранится")


SCENES = {"share":share,"calendar":calendar,"money":money,"paths":paths,"age":age,"orders":orders}


def encode(scenes, target):
    if not scenes:
        raise ValueError("Нужна хотя бы одна сцена")
    cmd=["ffmpeg","-v","error","-n","-f","rawvideo","-pixel_format","rgb24","-video_size",f"{W}x{H}",
         "-framerate",str(FPS),"-i","pipe:0","-an","-c:v","libx264","-preset","veryfast",
         "-crf","19","-pix_fmt","yuv420p","-movflags","+faststart",str(target)]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as proc:
        try:
            for scene in scenes:
                kind,frames=scene["kind"],scene["frames"]
                if not isinstance(frames,int) or frames<2 or kind not in SCENES:
                    raise ValueError(f"Некорректная сцена: {scene}")
                for n in range(frames):
                    im=Image.new("RGB",(W,H),PAPER if kind=="age" else BG)
                    SCENES[kind](im,ImageDraw.Draw(im),n/(frames-1),scene)
                    proc.stdin.write(im.tobytes())
        finally:
            proc.stdin.close()
        if proc.wait():
            raise RuntimeError("FFmpeg завершился с ошибкой")


def render(scenes, target):
    if target.exists():
        raise FileExistsError(target)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        partial=Path(tmp)/"video.mp4"
        encode(scenes, partial)
        os.link(partial, target)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("--scenes",type=Path)
    args=parser.parse_args()
    render(json.loads(args.scenes.read_text(encoding="utf-8")) if args.scenes else DEMO,args.output)
