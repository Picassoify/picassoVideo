import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { pathToFileURL } from "node:url";
import { videoRoot } from "../src/paths.mjs";
import { concatVideos, extractSheet, renderTitle } from "../src/render.mjs";

function sandbox(t) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "video's [test] %03d-"));
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
  return dir;
}

function useLibrary(t, library) {
  const previous = process.env.PICASSO_DESIGN;
  process.env.PICASSO_DESIGN = library;
  t.after(() => {
    if (previous === undefined) delete process.env.PICASSO_DESIGN;
    else process.env.PICASSO_DESIGN = previous;
  });
}

function ffmpeg(...args) {
  return execFileSync("ffmpeg", ["-v", "error", "-nostdin", ...args]);
}

function clip(file, seconds, fps = 1) {
  ffmpeg("-f", "lavfi", "-i", `color=red:s=16x16:r=${fps}:d=${seconds}`,
    "-vf", "drawbox=color=blue:t=fill:enable='gte(t,145)'", "-c:v", "libx264", file);
}

function checkTiles(file, rows, expectBlue) {
  const pixels = ffmpeg("-i", file, "-vf", `scale=6:${rows}:flags=neighbor`,
    "-pix_fmt", "rgb24", "-f", "rawvideo", "pipe:1");
  assert.equal(pixels.length, 6 * rows * 3);
  assert.ok(pixels[0] > 200, "first tile should be red");
  assert.ok(pixels.at(expectBlue ? -1 : -3) > 200, "last tile should cover the end of the clip");
}

test("contact sheets cover a three-minute stream and fill every tile for one frame", (t) => {
  const dir = sandbox(t);
  const sheet = path.join(dir, "sheet.jpg");
  for (const [seconds, fps] of [[180, 1], [0.04, 25]]) {
    const file = path.join(dir, `${seconds}.mp4`);
    clip(file, seconds, fps);
    assert.deepEqual(extractSheet(file, sheet), { out: sheet });
    checkTiles(sheet, 4, seconds === 180);
  }
});

test("ingest reads only top-level clips and regenerates isolated scratch references", async (t) => {
  const dir = sandbox(t);
  const library = path.join(dir, "library");
  const root = path.join(library, "videoInspiration");
  fs.mkdirSync(path.join(root, "discouragement"), { recursive: true });
  fs.writeFileSync(path.join(root, "discouragement", "bad.mp4"), "not a movie");
  fs.mkdirSync(path.join(root, "folder.mp4"));
  const source = path.join(root, "constructor.MP4");
  clip(source, 180);

  // Load the modules from a disposable project so even scratch is test-local.
  const src = path.join(dir, "src");
  fs.mkdirSync(src);
  for (const file of ["ingest.mjs", "render.mjs", "paths.mjs"]) {
    fs.copyFileSync(path.join(videoRoot, "src", file), path.join(src, file));
  }
  useLibrary(t, library);
  const { ingestInspiration } = await import(pathToFileURL(path.join(src, "ingest.mjs")));
  const refs = ingestInspiration();
  assert.equal(refs.length, 1);
  assert.deepEqual(JSON.parse(fs.readFileSync(path.join(dir, "scratch/videoInspiration/index.json"))), refs);
  const [ref] = refs;
  assert.equal(ref.sheet, "scratch/videoInspiration/refs/constructor/sheet.jpg");
  checkTiles(path.join(dir, ref.sheet), 5, true);
  assert.ok(fs.existsSync(path.join(dir, ref.notes)));
  const frames = path.join(dir, ref.frames);
  assert.equal(fs.readdirSync(frames).length, 180);
  fs.unlinkSync(source);
  clip(source, 0.04, 25);
  ingestInspiration();
  assert.deepEqual(fs.readdirSync(frames), ["001.jpg"]);
  assert.deepEqual(fs.readdirSync(root).sort(), ["constructor.MP4", "discouragement", "folder.mp4"]);
});

test("title text stays literal and concat resolves quoted relative paths", (t) => {
  const dir = sandbox(t);
  const out = path.join(dir, "it's [ok].mp4");
  const font = [
    "C:/Windows/Fonts/arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
  ].find((file) => fs.existsSync(file));
  if (font) {
    const library = path.join(dir, "library");
    fs.mkdirSync(path.join(library, "fonts/manrope"), { recursive: true });
    fs.copyFileSync(font, path.join(library, "fonts/manrope/Manrope[wght].ttf"));
    useLibrary(t, library);
  }
  renderTitle({ text: "%{bad}\n'\\:[],;", out, seconds: 0.08, size: 384 });
  const frame = ffmpeg("-i", out, "-frames:v", "1", "-pix_fmt", "gray", "-f", "rawvideo", "pipe:1");
  assert.ok(frame.subarray(0, frame.length / 2).some((p) => p > 200));
  assert.ok(frame.subarray(frame.length / 2).some((p) => p > 200));
  const film = path.join(dir, "joined.mp4");
  concatVideos([path.relative(process.cwd(), out), out], film);
  const pixels = ffmpeg("-i", film, "-vf", "scale=2:2", "-pix_fmt", "gray", "-f", "rawvideo", "pipe:1");
  assert.equal(pixels.length, 4 * 4);
  const good = fs.readFileSync(film);
  assert.throws(() => concatVideos([out, path.join(dir, "missing.mp4")], film));
  assert.deepEqual(fs.readFileSync(film), good);
  assert.deepEqual(fs.readdirSync(dir).filter((file) => file.startsWith(".encode-")), []);
});

test("launch preserves the previous export on frame and post-encode failures", (t) => {
  const dir = sandbox(t);
  const windows = process.platform === "win32";
  execFileSync(windows ? "py" : "python3", [...(windows ? ["-3"] : []), "-B", "-c", `
import json, sys, wave
from pathlib import Path
from types import SimpleNamespace
from PIL import Image
sys.path.insert(0, sys.argv[1])
import launch

launch.W, launch.H = 32, 18
out = Path("test.mp4")
def audio(path, design, frames, fps):
    with wave.open(str(path), "wb") as wav:
        wav.setparams((1, 2, 24000, 0, "NONE", ""))
        wav.writeframes(bytes(2 * 24000 * frames // fps))

def picture(frame):
    return Image.new("RGB", (32, 18), "red")

story = SimpleNamespace(frames=3, fps=30, samples=[0, 2], picture=picture,
                        art=SimpleNamespace(design=None, sources={}))
launch.render(story, out, True, None)
assert not out.exists()
launch.render(story, out, False, audio)
def snapshot():
    return {p: p.read_bytes() for p in Path(".").iterdir()}
good = snapshot()
assert len(good) == 4 and good[out]
story.picture = lambda frame: picture(frame) if not frame else Image.new("RGB", (1, 1))
try:
    launch.render(story, out, False, audio)
    raise AssertionError("bad frame accepted")
except ValueError as error:
    assert "Frame 1" in str(error)
assert snapshot() == good
story.picture = lambda frame: Image.new("RGB", (32, 18), "blue")
try:
    launch.render(story, out, False, lambda path, *_: path.write_bytes(b"invalid audio"))
    raise AssertionError("encoder failure ignored")
except (RuntimeError, BrokenPipeError):
    pass
assert snapshot() == good
story.art.sources = {"bad": Path("photo.jpg")}
Path("photo.jpg.json").write_text("invalid")
try:
    launch.render(story, out, False, audio)
    raise AssertionError("bad credits accepted")
except json.JSONDecodeError:
    pass
Path("photo.jpg.json").unlink()
assert snapshot() == good
`, path.join(videoRoot, "src")], { cwd: dir, stdio: "pipe" });
});
