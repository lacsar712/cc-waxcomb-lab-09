/* 蜂巢脾蜜检 · 掺假筛查 */
(function () {
  const api = "/api/adulterations";
  const title = "掺假筛查";
  async function refresh() {
    const rows = await WX.get(api);
    renderScreenTable(document.getElementById("data-table"), rows.items || []);
    const sum = await WX.get(api + "/summary");
    document.getElementById("summary-box").textContent = JSON.stringify(sum, null, 2);
    loadRejected();
  }
  function renderScreenTable(el, rows) {
    if (!el) return;
    if (!rows || !rows.length) { el.innerHTML = '<p class="muted">暂无数据</p>'; return; }
    const keys = ["id", "screen_no", "shift_no", "flag", "status", "note"];
    const head = "<table><thead><tr>" + keys.map(k => `<th>${k}</th>`).join("") + "<th>色谱详情</th></tr></thead><tbody>";
    const body = rows.map(r => {
      const rejected = r.status === "退蜜";
      const cells = keys.map(k => {
        if (k !== "status") return `<td>${r[k] ?? ""}</td>`;
        const chip = rejected ? '<span class="chip warn">退蜜 · 禁封标签</span>'
          : (r.status === "可疑" || r.status === "未清" ? '<span class="chip warn">' + r.status + "</span>"
            : '<span class="chip ok">' + r.status + "</span>");
        return `<td>${chip}</td>`;
      }).join("");
      return `<tr>${cells}<td><button type="button" data-shift="${r.shift_no}">读档</button></td></tr>`;
    }).join("");
    el.innerHTML = head + body + "</tbody></table>";
    el.querySelectorAll("button[data-shift]").forEach(btn => {
      btn.onclick = () => loadByShift(btn.dataset.shift).catch(e => WX.flash(e, true));
    });
  }
  async function loadByShift(shift) {
    const box = document.getElementById("screen-detail-box");
    if (!box) return;
    const out = await WX.get(api + "/by-shift?shift_no=" + encodeURIComponent(shift));
    const item = out.item || {};
    box.textContent = JSON.stringify(item, null, 2);
    const note = document.getElementById("screen-detail-note");
    if (note) {
      note.textContent = item.status === "退蜜"
        ? "当前为退蜜档：标签激光台禁压封签（与可疑/未清开筛不同道）。"
        : "班次色谱档：" + (item.status || "无档");
    }
  }
  async function loadRejected() {
    const box = document.getElementById("rejected-box");
    if (!box) return;
    const out = await WX.get(api + "/rejected");
    const items = out.items || [];
    if (!items.length) { box.innerHTML = '<p class="muted">当前无退蜜裁片</p>'; return; }
    box.innerHTML = "<ul class='hint-list'>" + items.map(i =>
      `<li><span class="chip warn">退蜜</span> ${i.screen_no} · ${i.shift_no} · 禁封标签</li>`).join("") + "</ul>";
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
      } catch (ex) {
        WX.flash(ex, true);
      }
    };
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
