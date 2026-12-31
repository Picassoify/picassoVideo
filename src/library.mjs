import fs from "node:fs";
import path from "node:path";
import { spawnSync } from "node:child_process";
import { resolveDesign, videoRoot } from "./paths.mjs";

const kinds = ["ui", "svg", "font", "icon", "texture", "knowledge", "spec", "video", "sfx", "video-asset", "lut", "inspiration"];

export function library(query, kind, limit = 6, root = resolveDesign()) {
  if (kind && !kinds.includes(kind)) throw new Error(`--kind: ${kinds.join(", ")}`);
  const words = query.toLowerCase().match(/[\p{L}\p{N}]+/gu);
  if (!words || !Number.isInteger(limit) || limit < 1 || limit > 30) {
    throw new Error("usage: library <terms> [--kind ui|svg|...] [--limit 1..30]");
  }
  const assets = JSON.parse(fs.readFileSync(path.join(root, "catalog", "assets.json"), "utf8"));
  const results = [];
  for (const a of assets) {
    const group = a.kind === "snippet" ? a.id.split(":")[1] : a.kind;
    const snippet = a.kind === "snippet" || a.kind === "ui" || a.kind === "svg" || a.hasDist;
    if (kind && kind !== group) continue;
    if (!a.path || /(^|[\\/])discouragement([\\/]|$)/i.test(a.path)) continue;
    const name = a.title || a.name || a.family || a.path;
    const title = name.toLowerCase();
    const text = [title, a.path, a.description, a.look, ...(a.tags || [])].join(" ").toLowerCase();
    const hits = words.filter(word => text.includes(word));
    if (!hits.length) continue;
    const score = 10 * hits.length + hits.filter(word => title.includes(word)).length;
    const file = path.resolve(root, a.path);
    if (path.relative(root, file).startsWith("..") || !fs.existsSync(file)) continue;
    const openRel = a.open || (snippet && a.hasDist ? `${a.path}/dist/index.html` : a.path);
    const open = path.resolve(root, openRel);
    const result = {
      kind: group,
      name,
      path: file,
      open: path.relative(root, open).startsWith("..") ? file : open,
      description: a.description || a.title || name,
      look: a.look || a.description || a.title || name,
      score,
    };
    if (snippet) {
      const files = (a.files || []).filter(f => /\/(src|dist)\/[^/]+\.(js|ts|css|scss|html|svg|jsx|tsx)$/i.test(f));
      result.sources = files.slice(0, 8).map(f => path.resolve(root, f))
        .filter(f => !path.relative(file, f).startsWith("..") && fs.existsSync(f));
      result.reuse = "Read sources. Extract the mechanism. Rebuild with this project's copy, type, and color. Do not paste demo chrome.";
    }
    if (a.notes) result.notes = path.resolve(root, a.notes);
    if (a.licenseName) result.license = a.licenseName;
    results.push(result);
  }
  results.sort((a,b) => b.score - a.score || a.name.localeCompare(b.name));
  return { query, matches: results.length, results: results.slice(0,limit) };
}

export function doctor(job = null) {
  if (job && !["proxy","verify","revision","render"].includes(job)) throw new Error("doctor --job proxy|verify|revision|render");
  const review = ["proxy","verify","revision"].includes(job);
  const checks = {};
  function check(name, fn) {
    try {
      checks[name] = { ok: true, detail: fn() };
    } catch (error) {
      checks[name] = { ok: false, detail: error.message };
    }
  }
  function run(command, args) {
    const r = spawnSync(command, args, { encoding: "utf8", timeout: 20000 });
    if (r.status !== 0) throw r.error || new Error(r.stderr.trim() || `${command} failed`);
    return r.stdout;
  }
  check("node", () => {
    if (Number(process.versions.node.split(".")[0]) < 18) throw new Error("Use Node 18 or newer");
    return process.version;
  });
  check("python", () => {
    const win = process.platform === "win32";
    return run(win ? "py" : "python3", [...(win ? ["-3"] : []), "-c",
      review ? (job==="revision" ? "import cv2, numpy; " : "") + "import sys; assert sys.version_info >= (3,10); print(sys.version.split()[0])" :
      `import sys, cv2, numpy, PIL
from PIL import features
if sys.version_info < (3,10): raise RuntimeError("Python 3.10+ required")
if not features.check("webp"): raise RuntimeError("Pillow needs WebP")
print(sys.version.split()[0], "OpenCV", cv2.__version__, "NumPy", numpy.__version__, "Pillow", PIL.__version__)`]).trim();
  });
  check("ffprobe", () => run("ffprobe", ["-version"]).split(/\r?\n/)[0]);
  check("ffmpeg", () => {
    const needed=[];
    if (!review || job==="proxy") needed.push([run("ffmpeg", ["-hide_banner","-encoders"]), ["libx264","aac"]]);
    const filters=job==="revision" ? ["scale"] : ["showinfo","astats","ebur128"];
    if (job==="proxy") filters.push("scale");
    if (!review) filters.push("drawtext");
    needed.push([run("ffmpeg", ["-hide_banner","-filters"]), filters]);
    for (const [text, names] of needed) {
      for (const name of names) if (!new RegExp(`\\b${name}\\b`).test(text)) throw new Error(`Missing FFmpeg ${name}`);
    }
    return run("ffmpeg", ["-version"]).split(/\r?\n/)[0];
  });
  if (review) return {ok:Object.values(checks).every(c=>c.ok),job,checks};
  check("playwright", () => {
    const win = process.platform === "win32";
    try {
      return run(win ? "py" : "python3", [...(win ? ["-3"] : []), "-c", "import playwright; print('playwright ready for capture, use, and stage')"]).trim();
    } catch {
      return "optional: install Playwright and Chromium for capture, use, and stage";
    }
  });
  check("design", () => {
    const root = resolveDesign();
    for (const item of ["catalog/assets.json", "fonts/manrope/Manrope[wght].ttf",
      "videoEssentials/videoSfx/effects/click.mp3"]) fs.accessSync(path.join(root,item), fs.constants.R_OK);
    return root;
  });
  let master = null;
  try {
    const designMaster = path.join(resolveDesign(), "videoDemo", "renders", "picasso-launch-v8.mp4");
    if (fs.existsSync(designMaster)) master = designMaster;
  } catch {}
  if (!master) {
    const local = path.join(videoRoot,"scratch","renders","picasso-launch-v8.mp4");
    if (fs.existsSync(local)) master = local;
  }
  return { ok: Object.values(checks).every(c => c.ok), checks, approvedReference: master };
}
