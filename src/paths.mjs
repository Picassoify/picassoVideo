import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

export const videoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");

function existsDir(p) {
  try {
    return fs.statSync(p).isDirectory();
  } catch {
    return false;
  }
}

export function resolveDesign() {
  if (process.env.PICASSO_DESIGN) {
    if (!existsDir(process.env.PICASSO_DESIGN)) throw new Error(`Invalid PICASSO_DESIGN: ${process.env.PICASSO_DESIGN}`);
    return path.resolve(process.env.PICASSO_DESIGN);
  }
  const sibling = path.resolve(videoRoot, "..", "picassoDesign");
  if (existsDir(sibling)) return sibling;
  let dir = process.cwd();
  for (let i = 0; i < 8; i++) {
    const candidate = path.join(dir, "picassoDesign");
    if (existsDir(candidate)) return candidate;
    const parent = path.dirname(dir);
    if (parent === dir) break;
    dir = parent;
  }
  throw new Error("picassoDesign not found. Set PICASSO_DESIGN.");
}

export function scratchDir(...parts) {
  const dir = path.join(videoRoot, "scratch", ...parts);
  fs.mkdirSync(dir, { recursive: true });
  return dir;
}

export function demoRoot() {
  try {
    const design = resolveDesign();
    const demo = path.join(design, "videoDemo");
    if (existsDir(demo)) return demo;
  } catch {
    // Fall through to local scratch for older checkouts.
  }
  return scratchDir();
}
