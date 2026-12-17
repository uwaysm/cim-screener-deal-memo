"""Record the offline sample. From the repository root run python scripts/record_demo.py."""

from __future__ import annotations

import argparse
from array import array
from base64 import b64encode
from collections.abc import Iterator
from contextlib import contextmanager
from html import escape
from io import BytesIO
import json
from math import cos, sin, tau
from pathlib import Path
import shutil
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from typing import TYPE_CHECKING, TypedDict
from urllib.error import URLError
from urllib.request import urlopen
import wave

import pdfplumber
from openpyxl import load_workbook
from PIL import ImageFont

if TYPE_CHECKING:
    from playwright.sync_api import Locator, Page

if __package__:
    from .capture_screenshots import DealReview, SIZE
else:
    from capture_screenshots import DealReview, SIZE

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "exports/demo_work"
MEDIA = ROOT / "docs/media"
STAGING = ROOT.parent / "_staging"
FPS = 30


class Scene(TypedDict):
    id: str
    action: str
    caption: str
    narration: str
    start: float
    end: float
    narration_seconds: float


def ffmpeg(*args: str | Path | float, report: bool = False) -> str:
    return subprocess.run(
        ["ffmpeg", "-nostdin", "-y", "-hide_banner", "-loglevel",
         "info" if report else "error", *map(str, args)],
        cwd=WORK, check=True, text=True, stderr=subprocess.PIPE if report else None,
    ).stderr or ""


def duration(path: Path) -> float:
    return float(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "csv=p=0", path,
    ]))


def narrate(voice: str) -> list[Scene]:
    scenes: list[Scene] = json.loads((ROOT / "scripts/demo_narration.json").read_text())
    model = Path(voice)
    if not model.is_file():
        model = STAGING / "voices" / model.with_suffix(".onnx")
    piper = STAGING / "tts/bin/piper"
    # Piper writes one timestamped file per line. Load the model only once.
    with TemporaryDirectory(dir=WORK) as tmp:
        subprocess.run([
            piper if piper.exists() else "piper", "-m", model.resolve(),
            "-d", tmp, "--sentence-silence", "0.13",
        ], input="\n".join(s["narration"] for s in scenes), text=True, check=True)
        clips = sorted(Path(tmp).glob("*.wav"), key=lambda p: int(p.stem))
        seconds = sum(map(duration, clips))
        # Allow for different speaking rates while keeping the pauses natural.
        padding = .8 * len(scenes)
        tempo = 1 if 62 <= seconds + padding <= 88 else seconds / (76 - padding)
        with wave.open(str(WORK / "voice.wav"), "wb") as track:
            track.setparams((1, 2, 48000, 0, "NONE", ""))
            frame = 0
            for scene, clip in zip(scenes, clips, strict=True):
                if len(scene["caption"]) > 65:
                    raise ValueError(f"Caption too long in {scene['id']}")
                path = WORK / f"{scene['id']}.wav"
                ffmpeg("-i", clip, "-af", f"atempo={tempo}" if tempo != 1 else "anull",
                       "-ar", 48000, "-ac", 1, path)
                with wave.open(str(path)) as wav:
                    n = wav.getnframes()
                    frames = round((n / 48000 + .8) * FPS)
                    scene.update(start=frame / FPS, end=(frame + frames) / FPS,
                                 narration_seconds=n / 48000)
                    frame += frames
                    lead = 14400  # 300 ms
                    track.writeframes(bytes(lead * 2))
                    track.writeframes(wav.readframes(n))
                    track.writeframes(bytes((frames * (48000 // FPS) - lead - n) * 2))
    (WORK / "timeline.json").write_text(json.dumps(scenes, indent=2) + "\n")
    return scenes


def music() -> None:
    """One seamless loop. Overlap the last two seconds of each chord with the next."""
    rate = 24000
    chords = [(48, 55, 59, 64), (45, 52, 55, 60), (41, 48, 57, 64), (43, 50, 55, 59)]
    samples = array("h", [0]) * (20 * rate)
    for index, chord in enumerate(chords):
        notes = [tau * 440 * 2 ** ((key - 69) / 12) for key in chord]
        for i in range(7 * rate):
            t = i / rate
            ramp = min(t, 2, 7 - t) / 2
            envelope = (1 - cos(tau / 2 * ramp)) / 2
            sound = sum(sin(f * t) + .09 * sin(2 * f * t) for f in notes)
            samples[(index * 5 * rate + i) % len(samples)] += round(850 * envelope * sound)
    with wave.open(str(WORK / "pad.wav"), "wb") as pad:
        pad.setparams((1, 2, rate, 0, "NONE", ""))
        pad.writeframes(samples.tobytes())


LOUDNESS = "loudnorm=I=-16:TP=-2.5:LRA=9"


def measure(path: str) -> dict[str, str]:
    log = ffmpeg("-i", path, "-vn", "-af", LOUDNESS + ":print_format=json",
                 "-f", "null", "-", report=True)
    return json.loads(log[log.rindex("{"):log.rindex("}") + 1])


def mix_audio(total: float) -> dict[str, str]:
    music()
    graph = (
        "[0:a]highpass=f=75,pan=stereo|c0=c0|c1=c0,asplit[voice][key];"
        f"[1:a]atrim=duration={total},lowpass=f=600,volume=0.38,pan=stereo|c0=c0|c1=c0,"
        f"adelay=0|17,afade=in:d=2,afade=out:st={total-3}:d=3[pad];"
        "[pad][key]sidechaincompress=threshold=0.045:ratio=3:attack=40:release=650[bed];"
        "[voice][bed]amix=inputs=2:duration=first:normalize=0"
    )
    ffmpeg("-i", "voice.wav", "-stream_loop", -1, "-i", "pad.wav",
           "-filter_complex", graph, "-ar", 48000, "-c:a", "pcm_f32le", "mix.wav")
    levels = measure("mix.wav")
    params = ":".join(f"measured_{key}={levels['input_' + key.lower()]}"
                      for key in ("I", "TP", "LRA", "thresh"))
    ffmpeg("-i", "mix.wav", "-af",
           f"{LOUDNESS}:{params}:offset={levels['target_offset']}:linear=true",
           "-ar", 48000, "-ac", 2, "-c:a", "aac", "-b:a", "160k", "audio.m4a")
    return measure("audio.m4a")


@contextmanager
def serve() -> Iterator[str]:
    try:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
    except PermissionError:
        raise SystemExit(
            "Recording needs a local TCP port. This environment blocks loopback sockets."
        ) from None
    url = f"http://127.0.0.1:{port}"
    with (WORK / "streamlit.log").open("w") as log:
        process = subprocess.Popen([
            sys.executable, "-m", "streamlit", "run", "app/streamlit_app.py",
            "--server.port", str(port), "--server.address", "127.0.0.1",
            "--server.headless", "true", "--server.fileWatcherType", "none",
        ], cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
        try:
            for _ in range(120):
                if process.poll() is not None:
                    break
                try:
                    with urlopen(url + "/_stcore/health", timeout=1) as response:
                        if response.status == 200:
                            break
                except (URLError, TimeoutError):
                    pass
                time.sleep(.25)
            else:
                raise RuntimeError(f"Streamlit startup timed out. See {log.name}")
            if process.poll() is not None:
                raise RuntimeError(f"Streamlit failed to start. See {log.name}")
            yield url
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def downloads_card(memo: Path, workbook: Path) -> str:
    """Display the actual memo and a readable extract of the downloaded workbook."""
    buffer = BytesIO()
    with pdfplumber.open(memo) as document:
        (page,) = document.pages
        page.to_image(resolution=120).original.save(buffer, format="PNG")
    encoded = b64encode(buffer.getvalue()).decode("ascii")
    book = load_workbook(workbook, read_only=True, data_only=True)
    try:
        rows = book["Financial summary"].values
        headers = next(rows)
        table = [f'<img src="data:image/png;base64,{encoded}" alt="One-page memo">',
                 "<div><small>EXCEL WORKBOOK</small><strong>Financial summary</strong>",
                 "<table><tr><th>Year</th><th>Revenue</th><th>Net profit</th></tr>"]
        for values in rows:
            row = dict(zip(headers, values, strict=True))
            table.append(f"<tr><td>{escape(str(row['Period']))}</td>"
                         f"<td>A${row['Revenue']:,.0f}</td>"
                         f"<td>A${row['Net profit']:,.0f}</td></tr>")
        table.append("</table><small>Extracted metrics · Criteria checks · Red flags</small></div>")
        return "".join(table)
    finally:
        book.close()


def scroll(container: Locator, top: float, ms: int = 1000) -> None:
    container.evaluate("""(el, [top, ms]) => new Promise(resolve => {
        const from = el.scrollTop, start = performance.now();
        const to = Math.min(top, el.scrollHeight - el.clientHeight);
        function tick(now) {
            const t = Math.min(1, Math.max(0, (now-start)/ms));
            el.scrollTop = from + (to-from) * (1-Math.cos(Math.PI*t))/2;
            if (t < 1) requestAnimationFrame(tick);
            else resolve();
        }
        requestAnimationFrame(tick);
    })""", [top, ms])


class Walkthrough(DealReview):
    """Drive the same controls as the stills with eased pointer movements."""

    def __init__(self, page: Page) -> None:
        super().__init__(page)
        self.pointer = (330.0, 185.0)
        page.evaluate("""() => {
            const pointer = document.querySelector('#demo-pointer');
            document.addEventListener('mousemove', e => {
                pointer.style.transform = 'translate('+e.clientX+'px,'+e.clientY+'px)';
            }, true);
            document.addEventListener('mousedown', e => {
                const dot = document.createElement('div');
                dot.style.cssText = 'position:fixed;width:32px;height:32px;background:#00786e55;'
                    + 'border:2px solid #00786e;border-radius:50%;pointer-events:none;z-index:2147483644';
                dot.style.left = e.clientX-16+'px';
                dot.style.top = e.clientY-16+'px';
                document.body.append(dot);
                dot.animate([{transform:'scale(.5)'},{transform:'scale(1.5)',opacity:0}],
                            430).finished.then(() => dot.remove());
            }, true);
        }""")
        page.mouse.move(*self.pointer)
        page.wait_for_timeout(500)

    def move(self, x: float, y: float, ms: int = 650) -> None:
        x0, y0 = self.pointer
        start = time.monotonic()
        while True:
            t = min(1, (time.monotonic() - start) * 1000 / ms)
            k = (1 - cos(t * tau / 2)) / 2
            self.page.mouse.move(x0 + (x-x0)*k, y0 + (y-y0)*k)
            if t == 1:
                break
            self.page.wait_for_timeout(24)
        self.pointer = (x, y)

    def point(self, target: Locator, ms: int = 600, fraction: float = .5,
              dy: float = 0) -> None:
        target.wait_for()
        box = target.bounding_box()
        self.move(box["x"] + box["width"] * fraction, box["y"] + box["height"]/2 + dy, ms)

    def click(self, target: Locator) -> None:
        self.point(target)
        self.page.wait_for_timeout(160)
        target.click(delay=100)

    def align(self, target: Locator, y: int = 85) -> None:
        delta = target.bounding_box()["y"] - y
        scroll(self.main, self.main.evaluate("el => el.scrollTop") + delta)

    def card(self, name: str, html: str = "") -> None:
        self.page.evaluate("""([name, html]) => {
            const card = document.querySelector('#demo-card');
            card.querySelector('section').innerHTML = html;
            card.className = name;
            card.style.opacity = '1';
        }""", [name, html])

    def title(self) -> None:
        self.page.locator("#demo-sync").evaluate("el => el.remove()")

    def choose_sample(self) -> None:
        self.page.locator("#demo-card").evaluate("el => el.style.opacity = '0'")
        self.page.wait_for_timeout(600)
        super().choose_sample()
        self.point(self.main.get_by_test_id("stMetric").first, 900, .9, 24)

    def show_evidence(self) -> None:
        self.open_tab("Source evidence")
        grid = self.evidence.get_by_test_id("stDataFrame")
        self.align(grid, 315)
        # The ninth sample fact is customer concentration, below a header row.
        row = grid.bounding_box()["y"] + 35 * 9.5
        left = grid.bounding_box()["x"]
        self.move(left + 190, row, 950)
        self.page.wait_for_timeout(1150)
        self.move(left + 880, row, 1550)

    def show_score(self) -> None:
        self.open_tab("Screening")
        grid = self.score.get_by_test_id("stDataFrame")
        box = grid.bounding_box()
        self.move(box["x"] + box["width"] * .72, box["y"] + 35 * 5.5, 950)
        self.page.wait_for_timeout(2100)
        self.point(self.score.get_by_text("2 of 6 criteria met"), 800, .2, 17)

    def show_risks(self) -> None:
        self.align(self.score.get_by_role("heading", name="Red flags"), 108)
        self.click(self.flag("Declining revenue"))
        self.score.get_by_text("A$11,000,000 to A$9,900,000").wait_for()
        self.page.wait_for_timeout(1750)
        self.click(self.flag("Owner dependence"))
        # The closed key-person flag quotes the same passage.
        owner = self.score.get_by_test_id("stExpander").filter(has_text="Owner dependence")
        owner.get_by_text("sole licence holder", exact=False).wait_for()
        self.move(1170, 705, 800)

    def show_memo(self) -> None:
        self.align(self.main.get_by_test_id("stTab").first, 155)
        self.open_tab("Draft memo")
        self.align(self.draft.get_by_role("heading", level=1))
        self.point(self.draft.locator("table"), 850, .95)
        self.page.wait_for_timeout(1050)
        self.align(self.draft.get_by_role("heading", name="Recommendation"), 665)
        self.move(610, 790)

    def add_question(self) -> None:
        self.align(self.notes, 290)
        self.click(self.notes)
        question = "When does the largest customer's contract come up for renewal?"
        self.notes.press_sequentially(question, delay=52)
        self.notes.press("Tab")
        self.draft.locator("p").filter(has_text="contract come up for renewal?").wait_for()
        self.settle()

    def download_files(self) -> None:
        for label, filename in (("Download PDF", "memo.pdf"), ("Download Excel", "screen.xlsx")):
            button = self.draft.get_by_role("button", name=label, exact=True)
            with self.page.expect_download() as download:
                self.click(button)
            download.value.save_as(WORK / filename)
            self.settle()
        self.card("files", downloads_card(WORK / "memo.pdf", WORK / "screen.xlsx"))
        self.page.wait_for_timeout(4000)

    def credits(self) -> None:
        self.card("credits")


def record(url: str, scenes: list[Scene]) -> tuple[int, list[float]]:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as api:
        browser = api.chromium.launch()
        context = browser.new_context(
            viewport=SIZE, color_scheme="light", device_scale_factor=1, accept_downloads=True,
            record_video_dir=WORK, record_video_size=SIZE, record_video_fps=FPS,
        )
        # Cover the dashboard as soon as the parser creates the body, before
        # Streamlit paints. Keep the card in place throughout the cold start.
        overlay = (ROOT / "scripts/demo_overlay.html").read_text()
        context.add_init_script(script="""
            if (window === window.top) {
                const observer = new MutationObserver(() => {
                    if (!document.body) return;
                    observer.disconnect();
                    document.body.insertAdjacentHTML('beforeend', %s);
                });
                observer.observe(document, {childList: true, subtree: true});
            }
        """ % json.dumps(overlay))
        page = context.new_page()
        video = page.video
        try:
            page.goto(url, wait_until="domcontentloaded")
            tour = Walkthrough(page)
            # Record actual boundaries too. A long rerun can borrow time within
            # its own shot without pushing all subsequent actions out of sync.
            start = time.monotonic()
            boundaries = [0.]
            for scene in scenes:
                print(f"Recording {scene['id']}", flush=True)
                getattr(tour, scene["action"])()
                budget = scene["end"] - scene["start"]
                remaining = start + boundaries[-1] + budget - time.monotonic()
                page.wait_for_timeout(max(250, remaining * 1000))
                boundaries.append(time.monotonic() - start)
            # Keep a still tail past Playwright's minimum final frame hold.
            page.wait_for_timeout(1250)
        finally:
            context.close()
            browser.close()
        path = video.path()
    path = path.replace(WORK / "capture.webm")
    return first_title_frame(path), boundaries


def first_title_frame(path: Path) -> int:
    """Find the first clean frame after the grey corner marker disappears."""
    # Decode the actual recording at its native frame rate. Browser startup,
    # static-frame holds and encoder shutdown don't share the action clock.
    pixels = subprocess.check_output([
        "ffmpeg", "-v", "error", "-i", str(path), "-vf",
        "crop=32:32:8:8,scale=1:1,format=gray", "-fps_mode", "passthrough",
        "-f", "rawvideo", "-",
    ])
    return marker_end(pixels)


def marker_end(pixels: bytes) -> int:
    """Ignore stray grey frames during browser startup."""
    marked = 0
    for frame, level in enumerate(pixels):
        if marked >= 3 and level > 200:
            return frame
        marked = marked + 1 if 70 <= level <= 90 else 0
    raise RuntimeError("Opening card timing marker missing from capture")


def ass_time(seconds: float) -> str:
    minutes, ticks = divmod(round(seconds * 100), 6000)
    return f"0:{minutes:02}:{ticks//100:02}.{ticks%100:02}"


def captions(scenes: list[Scene]) -> None:
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1600
PlayResY: 1000
ScaledBorderAndShadow: yes
[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Default,DejaVu Sans,42,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,5,0,0,0,1
[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""
    # libass scales DejaVu Sans to its line height (42 units ≈ 36 px em).
    font = ImageFont.truetype("DejaVuSans.ttf", 36)
    with (WORK / "captions.ass").open("w", encoding="utf-8") as file:
        file.write(header)
        for scene in scenes:
            text = scene["caption"]
            if not text:
                continue
            start, end = ass_time(scene["start"] + .12), ass_time(scene["end"] - .1)
            event = f"{start},{end},Default,,0,0,0,,"
            # Two layers keep the capsule translucent and the lettering opaque.
            w = round(font.getlength(text)) + 84
            if w > SIZE["width"] - 40:
                raise ValueError(f"Caption exceeds frame width in {scene['id']}")
            shape = (f"m 34 0 l {w-34} 0 b {w+11} 0 {w+11} 68 {w-34} 68 "
                     "l 34 68 b -11 68 -11 0 34 0")
            file.write(rf"Dialogue: 0,{event}{{\an7\pos({800-w//2},891)\fad(160,160)"
                       rf"\1c&H462D10&\1a&H18&\p1}}{shape}" + "\n")
            file.write(rf"Dialogue: 1,{event}{{\pos(800,925)\fad(160,160)}}{text}" + "\n")


def render(scenes: list[Scene], first_frame: int, boundaries: list[float]) -> Path:
    captions(scenes)
    # Compress only overruns, linearly within each affected scene.
    pts = "PTS-STARTPTS"
    for scene, a, b in zip(scenes, boundaries[:-1], boundaries[1:], strict=True):
        extra = b - a - (scene["end"] - scene["start"])
        if abs(extra) > .001:
            pts += f"-({extra:.6f}/TB)*clip((T-STARTT-{a:.6f})/{b-a:.6f},0,1)"
    total = scenes[-1]["end"]
    filters = (f"trim=start_frame={first_frame},setpts='{pts}',fps={FPS},tpad=stop_mode=clone:stop_duration=1,"
               f"ass=captions.ass,fade=out:st={total-.45}:d=0.45")
    path = WORK / "demo.mp4"
    for crf in (23, 26, 29, 32):
        ffmpeg("-i", "capture.webm", "-i", "audio.m4a",
               "-vf", filters, "-t", total, "-c:v", "libx264", "-crf", crf,
               "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", path)
        if path.stat().st_size < 10_000_000:
            return path
    raise RuntimeError("MP4 exceeds 10 MB")


def preview(movie: Path, scenes: list[Scene]) -> Path:
    """Cut a silent twelve-second loop, avoiding caption transitions."""
    timeline = {s["id"]: s for s in scenes}
    inputs = []
    for key, seconds in (("intro", 1.5), ("evidence", 3.5), ("risks", 3.5), ("export", 3.5)):
        scene = timeline[key]
        start = 0 if key == "intro" else scene["end"] - seconds - .35
        inputs.extend(["-ss", start, "-t", seconds, "-i", movie])
    path = WORK / "demo-preview.gif"
    for width, colours in [(800, 256), (800, 128), (760, 96)]:
        graph = (
            "[0:v][1:v][2:v][3:v]concat=n=4:v=1:a=0,fps=10,"
            f"scale={width}:-1:flags=lanczos,split[p][v];"
            f"[p]palettegen=max_colors={colours}:stats_mode=diff[map];"
            "[v][map]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle"
        )
        ffmpeg(*inputs, "-filter_complex", graph, "-an", "-loop", 0, path)
        if path.stat().st_size < 8_000_000:
            return path
    raise RuntimeError("Preview exceeds 8 MB")


def check_stills(movie: Path, scenes: list[Scene]) -> None:
    """Check the first frame, key decisions, downloaded files and credits."""
    folder = WORK / "stills"
    folder.mkdir(exist_ok=True)
    times = {s["id"]: s for s in scenes}
    for i, key in enumerate(("intro", "evidence", "score", "risks", "export", "outro"), 1):
        at = 0 if key == "intro" else times[key]["end"] - 1.5
        ffmpeg("-ss", at, "-i", movie, "-frames:v", 1, folder / f"{i:02}-{key}.png")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--voice", default="en_GB-alba-medium",
                        help="Piper model name in ../_staging/voices or a local .onnx path")
    args = parser.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    scenes = narrate(args.voice)
    total = scenes[-1]["end"]
    if not 60 <= total <= 90:
        raise RuntimeError(f"Narration outside the 60–90 second window ({total:.1f}s)")
    for scene in scenes:
        print(f"{scene['start']:5.2f} – {scene['end']:5.2f}s  {scene['id']}  "
              f"{scene['narration']}", flush=True)
    print(f"Total duration {total:.2f}s", flush=True)
    levels = mix_audio(total)
    print(f"AAC mix {levels['input_i']} LUFS, {levels['input_tp']} dBTP", flush=True)
    if abs(float(levels["input_i"]) + 16) > 1 or float(levels["input_tp"]) > -1.5:
        raise RuntimeError("Encoded audio outside the target loudness range")
    with serve() as url:
        first_frame, boundaries = record(url, scenes)
    movie = render(scenes, first_frame, boundaries)
    check_stills(movie, scenes)
    gif = preview(movie, scenes)
    MEDIA.mkdir(parents=True, exist_ok=True)
    for path in (movie, gif):
        shutil.copyfile(path, MEDIA / path.name)
        print(f"docs/media/{path.name}  {duration(path):.2f}s  {path.stat().st_size / 1e6:.2f} MB")


if __name__ == "__main__":
    main()
