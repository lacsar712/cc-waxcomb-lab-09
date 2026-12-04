/* 蜂巢脾蜜检 · 标签封存 */
(function () {
  const api = "/api/labels";
  const title = "标签封存";
  async function refresh() {
    const rows = await WX.get(api);
    renderSealTable(document.getElementById("data-table"), rows.items || []);
    const sum = await WX.get(api + "/summary");
    document.getElementById("summary-box").textContent = JSON.stringify(sum, null, 2);
  }
  function renderSealTable(el, rows) {
    if (!el) return;
    if (!rows || !rows.length) { el.innerHTML = '<p class="muted">暂无数据</p>'; return; }
    const keys = ["id", "label_no", "fill_no", "batch_code", "status", "seal_reason_zh", "note"];
    const head = "<table><thead><tr>" + keys.map(k => `<th>${k === "seal_reason_zh" ? "封签闸" : k}</th>`).join("") + "<th>操作</th></tr></thead><tbody>";
    const body = rows.map(r => {
      const rejected = r.seal_reason_code === "reject_adulteration";
      const blocked = r.seal_allowed === false;
      const badge = blocked
        ? `<span class="chip warn">${r.seal_reason_code || "阻断"} · ${r.seal_reason_zh || ""}</span>`
        : (r.status === "已封存" ? '<span class="chip ok">已封存</span>' : '<span class="chip ok">可压封</span>');
      const canSeal = r.status !== "已封存" && r.status !== "作废";
      const btn = canSeal
        ? (rejected
            ? '<button type="button" disabled title="退蜜色谱禁封标签">压封（退蜜拦）</button>'
            : `<button type="button" data-seal-id="${r.id}">压封</button>`)
        : '<span class="muted">—</span>';
      return "<tr>" + keys.map(k => `<td>${k === "seal_reason_zh" ? badge : (r[k] ?? "")}</td>`).join("") + `<td>${btn}</td></tr>`;
    }).join("");
    el.innerHTML = head + body + "</tbody></table>";
    el.querySelectorAll("button[data-seal-id]").forEach(btn => {
      btn.onclick = async () => {
        try {
          await WX.post(`${api}/${btn.dataset.sealId}/seal`, {});
          WX.flash("封签已压（单轨写入）", false);
          await refresh();
        } catch (e) {
          WX.flash(e, true);
        }
      };
    });
  }
  function bind() {
    WX.wireChrome();
    document.getElementById("btn-refresh").onclick = () => refresh().catch((e) => WX.flash(e, true));
    document.getElementById("action-form").onsubmit = async (e) => {
      e.preventDefault();
      try {
        const fd = new FormData(e.target);
        const body = {};
        fd.forEach((v, k) => { body[k] = v; });
        await WX.post(api, body);
        WX.flash(title + "已写入", false);
        e.target.reset();
        await refresh();
      } catch (ex) {
        WX.flash(ex, true);
      }
    };
    document.getElementById("btn-cross").onclick = async () => {
      try {
        const shift = document.getElementById("cross-shift").value.trim();
        const out = await WX.get("/api/gate/snapshot?shift_no=" + encodeURIComponent(shift));
        document.getElementById("cross-out").textContent = JSON.stringify(out, null, 2);
        const readyBox = document.getElementById("readiness-box");
        if (readyBox) WX.renderReadiness(readyBox, out.readiness);
        renderSealDecision(shift);
      } catch (ex) {
        WX.flash(ex, true);
      }
    };
    document.getElementById("btn-decision").onclick = async () => {
      try {
        const shift = document.getElementById("cross-shift").value.trim();
        await renderSealDecision(shift);
      } catch (ex) {
        WX.flash(ex, true);
      }
    };
  }
  async function renderSealDecision(shift) {
    const box = document.getElementById("seal-decision-box");
    if (!box || !shift) return;
    const d = await WX.get("/api/gate/seal-decision?shift_no=" + encodeURIComponent(shift));
    const chip = d.allowed ? '<span class="chip ok">可压封</span>' : '<span class="chip warn">' + d.reason_code + " · " + d.reason_zh + "</span>";
    const adul = d.adulteration || {};
    box.innerHTML = chip +
      `<p class="muted">色谱引用：${adul.screen_no || "无"} / ${adul.status || "无档"} / ${adul.flag || ""}</p>`;
  }
  function start() {
    bind();
    setTimeout(async () => {
      try {
        await WX.boot(title);
        await refresh();
      } catch (e) {
        WX.flash(e, true);
      }
    }, 50);
  }
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start);
  } else {
    start();
  }
})();
