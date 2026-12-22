import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { resolveDesign, scratchDir, videoRoot } from "./paths.mjs";

function run(cmd, args, cwd) {
  const result = spawnSync(cmd, args, { cwd, encoding: "utf8", stdio: "pipe" });
  if (result.status !== 0) {
    throw new Error(`${cmd} ${args.join(" ")}\n${result.error || result.stderr || result.stdout}`);
  }
  return result.stdout;
}

// Keep filter inputs local and publish only a completed, nonempty output.
function encode(out, inputs) {
  const parent = path.resolve(path.dirname(out));
  fs.mkdirSync(parent, { recursive: true });
  const work = fs.mkdtempSync(path.join(parent, ".encode-"));
  try {
    const file = `output${path.extname(out)}`;
    run("ffmpeg", ["-v", "error", "-nostdin", "-xerror", "-abort_on", "empty_output",
      ...inputs(work), file], work);
    const staged = path.join(work, file);
    if (!fs.statSync(staged).size) throw new Error(`Empty FFmpeg output: ${out}`);
    fs.renameSync(staged, out);
    return { out };
  } finally {
    fs.rmSync(work, { recursive: true, force: true });
  }
}

function fontFile() {
  const design = resolveDesign();
  const manrope = path.join(design, "fonts", "manrope", "Manrope[wght].ttf");
  if (fs.existsSync(manrope)) return manrope;
  throw new Error("Manrope font missing from picassoDesign/fonts");
}

export function python(script, args) {
  const windows = process.platform === "win32";
  return run(windows ? "py" : "python3", [
    ...(windows ? ["-3"] : []), path.join(videoRoot, "src", script), ...args,
  ]);
}

export function pythonStatus(script, args) {
  const windows = process.platform === "win32";
  const cmd = windows ? "py" : "python3";
  const argv = [...(windows ? ["-3"] : []), path.join(videoRoot, "src", script), ...args];
  return spawnSync(cmd, argv, { encoding: "utf8", stdio: "pipe" });
}

export function renderMatchcut({ plan, out, preview = false, work }) {
  work ??= scratchDir("matchcut", path.parse(out).name);
  const edit = JSON.parse(fs.readFileSync(plan,"utf8").replace(/^\uFEFF/,""));
  const options = [];
  if (!edit.canvas && !["title","subtitle","credit"].every(k=>edit[k]==="")) {
    const grotesk = path.join(resolveDesign(),"fonts","spacegrotesk","SpaceGrotesk[wght].ttf");
    options.push("--font",fs.existsSync(grotesk) ? grotesk : fontFile());
  }
  if (Array.isArray(edit.shots) && edit.shots.slice(1).some(s => s?.click)) {
    options.push("--click",path.join(resolveDesign(),"videoEssentials","videoSfx","effects","click.mp3"));
  }
  return JSON.parse(python("matchcut.py", [
    "--plan", plan, "--work", work, "--out", out,
    ...options,
    ...(preview ? ["--preview"] : []),
  ]));
}

export function renderTitle({ text, out, seconds = 1.6, size = 1080, fps = 25 }) {
  return encode(out, (work) => {
    fs.copyFileSync(fontFile(), path.join(work, "font.ttf"));
    fs.writeFileSync(path.join(work, "title.txt"), text, "utf8");
    return [
      "-f", "lavfi", "-i", `color=c=black:s=${size}x${size}:d=${seconds}:r=${fps}`,
      "-vf", "drawtext=fontfile=font.ttf:textfile=title.txt:expansion=none:fontcolor=white:fontsize=72:x=(w-text_w)/2:y=(h-text_h)/2",
      "-c:v", "libx264", "-pix_fmt", "yuv420p",
    ];
  });
}

export function concatVideos(files, out) {
  return encode(out, (work) => {
    const lines = files.map((file) => {
      const absolute = path.resolve(file).split(path.sep).join("/");
      if (/[\r\n]/.test(absolute)) throw new Error("Invalid newline in video path");
      if (!fs.statSync(file).isFile()) throw new Error(`Not a video file: ${file}`);
      return `file '${absolute.replace(/'/g, "'\\''")}'`;
    });
    fs.writeFileSync(path.join(work, "files.txt"), lines.join("\n"));
    return ["-f", "concat", "-safe", "0", "-i", "files.txt", "-c", "copy"];
  });
}

export function probeVideo(file) {
  const info = JSON.parse(run("ffprobe", [
    "-v", "error", "-select_streams", "V:0", "-show_entries",
    "stream=duration,width,height,r_frame_rate:format=duration", "-of", "json", path.resolve(file),
  ]));
  const stream = info.streams?.[0];
  if (!stream) throw new Error(`No video stream: ${file}`);
  const duration = [stream.duration, info.format?.duration].map(Number)
    .find((value) => Number.isFinite(value) && value > 0);
  if (!duration) throw new Error(`Unknown video duration: ${file}`);
  return { ...stream, duration };
}

export function extractSheet(video, out, { rows = 4, width = 180, duration = probeVideo(video).duration } = {}) {
  const count = 6 * rows;
  // Sample the whole stream, including subsecond clips. Pad any timestamp rounding gap.
  return encode(out, () => [
    "-i", path.resolve(video), "-map", "0:V:0",
    "-vf", `setpts=PTS-STARTPTS,fps=${count}/${duration}:eof_action=pass,scale=${width}:-1,tpad=stop_mode=clone:stop=${count - 1},tile=6x${rows}`,
    "-frames:v", "1", "-update", "1",
  ]);
}
