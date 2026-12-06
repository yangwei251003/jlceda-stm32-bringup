"use strict";

// EasyEDA V3 journals use (type,id), largest ticket, then smallest client.
// Preserve original file line numbers when passing a resolved snapshot to the upstream geometry reader.
function snapshot(bytes, pageUUID) {
  const documents = new Map();
  let doc, client;
  const lines = bytes.toString("utf8").replace(/^\uFEFF/, "").split(/\r?\n/);
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i], mark = line.indexOf("||");
    if (!line.trim()) continue;
    if (mark <= 0 || !line.endsWith("|")) throw Error("Malformed EDA record on line " + (i+1));
    const head = JSON.parse(line.slice(0, mark));
    const payload = line.slice(mark+2, -1);
    const body = payload ? JSON.parse(payload) : null;
    if (head.type === "DOCHEAD") {
      if (!body?.uuid || !body.docType) throw Error("Incomplete document header on line " + (i+1));
      const key = JSON.stringify([body.docType, body.uuid]);
      if (!documents.has(key)) documents.set(key, {head:line, info:body, records:new Map()});
      doc = documents.get(key);
      client = String(body.client || "");
      continue;
    }
    if (!doc) throw Error("Record before document header");
    if (head.type === "DELETE_DOC") throw Error("Whole-document tombstone: export the current page from the editor");
    if (typeof head.type !== "string" || head.id == null || !Number.isSafeInteger(head.ticket))
      throw Error("Incomplete record identity on line " + (i+1));
    const key = JSON.stringify([head.type,head.id]);
    const old = doc.records.get(key);
    const current = {line, n:i+1, head, payload, client, deleted:body == null || body === ""};
    if (!old || head.ticket > old.head.ticket || (head.ticket === old.head.ticket && client < old.client))
      doc.records.set(key,current);
    else if (head.ticket === old.head.ticket && client === old.client && payload !== old.payload)
      throw Error("Unresolved equal-clock record on line " + (i+1));
  }

  const content = [];
  const sourceLines = new Map();
  let pageFound = false;
  for (const item of documents.values()) {
    const page = item.info.docType === "SCH_PAGE";
    if (page && item.info.uuid !== pageUUID) continue;
    if (page) pageFound = true;
    content.push(item.head);
    for (const r of item.records.values()) {
      if (r.deleted) continue;
      content.push(r.line);
      if (page && r.head.type === "COMPONENT") sourceLines.set(r.head.id,r.n);
    }
  }
  if (!pageFound) throw Error("Schematic page identity does not match the project index");
  return {text:content.join("\n")+"\n", sourceLines};
}

module.exports = {snapshot};
