"use strict";

// Geometry and library decoding use the pinned official MIT reader. Only the
// selected schematic page is read. This tool never opens an editor session.
const fs = require("node:fs");
const path = require("node:path");
const crypto = require("node:crypto");
const {readSheet, sheetNetlist} = require("./vendor/netlist");

const sha = (bytes) => crypto.createHash("sha256").update(bytes).digest("hex");

function fail(message) { throw new Error(message); }

function readIndex(indexPath, requested) {
  const index = fs.realpathSync(indexPath);
  if (path.extname(index).toLowerCase() !== ".eprj3") fail("Expected an .eprj3 index");
  const root = path.dirname(index);
  const bytes = fs.readFileSync(index);
  const data = JSON.parse(bytes.toString("utf8").replace(/^\uFEFF/, ""));
  if (data.format !== "folder" || !data.profile) fail("Unsupported .eprj3 index format");
  const sheets = Object.values(data.profile.sheets || {}).map(sheet => {
    const sch = data.profile.schematics[sheet.schematic_uuid];
    if (!sch || !sch.name || !sheet.title) fail("Incomplete schematic index");
    for (const part of [sch.name, sheet.title]) {
      if (part === ".." || part.includes("/") || part.includes("\\"))
        fail("Invalid schematic path component");
    }
    return {name: sch.name + "/" + sheet.title, uuid: sheet.uuid,
      file: path.join(root, "sch", sch.name, sheet.title + ".esch2")};
  });
  const targets = requested ? sheets.filter(s => s.name === requested) : sheets;
  if (targets.length !== 1) fail("Select exactly one --sheet from: " + sheets.map(s=>s.name).join(", "));
  const page = targets[0];
  const file = fs.realpathSync(page.file);
  const relative = path.relative(root, file);
  if (relative.startsWith("..") || path.isAbsolute(relative)) fail("Schematic outside project");
  return {index, root, page, file, projectHash: sha(bytes), relative: relative.split(path.sep).join("/")};
}

function inspect(indexPath, requested) {
  const {index, page, file, projectHash, relative} = readIndex(indexPath, requested);
  const bytes = fs.readFileSync(file);
  const docs = readSheet(file);
  if (docs.main.docType !== "SCH_PAGE" || docs.main.uuid !== page.uuid)
    fail("Schematic page identity does not match the project index");
  const owners = new Map();
  const docLabels = new Map();
  for (const doc of docs.docs) {
    const meta = doc.records.find(r => r.type === "META");
    docLabels.set(doc.uuid, meta?.body?.title || "");
  }
  const lines = bytes.toString("utf8").replace(/^\uFEFF/, "").split(/\r?\n/);
  let isPage = false;
  const sourceLines = new Map();
  for (let i=0; i < lines.length; i++) {
    if (!lines[i].trim()) continue;
    const split = lines[i].indexOf("||");
    if (split < 1 || !lines[i].endsWith("|")) fail("Malformed EDA record on line " + (i+1));
    const h = JSON.parse(lines[i].slice(0,split));
    const payload = lines[i].slice(split+2,-1);
    if (h.type === "DOCHEAD") isPage = JSON.parse(payload).docType === "SCH_PAGE";
    if (isPage && h.type === "COMPONENT") sourceLines.set(h.id,i+1);
  }
  for (const r of docs.main.records) {
    if (r.type !== "ATTR" || !r.body?.parentId) continue;
    const id = r.body.parentId;
    if (!owners.has(id)) owners.set(id,{});
    const o=owners.get(id);
    o[r.body.key] = r.body.value;
  }
  const parts = [];
  for (const record of docs.main.records.filter(r=>r.type==="COMPONENT")) {
    const a = owners.get(record.id) || {};
    if (!a.Designator) continue;
    if (record.body?.isMirror) fail("Mirrored component on selected page requires native netlist verification");
    parts.push({ref:a.Designator, label:a.Name || "", symbol:docLabels.get(a.Symbol)||"",
      device:docLabels.get(a.Device)||"", footprint:a.FootprintName||docLabels.get(a.Footprint)||"",
      line:sourceLines.get(record.id)});
  }
  const netlist = sheetNetlist(file);
  const nets=netlist.nets.map(n=>({name:n.name,pins:n.pins.map(p=>({ref:p.ref,num:String(p.num),name:p.name}))}));
  if (sha(fs.readFileSync(index)) !== projectHash || sha(fs.readFileSync(file)) !== sha(bytes))
    fail("Project changed during extraction. Save and retry.");
  return {schema:1,index:path.basename(index),index_sha256:projectHash,sheet:page.name,
    file:relative,sheet_sha256:sha(bytes),wire_count:netlist.wireCount,parts,nets};
}

try {
  console.log(JSON.stringify(inspect(process.argv[2],process.argv[3])));
} catch (error) {
  console.error(error.message);
  process.exitCode=2;
}
