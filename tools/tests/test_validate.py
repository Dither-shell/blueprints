"""Each test breaks one rule and checks the validator catches it.

Run: python3 -m unittest discover -s tools/tests
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import validate  # noqa: E402

FFMPEG = shutil.which("ffmpeg")


def dump(obj) -> str:
    return json.dumps(obj, indent=2, ensure_ascii=False) + "\n"


class Blueprint(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.bp = self.tmp / "test-desk"
        (self.bp / "pictures").mkdir(parents=True)
        Image.new("RGB", (1280, 720), (40, 20, 30)).save(self.bp / "wallpaper.png")
        Image.new("RGB", (1280, 720), (10, 10, 10)).save(self.bp / "preview.png")
        Image.new("RGBA", (64, 64), (255, 0, 0, 128)).save(
            self.bp / "pictures" / "cat.png"
        )
        ref = {"w": 1874, "h": 933}
        self.meta = {
            "schema": 1,
            "id": "test-desk",
            "name": "Test desk",
            "description": "A small desk.",
            "tags": ["test"],
            "minArctic": "0.1.0",
            "ref": ref,
        }
        self.layout = {
            "schema": 1,
            "ref": ref,
            "widgets": [
                {
                    "id": "pixel",
                    "kind": "pixel",
                    "x": 0,
                    "y": 0,
                    "scale": 1,
                    "opacity": 1,
                },
                {
                    "id": "weather",
                    "kind": "weather",
                    "x": 1,
                    "y": 0,
                    "scale": 1,
                    "opacity": 1,
                    "variant": "wide",
                    "sky": True,
                },
                {
                    "id": "sticker-cat",
                    "kind": "sticker",
                    "x": 1,
                    "y": 1,
                    "scale": 0.8,
                    "opacity": 1,
                    "source": "pictures/cat.png",
                    "tilt": 8,
                    "shadow": True,
                    "look": "photo",
                },
            ],
        }
        self.look = {"appearance": {"accent": "mint"}, "frame": {"thickness": 5}}
        self.write()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def write(self):
        (self.bp / "blueprint.json").write_text(dump(self.meta))
        (self.bp / "layout.json").write_text(dump(self.layout))
        (self.bp / "look.json").write_text(dump(self.look))

    def problems(self):
        r = validate.Result()
        validate.check_blueprint(self.bp, r)
        return [f"{p.path}: {p.message}" for p in r.problems]

    def assertFails(self, needle):
        found = self.problems()
        self.assertTrue(
            any(needle in p for p in found), f"expected {needle!r} in {found}"
        )

    # ---- the baseline is clean -------------------------------------------
    def test_valid(self):
        self.assertEqual(self.problems(), [])

    def test_small_meter_layouts(self):
        meters = []
        for kind in ("battery", "network", "cpu", "ram", "gpu", "disk"):
            widget = dict(id=kind, kind=kind, x=0, y=0, scale=1, opacity=1)
            meters.append(widget)
            self.layout["widgets"].append(widget)
        for variant, width, height in (
            ("mini", 176, 80),
            ("tile", 80, 80),
            ("chip", 176, 48),
        ):
            for widget in meters:
                widget.update(variant=variant, width=width, height=height)
                if widget["kind"] != "network":
                    widget["meter"] = "pills" if variant == "tile" else "bar"
            self.write()
            self.assertEqual(self.problems(), [])
        meters[0]["meter"] = "spark"
        self.write()
        self.assertFails("meter")
        meters[0]["meter"] = "bar"
        widget["device"] = "eth0"
        self.write()
        self.assertFails("device")

    def test_native_canvas_dimensions(self):
        weather = self.layout["widgets"][1]
        weather.update(width=432, height=176)
        self.write()
        self.assertEqual(self.problems(), [])
        weather["width"] = 1025
        self.write()
        self.assertFails("width")

    def test_widget_style_on_several_kinds(self):
        self.layout["widgets"][0].update(
            style="mvkweb.mvks-paper/paper",
            styleOptions={"sheet": "glass"},
        )
        self.layout["widgets"][1].update(style="mvkweb.mvks-paper/paper")
        self.layout["widgets"][2].update(
            style="alice.stickers-v2/inkStyle1",
            styleOptions={"border": "thin", "grain": "fine"},
        )
        for kind in ("dial", "cpu", "note"):
            self.layout["widgets"].append(
                {
                    "id": f"{kind}-1" if kind == "note" else kind,
                    "kind": kind,
                    "x": 0.5,
                    "y": 0.5,
                    "scale": 1,
                    "opacity": 1,
                    "style": "mvkweb.mvks-paper/paper",
                    "styleOptions": {"sheet": "tracing", "numbers": "quarters"},
                }
            )
        self.write()
        self.assertEqual(self.problems(), [])

    def test_bad_widget_style_strings(self):
        bad_values = [
            "paper",
            "mvkweb/paper",
            "mvkweb.paper/",
            "Mvkweb.mvks-paper/paper",
            "mvkweb.mvks-paper/Paper",
            "mvkweb.mvks-paper/my-paper",
            "mvkweb.mvks-paper/paper/extra",
            "-bad.plugin/paper",
            "a" * 40 + ".b/paper",
            "a." + "b" * 49 + "/paper",
            "a.b/" + "c" * 25,
            123,
        ]
        for bad in bad_values:
            with self.subTest(style=bad):
                self.layout["widgets"][0]["style"] = bad
                self.write()
                self.assertFails("widgets[0].style")

    def test_bad_widget_style_options(self):
        self.layout["widgets"][0]["style"] = "mvkweb.mvks-paper/paper"
        bad_opts = [
            "glass",
            ["sheet"],
            {"Sheet": "glass"},
            {"sheet": "Glass"},
            {"sheet": "my-glass"},
            {"sheet": True},
            {"sheet": None},
            {"sheet": 1},
            {"a" * 25: "glass"},
            {"sheet": "a" * 25},
        ]
        for bad in bad_opts:
            with self.subTest(styleOptions=bad):
                self.layout["widgets"][0]["styleOptions"] = bad
                self.write()
                self.assertFails("widgets[0].styleOptions")

    def test_widget_style_options_without_style(self):
        for opts in ({"sheet": "glass"}, {}):
            with self.subTest(styleOptions=opts):
                self.layout["widgets"][0].pop("style", None)
                self.layout["widgets"][0]["styleOptions"] = opts
                self.write()
                self.assertFails("styleOptions requires")

    def test_widget_style_options_limit(self):
        self.layout["widgets"][0]["style"] = "mvkweb.mvks-paper/paper"
        self.layout["widgets"][0]["styleOptions"] = {
            f"opt{i}": f"val{i}" for i in range(12)
        }
        self.write()
        self.assertEqual(self.problems(), [])

        self.layout["widgets"][0]["styleOptions"]["opt12"] = "val12"
        self.write()
        self.assertFails("more than 12 options")

    # ---- structure -------------------------------------------------------
    def test_code_file_rejected(self):
        (self.bp / "evil.qml").write_text("import QtQuick\nItem {}\n")
        self.assertFails("isn't an allowed file")

    def test_symlink_rejected(self):
        os.symlink("/etc/passwd", self.bp / "pictures" / "dog.png")
        self.assertFails("is a symlink")

    def test_hidden_file_rejected(self):
        (self.bp / ".env").write_text("TOKEN=1\n")
        self.assertFails("is hidden")

    def test_extra_folder_rejected(self):
        (self.bp / "scripts").mkdir()
        self.assertFails("isn't an allowed folder")

    def test_two_wallpapers_rejected(self):
        Image.new("RGB", (1280, 720)).save(self.bp / "wallpaper.jpg")
        self.assertFails("exactly one wallpaper")

    def test_missing_preview(self):
        (self.bp / "preview.png").unlink()
        self.assertFails("preview.png: is missing")

    # ---- files are what they claim ---------------------------------------
    def test_fake_png(self):
        (self.bp / "pictures" / "cat.png").write_text("#!/bin/sh\nrm -rf ~\n")
        self.assertFails("isn't really a .png")

    def test_jpeg_named_png(self):
        Image.new("RGB", (64, 64)).save(self.bp / "pictures" / "cat.png", format="JPEG")
        self.assertFails("isn't really a .png")

    def test_exif_metadata(self):
        im = Image.new("RGB", (64, 64))
        exif = Image.Exif()
        exif[0x010F] = "Camera"
        im.save(self.bp / "pictures" / "cat.png", exif=exif)
        self.assertFails("hidden metadata")

    def test_png_text_chunk(self):
        from PIL import PngImagePlugin

        info = PngImagePlugin.PngInfo()
        info.add_text("Comment", "hello")
        Image.new("RGBA", (64, 64)).save(self.bp / "pictures" / "cat.png", pnginfo=info)
        self.assertFails("hidden metadata")

    def test_animated_rejected(self):
        frames = [
            Image.new("RGBA", (64, 64), c) for c in ((255, 0, 0, 255), (0, 255, 0, 255))
        ]
        frames[0].save(
            self.bp / "pictures" / "cat.png", save_all=True, append_images=frames[1:]
        )
        self.assertFails("is animated")

    def test_small_wallpaper(self):
        Image.new("RGB", (640, 360)).save(self.bp / "wallpaper.png")
        self.assertFails("needs at least 1280×720")

    def test_truncated_image(self):
        data = (self.bp / "wallpaper.png").read_bytes()
        (self.bp / "wallpaper.png").write_bytes(data[: len(data) // 2])
        self.assertFails("can't be decoded safely")

    @unittest.skipUnless(FFMPEG, "ffmpeg not installed")
    def test_video_with_audio(self):
        (self.bp / "wallpaper.png").unlink()
        subprocess.run(
            [
                FFMPEG,
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "color=c=black:s=320x240:d=1",
                "-f",
                "lavfi",
                "-i",
                "anullsrc",
                "-shortest",
                "-c:v",
                "libx264",
                "-c:a",
                "aac",
                str(self.bp / "wallpaper.mp4"),
            ],
            check=True,
        )
        self.assertFails("has an audio track")

    @unittest.skipUnless(FFMPEG, "ffmpeg not installed")
    def test_video_ok(self):
        (self.bp / "wallpaper.png").unlink()
        subprocess.run(
            [
                FFMPEG,
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "color=c=black:s=320x240:d=1",
                "-c:v",
                "libx264",
                str(self.bp / "wallpaper.mp4"),
            ],
            check=True,
        )
        self.assertEqual(self.problems(), [])

    # ---- JSON ------------------------------------------------------------
    def test_unknown_field(self):
        self.meta["homepage"] = "x"
        self.write()
        self.assertFails("unknown field 'homepage'")

    def test_author_not_allowed(self):
        self.meta["author"] = "someone-else"
        self.write()
        self.assertFails("must not set author")

    def test_duplicate_keys(self):
        (self.bp / "blueprint.json").write_text('{"schema": 1, "schema": 2}\n')
        self.assertFails("duplicate key")

    def test_nan(self):
        (self.bp / "layout.json").write_text('{"schema": NaN}\n')
        self.assertFails("not valid JSON")

    def test_not_canonical(self):
        (self.bp / "blueprint.json").write_text(json.dumps(self.meta))
        self.assertFails("not formatted canonically")

    def test_id_mismatch(self):
        self.meta["id"] = "other"
        self.write()
        self.assertFails("must match the folder name")

    def test_unknown_widget(self):
        self.layout["widgets"].append(
            {"id": "shell", "kind": "shell", "x": 0, "y": 0, "scale": 1, "opacity": 1}
        )
        self.write()
        self.assertFails("isn't a widget Arctic has")

    def test_out_of_range(self):
        self.layout["widgets"][0]["scale"] = 40
        self.write()
        self.assertFails("scale must be a number")

    def test_bad_variant(self):
        self.layout["widgets"][1]["variant"] = "huge"
        self.write()
        self.assertFails("variant must be one of")

    def test_path_traversal(self):
        self.layout["widgets"][2]["source"] = "pictures/../../../etc/passwd"
        self.write()
        self.assertFails("source is invalid")

    def test_absolute_source(self):
        self.layout["widgets"][2]["source"] = "/home/me/Pictures/cat.png"
        self.write()
        self.assertFails("home folder path")

    def test_missing_picture(self):
        self.layout["widgets"][2]["source"] = "pictures/dog.png"
        self.write()
        self.assertFails("which isn't in the blueprint")

    def test_unused_picture(self):
        Image.new("RGBA", (8, 8)).save(self.bp / "pictures" / "spare.png")
        self.assertFails("isn't used by any widget")

    def test_multi_id(self):
        self.layout["widgets"][2]["id"] = "evil"
        self.write()
        self.assertFails("must be 'sticker' or sticker-")

    def test_look_bad_accent(self):
        self.look["appearance"]["accent"] = "#ff0000"
        self.write()
        self.assertFails("appearance.accent is invalid")

    def test_look_bar(self):
        plugin = "mvkweb.mvks-paper/paper"
        for notch in (
            {"barStyle": "drift"},
            {"barStyle": plugin},
            {"barStyle": plugin, "barOptions": {}},
            {"barStyle": plugin, "barOptions": {"edge": "framed"}},
        ):
            self.look["notch"] = notch
            self.write()
            self.assertEqual(self.problems(), [], notch)
        for bad in ("neon", "", 4, None, ["drift"], "../x/paper", plugin + "\n"):
            self.look["notch"] = {"barStyle": bad}
            self.write()
            self.assertFails("notch.barStyle is invalid")
        for bad in ("framed", ["edge"], None):
            self.look["notch"] = {"barStyle": plugin, "barOptions": bad}
            self.write()
            self.assertFails("notch.barOptions must be an object")
        self.look["notch"] = {"barStyle": plugin, "barOptions": {"edge": "a b"}}
        self.write()
        self.assertFails("notch.barOptions.edge must use short ids")
        for notch in ({"barOptions": {}}, {"barStyle": "drift", "barOptions": {}}):
            self.look["notch"] = notch
            self.write()
            self.assertFails("notch.barOptions requires a plugin's notch.barStyle")

    def test_look_backend_setting(self):
        self.look["weather"] = {"location": "Paris"}
        self.write()
        self.assertFails("unknown field 'weather'")

    # ---- privacy ---------------------------------------------------------
    def test_link(self):
        self.meta["description"] = "see https://example.com"
        self.write()
        self.assertFails("contains a link")

    def test_email(self):
        self.meta["description"] = "mail me at a.b@example.org"
        self.write()
        self.assertFails("email address")

    def test_token(self):
        self.meta["description"] = "ghp_" + "a" * 36
        self.write()
        self.assertFails("GitHub token")

    def test_invisible_characters(self):
        self.meta["name"] = "Desk‮evil"
        self.write()
        self.assertFails("control or invisible characters")


class Scope(unittest.TestCase):
    def check(self, *paths):
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as fh:
            fh.write("\n".join(paths) + "\n")
        r = validate.Result()
        validate.check_scope(Path(fh.name), r)
        os.unlink(fh.name)
        return [p.message for p in r.problems]

    def test_own_folder(self):
        self.assertEqual(
            self.check(
                "blueprints/a-desk/layout.json", "blueprints/a-desk/pictures/x.png"
            ),
            [],
        )

    def test_workflow_touched(self):
        self.assertTrue(
            any(
                "outside" in m
                for m in self.check(
                    "blueprints/a-desk/layout.json", ".github/workflows/x.yml"
                )
            )
        )

    def test_tools_only(self):
        self.assertEqual(self.check("tools/validate.py", "AGENTS.md"), [])

    def test_tools_with_blueprint(self):
        self.assertTrue(
            any(
                "outside" in m
                for m in self.check(
                    "blueprints/a-desk/layout.json", "tools/validate.py"
                )
            )
        )

    def test_two_blueprints(self):
        self.assertTrue(
            any(
                "touches 2 blueprints" in m
                for m in self.check("blueprints/a/x.json", "blueprints/b/x.json")
            )
        )


class Index(unittest.TestCase):
    def test_plugins_are_listed(self):
        import build_index

        widgets = [
            {"kind": "gpu"},
            {"style": "b.two/x"},
            {"style": "a.one/y"},
            {"style": "a.one/z"},
            {"style": "a.one/y"},
        ]
        self.assertEqual(
            build_index.plugins_used(widgets),
            [
                {"id": "a.one", "styles": ["y", "z"], "widgets": 3},
                {"id": "b.two", "styles": ["x"], "widgets": 1},
            ],
        )
        self.assertEqual(build_index.plugins_used([{"kind": "gpu"}]), [])
        look = {"notch": {"barStyle": "a.one/z"}}
        self.assertEqual(
            build_index.plugins_used([], look),
            [{"id": "a.one", "styles": [], "widgets": 0, "bar": "z"}],
        )
        self.assertEqual(
            build_index.plugins_used([{"style": "a.one/y"}], look),
            [{"id": "a.one", "styles": ["y"], "widgets": 1, "bar": "z"}],
        )
        for own in ({}, {"notch": {}}, {"notch": {"barStyle": "drift"}}):
            self.assertEqual(build_index.plugins_used([], own), [])


class Repo(unittest.TestCase):
    def test_published_blueprints(self):
        r = validate.Result()
        for bp in sorted((validate.ROOT / "blueprints").iterdir()):
            if bp.is_dir():
                validate.check_blueprint(bp, r)
        self.assertEqual([f"{p.path}: {p.message}" for p in r.problems], [])


if __name__ == "__main__":
    unittest.main()
