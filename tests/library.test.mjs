import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import os from "node:os";
import { library } from "../src/library.mjs";
import { downloadResult, searchCommons } from "../src/archive.mjs";

function sandbox(t) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(),"picasso-library-"));
  t.after(()=>fs.rmSync(dir,{recursive:true,force:true}));
  return dir;
}

test("mechanism search separates UI from SVG and never promotes negative references",t=>{
  const root = sandbox(t);
  fs.mkdirSync(path.join(root,"catalog"));
  const assets = ["ui","svg"].map(kind=>{
    const rel = `${kind}Snippets/${kind}/dial`;
    fs.mkdirSync(path.join(root,rel,"src"),{recursive:true});
    fs.writeFileSync(path.join(root,rel,"src/index.html"),"");
    return {kind:"snippet",name:"dial",id:`snippet:${kind}:dial`,path:rel,files:[`${rel}/src/index.html`]};
  });
  const bad = "videoInspiration/discouragement/dial.mp4";
  fs.mkdirSync(path.dirname(path.join(root,bad)),{recursive:true});
  fs.writeFileSync(path.join(root,bad),"");
  assets.push({kind:"video",name:"dial",path:bad});
  fs.writeFileSync(path.join(root,"catalog/assets.json"),JSON.stringify(assets));
  assert.equal(library("dial",null,8,root).matches,2);
  assert.equal(library("dial","video",8,root).matches,0);
  const results = library("dial","svg",8,root).results;
  assert.equal(results.length,1);
  assert.equal(results[0].sources[0],path.join(root,"svgSnippets/svg/dial/src/index.html"));
  assert.throws(()=>library("","ui",4,root));
});

test("Commons lookup keeps rights and downloads never replace similarly named files",async t=>{
  const dir = sandbox(t);
  const original = global.fetch;
  t.after(()=>{global.fetch=original;});
  const file = "https://upload.wikimedia.org/example.png";
  const imageinfo = [{url:file,mime:"image/png",width:32,height:32,
    extmetadata:{Artist:{value:"<b>A</b>"},LicenseUrl:{value:"https://example.org/license"}}}];
  global.fetch=async()=>Response.json({query:{pages:[{title:"File:bird.png.png",imageinfo}]}});
  const [item]=await searchCommons("bird",1);
  assert.equal(item.artist,"A");
  assert.equal(item.licenseUrl,"https://example.org/license");
  global.fetch=async()=>new Response("mock",{headers:{"content-type":"image/png"}});
  const first=await downloadResult(item,dir);
  assert.equal(first.file,path.join(dir,"bird.png"));
  assert.equal((await downloadResult(item,dir)).file,first.file);
  const next=await downloadResult({...item,url:"https://upload.wikimedia.org/other.png"},dir);
  assert.notEqual(first.file,next.file);
  global.fetch=async()=>new Response("error",{headers:{"content-type":"text/html"}});
  await assert.rejects(downloadResult({...item,title:"error.png"},dir),/bitmap/);
});
