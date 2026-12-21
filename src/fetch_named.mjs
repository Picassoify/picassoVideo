import { downloadResult } from "./archive.mjs";
import { scratchDir } from "./paths.mjs";

const titles = process.argv.slice(2);
const dest = scratchDir("curated-archive");
const UA = "picassoVideo/0.1 (https://github.com/Picassoify/picassoVideo; local agent library)";

for (const title of titles) {
  const url = new URL("https://commons.wikimedia.org/w/api.php");
  url.searchParams.set("action", "query");
  url.searchParams.set("format", "json");
  url.searchParams.set("formatversion", "2");
  url.searchParams.set("titles", title.startsWith("File:") ? title : `File:${title}`);
  url.searchParams.set("prop", "imageinfo");
  url.searchParams.set("iiprop", "url|size|mime|extmetadata");
  url.searchParams.set("iiurlwidth", "1600");
  url.searchParams.set("iiextmetadatafilter", "LicenseShortName|Artist|ImageDescription|Credit|Attribution");
  const res = await fetch(url, { headers: { "User-Agent": UA, "Api-User-Agent": UA } });
  const data = await res.json();
  const page = data?.query?.pages?.[0];
  const info = page?.imageinfo?.[0];
  if (!info) {
    console.log(`MISSING ${title}`);
    continue;
  }
  const meta = info.extmetadata || {};
  const item = {
    provider: "wikimedia-commons",
    title: String(page.title || "").replace(/^File:/, ""),
    page: `https://commons.wikimedia.org/wiki/${encodeURIComponent(page.title || "")}`,
    url: info.url || "",
    thumb: info.thumburl || info.url || "",
    width: info.width || null,
    height: info.height || null,
    mime: info.mime || "",
    license: String(meta.LicenseShortName?.value || "").replace(/<[^>]*>/g, ""),
    artist: String(meta.Artist?.value || "").replace(/<[^>]*>/g, ""),
    description: String(meta.ImageDescription?.value || "").replace(/<[^>]*>/g, ""),
  };
  try {
    const saved = await downloadResult(item, dest);
    console.log(`SAVED ${saved.file}`);
  } catch (error) {
    console.log(`FAIL ${title}: ${error.message}`);
  }
  await new Promise((resolve) => setTimeout(resolve, 250));
}
