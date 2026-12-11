#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""最小可用的剪映 OTIOZ 写入库（仅协议已验证子集）。

只写：多轨、图片 transform/scale/rotation/关键帧、可编辑文字、封面。
不写：转场、滤镜、蒙版、字体族、音频轨——这些进剪映手补。

硬约束（均为实测）：
1. 关键帧末点 < 片段时长，统一压到 dur-0.02s；
2. 一个镜头一个片段，不拆段（拆段会产生 0ms Gap 被整包拒收）；
3. 时间先量化到毫秒再算间隔；
4. ZIP 根目录直放 content.otio 与 media/。

用法：
    python3 otioz_lib.py --selftest
    python3 otioz_lib.py --validate path/to/content.otio
"""
import argparse
import json
import os
import sys
import tempfile
import uuid
import zipfile

W, H = 1080, 1920
RATE = 1000          # RationalTime rate：毫秒
KF_TAIL = 0.02       # 关键帧末点与片段结束的最小间隔（秒）
OVERSCAN = 1.30      # 素材预贴倍数


# ---------------- 时间与 id ----------------
def rt(sec):
    return {"OTIO_SCHEMA": "RationalTime.1",
            "value": int(round(sec * RATE)), "rate": RATE}


def tr(dur, start=0.0):
    return {"OTIO_SCHEMA": "TimeRange.1",
            "start_time": rt(start), "duration": rt(dur)}


def gap(dur):
    return {"OTIO_SCHEMA": "Gap.1", "source_range": tr(dur)}


def uid(*parts):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "otioz:" + ":".join(str(p) for p in parts)))


def clip_dur_sec(item):
    d = item["source_range"]["duration"]
    return d["value"] / float(d["rate"])


# ---------------- 片段 ----------------
def media_ref(rel, material_id):
    return {"OTIO_SCHEMA": "ExternalReference.1",
            "name": os.path.basename(rel),
            "target_url": rel,
            "metadata": {"jianying": {"material_id": material_id}}}


def image_clip(rel, material_id, dur, x=0.0, y=0.0, sx=1.0, sy=1.0, rot=0.0,
               keyframes=None, name=None):
    clip_md = {"transform": {"x": x, "y": y}, "scale": {"x": sx, "y": sy}}
    if rot:
        clip_md["rotation"] = rot
    md = {"clip": clip_md}
    if keyframes:
        md["keyframes"] = keyframes
    return {"OTIO_SCHEMA": "Clip.1",
            "name": name or os.path.basename(rel),
            "source_range": tr(dur),
            "media_reference": media_ref(rel, material_id),
            "metadata": {"jianying": md}}


def text_clip(text, dur, font_size=12, color="#FFFFFF", x=0.0, y=0.0,
              bold=0.008, border=None, shadow=True, name=None, alignment="center"):
    j = {"text": text, "font_size": font_size, "text_color": color,
         "alignment": alignment, "bold_width": bold, "line_spacing": 0.02}
    if border:
        j["border"] = {"color": border, "width": 0.08, "opacity": 0.9, "mode": "outer"}
    if shadow:
        j["shadow"] = {"color": "#000000", "opacity": 0.65, "distance": 6,
                       "smoothing": 0.6, "angle": -45}
    return {"OTIO_SCHEMA": "Clip.1",
            "name": name or text.split("\n")[0][:12],
            "source_range": tr(dur),
            "media_reference": {
                "OTIO_SCHEMA": "MissingReference.1",
                "metadata": {"jianying": dict(j, material_id=uid("text", text, dur,
                                                                 font_size, x, y))}},
            "metadata": {"jianying": {"clip": {"transform": {"x": x, "y": y}}}}}


def track(items, kind="Video"):
    """items: [(start_sec, item)]。时间先量化到毫秒再插 Gap，避免 0ms Gap。"""
    items = sorted(items, key=lambda z: z[0])
    children, cur_ms = [], 0
    for start, item in items:
        st_ms = int(round(start * RATE))
        if st_ms > cur_ms:
            children.append(gap((st_ms - cur_ms) / float(RATE)))
            cur_ms = st_ms
        children.append(item)
        cur_ms = max(cur_ms, st_ms) + int(round(clip_dur_sec(item) * RATE))
    return {"OTIO_SCHEMA": "Track.1", "kind": kind, "children": children}


def build(name, tracks, cover_rel=None):
    md = {"canvas": {"ratio": "9:16", "width": W, "height": H}}
    if cover_rel:
        rel, mid = cover_rel
        md["cover"] = mid
        md["media_references"] = [media_ref(rel, mid)]
    return {"OTIO_SCHEMA": "Timeline.1", "name": name,
            "metadata": {"jianying": md},
            "tracks": {"OTIO_SCHEMA": "Stack.1", "name": "tracks",
                       "children": tracks}}


# ---------------- 动效与关键帧 ----------------
def ease(p):
    p = min(1.0, max(0.0, p))
    return 1 - (1 - p) ** 3


def ease_io(p):
    p = min(1.0, max(0.0, p))
    return p * p * (3 - 2 * p)


def geom(motion, u, d):
    """返回 (scale, dx_px, dy_px, rot_deg, scaleX)。"""
    p = min(1.0, max(0.0, u / d))
    if motion == "zoom":
        return 0.70 + 0.36 * ease(min(1.0, u / 0.22)) + 0.02 * p, 0.0, 0.0, 0.0, 1.0
    if motion == "push":
        return 1.00 + 0.06 * p, 0.0, 0.0, 0.0, 1.0
    if motion == "flyL":
        e = ease(min(1.0, u / 0.20))
        return 0.92 + 0.08 * e + 0.02 * p, -230 * (1 - e), 0.0, -8 * (1 - e), 1.0
    if motion == "flyR":
        e = ease(min(1.0, u / 0.20))
        return 0.92 + 0.08 * e + 0.02 * p, 230 * (1 - e), 0.0, 8 * (1 - e), 1.0
    if motion == "flyU":
        e = ease(min(1.0, u / 0.20))
        return 0.94 + 0.06 * e + 0.02 * p, 0.0, -260 * (1 - e), 6 * (1 - e), 1.0
    if motion == "spin":
        e = ease(min(1.0, u / 0.24))
        return 0.90 + 0.10 * e + 0.02 * p, 0.0, 0.0, -12 * (1 - e), 1.0
    if motion == "flip":
        return 1.00 + 0.05 * p, 0.0, 0.0, 0.0, max(0.001, 1.0 - ease_io(p))
    return 1.00 + 0.06 * p, 0.0, 0.0, 0.0, 1.0


def keyframes(dur, samples):
    """samples: [(u, scale, dx, dy, rot[, scaleX])]，u 为镜头内秒。

    末点压到 dur-0.02s，时间量化到毫秒；坐标归一化到画布。
    """
    last = max(0.02, dur - KF_TAIL)
    pts = []
    for s in samples:
        u = min(max(0.0, float(s[0])), last)
        sc, dx, dy, rot = float(s[1]), float(s[2]), float(s[3]), float(s[4])
        wx = float(s[5]) if len(s) > 5 else 1.0
        pts.append((u, sc, sc * wx, dx, dy, rot))
    pts.sort(key=lambda z: z[0])
    if len(pts) == 1:
        pts.append(pts[0])
    sx, sy, xs, ys, ro = [], [], [], [], []
    seen = set()
    for u, sc, scx, dx, dy, rot in pts:
        t = int(round(u * 1000)) * 1000          # 微秒
        if t in seen:
            continue
        seen.add(t)
        sx.append({"time_us": t, "value": round(OVERSCAN * scx, 4)})
        sy.append({"time_us": t, "value": round(OVERSCAN * sc, 4)})
        xs.append({"time_us": t, "value": round(dx / (W / 2.0), 5)})
        ys.append({"time_us": t, "value": round(-dy / (H / 2.0), 5)})
        if abs(rot) > 0.02:
            ro.append({"time_us": t, "value": round(rot, 3)})
    kf = {"scale": {"x": sx, "y": sy},
          "transform": {"x": xs, "y": ys}}
    if ro:
        kf["rotation"] = ro
    return kf


def samples_for(dur, motion, step=0.06):
    last = max(0.02, dur - KF_TAIL)
    n = max(2, min(9, int(round(last / step)) + 1))
    return [(last * i / (n - 1.0),) + geom(motion, last * i / (n - 1.0), dur)
            for i in range(n)]


# ---------------- 打包与校验 ----------------
def packaging(name, doc, pkg_dir, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(pkg_dir, "content.otio"), "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=2)
    out = os.path.join(out_dir, name + ".otioz")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for root, _, files in os.walk(pkg_dir):
            for fn in files:
                fp = os.path.join(root, fn)
                z.write(fp, os.path.relpath(fp, pkg_dir))
    return out


def iter_series(kf):
    """展开 keyframes 结构，产出 (轴名, 关键帧列表)；scale/transform 是 x/y 嵌套。"""
    for axis, val in kf.items():
        if isinstance(val, list):
            yield axis, val
        elif isinstance(val, dict):
            for sub, arr in val.items():
                if isinstance(arr, list):
                    yield "%s.%s" % (axis, sub), arr


def validate(doc, pkg_dir=None):
    """返回问题列表；空列表才允许导入。"""
    problems = []
    timeline_dur = 0.0
    tracks = doc.get("tracks", {}).get("children", [])
    if not tracks:
        problems.append("timeline has no tracks")
    for ti, t in enumerate(tracks):
        cur = 0.0
        for c in t.get("children", []):
            dur = clip_dur_sec(c)
            if dur <= 0:
                problems.append("track %d: non-positive duration" % ti)
            if c.get("OTIO_SCHEMA") == "Gap.1":
                if dur <= 0:
                    problems.append("track %d: zero-length Gap" % ti)
            else:
                kf = c.get("metadata", {}).get("jianying", {}).get("keyframes", {})
                for axis, series in iter_series(kf):
                    times = [z["time_us"] for z in series]
                    if times != sorted(times):
                        problems.append("track %d clip %s: %s keyframes not sorted"
                                        % (ti, c.get("name"), axis))
                    if times and times[-1] >= int(round(dur * 1e6)):
                        problems.append("track %d clip %s: %s last keyframe %.3fs >= dur %.3fs"
                                        % (ti, c.get("name"), axis,
                                           times[-1] / 1e6, dur))
                if pkg_dir:
                    rel = c.get("media_reference", {}).get("target_url")
                    if rel and not os.path.isfile(os.path.join(pkg_dir, rel)):
                        problems.append("track %d: missing media %s" % (ti, rel))
            cur += dur
        timeline_dur = max(timeline_dur, cur)
    md = doc.get("metadata", {}).get("jianying", {})
    cover = md.get("cover")
    if cover:
        refs = md.get("media_references", [])
        if not any(r.get("metadata", {}).get("jianying", {}).get("material_id") == cover
                   for r in refs):
            problems.append("cover material_id not declared in media_references")
    if timeline_dur <= 0:
        problems.append("timeline duration is 0")
    return problems


def stats(doc):
    maxt = 0.0
    for t in doc["tracks"]["children"]:
        maxt = max(maxt, sum(clip_dur_sec(c) for c in t["children"]))
    return len(doc["tracks"]["children"]), maxt


# ---------------- 自检 ----------------
def selftest():
    ok = True

    def check(cond, msg):
        nonlocal ok
        print(("PASS " if cond else "FAIL ") + msg)
        ok = ok and bool(cond)

    tmp = tempfile.mkdtemp(prefix="otioz_selftest_")
    pkg = os.path.join(tmp, "pkg")
    media = os.path.join(pkg, "media")
    os.makedirs(media)
    for name in ("photo_01.jpg", "photo_02.jpg", "cover.jpg"):
        with open(os.path.join(media, name), "wb") as f:
            f.write(b"\xff\xd8\xff\xd9")

    shots = [("media/photo_01.jpg", 0.90, "zoom"),
             ("media/photo_02.jpg", 1.20, "flyL")]
    items, t0 = [], 0.0
    for rel, dur, motion in shots:
        items.append((t0, image_clip(rel, uid("t", rel), dur,
                                     keyframes=keyframes(dur, samples_for(dur, motion)),
                                     name=os.path.basename(rel))))
        t0 += dur
    tracks = [track([(0.0, image_clip("media/cover.jpg", uid("bg"), 2.10))]),
              track(items),
              track([(0.10, text_clip("SELFTEST", 0.50, 40, "#E23A2E", x=0.0, y=0.2))])]
    doc = build("selftest", tracks, ("media/cover.jpg", uid("bg")))
    probs = validate(doc, pkg_dir=pkg)
    check(not probs, "validate -> %s" % (probs or "no problems"))

    for ti, t in enumerate(doc["tracks"]["children"]):
        for c in t["children"]:
            if c.get("OTIO_SCHEMA") == "Gap.1":
                check(clip_dur_sec(c) > 0, "track %d gap > 0ms" % ti)
            kf = c.get("metadata", {}).get("jianying", {}).get("keyframes", {})
            for axis, series in iter_series(kf):
                check(series[-1]["time_us"] < int(round(clip_dur_sec(c) * 1e6)),
                      "%s %s last keyframe < dur" % (c.get("name"), axis))

    out = packaging("selftest", doc, pkg, tmp)
    with zipfile.ZipFile(out) as z:
        names = z.namelist()
        check("content.otio" in names, "zip root has content.otio")
        check(any(n.startswith("media/") for n in names), "zip root has media/")
        check(not any(n.startswith("pkg/") for n in names), "no extra parent folder")
        doc2 = json.loads(z.read("content.otio").decode("utf-8"))
    nt, dur = stats(doc2)
    print("INFO tracks=%d duration=%.2fs size=%d bytes" % (nt, dur, os.path.getsize(out)))
    check(abs(dur - 2.10) < 1e-6, "duration == 2.10s")

    print("SELFTEST", "OK" if ok else "FAILED")
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(description="Minimal Jianyin OTIOZ writer")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--validate", metavar="CONTENT_OTIO")
    args = ap.parse_args()
    if args.selftest:
        sys.exit(selftest())
    if args.validate:
        with open(args.validate, encoding="utf-8") as f:
            doc = json.load(f)
        probs = validate(doc, os.path.dirname(os.path.abspath(args.validate)))
        for p in probs:
            print("PROBLEM", p)
        print("OK" if not probs else "FAILED (%d)" % len(probs))
        sys.exit(0 if not probs else 1)
    ap.print_help()


if __name__ == "__main__":
    main()
