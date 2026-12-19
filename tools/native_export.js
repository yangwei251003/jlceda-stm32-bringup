const {project, schematic, page} = __CLI__.args;
if (!eda.sys_Environment.isClient()) throw Error("desktop session required");
// A headless instance may have no sidebar tree. Wait for the actual project
// identity and page list, then require both editor readiness barriers below.
let p;
for (let n=0; n<25; n++) {
    p = await eda.dmt_Project.getCurrentProjectInfo();
    if (p?.friendlyName === project && p.uuid) break;
    await new Promise(resolve=>setTimeout(resolve,200));
}
if (!p || p.friendlyName !== project) throw Error("unexpected project: " + p?.friendlyName);
let sheets;
for (let i=0; i<15; i++) {
    sheets = await eda.dmt_Schematic.getAllSchematicsInfo();
    if (sheets?.some(s=>s.name===schematic && s.page?.length)) break;
    await new Promise(resolve=>setTimeout(resolve,200));
}
const candidates = (sheets || []).filter(x => x.name === schematic && x.parentProjectUuid === p.uuid);
if (candidates.length !== 1) throw Error("ambiguous schematic");
const pages = (candidates[0].page || []).filter(x => x.name === page);
if (pages.length !== 1 || candidates[0].page.length !== 1) throw Error("requires one sheet in the schematic");
const tab = await eda.dmt_EditorControl.openDocument(pages[0].uuid);
if (!tab || !await eda.dmt_EditorControl.waitForDocumentReady(tab, 25000)) throw Error("sheet not loaded");
const active = await eda.dmt_SelectControl.getCurrentDocumentInfo();
if (active?.documentType !== EDMT_EditorDocumentType.SCHEMATIC_PAGE || active.uuid !== pages[0].uuid || active.parentProjectUuid !== p.uuid) throw Error("wrong active sheet");
const state = await eda.sch_Document.waitForAllDocsConsistent({ timeoutMs: 25000 });
if (!state.ok) throw Error("schematic is not consistent");
const file = await eda.sch_ManufactureData.getNetlistFile("verify", ESYS_NetlistType.PROTEL2);
if (!file?.size) throw Error("native export is empty");
const content = await file.text();
return {project:p.friendlyName, schematic, page, version:eda.sys_Environment.getEditorCurrentVersion(), size:file.size, content};