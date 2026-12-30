"""Local recorder regression tests. No credentials, network calls or application data."""

import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from scripts import record_demo_tour as tour


class RecordingTests(unittest.TestCase):
    def test_zoom_timing_alignment_and_cleanup(self):
        with tour.sync_playwright() as pw:
            browser = pw.chromium.launch()
            p = browser.new_page(viewport={"width": 1920, "height": 1080})
            p.add_init_script(tour.OVERLAY.replace("HEADLESS", "true"))
            p.goto(
                "data:text/html,<main class=workspace style='height:1800px'>"
                "<input type=range style='margin:560px;width:400px'></main>"
                "<section class=cp-window style='position:fixed;bottom:20px;right:20px;"
                "width:380px;height:520px'></section>"
            )
            director = tour.Director(p, SimpleNamespace(dry_run=True, no_tags=False, no_zoom=False))
            slider = p.locator("input")
            before = slider.bounding_box()
            tag = p.locator("#tour-tag")
            tag.evaluate("e=>{e.hidden=false;e.textContent='Planner'}")
            label = tag.bounding_box()
            with director.zoom(slider):
                start = time.monotonic()
                scaled = slider.bounding_box()
                self.assertAlmostEqual(scaled["width"], before["width"] * 1.35, delta=0.1)
                for axis, dim in (("x", "width"), ("y", "height")):
                    self.assertAlmostEqual(
                        scaled[axis] + scaled[dim] / 2, before[axis] + before[dim] / 2, delta=0.1
                    )
                self.assertEqual(tag.bounding_box(), label)
                p.mouse.click(
                    scaled["x"] + scaled["width"] * 0.3, scaled["y"] + scaled["height"] / 2
                )
                self.assertAlmostEqual(int(slider.input_value()), 30, delta=2)
            self.assertGreaterEqual(time.monotonic() - start, 2.45)
            self.assertEqual(slider.bounding_box(), before)

            chat = p.locator(".cp-window")
            original = chat.bounding_box()
            with self.assertRaisesRegex(RuntimeError, "interrupted"):
                with director.zoom(chat):
                    box = chat.bounding_box()
                    self.assertLessEqual(box["x"] + box["width"], 1920)
                    self.assertLessEqual(box["y"] + box["height"], 1080)
                    self.assertAlmostEqual(box["height"], 520 * 1.35, delta=0.1)
                    raise RuntimeError("interrupted")
            self.assertEqual(chat.bounding_box(), original)
            p.emulate_media(reduced_motion="reduce")
            with director.zoom(slider):
                self.assertEqual(slider.bounding_box(), before)
            p.emulate_media(reduced_motion="no-preference")
            director.zoom_enabled = False
            with director.zoom(slider):
                self.assertEqual(slider.bounding_box(), before)
            browser.close()

    def test_stage_and_redaction(self):
        marker = "example-sensitive-value"
        with self.assertRaises(subprocess.CalledProcessError) as caught:
            with tour.stage("audio_mix"), tour.stage("ffmpeg_mux"):
                raise subprocess.CalledProcessError(
                    1, ["ffmpeg"], stderr=f"Access denied: {marker}\nmore details".encode()
                )
        message = tour.failure(caught.exception, marker)
        self.assertIn("stage=ffmpeg_mux", message)
        self.assertIn("Access denied", message)
        self.assertNotIn(marker, message)
        self.assertNotIn("more details", message)
        self.assertNotIn(marker, tour.failure(ValueError("DEMO_MASTER_PASSWORD=" + marker)))

    def test_missing_handle_closes_browser(self):
        browser, ctx = Mock(), Mock()
        with self.assertRaises(tour.TourError) as caught:
            tour.close_capture(browser, ctx, None, recording=True)
        self.assertIn("stage=video_finalize", tour.failure(caught.exception))
        ctx.close.assert_called_once()
        browser.close.assert_called_once()

    def test_mux_only_needs_no_login_or_voice_service(self):
        with (
            tempfile.TemporaryDirectory() as temp,
            patch.object(tour, "OUT", Path(temp)),
            patch.object(tour, "dotenv_values") as credentials,
            patch.object(tour, "sync_playwright") as browser,
            patch.object(tour, "narrate") as tts,
            patch.object(tour.sys, "argv", ["record_demo_tour.py", "--mux-only"]),
            self.assertRaises(SystemExit) as caught,
        ):
            tour.main()
        self.assertIn("stage=capture_recovery", str(caught.exception))
        credentials.assert_not_called()
        browser.assert_not_called()
        tts.assert_not_called()

    def test_real_chromium_finalize_and_offline_mux(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(tour, "OUT", Path(temp)):
            folder = tour.OUT / "raw" / "test"
            folder.mkdir(parents=True)
            scene = {"id": "check", "lines": ["Recorder check"]}
            clip = tour.clip_path(scene, tour.OUT / "audio")
            clip.parent.mkdir()
            tour.run(
                tour.tool("ffmpeg"),
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "anullsrc=r=48000:cl=mono",
                "-t",
                "0.6",
                clip,
            )
            clip.with_suffix(".json").write_text("[0, 0.3]", encoding="utf8")
            size = {"width": 1920, "height": 1080}
            with tour.sync_playwright() as pw:
                browser = pw.chromium.launch()
                ctx = browser.new_context(
                    viewport=size, record_video_dir=folder, record_video_size=size
                )
                page = ctx.new_page()
                video = page.video
                page.set_content("<h1>Recorder check</h1>")
                page.wait_for_timeout(1100)
                tour.save_capture(folder, [dict(scene, audio=clip, start=0.1, end=1)])
                path = tour.close_capture(browser, ctx, video, recording=True)
            self.assertEqual(tour.recover([scene]), path)
            self.assertEqual(scene["start"], 0.1)
            tour.render([scene], path)
            tour.verify_mp4(tour.OUT / "spend_it_right_full_demo.mp4", 1)
            self.assertTrue(path.exists())


if __name__ == "__main__":
    unittest.main()
