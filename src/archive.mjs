import fs from "node:fs";
import path from "node:path";
import { scratchDir } from "./paths.mjs";

const UA = "picassoVideo/0.1 (https://github.com/Picassoify/picassoVideo; local agent library)";

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function stripHtml(value) {
  return String(value || "")
    .replace(/<[^>]*>/g, "")
    .replace(/\s+/g, " ")
    .trim();
}

async function request(url, json = false) {
  for (let attempt=0; attempt<3; attempt++) {
    const res = await fetch(url, { headers: { "User-Agent": UA, "Api-User-Agent": UA },
      signal: AbortSignal.timeout(20000) });
    const data = json && res.ok ? await res.json() : null;
    if (res.ok && !data?.error) return json ? data : res;
    const message = data?.error?.info || data?.error?.code || `HTTP ${res.status}`;
    const transient = res.status === 429 || res.status >= 500 || /busy|timeout|maxlag/i.test(message);
    const seconds = Number(res.headers.get("retry-after")) || 2 ** attempt;
    if (!transient || attempt === 2 || seconds > 15) throw new Error(`Commons: ${message}`);
    await sleep(1000*seconds);
  }
}

export async function searchCommons(query, limit = 8) {
  if (!query.trim() || !Number.isInteger(limit) || limit<1 || limit>50) throw new Error("Check query and limit (1..50)");
  const url = new URL("https://commons.wikimedia.org/w/api.php");
  url.searchParams.set("action", "query");
  url.searchParams.set("format", "json");
  url.searchParams.set("formatversion", "2");
  url.searchParams.set("generator", "search");
  url.searchParams.set("gsrnamespace", "6");
  url.searchParams.set("gsrlimit", String(limit));
  url.searchParams.set("gsrsearch", `${query} filetype:bitmap`);
  url.searchParams.set("prop", "imageinfo");
  url.searchParams.set("iiprop", "url|size|mime|extmetadata");
  url.searchParams.set("iiurlwidth", "1600");
  url.searchParams.set(
    "iiextmetadatafilter",
    "LicenseShortName|LicenseUrl|Artist|ImageDescription|Credit|Attribution"
  );

  let data;
  try {
    data = await request(url,true);
  } catch (error) {
    if (!/busy|timeout|maxlag/i.test(error.message)) throw error;
    // Commons' filename index remains available during full-text outages.
    for (const param of ["gsrnamespace","gsrlimit","gsrsearch"]) url.searchParams.delete(param);
    url.searchParams.set("generator","allimages");
    url.searchParams.set("gaiprefix",query.trim());
    url.searchParams.set("gailimit",String(limit));
    data = await request(url,true);
    if (!data.query?.pages?.length) throw error;
    console.error("Commons search busy. Showing filename-prefix matches only.");
  }
  const pages = data?.query?.pages || [];
  return pages
    .slice()
    .sort((a, b) => (a.index || 0) - (b.index || 0))
    .map((page) => {
      const info = page.imageinfo?.[0] || {};
      const meta = info.extmetadata || {};
      return {
        provider: "wikimedia-commons",
        title: String(page.title || "").replace(/^File:/, ""),
        page: `https://commons.wikimedia.org/wiki/${encodeURIComponent(page.title || "")}`,
        url: info.url || "",
        thumb: info.thumburl || info.url || "",
        width: info.width || null,
        height: info.height || null,
        mime: info.mime || "",
        license: stripHtml(meta.LicenseShortName?.value),
        licenseUrl: stripHtml(meta.LicenseUrl?.value),
        artist: stripHtml(meta.Artist?.value),
        description: stripHtml(meta.ImageDescription?.value),
      };
    })
    .filter((item) => item.url && /^image\/(jpeg|png|webp|tiff)$/i.test(item.mime));
}

export async function downloadResult(item, destDir = scratchDir("archive")) {
  fs.mkdirSync(destDir, { recursive: true });
  const sourceUrl = item.url && (item.width || 0) <= 2400 ? item.url : item.thumb || item.url;
  const ext = path.extname(new URL(sourceUrl).pathname) || ".jpg";
  const safe = item.title.replace(/(\.(jpe?g|webp|png|tiff?))+$/i,"")
    .replace(/[^a-zA-Z0-9._-]+/g, "-").slice(0, 80) || "image";
  let file = path.join(destDir, `${safe}${ext}`);
  for (let i=2; fs.existsSync(file) || fs.existsSync(`${file}.json`); i++) {
    if (fs.existsSync(`${file}.json`) && fs.existsSync(file)) {
      const prior = JSON.parse(fs.readFileSync(`${file}.json`,"utf8"));
      if (prior.url === item.url && fs.statSync(file).size > 0) return {...prior,file};
    }
    file = path.join(destDir,`${safe}-${i}${ext}`);
  }
  const res = await request(sourceUrl);
  if (!/^image\/(jpeg|png|webp|tiff)\b/i.test(res.headers.get("content-type") || "")) {
    throw new Error(`Expected a bitmap for ${item.title}`);
  }
  const buf = Buffer.from(await res.arrayBuffer());
  if (!buf.length) throw new Error(`Empty image for ${item.title}`);
  fs.writeFileSync(file, buf, { flag:"wx" });
  const sidecar = {
    ...item,
    file,
    downloadedAt: new Date().toISOString(),
  };
  fs.writeFileSync(`${file}.json`, JSON.stringify(sidecar, null, 2));
  return sidecar;
}
