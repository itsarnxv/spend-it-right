"""Direct the local Spend It Right demo. No credentials on the command line."""

import argparse
import asyncio
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import wave
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

import edge_tts
from dotenv import dotenv_values
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "demo_output"
SITE = "http://127.0.0.1:5173"
VOICE = "en-US-AndrewMultilingualNeural"
LOGINS = dict(
    BRAND="brand.demo", AGENCY="agency.demo", INFLUENCER="creator.demo", ADMIN="admin.master"
)
REQUIRED = {
    "PUBLIC": "landing",
    "BRAND": "overview intelligence trends ads graph discovery "
    "studio planner gate copilot report counterfactual",
    "AGENCY": "review shipment",
    "INFLUENCER": "passport consent market reviews",
    "ADMIN": "product operations closing",
}


class TourError(Exception):
    """Messages are static and safe to print."""


@contextmanager
def stage(name):
    try:
        yield
    except Exception as exc:
        if not hasattr(exc, "tour_stage"):
            exc.tour_stage = name
        raise


def failure(exc, password=None):
    name = getattr(exc, "tour_stage", "setup")
    if isinstance(exc, subprocess.CalledProcessError):
        lines = (exc.stderr or b"").decode(errors="replace").strip().splitlines()
        reason = f"exit {exc.returncode}: " + (lines[0] if lines else "no diagnostic")
    else:
        # Playwright call logs may include filled values, URLs and page contents.
        reason = str(exc).partition("\n")[0]
    if password:
        for value in {password, repr(password)[1:-1], json.dumps(password)[1:-1]}:
            reason = reason.replace(value, "[REDACTED]")
    reason = re.sub(
        r"(?i)(?:password[\s:=]+|authorization|cookie|bearer|token|api[_-]?key|gsk_|https?://).*",
        "[REDACTED]",
        reason,
    )
    if name.startswith("scene_") and not isinstance(exc, TourError):
        reason = "Browser interaction failed. Check the last reported control."
    return f"Tour failed stage={name} ({type(exc).__name__}): {reason[:300]}"


def check(ok, message):
    if not ok:
        raise TourError(message)


def storyboard():
    scenes = json.loads(
        Path(__file__).with_name("demo_storyboard.json").read_text(encoding="utf-8-sig")
    )
    screens = json.loads(
        (ROOT / "frontend/src/app/navigation/screens.json").read_text(encoding="utf8")
    )
    matrix = (ROOT / "docs/RBAC_MATRIX.md").read_text(encoding="utf8")
    expected = [(r, key) for r, ids in REQUIRED.items() for key in ids.split()]
    check(
        [(s["role"], s["id"]) for s in scenes] == expected, "Incomplete or reordered walkthrough."
    )
    for role, account in LOGINS.items():
        chapter = next(s for s in scenes if s["role"] == role)
        check(chapter.get("login") == account, f"Missing or incorrect demo login for {role}")
    for s in scenes:
        path = s["route"].split("?")[0]
        check(
            path in matrix
            and any(
                p["path"] == path
                and (s["role"] in p["roles"] or (path == "/" and s["role"] == "PUBLIC"))
                for p in screens
            ),
            f"Invalid route for {s['id']}",
        )
        check(s["lines"] and all(t.strip() for t in s["lines"]), "Missing narration.")
    return scenes


def tool(name):
    binary = shutil.which(name)
    if not binary:
        packages = Path(os.getenv("LOCALAPPDATA", "")) / "Microsoft/WinGet/Packages"
        binary = next(packages.glob(f"Gyan.FFmpeg*/**/bin/{name}.exe"), None)
    check(binary, f"Install {name} and add it to PATH.")
    return str(binary)


def run(*args):
    return subprocess.run(args, check=True, capture_output=True).stdout


def duration(path):
    return float(
        run(
            tool("ffprobe"),
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "csv=p=0",
            path,
        )
    )


async def narrate(scenes):
    cache = OUT / "audio"
    cache.mkdir(parents=True, exist_ok=True)
    slots = asyncio.Semaphore(3)

    async def prepare(s):
        async with slots:
            await narrate_scene(s, cache)

    await asyncio.gather(*(prepare(scene) for scene in scenes))


def clip_path(s, cache):
    text = " ".join(s["lines"])
    key = hashlib.sha256((VOICE + "+4%" + text).encode()).hexdigest()[:12]
    return cache / f"{s['id']}-{key}.mp3"


def load_clip(s, path):
    cues = path.with_suffix(".json")
    check(path.is_file() and cues.is_file(), f"Missing cached audio or word timings for {s['id']}")
    s["audio"] = path
    s["words"] = json.loads(cues.read_text(encoding="utf8"))
    s["seconds"] = duration(path)
    check(s["words"] and s["seconds"] > 0, f"Invalid cached narration for {s['id']}")


async def narrate_scene(s, cache):
    text = " ".join(s["lines"])
    path = clip_path(s, cache)
    cues = path.with_suffix(".json")
    if not (path.exists() and cues.exists()):
        for attempt in range(8):
            try:
                words = []
                voice = edge_tts.Communicate(
                    text,
                    VOICE,
                    rate="+4%",
                    boundary="WordBoundary",
                    receive_timeout=12,
                    max_retries=1,
                )
                temp = path.with_suffix(".part")
                with temp.open("wb") as audio:
                    async for packet in voice.stream():
                        if packet["type"] == "audio":
                            audio.write(packet["data"])
                        elif packet["type"] == "WordBoundary":
                            words.append(packet["offset"] / 1e7)
                check(words and duration(temp) > 0, "Empty voiceover")
                temp.replace(path)
                cues.write_text(json.dumps(words), encoding="utf8")
                break
            except Exception:
                if attempt == 7:
                    raise TourError(
                        f"Narration failed for {s['id']}. Check Edge TTS connectivity."
                    ) from None
                await asyncio.sleep(min(8, 2**attempt))
    load_clip(s, path)
    print(f"Audio {s['id']} {s['seconds']:.2f}s", flush=True)


def stamp(t):
    minutes, ms = divmod(round(t * 1000), 60000)
    return f"{minutes // 60:02}:{minutes % 60:02}:{ms // 1000:02},{ms % 1000:03}"


def save_capture(folder, scenes):
    # Preserve real scene offsets even if finalization or encoding fails.
    rows = [
        dict(scene=s["id"], clip=s["audio"].name, start=s["start"], end=s["end"]) for s in scenes
    ]
    (folder / "capture.json").write_text(json.dumps(rows, indent=2), encoding="utf8")


def recover(scenes, selected=None):
    raw = OUT / "raw"
    if selected is None:
        candidates = list(raw.glob("*.webm"))
        for manifest in raw.glob("*/capture.json"):
            candidates.extend(manifest.parent.glob("*.webm"))
        check(candidates, "No completed WebM found in demo_output/raw")
        selected = max(candidates, key=lambda path: path.stat().st_mtime_ns)
    check(selected.is_file() and selected.suffix.lower() == ".webm", "Expected a raw WebM file")
    manifest = selected.with_name("capture.json")
    rows = json.loads(manifest.read_text(encoding="utf8")) if manifest.exists() else None
    if rows is not None:
        check([r["scene"] for r in rows] == [s["id"] for s in scenes], "Capture scenes differ")
    else:
        check(selected.parent.resolve() == raw.resolve(), "Missing completed capture manifest")
        print("Legacy WebM: reconstructing scene starts from measured narration lengths.")
    clock = 0.0
    for i, s in enumerate(scenes):
        load_clip(s, clip_path(s, OUT / "audio"))
        if rows is None:
            s["start"], s["end"] = clock, clock + s["seconds"]
        else:
            row = rows[i]
            check(row["clip"] == s["audio"].name, "Storyboard differs from recorded narration")
            s["start"], s["end"] = row["start"], row["end"]
            check(
                s["start"] >= clock and s["end"] - s["start"] >= s["seconds"] - 0.05,
                "Invalid capture timings",
            )
        clock = s["end"]
    if rows is None:
        check(
            abs(duration(selected) - clock) < 1,
            "WebM and narration differ by at least 1s. Cannot safely infer missing scene timings.",
        )
    return selected


def verify_mp4(path, seconds):
    info = json.loads(
        run(
            tool("ffprobe"),
            "-v",
            "error",
            "-show_entries",
            "format=duration:stream=codec_name,width,height",
            "-of",
            "json",
            path,
        )
    )
    streams = info["streams"]
    check(
        [s["codec_name"] for s in streams] == ["h264", "aac", "mov_text"],
        "Missing expected video, audio or subtitle stream",
    )
    check((streams[0]["width"], streams[0]["height"]) == (1920, 1080), "Expected 1080p video")
    check(abs(float(info["format"]["duration"]) - seconds) < 0.2, "Unexpected MP4 duration")


def render(scenes, video=None):
    ff = tool("ffmpeg")
    subs = OUT / "spend_it_right_subtitles.srt"
    audio = OUT / "spend_it_right_voiceover.mp3"
    wav = OUT / "mix.wav"
    timeline = []
    with wave.open(str(wav), "wb") as mix, subs.open("w", encoding="utf8") as captions:
        mix.setparams((1, 2, 48000, 0, "NONE", "NONE"))
        n = 0
        for s in scenes:
            start = s["start"]
            timeline.append({"scene": s["id"], "start": start, "duration": s["seconds"]})
            mix.writeframes(bytes(2 * max(0, round(start * 48000) - mix.tell())))
            mix.writeframes(
                run(
                    ff,
                    "-v",
                    "error",
                    "-i",
                    s["audio"],
                    "-ac",
                    "1",
                    "-ar",
                    "48000",
                    "-f",
                    "s16le",
                    "pipe:1",
                )
            )
            tokens = " ".join(s["lines"]).split()
            words = s["words"]

            def offset(i, tokens=tokens, words=words, s=s):
                if i == len(tokens):
                    return s["seconds"]
                return words[round(i * (len(words) - 1) / (len(tokens) - 1))]

            for i in range(0, len(tokens), 9):
                j = min(i + 9, len(tokens))
                n += 1
                captions.write(
                    f"{n}\n{stamp(start + offset(i))} --> {stamp(start + offset(j))}\n"
                    f"{' '.join(tokens[i:j])}\n\n"
                )
        end = scenes[-1]["end"]
        mix.writeframes(bytes(2 * max(0, round(end * 48000) - mix.tell())))
    (OUT / "timing.json").write_text(json.dumps(timeline, indent=2), encoding="utf8")
    run(ff, "-v", "error", "-y", "-i", wav, "-b:a", "192k", audio)
    if video:
        with stage("ffmpeg_mux"):
            mux(ff, video, wav, subs, end)


def mux(ff, video, wav, subs, end):
    offset = duration(video) - end
    check(-0.5 <= offset < 5, "Raw recording length does not match the tour")
    out = OUT / "spend_it_right_full_demo.mp4"
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        candidate = Path(tmp) / out.name
        run(
            ff,
            "-v",
            "error",
            "-xerror",
            "-y",
            "-ss",
            str(max(0, offset)),
            "-i",
            video,
            "-i",
            wav,
            "-i",
            subs,
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-map",
            "2:s:0",
            "-vf",
            "fps=30,tpad=stop_mode=clone:stop_duration=2",
            "-t",
            str(end),
            "-c:v",
            "libx264",
            "-crf",
            "18",
            "-preset",
            "veryfast",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-c:s",
            "mov_text",
            "-movflags",
            "+faststart",
            candidate,
        )
        with stage("mp4_verify"):
            verify_mp4(candidate, end)
        with stage("mp4_publish"):
            candidate.replace(out)
    print(f"PASS {out} ({end:.2f}s, 1080p H.264, AAC, subtitles)", flush=True)


OVERLAY = """
document.addEventListener("DOMContentLoaded", () => {
 const style=document.createElement("style");
 style.textContent='.dot-cursor{display:none!important}';
 document.head.append(style);
 const tag=document.createElement("div");
 tag.id="tour-tag";
 tag.style.cssText=`pointer-events:none;position:fixed;bottom:18px;left:24px;z-index:99998;
 background:#ffe14d;border:2px solid black;box-shadow:4px 4px black;
 color:black;padding:9px 15px;font:bold 15px monospace;letter-spacing:1px`;
 tag.hidden=true;
 document.body.append(tag);

 // Animate CSS transforms on the live surface, leaving the chapter tag and layout alone.
 // Browser top-layer dialogs and fixed Copilot windows need their own transform.
 window.tourZoomIn=async target=>{
   if(matchMedia("(prefers-reduced-motion: reduce)").matches) return false;
   const surface=target.closest("dialog[open], .cp-window, .workspace") || target;
   const scale=1.35;
   const r=target.getBoundingClientRect(), box=surface.getBoundingClientRect();
   const cx=r.left+r.width/2, cy=r.top+r.height/2;
   const transformOrigin=(cx-box.left)+"px "+(cy-box.top)+"px";
   // Keep the focal point stationary unless the enlarged control would be cropped.
   function shift(center, size, limit) {
     const edge=Math.min(limit/2, size*scale/2+16);
     return Math.max(edge, Math.min(center, limit-edge))-center;
   }
   const dx=shift(cx,r.width,innerWidth), dy=shift(cy,r.height,innerHeight);
   const motion=surface.animate([
     {transformOrigin, transform:"translate(0px,0px) scale(1)"},
     {transformOrigin, transform:"translate("+dx+"px,"+dy+"px) scale("+scale+")"}
   ],{duration:420, easing:"cubic-bezier(.4,0,.2,1)", fill:"both"});
   await motion.finished;
   const until=performance.now()+2500;
   window.tourZoomOut=async ()=>{
     try {
       await new Promise(resolve=>setTimeout(resolve,Math.max(0,until-performance.now())));
       motion.reverse();
       await motion.finished;
     } finally {
       motion.cancel();
       delete window.tourZoomOut;
     }
   };
   return true;
 };
 if (!HEADLESS) return;
 const dot=document.createElement("div");
 dot.style.cssText=`pointer-events:none;position:fixed;z-index:99999;
 background:#ffe14d;width:16px;height:16px;border:2px solid black;border-radius:50%;
 transform:translate(-50%,-50%);left:-20px`;
 document.body.append(dot);
 document.addEventListener("mousemove", e=>{
   const host=document.querySelector("dialog[open]") || document.body;
   if(dot.parentElement!==host)host.append(dot);
   dot.style.left=e.clientX+"px"; dot.style.top=e.clientY+"px";
 }, true);
 document.addEventListener("mousedown", ()=>{
   const ring=dot.cloneNode();dot.parentElement.append(ring);
   ring.style.background="transparent";ring.style.borderColor="#ae8aff";
   ring.animate([{scale:1,opacity:1},{scale:3,opacity:0}],400).finished.then(()=>ring.remove());
 }, true);
});
"""


class Director:
    def __init__(self, page, options):
        self.p = page
        self.dry = options.dry_run
        self.tags = not options.no_tags
        self.zoom_enabled = not options.no_zoom
        self.role = "PUBLIC"
        self.links = {}
        self.step = "startup"
        self.p.set_default_timeout(10000)
        self.p.on("response", self.observe)
        self.errors = []

    def observe(self, response):
        path = urlsplit(response.url).path
        if response.status >= 400 and path.startswith("/api/v1/"):
            self.errors.append(response.status)

    def idle(self):
        self.p.wait_for_load_state("networkidle", timeout=20000)
        self.p.evaluate(
            "() => document.fonts.ready.then(()=>new Promise(r=>"
            "requestAnimationFrame(()=>requestAnimationFrame(()=>r(true)))))"
        )

    def button(self, name):
        return self.p.get_by_role("button", name=re.compile(name, re.I)).first

    def visible(self, target, what):
        self.step = what
        target.first.wait_for(state="visible")
        return target.first

    def heading(self, text):
        return self.visible(self.p.get_by_role("heading", name=re.compile(text, re.I)), text)

    def move(self, el):
        el.scroll_into_view_if_needed()
        box = el.bounding_box()
        if box:
            self.p.mouse.move(
                box["x"] + box["width"] / 2,
                box["y"] + box["height"] / 2,
                steps=1 if self.dry else 19,
            )

    @contextmanager
    def zoom(self, target):
        """Run the interaction on the enlarged control, then restore before the next action."""
        active = False
        if self.zoom_enabled:
            target.scroll_into_view_if_needed()
            active = target.evaluate("el => window.tourZoomIn(el)")
        try:
            yield
        finally:
            if active:
                self.p.evaluate("() => window.tourZoomOut()")

    def click(self, target, what):
        el = self.visible(target, what)
        self.move(el)
        el.click()

    def press(self, name):
        self.click(self.button(name), name)

    def at(self, fraction):
        if not self.dry:
            remaining = self.start + self.length * fraction - time.perf_counter()
            if remaining > 0:
                self.p.wait_for_timeout(remaining * 1000)

    def scroll(self, fraction=0.95, position=1):
        ms = (
            0
            if self.dry
            else max(0, 1000 * (self.start + self.length * fraction - time.perf_counter()))
        )
        self.p.evaluate(
            """([pos,ms])=>new Promise(resolve=>{
          const start=performance.now(), y=scrollY;
          const dest=Math.max(0,document.documentElement.scrollHeight-innerHeight)*pos;
          function step(t){
            const f=ms?Math.min(1,Math.max(0,(t-start)/ms)):1;
            window.scrollTo({top:y+(dest-y)*(1-Math.cos(Math.PI*f))/2,behavior:'instant'});
            if(f<1)requestAnimationFrame(step);else resolve(true)
          }
          requestAnimationFrame(step)
        })""",
            [position, ms],
        )

    def logout(self):
        if self.role == "PUBLIC":
            return
        self.p.keyboard.press("Escape")
        if not self.p.locator("button.signout:visible").count():
            self.p.goto(SITE + "/dashboard")
        with self.p.expect_response("**/api/v1/auth/logout") as result:
            self.click(self.p.locator("button.signout:visible"), "sign out")
        check(result.value.ok, "Logout failed")
        self.p.wait_for_url(SITE + "/login")
        print(f"PASS {self.role} logout", flush=True)
        self.role = "PUBLIC"

    def login(self, role, password):
        self.logout()
        p = self.p
        if p.url != SITE + "/login":
            p.goto(SITE + "/login")
        email = LOGINS[role] + "@spenditright.example"
        self.step = "masked login form"
        p.locator("input[type=email]").fill(email)
        check(p.url == SITE + "/login", "Unexpected login site")
        p.locator("input[name=password][type=password]").fill(password)
        with (
            p.expect_response("**/api/v1/overview", timeout=18000) as overview,
            p.expect_response("**/api/v1/users/me") as identity,
        ):
            with p.expect_response("**/api/v1/auth/login") as response:
                self.press("^Sign in$")
            self.step = "login response"
            check(response.value.ok, f"{role} login rejected (HTTP {response.value.status})")
            self.role = role
        self.step = "checking dashboard identity"
        p.wait_for_url(SITE + "/dashboard")
        user = identity.value.json()
        summary = overview.value.json()
        check(
            user["email"] == email
            and user["role"] == role
            and summary["role"] == role
            and summary["source"] == "DEMO_SEED",
            "Unexpected identity or non-demo environment",
        )
        self.heading("overview")
        print(f"PASS {LOGINS[role]} -> {role} /dashboard DEMO_SEED", flush=True)

    def navigate(self, s):
        p = self.p
        route = s["route"]
        key = s["id"]
        if key == "landing":
            p.goto(SITE + route)
        elif route == "/creators/:id/passport":
            link = p.locator('nav[aria-label=Workspace] a[href$="/passport"]:visible').first
            self.links["passport"] = link.get_attribute("href")
            route = self.links["passport"]
            if p.url != SITE + route:
                self.click(link, "My passport")
        elif ":id" in route:
            route = self.links[route.split("/")[-1]]
            if p.url != SITE + route:
                if key == "planner":
                    self.click(p.locator(f'a[href="{route}"]'), "draft launch")
                else:
                    p.goto(SITE + route)
        elif key == "operations" and p.url.endswith("/trust-passport"):
            p.goto(SITE + route)
        elif p.url != SITE + route:
            self.click(p.locator(f'nav[aria-label=Workspace] a[href="{route}"]:visible'), route)
        self.step = "route " + s["route"]
        if key == "landing":
            route = "/"
        p.wait_for_url(SITE + route)
        self.idle()
        if key != "landing":
            self.visible(p.locator("main h1"), "page heading")
            if key != "product":
                self.visible(p.locator("button.signout:visible"), "signed-in workspace")
        if self.tags:
            p.evaluate(
                """text=>{const tag=document.getElementById('tour-tag');
                tag.textContent=text;tag.hidden=false}""",
                self.tag,
            )
        check(p.url == SITE + route, "Unexpected route redirect")

    def select(self, label, pattern):
        self.step = label + " selector"
        field = self.p.get_by_role("combobox", name=label, exact=True)
        option = field.locator("option").filter(has_text=re.compile(pattern, re.I)).first
        option.wait_for(state="attached")
        field.select_option(value=option.get_attribute("value"))
        self.idle()
        return field.locator("option:checked").inner_text()

    def prior_action(self, message):
        print(message, flush=True)
        if self.tags:
            self.p.locator("#tour-tag").evaluate(
                "(tag,text)=>tag.textContent += ' // ' + text", message.upper()
            )

    def play(self, scenes, password):
        zero = time.perf_counter()
        for i, s in enumerate(scenes, 1):
            self.start = time.perf_counter()
            self.length = s.get("seconds", 0)
            self.errors.clear()
            s["start"] = self.start - zero
            self.tag = f"{i:02} // {s['title'].upper()}"
            key = s["id"]
            print(f"Check {i:02} {s['role']} {s['route']} {key}", flush=True)
            with stage("scene_" + key):
                if s["role"] != self.role:
                    self.login(s["role"], password)
                self.navigate(s)
                getattr(self, key)()
                if key != "closing":
                    self.idle()
                check(
                    not self.errors,
                    f"API error in {key} (HTTP {self.errors[0] if self.errors else '-'})",
                )
            self.at(1)
            s["end"] = time.perf_counter() - zero
            print(f"PASS {key}", flush=True)
        self.logout()

    def landing(self):
        p = self.p
        p.get_by_label("Opening animation").wait_for(state="hidden")
        self.at(0.13)
        panels = p.locator("#engines button[aria-expanded]")
        self.step = "four engine panels"
        expect(panels).to_have_count(4)
        p.locator("#engines").evaluate("e=>e.scrollIntoView({block:'center',behavior:'smooth'})")
        p.wait_for_timeout(750)
        for i in range(4):
            self.at(0.18 + 0.105 * i)
            panel = panels.nth(i)
            self.click(panel, f"engine {i + 1}")
            expect(panel).to_have_attribute("aria-expanded", "true")
        self.at(0.61)
        p.keyboard.press("Escape")
        self.scroll()
        self.visible(p.locator("footer"), "landing footer")

    def overview(self):
        self.heading("overview")
        self.scroll()

    def intelligence(self):
        self.heading("autonomous intelligence cycle")
        for i, label in enumerate(
            ["observe", "understand", "remember", "compare", "learn", "recommend"]
        ):
            self.at(0.08 + i * 0.075)
            self.press(label)
        self.heading("latest collected posts")
        self.heading("emerging topics")
        self.scroll()

    def trends(self):
        p = self.p
        topics = p.locator(".topic-list button").filter(has_text=re.compile(r"\+"))
        for i in (1, 2, 0):
            self.click(topics.nth(i), "rising topic")
            self.idle()
            chart = self.visible(
                p.locator('[aria-label^="Weekly posts, observed"]'), "80% forecast"
            )
            self.move(chart)
            if i == 0:
                with self.zoom(chart):
                    self.move(chart)
            self.at({1: 0.22, 2: 0.43, 0: 0.63}[i])
        self.heading("related creators")
        self.heading("brands & products")
        self.scroll()

    def ads(self):
        self.heading("Ad library")
        self.visible(
            self.p.locator('[aria-label="Newly observed ads per advertiser"]'), "advertiser chart"
        )
        self.scroll()

    def graph(self):
        p = self.p
        self.visible(p.locator("canvas"), "graph canvas")
        network = self.visible(p.locator(".canvas12"), "graph nodes")
        with self.zoom(network):
            self.move(network)
        self.click(
            p.locator(".nodes12 button")
            .filter(has_text="EchoForge Audio")
            .filter(has=p.locator(".kind12", has_text="Brand")),
            "EchoForge brand",
        )
        for i, kind in enumerate(["Product", "Social post", "Topic", "Social post", "Influencer"]):
            self.at((0.27, 0.38, 0.48, 0.76, 0.85)[i])
            self.press("Expand neighbors")
            self.idle()
            neighbors = p.locator(".neighbor12").filter(
                has=p.locator(".kind12").filter(has_text=kind)
            )
            if i == 0:
                neighbors = neighbors.filter(has_text="PulseCast")
            if i == 2:
                neighbors = neighbors.filter(has_text="#CreatorDesk")
                with self.zoom(neighbors.first):
                    self.move(neighbors.first)
            self.click(neighbors.first, kind + " neighbor")
        self.at(0.93)
        self.press("Close inspector")
        self.scroll()

    def discovery(self):
        self.p.get_by_label("Search creators").fill("gaming")
        self.press("Apply filters")
        self.idle()
        self.heading("Creator results")
        self.scroll()

    def studio(self):
        for dest, title in [
            ("planner", "Q1 Gaming Audio Launch"),
            ("report", "Creator Setup Winter Push"),
        ]:
            link = self.visible(self.p.locator(f'a[href$="/{dest}"]').filter(has_text=title), title)
            href = link.get_attribute("href")
            check(re.fullmatch(r"/campaigns/[\da-f-]+/" + dest, href), "Unexpected campaign link")
            self.links[dest] = href
        self.scroll()
        self.scroll(0.99, 0)

    def planner(self):
        p = self.p
        field = p.get_by_label("Campaign budget (INR)")
        self.step = "ten lakh campaign"
        expect(field).to_have_value("1000000")
        self.links["trust-passport"] = p.locator('a[href$="/trust-passport"]').first.get_attribute(
            "href"
        )
        chart = p.locator('[aria-label^="INR allocation"]')
        self.visible(chart, "allocation Sankey")
        slider = self.visible(p.get_by_label("Adjust budget"), "budget slider")
        self.at(0.21)
        with self.zoom(slider):
            self.move(slider)
            box = slider.bounding_box()
            p.mouse.down()
            try:
                p.mouse.move(
                    box["x"] + box["width"] * 0.30,
                    box["y"] + box["height"] / 2,
                    steps=4 if self.dry else 48,
                )
            finally:
                p.mouse.up()
            field.fill("600000")
        self.press("Recalculate Plan")
        self.idle()
        self.visible(chart, "recalculated Sankey")
        expect(field).to_have_value("600000")
        self.scroll(0.65, 0.46)
        self.press("Why selected")
        self.heading("Why selected")
        self.at(0.81)
        p.keyboard.press("Escape")
        self.scroll()

    def gate(self):
        for i, name in enumerate(["I reviewed", "I understand", "I authorize"]):
            self.at(0.1 + 0.11 * i)
            self.click(self.p.get_by_label(re.compile(name)), name)
        self.press("Approve & Lock Campaign Budget")
        self.visible(self.p.get_by_text("Human Approval Gate"), "confirmation dialog")
        self.at(0.83)
        self.press("^Cancel$")

    def copilot(self):
        p = self.p
        self.press("^AI Copilot$")
        field = self.visible(p.get_by_label("Message Copilot"), "Copilot composer")
        if not self.dry:
            field.press_sequentially(
                "What should I check before approving this campaign plan? "
                "Answer in two short bullets.",
                delay=24,
            )
            field.press("Enter")
            p.locator(".cp-assistant").last.wait_for(timeout=25000)
        chat = self.visible(p.locator(".cp-window"), "Copilot window")
        with self.zoom(chat):
            self.move(chat.locator(".cp-feed"))
        if not self.dry:
            p.locator(".cp-cursor").wait_for(state="hidden", timeout=30000)
            check(not p.locator(".cp-window [role=alert]").count(), "Copilot request failed")
            self.at(0.94)
        self.press("Minimize Copilot")

    def report(self):
        self.heading("Tracked Direct Conversions")
        self.heading("Model-Attributed Estimates")
        self.scroll(0.8)
        self.scroll(0.99, 0)

    def counterfactual(self):
        self.press("Campaign Counterfactual Engine")
        self.press("^Simulate$")
        self.idle()
        self.heading("Campaign Autopsy")
        self.visible(self.p.get_by_label("Budget Regret Score"), "regret gauge")
        self.scroll()

    def review(self):
        self.select("Product", "KeyCraft")
        self.heading("Evidence documents")
        self.press("Certification Validation")
        self.visible(self.p.locator(".assistant14"), "precheck")
        self.heading("Decision history")
        status = self.visible(self.p.get_by_label("Check status"), "officer review")
        note = "Demo rehearsal. Certification not evaluated."
        notes = self.p.get_by_label("Private reviewer notes")
        recorded = status.input_value() == "NOT_COMPLETED" and notes.input_value() == note
        check(
            recorded or status.input_value() == "IN_REVIEW", "Unexpected demo certification state"
        )
        self.at(0.48)
        if recorded:
            self.prior_action("Review already recorded")
            self.move(notes)
        elif not self.dry:
            status.select_option("NOT_COMPLETED")
            notes.fill(note)
            self.press("^Save check$")
            self.visible(self.p.get_by_text("Review record saved."), "review saved")
        decision = self.p.locator(".panel11").filter(
            has=self.p.get_by_role("heading", name="Final decision", exact=True)
        )
        with self.zoom(self.visible(decision, "TrustGate final decision")):
            self.move(self.p.get_by_label("Decision rationale"))
        self.scroll()

    def shipment(self):
        sample = self.select(
            "Sample request", "EchoForge Pro X1 Gaming Headset.*Mira Plays.*(Requested|Approved)"
        )
        self.heading("Sample tracking")
        approved = "approved" in sample.lower()
        if approved:
            self.prior_action("Sample already accepted")
        self.visible(
            self.button("Mark as shipped" if approved else "Accept sample request"),
            "headset sample status",
        )
        self.at(0.42)
        if not self.dry and not approved:
            self.press("Accept sample request")
            self.visible(self.button("Mark as shipped"), "approved sample")
        self.scroll()

    def passport(self):
        for name in [
            "Historical content",
            "Audience insights",
            "Influencer Intel",
            "Consent manager",
        ]:
            self.heading(name)
        self.visible(self.p.locator(".gauge13"), "creator prediction interval")
        self.scroll()

    def consent(self):
        p = self.p
        row = p.locator(".consent-list .record12").filter(
            has_text=re.compile("EchoForge.*Audience Demographics", re.I)
        )
        self.visible(row, "audience permission")
        org = row.locator("small").inner_text()
        search = p.get_by_placeholder("Brand or org ID")
        search.fill(org)
        p.get_by_label("Consent scope").select_option("AUDIENCE_DEMOGRAPHICS")
        grant = (
            p.locator(".consent-list .record12")
            .filter(has_text=org)
            .get_by_role("button", name="Grant")
        )
        self.visible(grant, "original grantee")
        expect(grant).to_be_disabled()
        if not self.dry:

            def confirm(action):
                direction = "from" if action == "Revoke" else "for"
                expected = f"{action} Audience Demographics {direction} {org}?"
                p.once(
                    "dialog",
                    lambda d: d.accept() if d.message.lower() == expected.lower() else d.dismiss(),
                )

            confirm("Revoke")
            self.click(row.get_by_role("button", name="Revoke"), "revoke audience grant")
            try:
                self.visible(p.get_by_text("Access revoked."), "revocation")
                self.at(0.6)
            finally:
                expect(grant).to_be_enabled()
                confirm("Grant")
                self.click(grant, "restore audience permission")
                self.visible(row, "restored access")
        search.fill("")

    def market(self):
        self.visible(self.button("Verified with limitations"), "verified listings")
        cover = self.visible(self.p.locator(".offer13 img"), "demo product image")
        cover.evaluate("img=>img.decode()")
        check(cover.evaluate("img=>img.naturalWidth>0"), "Missing marketplace image")
        self.press("Product Trust Passport")
        self.heading("Product Trust Passport")
        self.at(0.44)
        self.p.keyboard.press("Escape")
        self.scroll()

    def reviews(self):
        self.select("Sample request", "PulseCast.*Mira.*Tested")
        self.press("Independent Creator Truth Reviews")
        self.scroll(0.49)
        self.press("Paid Promotional Posts")
        self.scroll(0.9)

    def product(self):
        self.heading("EchoForge Pro X1 Gaming Headset")
        self.heading("Verification checks")
        self.visible(
            self.p.get_by_text(re.compile("verification limitations", re.I)), "limitations"
        )
        self.scroll()

    def operations(self):
        self.heading("Social sync logs")
        self.scroll(0.27)
        self.scroll(0.39, 0)
        self.click(self.p.get_by_text("Users", exact=True), "Users")
        self.heading("Provision Company Verifier")
        self.at(0.66)
        self.click(self.p.get_by_text("Security logs", exact=True), "Security logs")
        self.heading("Latest security events")
        self.scroll()

    def closing(self):
        self.logout()
        self.p.set_content("""<!doctype html><style>
        body{margin:0;background:#090909;color:white;height:100vh;display:grid;place-content:center;
             font:700 26px monospace}h1{font:bold 148px Arial;letter-spacing:-9px;margin:28px 0}
        em{font-style:normal;color:#ffe14d}section{display:flex;gap:26px;margin:60px 0 32px}
        article{background:#ffe14d;color:black;padding:32px;box-shadow:6px 6px white}
        article:nth-child(2){background:#8beafa}article:nth-child(3){background:#fe85e4}
        b{font:bold 74px Arial;display:block;margin:12px 0}small{color:#ccc}</style>
        <em>/// SYNTHETIC BENCHMARKS &nbsp; / &nbsp; DEMO SEED</em>
        <h1>SPEND IT <em>RIGHT.</em></h1>
        React → FastAPI → Knowledge graph + ML → OR-Tools → Human approval
        <section><article>01 / TREND SCOUT<b>0.6400</b>ARIMA Precision@10</article>
        <article>02 / INFLUENCER INTEL<b>75.78%</b>History-only coverage</article>
        <article>03 / CAMPAIGN AUDITOR<b>0.9479</b>Mixed alteration F1</article></section>
        <small>Source · README benchmark results &nbsp; // &nbsp;
        Official competition CSV pending</small>""")
        self.heading("Spend It Right")


def close_capture(browser, ctx, video, *, recording):
    """Flush Chromium and resolve the video while the Playwright loop is still alive."""
    try:
        with stage("context_close"):
            ctx.close()
        if recording:
            with stage("video_finalize"):
                check(video is not None, "Playwright did not create a video handle")
                path = video.path()
                check(
                    path.is_file() and path.stat().st_size, "Playwright returned an empty recording"
                )
                return path
    finally:
        with stage("browser_close"):
            browser.close()


def main():
    password = None
    try:
        args = options()
        if not args.mux_only:
            password = dotenv_values(
                ROOT / "backend/.env", interpolate=False, encoding="utf-8-sig"
            ).get("DEMO_MASTER_PASSWORD")
        execute(args, password)
    except Exception as exc:
        sys.exit(failure(exc, password))


def options():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for name in ["dry-run", "auto-mp4", "recordly", "mux-only"]:
        mode.add_argument("--" + name, action="store_true")
    parser.add_argument("--no-tags", action="store_true")
    parser.add_argument("--no-zoom", action="store_true", help="Disable camera close-ups")
    parser.add_argument("--webm", type=Path, help="Select a specific raw capture for --mux-only")
    args = parser.parse_args()
    if args.webm and not args.mux_only:
        parser.error("--webm requires --mux-only")
    return args


def execute(args, password):
    with stage("preflight"):
        scenes = storyboard()
        for binary in ("ffmpeg", "ffprobe"):
            run(tool(binary), "-version")
    print("PASS storyboard, RBAC, edge-tts, ffmpeg and ffprobe", flush=True)
    if args.mux_only:
        with stage("capture_recovery"):
            path = recover(scenes, args.webm)
        with stage("audio_mix"):
            render(scenes, path)
        return
    check(password, "Missing demo credential in backend/.env. All four logins are required.")
    print("PASS backend/.env loaded", flush=True)
    for key in ("PWDEBUG", "DEBUG"):
        os.environ.pop(key, None)
    if not args.dry_run:
        with stage("narration"):
            asyncio.run(narrate(scenes))
    size = {"width": 1920, "height": 1080}
    opts = {}
    if args.auto_mp4:
        raw = OUT / "raw"
        raw.mkdir(parents=True, exist_ok=True)
        folder = Path(tempfile.mkdtemp(prefix="tour-", dir=raw))
        opts = {"record_video_dir": folder, "record_video_size": size}
    with stage("browser"), sync_playwright() as pw:
        browser = pw.chromium.launch(headless=not args.recordly, args=["--window-size=1920,1080"])
        ctx = browser.new_context(viewport=size, device_scale_factor=1, **opts)
        ctx.add_init_script(OVERLAY.replace("HEADLESS", json.dumps(not args.recordly)))
        page = ctx.new_page()
        video = page.video if args.auto_mp4 else None
        tour = Director(page, args)
        completed = False
        try:
            if args.recordly:
                input("Press ENTER once Recordly is recording this Chromium window...")
            tour.play(scenes, password)
            if args.auto_mp4:
                with stage("capture_timing"):
                    save_capture(folder, scenes)
            completed = True
        except Exception as exc:
            print(f"Stopped at {tour.step} ({type(exc).__name__})", file=sys.stderr)
            try:
                tour.logout()
            except Exception:
                print("Could not verify logout. Check active demo sessions.", file=sys.stderr)
            raise
        finally:
            path = close_capture(browser, ctx, video, recording=args.auto_mp4 and completed)
    if not args.dry_run:
        with stage("audio_mix"):
            render(scenes, path)
    print("PASS public landing, all 4 authenticated walkthroughs and 22 scenes")


if __name__ == "__main__":
    main()
