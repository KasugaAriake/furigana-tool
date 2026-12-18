const SAMPLE_LINK =
  "Lモンスターを含むサイバース族モンスター2体以上\n" +
  "このカード名の②の効果は1ターンに1度しか使用できない。" +
  "①：このカードの攻撃力はL素材としたLモンスターのリンクマーカーの数合計×700アップする。" +
  "②：このカードがL召喚した場合、フィールドのカード1枚を対象として発動できる。そのカードを除外する。" +
  "③：このカードがフィールドから離れた場合に除外する。";

const SAMPLE_OCG =
  "サイバース族チューナー＋チューナー以外のモンスター1体以上\n" +
  "このカード名の①②の効果はそれぞれ1ターンに1度しか使用できない。\n" +
  "①：自分・相手ターンに、魔法・罠カードが発動した時、自分の墓地から雷族または獣族モンスター1体を除外して発動できる。その発動を無効にし破壊する。\n" +
  "②：このカードが表側表示で存在する限り、相手モンスターが攻撃宣言する度に、自分のEXデッキからS・X・Lモンスター1体を墓地へ送る事ができる。その後、裏側守備表示モンスター1体を持ち主の手札に戻す。";

const $ = (id) => document.getElementById(id);

const inputEl = $("input-text");
const outputEl = $("output-text");
const previewEl = $("ruby-preview");
const statsEl = $("stats-bar");
const alertsEl = $("review-alerts");
const dictListEl = $("dict-list");
const dictCountEl = $("dict-count");
const dictKeyEl = $("dict-key");
const dictValEl = $("dict-val");
const toastEl = $("toast");

let customDict = {};
let debounceTimer = null;
let toastTimer = null;

function showToast(msg) {
  toastEl.textContent = msg;
  toastEl.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toastEl.classList.remove("show"), 2000);
}

function getOptions() {
  return {
    per_char: $("opt-per-char").checked,
    annotate_abbrevs: $("opt-abbrevs").checked,
    annotate_quotes: $("opt-quotes").checked,
    annotate_lp: $("opt-lp").checked,
    normalize_width: $("opt-width").checked,
  };
}

async function runAnnotate() {
  const text = inputEl.value;
  if (!text.trim()) {
    outputEl.value = "";
    previewEl.innerHTML =
      '<span class="placeholder-text">输入日文效果文本后，这里会以实体卡效果栏样式实时显示振假名预览。</span>';
    statsEl.innerHTML = "";
    alertsEl.classList.add("hidden");
    alertsEl.innerHTML = "";
    return;
  }

  try {
    const resp = await fetch("/api/annotate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, ...getOptions() }),
    });
    const data = await resp.json();
    if (!data.ok) {
      showToast(data.error || "注音失败");
      return;
    }
    outputEl.value = data.text;
    previewEl.innerHTML = data.ruby_html;
    renderStatsAndAlerts(data);
  } catch (err) {
    showToast("连接本地服务失败，请确认 server.py 正在运行");
  }
}

async function refreshPreviewOnly() {
  const text = outputEl.value;
  if (!text.trim()) {
    previewEl.innerHTML =
      '<span class="placeholder-text">输入日文效果文本后，这里会以实体卡效果栏样式实时显示振假名预览。</span>';
    return;
  }
  try {
    const resp = await fetch("/api/preview", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    });
    const data = await resp.json();
    if (data.ok) {
      previewEl.innerHTML = data.ruby_html;
    }
  } catch (_) {}
}

function renderStatsAndAlerts(data) {
  const s = data.stats || {};
  const ygoHits = (s.ygo_dict || 0) + (s.ygo_single || 0);
  const pills = [];
  if (ygoHits > 0) pills.push(`<span class="stat-pill">YGO 词典: ${ygoHits}</span>`);
  if (s.abbrev > 0) pills.push(`<span class="stat-pill">缩写: ${s.abbrev}</span>`);
  if (s.custom > 0) pills.push(`<span class="stat-pill">自定义: ${s.custom}</span>`);
  if (s.preserved > 0) pills.push(`<span class="stat-pill">保留已有: ${s.preserved}</span>`);
  if (s.fallback > 0) pills.push(`<span class="stat-pill stat-pill-warn">常规推断: ${s.fallback}</span>`);
  if (s.unknown > 0) pills.push(`<span class="stat-pill stat-pill-err">未识别: ${s.unknown}</span>`);
  statsEl.innerHTML = pills.join("");

  const fb = data.fallback_hits || [];
  const unk = data.unknown_kanji || [];
  if (fb.length === 0 && unk.length === 0) {
    alertsEl.classList.add("hidden");
    alertsEl.innerHTML = "";
    return;
  }

  alertsEl.classList.remove("hidden");
  alertsEl.innerHTML = "";

  if (fb.length > 0) {
    const row = document.createElement("div");
    row.className = "alert-row alert-warn";
    row.innerHTML = "<strong>常规单字推断（点击可加入自定义词典）：</strong>";
    for (const item of fb) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "kanji-chip";
      btn.textContent = `${item.kanji} (${item.reading})`;
      btn.addEventListener("click", () => {
        dictKeyEl.value = item.kanji;
        dictValEl.value = `[${item.kanji}(${item.reading})]`;
        dictValEl.focus();
      });
      row.appendChild(btn);
    }
    alertsEl.appendChild(row);
  }

  if (unk.length > 0) {
    const row = document.createElement("div");
    row.className = "alert-row alert-err";
    row.innerHTML = "<strong>未识别汉字（点击添加到自定义词典）：</strong>";
    for (const ch of unk) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "kanji-chip";
      btn.textContent = ch;
      btn.addEventListener("click", () => {
        dictKeyEl.value = ch;
        dictValEl.value = `[${ch}()]`;
        dictValEl.focus();
      });
      row.appendChild(btn);
    }
    alertsEl.appendChild(row);
  }
}

async function loadDict() {
  try {
    const resp = await fetch("/api/custom-dict");
    const data = await resp.json();
    if (data.ok) {
      customDict = data.entries || {};
      renderDict();
    }
  } catch (_) {}
}

async function persistDict() {
  const resp = await fetch("/api/custom-dict", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ entries: customDict }),
  });
  const data = await resp.json();
  if (data.ok) {
    customDict = data.entries || {};
    renderDict();
    runAnnotate();
  }
}

function renderDict() {
  const keys = Object.keys(customDict);
  dictCountEl.textContent = String(keys.length);
  dictListEl.innerHTML = "";
  if (keys.length === 0) {
    dictListEl.innerHTML =
      '<div class="dict-empty">当前还没有自定义词条。可以直接添加自定义字段或特殊卡名读音，保存后即时生效。</div>';
    return;
  }

  for (const k of keys) {
    const item = document.createElement("div");
    item.className = "dict-item";

    const kSpan = document.createElement("span");
    kSpan.className = "dict-item-key";
    kSpan.textContent = k;

    const arrow = document.createElement("span");
    arrow.className = "dict-item-arrow";
    arrow.textContent = "→";

    const vSpan = document.createElement("span");
    vSpan.className = "dict-item-val";
    vSpan.textContent = customDict[k];
    vSpan.title = "点击编辑";
    vSpan.style.cursor = "pointer";
    vSpan.addEventListener("click", () => {
      dictKeyEl.value = k;
      dictValEl.value = customDict[k];
      dictValEl.focus();
    });

    const del = document.createElement("button");
    del.type = "button";
    del.className = "dict-del";
    del.title = "删除词条";
    del.textContent = "×";
    del.addEventListener("click", async () => {
      delete customDict[k];
      await persistDict();
      showToast(`已删除「${k}」`);
    });

    item.append(kSpan, arrow, vSpan, del);
    dictListEl.appendChild(item);
  }
}

function scheduleAnnotate() {
  clearTimeout(debounceTimer);
  debounceTimer = setTimeout(runAnnotate, 120);
}

inputEl.addEventListener("input", scheduleAnnotate);
outputEl.addEventListener("input", () => {
  clearTimeout(debounceTimer);
  debounceTimer = setTimeout(refreshPreviewOnly, 120);
});

for (const optId of ["opt-per-char", "opt-abbrevs", "opt-quotes", "opt-lp", "opt-width"]) {
  $(optId).addEventListener("change", runAnnotate);
}

$("btn-copy").addEventListener("click", async () => {
  if (!outputEl.value) {
    showToast("暂无可复制内容");
    return;
  }
  try {
    await navigator.clipboard.writeText(outputEl.value);
    showToast("已复制到剪贴板");
  } catch (_) {
    outputEl.select();
    document.execCommand("copy");
    showToast("已复制到剪贴板");
  }
});

$("btn-strip").addEventListener("click", async () => {
  const src = inputEl.value || outputEl.value;
  if (!src) return;
  const resp = await fetch("/api/strip", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text: src }),
  });
  const data = await resp.json();
  if (data.ok) {
    inputEl.value = data.text;
    runAnnotate();
    showToast("已还原为纯文本并重新注音");
  }
});

$("btn-clear").addEventListener("click", () => {
  inputEl.value = "";
  runAnnotate();
  inputEl.focus();
});

$("btn-sample-link").addEventListener("click", () => {
  inputEl.value = SAMPLE_LINK;
  runAnnotate();
});

$("btn-sample-ocg").addEventListener("click", () => {
  inputEl.value = SAMPLE_OCG;
  runAnnotate();
});

$("dict-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const k = dictKeyEl.value.trim();
  const v = dictValEl.value.trim();
  if (!k || !v) {
    showToast("请填写日文词条和注音内容");
    return;
  }
  customDict[k] = v;
  dictKeyEl.value = "";
  dictValEl.value = "";
  await persistDict();
  showToast(`已保存自定义词条「${k}」`);
});

// Theme toggle (light mode by default)
const themeBtn = $("btn-theme");
function applyTheme(theme) {
  if (theme === "dark") {
    document.documentElement.setAttribute("data-theme", "dark");
    themeBtn.textContent = "☀️ 亮色";
  } else {
    document.documentElement.removeAttribute("data-theme");
    themeBtn.textContent = "🌙 暗色";
  }
  localStorage.setItem("ygo-furigana-theme", theme);
}

applyTheme(localStorage.getItem("ygo-furigana-theme") || "light");
themeBtn.addEventListener("click", () => {
  const cur = document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";
  applyTheme(cur === "dark" ? "light" : "dark");
});

loadDict();
