#!/usr/bin/env python3
"""
Hindi Mystery Video Factory — Colab/Linux automated documentary video builder.

Pipeline:
1. Reads episodes/<episode>/scenes.json
2. Generates natural Hindi voiceover per scene via edge-tts
3. Measures exact audio duration via ffprobe
4. Builds smooth 1920x1080 Ken Burns zoom/pan clips with dark mystery grading
5. Concatenates clips with fade transitions
6. Generates clean Hindi SRT subtitles (Devanagari-safe with Noto Sans Devanagari)
7. Mixes BGM (e.g. "Elegy" by Wayne Jones from Google Drive, or fallback ambient drone)
8. Outputs final YouTube-ready 1080p H.264 MP4
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path
from typing import List, Optional, Tuple

import edge_tts
from PIL import Image, ImageEnhance, ImageFilter


def resolve_wikimedia_url(file_title: str, width: int = 1920) -> Optional[str]:
    """Resolves a Wikimedia Commons 'File:...' title to a direct high-res image URL."""
    params = urllib.parse.urlencode(
        {
            "action": "query",
            "titles": file_title,
            "prop": "imageinfo",
            "iiprop": "url",
            "iiurlwidth": str(width),
            "format": "json",
        }
    )
    api_url = f"https://commons.wikimedia.org/w/api.php?{params}"
    req = urllib.request.Request(
        api_url,
        headers={"User-Agent": "HindiMysteryVideoFactory/1.0 (https://github.com/Akashgoswami580/hindi-mystery-video-factory)"},
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    pages = payload.get("query", {}).get("pages", {})
    for page in pages.values():
        info = page.get("imageinfo", [])
        if info:
            return info[0].get("thumburl") or info[0].get("url")
    return None


def ensure_scene_image(
    img_path: Path,
    wikimedia_file: Optional[str] = None,
    fallback_url: Optional[str] = None,
) -> Path:
    """Uses local scene image, or fetches Wikimedia Commons / fallback_url inside Colab, or creates a dark card."""
    if img_path.exists() and img_path.stat().st_size > 5_000:
        return img_path
    alt = img_path.with_suffix(".jpg" if img_path.suffix.lower() == ".png" else ".png")
    if alt.exists() and alt.stat().st_size > 5_000:
        return alt

    img_path.parent.mkdir(parents=True, exist_ok=True)
    target_url = fallback_url
    if not target_url and wikimedia_file:
        try:
            print(f"🌐 Resolving Wikimedia Commons image: {wikimedia_file}")
            target_url = resolve_wikimedia_url(wikimedia_file, width=1920)
        except Exception as exc:
            print(f"⚠️ Wikimedia API failed ({exc})")

    if target_url:
        try:
            print(f"⬇️ Downloading image for {img_path.name} ...")
            req = urllib.request.Request(
                target_url,
                headers={"User-Agent": "HindiMysteryVideoFactory/1.0 (Google Colab educational tool)"},
            )
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = resp.read()
            if len(data) > 10_000:
                img_path.write_bytes(data)
                return img_path
        except Exception as exc:
            print(f"⚠️ Download failed ({exc}), using styled dark card.")

    img = Image.new("RGB", (1920, 1080), (14, 14, 20))
    from PIL import ImageDraw
    draw = ImageDraw.Draw(img)
    for y in range(1080):
        v = int(12 + 24 * (1 - abs(y - 540) / 540))
        draw.line([(0, y), (1920, y)], fill=(v, int(v * 0.9), int(v * 0.78)))
    img.save(img_path, quality=92)
    return img_path


def prepare_16x9_canvas(src_path: Path, out_path: Path, size: Tuple[int, int] = (2560, 1440)) -> Path:
    """Formats any photo into a crisp documentary 16:9 frame (blurred dark cinema backdrop for portraits)."""
    tw, th = size
    with Image.open(src_path) as im:
        im = im.convert("RGB")
        w, h = im.size
        aspect = w / max(1, h)
        target_aspect = tw / th

        if aspect >= 1.35:
            # Widescreen image: center-crop cleanly to fill canvas
            scale = max(tw / w, th / h)
            nw, nh = int(round(w * scale)), int(round(h * scale))
            resized = im.resize((nw, nh), Image.Resampling.LANCZOS)
            left = (nw - tw) // 2
            top = (nh - th) // 2
            canvas = resized.crop((left, top, left + tw, top + th))
        else:
            # Portrait / square painting: PhiloSophic-style blurred dark backdrop + full uncropped painting
            bg_scale = max(tw / w, th / h)
            bg = im.resize((int(round(w * bg_scale)), int(round(h * bg_scale))), Image.Resampling.LANCZOS)
            bl = (bg.width - tw) // 2
            bt = (bg.height - th) // 2
            bg = bg.crop((bl, bt, bl + tw, bt + th))
            bg = bg.filter(ImageFilter.GaussianBlur(radius=42))
            bg = ImageEnhance.Brightness(bg).enhance(0.28)
            bg = ImageEnhance.Color(bg).enhance(0.65)

            fg_h = int(th * 0.90)
            fg_w = int(round(fg_h * aspect))
            if fg_w > int(tw * 0.85):
                fg_w = int(tw * 0.85)
                fg_h = int(round(fg_w / aspect))
            fg = im.resize((fg_w, fg_h), Image.Resampling.LANCZOS)

            canvas = bg
            fx = (tw - fg_w) // 2
            fy = (th - fg_h) // 2
            # Subtle warm museum border around the painting
            from PIL import ImageDraw
            draw = ImageDraw.Draw(canvas)
            draw.rectangle([fx - 6, fy - 6, fx + fg_w + 6, fy + fg_h + 6], outline=(165, 134, 78), width=4)
            canvas.paste(fg, (fx, fy))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, quality=94)
    return out_path


def run(cmd: List[str], check: bool = True) -> subprocess.CompletedProcess:
    print("→", " ".join(str(c) for c in cmd[:8]), "..." if len(cmd) > 8 else "")
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if check and proc.returncode != 0:
        print("STDOUT:", proc.stdout[-1500:])
        print("STDERR:", proc.stderr[-2500:])
        raise RuntimeError(f"Command failed ({proc.returncode}): {cmd[0]}")
    return proc


def get_duration(media_path: Path) -> float:
    proc = run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(media_path),
        ]
    )
    return float(proc.stdout.strip())


async def synthesize_tts(text: str, out_mp3: Path, voice: str, rate: str, pitch: str) -> None:
    comm = edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch=pitch)
    await comm.save(str(out_mp3))


def split_hindi_chunks(text: str, max_chars: int = 58) -> List[str]:
    """Splits Hindi narration into crisp readable subtitle lines."""
    # Split on sentence punctuation first while keeping natural cadence.
    parts = [p.strip() for p in re.split(r"(?<=[।.?!,])\s+", text.strip()) if p.strip()]
    chunks: List[str] = []
    for part in parts:
        words = part.split()
        cur = ""
        for w in words:
            candidate = (cur + " " + w).strip() if cur else w
            if len(candidate) <= max_chars:
                cur = candidate
            else:
                if cur:
                    chunks.append(cur)
                cur = w
        if cur:
            chunks.append(cur)
    return chunks or [text.strip()]


def fmt_srt_time(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    h = ms_total // 3_600_000
    ms_total %= 3_600_000
    m = ms_total // 60_000
    ms_total %= 60_000
    s = ms_total // 1000
    ms = ms_total % 1000
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def build_srt(scene_timings: List[Tuple[float, float, str]], out_srt: Path) -> None:
    lines: List[str] = []
    idx = 1
    for start, end, narration in scene_timings:
        chunks = split_hindi_chunks(narration)
        total_chars = max(1, sum(len(c) for c in chunks))
        dur = max(0.5, end - start)
        cursor = start
        for i, chunk in enumerate(chunks):
            frac = len(chunk) / total_chars
            seg_end = end if i == len(chunks) - 1 else min(end, cursor + dur * frac)
            lines.append(str(idx))
            lines.append(f"{fmt_srt_time(cursor)} --> {fmt_srt_time(max(cursor + 0.3, seg_end - 0.05))}")
            lines.append(chunk)
            lines.append("")
            cursor = seg_end
            idx += 1
    out_srt.write_text("\n".join(lines), encoding="utf-8")


def ken_burns_expr(motion: str, frames: int) -> Tuple[str, str, str]:
    """Returns (z_expr, x_expr, y_expr) for smooth 1080p FFmpeg zoompan."""
    f = max(1, frames)
    if motion == "zoom_out":
        return (
            f"if(eq(on,1),1.16,max(1.0,1.16-0.16*on/{f}))",
            "iw/2-(iw/zoom/2)",
            "ih/2-(ih/zoom/2)",
        )
    if motion == "pan_right":
        return (
            "1.12",
            f"(iw-iw/zoom)*on/{f}",
            "ih/2-(ih/zoom/2)",
        )
    if motion == "pan_left":
        return (
            "1.12",
            f"(iw-iw/zoom)*(1-on/{f})",
            "ih/2-(ih/zoom/2)",
        )
    # default: zoom_in
    return (
        f"min(1.16,1.0+0.16*on/{f})",
        "iw/2-(iw/zoom/2)",
        "ih/2-(ih/zoom/2)",
    )


def render_scene_clip(
    image_path: Path,
    audio_path: Path,
    out_mp4: Path,
    duration: float,
    motion: str,
    fps: int = 30,
) -> None:
    frames = max(30, int(round(duration * fps)))
    z_expr, x_expr, y_expr = ken_burns_expr(motion, frames)
    fade_out_start = max(0.0, duration - 0.45)

    # prepare_16x9_canvas already produces 2560x1440 for shimmer-free zoompan
    vf = (
        f"zoompan=z='{z_expr}':x='{x_expr}':y='{y_expr}':d={frames}:s=1920x1080:fps={fps},"
        "eq=contrast=1.06:brightness=-0.02:saturation=0.92,"
        "vignette=PI/4.8,"
        f"fade=t=in:st=0:d=0.45,fade=t=out:st={fade_out_start:.2f}:d=0.45,"
        "format=yuv420p"
    )
    # Pad audio with slight silence tail so narration breathes naturally
    af = f"apad=whole_dur={duration:.3f}"

    run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(image_path),
            "-i",
            str(audio_path),
            "-vf",
            vf,
            "-af",
            af,
            "-t",
            f"{duration:.3f}",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "20",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-ar",
            "48000",
            "-ac",
            "2",
            str(out_mp4),
        ]
    )


def generate_fallback_drone(out_mp3: Path, duration: float) -> None:
    """Creates a subtle dark cinematic drone pad if user hasn't added bgm.mp3 yet."""
    print("ℹ️ bgm.mp3 नहीं मिला — अस्थायी डार्क सस्पेंस एम्बिएंट म्यूज़िक बनाया जा रहा है...")
    expr = (
        "0.22*sin(2*PI*55*t)+0.14*sin(2*PI*82.41*t)+0.10*sin(2*PI*110*t+0.5*sin(2*PI*0.12*t))"
        "+0.06*sin(2*PI*130.81*t+0.4*sin(2*PI*0.09*t))"
    )
    run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"aevalsrc='{expr}':s=44100:d={duration + 2:.2f}",
            "-af",
            "lowpass=f=380,aecho=0.8:0.88:900:0.45,volume=0.8",
            "-c:a",
            "libmp3lame",
            "-b:a",
            "192k",
            str(out_mp3),
        ]
    )


def detect_hindi_font() -> str:
    """Finds installed Devanagari font name for libass subtitle burning."""
    proc = subprocess.run(
        ["fc-match", "-f", "%{family}", ":lang=hi"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    font = proc.stdout.strip().split(",")[0].strip() if proc.returncode == 0 else ""
    if not font:
        font = "Noto Sans Devanagari"
    print(f"🔤 Using Hindi subtitle font: {font}")
    return font


def find_bgm(explicit_bgm: Optional[str], ep_dir: Path) -> Optional[Path]:
    candidates = []
    if explicit_bgm:
        candidates.append(Path(explicit_bgm))
    candidates.extend(
        [
            Path("/content/drive/MyDrive/Mystery_Video_Factory/bgm.mp3"),
            ep_dir / "bgm.mp3",
            Path("bgm.mp3"),
        ]
    )
    for c in candidates:
        if c.exists() and c.stat().st_size > 10_000:
            return c
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Hindi Mystery documentary MP4")
    parser.add_argument("--episode", default="ep01_mona_lisa", help="Folder name inside episodes/")
    parser.add_argument("--bgm", default=None, help="Optional path to bgm.mp3 (e.g. Elegy - Wayne Jones)")
    parser.add_argument("--out-dir", default="output", help="Output directory")
    parser.add_argument("--no-subtitles", action="store_true", help="Skip burning subtitles into MP4")
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent
    ep_dir = repo_root / "episodes" / args.episode
    scenes_path = ep_dir / "scenes.json"
    if not scenes_path.exists():
        sys.exit(f"scenes.json not found at {scenes_path}")

    meta = json.loads(scenes_path.read_text(encoding="utf-8"))
    voice = meta.get("voice", "hi-IN-MadhurNeural")
    rate = meta.get("voice_rate", "-6%")
    pitch = meta.get("voice_pitch", "-3Hz")
    bgm_vol = float(meta.get("bgm_volume", 0.14))
    pause_after = float(meta.get("pause_after_sec", 0.45))

    work_dir = repo_root / "_work" / args.episode
    if work_dir.exists():
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)

    out_dir = Path(args.out_dir) / args.episode
    out_dir.mkdir(parents=True, exist_ok=True)

    clip_paths: List[Path] = []
    scene_timings: List[Tuple[float, float, str]] = []
    timeline_cursor = 0.0

    print(f"\n🎬 Building Episode: {meta.get('title', args.episode)}")
    for idx, scene in enumerate(meta["scenes"], start=1):
        sid = scene["id"]
        raw_img = ensure_scene_image(
            ep_dir / scene["image"],
            wikimedia_file=scene.get("wikimedia_file"),
            fallback_url=scene.get("fallback_url"),
        )
        img_path = prepare_16x9_canvas(raw_img, work_dir / f"{sid}_16x9.jpg")

        narration = scene["narration"].strip()
        audio_mp3 = work_dir / f"{sid}.mp3"
        clip_mp4 = work_dir / f"{sid}.mp4"

        print(f"\n[{idx}/{len(meta['scenes'])}] 🎙️ Voiceover: {sid}")
        asyncio.run(synthesize_tts(narration, audio_mp3, voice, rate, pitch))

        audio_dur = get_duration(audio_mp3)
        clip_dur = audio_dur + pause_after
        scene_timings.append((timeline_cursor, timeline_cursor + audio_dur, narration))
        timeline_cursor += clip_dur

        print(f"[{idx}/{len(meta['scenes'])}] 🎞️ Rendering clip ({clip_dur:.2f}s, {scene.get('motion','zoom_in')})")
        render_scene_clip(img_path, audio_mp3, clip_mp4, clip_dur, scene.get("motion", "zoom_in"))
        clip_paths.append(clip_mp4)

    # Concatenate all scene clips
    concat_txt = work_dir / "concat.txt"
    concat_txt.write_text("\n".join(f"file '{p.resolve()}'" for p in clip_paths), encoding="utf-8")
    merged_mp4 = work_dir / "merged.mp4"
    print("\n🧩 Merging scenes...")
    run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_txt),
            "-c",
            "copy",
            str(merged_mp4),
        ]
    )

    total_dur = get_duration(merged_mp4)
    srt_path = out_dir / f"{args.episode}.srt"
    build_srt(scene_timings, srt_path)
    print(f"📝 Subtitles saved: {srt_path}")

    # BGM handling
    bgm_file = find_bgm(args.bgm, ep_dir)
    if bgm_file:
        print(f"🎵 Using BGM: {bgm_file}")
    else:
        bgm_file = work_dir / "fallback_drone.mp3"
        generate_fallback_drone(bgm_file, total_dur)

    final_mp4 = out_dir / f"{args.episode}_final_1080p.mp4"
    fade_out_st = max(0.0, total_dur - 2.5)

    # Mix voiceover + looped faded BGM + optional burned-in Hindi subtitles
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(merged_mp4),
        "-stream_loop",
        "-1",
        "-i",
        str(bgm_file),
    ]

    filter_parts = [
        f"[1:a]atrim=0:{total_dur:.3f},asetpts=PTS-STARTPTS,"
        f"volume={bgm_vol:.3f},afade=t=in:st=0:d=1.5,afade=t=out:st={fade_out_st:.2f}:d=2.5[bgm]",
        "[0:a][bgm]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,"
        "alimiter=limit=0.95[aout]",
    ]

    if args.no_subtitles:
        cmd.extend(["-filter_complex", ";".join(filter_parts), "-map", "0:v", "-map", "[aout]", "-c:v", "copy"])
    else:
        font_name = detect_hindi_font()
        # Escape path for FFmpeg subtitles filter
        srt_escaped = str(srt_path.resolve()).replace("\\", "/").replace(":", "\\:")
        style = (
            f"FontName={font_name},FontSize=19,PrimaryColour=&H00FFFFFF,"
            "OutlineColour=&H00000000,BackColour=&H66000000,"
            "BorderStyle=1,Outline=2,Shadow=1,Alignment=2,MarginV=38"
        )
        filter_parts.append(f"[0:v]subtitles='{srt_escaped}':force_style='{style}'[vout]")
        cmd.extend(
            [
                "-filter_complex",
                ";".join(filter_parts),
                "-map",
                "[vout]",
                "-map",
                "[aout]",
                "-c:v",
                "libx264",
                "-preset",
                "medium",
                "-crf",
                "19",
                "-pix_fmt",
                "yuv420p",
            ]
        )

    cmd.extend(["-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-shortest", str(final_mp4)])
    print("\n🚀 Rendering final 1080p YouTube MP4...")
    run(cmd)

    # Copy thumbnail & SEO helper into output folder
    for tname in ("thumbnail.jpg", "thumbnail.png"):
        thumb_src = ep_dir / "images" / tname
        if thumb_src.exists():
            shutil.copy2(thumb_src, out_dir / tname)
            break
    seo_src = ep_dir / "seo.md"
    if seo_src.exists():
        shutil.copy2(seo_src, out_dir / "seo.md")

    size_mb = final_mp4.stat().st_size / (1024 * 1024)
    print(f"\n✅ DONE! Final Video: {final_mp4} ({total_dur:.1f}s, {size_mb:.1f} MB)")


if __name__ == "__main__":
    main()
