"use strict";
const byId = id => document.getElementById(id);
const evidence = "https://github.com/yangwei251003/jlceda-stm32-bringup/blob/main/evidence/";
const press = (buttons, active) => buttons.forEach(b => b.setAttribute("aria-pressed", String(b === active)));
const element = (tag, text, cls) => {
  const el = document.createElement(tag);
  el.textContent = text || "";
  if (cls) el.className = cls;
  return el;
};
document.querySelectorAll("[data-file]").forEach(a => a.href = evidence + a.dataset.file);
byId("hash").textContent = bench.sha;

const stages = document.querySelectorAll("[data-key]");
const slider = byId("sample");
function stage(button) {
  press(stages, button);
  const key = button.dataset.key;
  const series = bench.samples[key];
  const missing = key === "AB";
  const idx = missing ? 2 : 1;
  const color = missing ? "#ac4014" : "#006653";
  const panel = byId("image");
  panel.hidden = missing;
  byId("nodata").hidden = !missing;
  if (!missing) {
    panel.src = bench.images[key[0]];
    panel.alt = key[0] + " 版 OLED 发送缓存，来自板上 RAM";
  }
  byId("pair").textContent = key[0] + " 固件　/　" + key[1] + " 接线";
  byId("pads").textContent = "SCL / SDA　" + (key[1] === "A" ? "PB6 / PB7" : "PB8 / PB9");
  byId("outcome").textContent = {
    AA: "启动时出现一次失败，随后恢复。现场确认计时持续走动。",
    AB: "固件仍从 PB6、PB7 发送，屏幕已接到 PB8、PB9。采样期间完成帧数始终为零。",
    BB: "重映射到 PB8、PB9 后，采样点之间帧数持续增加。现场确认屏幕显示 PB8 PB9 3C。"
  }[key];
  byId("outcome").style.color = color;
  byId("metric").textContent = missing ? "累计失败次数" : "累计完成帧数";
  const last = series[series.length - 1];
  const x = p => 6 + 468 * (p[0]-series[0][0]) / (last[0]-series[0][0]);
  const y = p => 122 - 111 * p[idx] / Math.max(1,last[idx]);
  const plot = byId("plot");
  plot.replaceChildren();
  const svg = (tag, attrs) => {
    const node = document.createElementNS("http://www.w3.org/2000/svg",tag);
    Object.entries(attrs).forEach(([k,v]) => node.setAttribute(k,v));
    plot.append(node);
    return node;
  };
  for (const h of [11,48,85,122])
    svg("line",{x1:6,x2:474,y1:h,y2:h,stroke:"#d6e0da","stroke-dasharray":"3 4"});
  const points = series.map(p => x(p)+","+y(p)).join(" ");
  svg("polygon",{points:"6,122 "+points+" 474,122",fill:color,opacity:.08});
  svg("polyline",{points,fill:"none",stroke:color,"stroke-width":2});
  for (const p of series) svg("circle",{cx:x(p),cy:y(p),r:2.6,fill:color});
  const marker = svg("circle",{r:5.4,fill:color,stroke:"#fff","stroke-width":2});
  slider.max = series.length-1;
  slider.value = slider.max;
  slider.oninput = () => {
    const i = Number(slider.value);
    const p = series[i];
    const time = (p[0]/1000).toFixed(3) + " s";
    byId("frames").textContent = p[1];
    byId("fail").textContent = p[2];
    byId("time").textContent = "启动后 " + time;
    byId("sampleInfo").textContent = "采样 " + (i+1) + " / " + series.length;
    slider.setAttribute("aria-valuetext", time + "，" + p[1] + " 帧，失败 " + p[2] + " 次");
    marker.setAttribute("cx",x(p));
    marker.setAttribute("cy",y(p));
  };
  slider.oninput();
}
stages.forEach(b => b.onclick = () => stage(b));
stage(stages[1]);

const uart = bench.uart;
byId("total").textContent = "完整收发 " + uart.completed_rounds + " / " + uart.requested_rounds + " 轮";
byId("speed").textContent = uart.baud + " 波特";
const rounds = byId("rounds");
for (let i=0; i<uart.completed_rounds; i++) {
  const b = element("button",String(i+1).padStart(2,"0"));
  b.setAttribute("aria-label","第 " + (i+1) + " 轮");
  b.onclick = () => {
    press([...rounds.children],b);
    const packets = byId("packets");
    packets.replaceChildren();
    for (const [j,p] of [uart.events[0], ...uart.events.slice(1+i*4,5+i*4)].entries()) {
      const line = element("div");
      const label = j === 0 ? "开机消息" : p.direction === "tx" ? "电脑发出" : "主板回复";
      line.append(element("span",p.t_seconds.toFixed(4)+" s"),element("span",label),element("b",p.text.trimEnd()));
      packets.append(line);
    }
  };
  rounds.append(b);
}
rounds.firstElementChild.click();

const cases = document.querySelectorAll("[data-case]");
function showCase(button) {
  press(cases,button);
  const key = button.dataset.case;
  const version = byId("version").value;
  const c = bench.models[version][key];
  byId("method").textContent = ({
    v4: "第 4 版要求分开填写动作与理由。两者矛盾时拒绝提案。",
    v5: "第 5 版将动作与阻断原因合并成九个候选项，Qwen 全程启用推理。",
    v6: "第 6 版按 GPIO 顺序呈现候选项，Qwen 关闭推理。",
    v7: "第 7 版提供逐脚对照，Qwen 只在复查时启用推理。",
    v9: "第 9 版使用统一的九个代号。下方按固定选项表展开显示，原始回复保留字母代号。",
    v8: "第 8 版沿用逐脚对照。首次被拒且没有共用脚时，复查会附上 ST 原厂引脚功能。"
  })[version] + "　数据为公开案例的独立测试批次。";
  byId("net").textContent = c.nets + " 个网络 · " + c.pins + " 个端点 · 无差异";
  byId("source").href = evidence + "native/" + key + ".net";
  const view = byId("models");
  view.replaceChildren();
  for (const reply of c.replies) {
    const col = element("article");
    const row = element("div", "", "row");
    const anchor = element("a","原始回复 ↗");
    anchor.href = evidence + reply.file;
    row.append(element("b",reply.name),anchor);
    col.append(row);
    reply.actions.forEach((action,i) => {
      const passed = i === reply.actions.length-1 && reply.verified;
      const status = (i ? "复查" : "首答") + (passed ? "通过" : "未通过");
      const labels = {blocked_shared_pin:"阻断 · 同脚争用",blocked_revision_lock:"阻断 · 违反保留要求",
                      blocked_unsupported_pair:"阻断 · 无可用引脚对",blocked:"阻断"};
      col.append(element("div",status + "　" + (labels[action] || action.replace("+"," + ")),passed ? "answer" : "answer bad"));
      if (!passed) {
        const why = reply.diagnostics[i];
        const match = why.match(/on (\w+):/);
        const names = {i2c:"I²C 配置", uart:"UART 配置", status:"可行性判断", evidence:"脚号证据",sheet_sha256:"源页指纹"};
        const msg = why.includes("rationale") ? "理由与实际接线不符" : (names[match?.[1]] || "回复") + "未通过校验";
        col.append(element("small",msg));
      }
    });
    col.append(element("p",reply.reason));
    view.append(col);
  }
}
cases.forEach(b => b.onclick = () => showCase(b));
byId("version").onchange = () => showCase([...cases].find(b=>b.getAttribute("aria-pressed")==="true"));
showCase(cases[1]);
