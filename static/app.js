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

const toastEl = $("toast");
let toastTimer = null;

function showToast(msg) {
  toastEl.textContent = msg;
  toastEl.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toastEl.classList.remove("show"), 2600);
}

async function copyText(str, okMsg = "已复制到剪贴板") {
  if (!str) {
    showToast("暂无可复制内容");
    return;
  }
  try {
    await navigator.clipboard.writeText(str);
    showToast(okMsg);
  } catch (_) {
    const tmp = document.createElement("textarea");
    tmp.value = str;
    document.body.appendChild(tmp);
    tmp.select();
    document.execCommand("copy");
    tmp.remove();
    showToast(okMsg);
  }
}

/* ==================== TAB SWITCHING & THEME ==================== */
function switchTab(name) {
  const isMaker = name === "maker";
  $("tab-maker").classList.toggle("active", isMaker);
  $("tab-furigana").classList.toggle("active", !isMaker);
  $("view-maker").classList.toggle("hidden", !isMaker);
  $("view-furigana").classList.toggle("hidden", isMaker);
  localStorage.setItem("ygo-furigana-tab", name);
}

$("tab-maker").addEventListener("click", () => switchTab("maker"));
$("tab-furigana").addEventListener("click", () => switchTab("furigana"));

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

/* ==================== SHARED CUSTOM FURIGANA DICT ==================== */
let customDict = {};
const dictListEl = $("dict-list");
const dictCountEl = $("dict-count");
const dictKeyEl = $("dict-key");
const dictValEl = $("dict-val");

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
    if (makerState.packRaw) {
      await convertLoadedPack(makerState.selectedIdx);
    }
  }
}

function renderDict() {
  const keys = Object.keys(customDict);
  dictCountEl.textContent = String(keys.length);
  dictListEl.innerHTML = "";
  if (keys.length === 0) {
    dictListEl.innerHTML =
      '<div class="dict-empty">当前还没有自定义振假名词条。可为 DIY 汉字或卡名设置指定注音，保存后即时生效。</div>';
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
      showToast(`已删除注音词条「${k}」`);
    });

    item.append(kSpan, arrow, vSpan, del);
    dictListEl.appendChild(item);
  }
}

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
  showToast(`已保存注音词条「${k}」`);
});

function renderReviewAlerts(container, fallbackHits, unknownKanji) {
  const fb = fallbackHits || [];
  const unk = unknownKanji || [];
  if (fb.length === 0 && unk.length === 0) {
    container.classList.add("hidden");
    container.innerHTML = "";
    return;
  }
  container.classList.remove("hidden");
  container.innerHTML = "";

  if (fb.length > 0) {
    const row = document.createElement("div");
    row.className = "alert-row alert-warn";
    row.innerHTML = "<strong>常规单字推断（点击可加入振假名词典）：</strong>";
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
    container.appendChild(row);
  }

  if (unk.length > 0) {
    const row = document.createElement("div");
    row.className = "alert-row alert-err";
    row.innerHTML = "<strong>未识别汉字（常见于尚未译为日文的中文卡名，或点击添加到词典）：</strong>";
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
    container.appendChild(row);
  }
}

/* ==================== CN -> JP ARCHETYPE NAME MAP ==================== */
let cn2jpNames = {};
const cn2jpListEl = $("cn2jp-list");
const cn2jpCountEl = $("cn2jp-count");
const cn2jpKeyEl = $("cn2jp-key");
const cn2jpValEl = $("cn2jp-val");

async function loadCn2JpDict() {
  try {
    const resp = await fetch("/api/cn2jp-dict");
    const data = await resp.json();
    if (data.ok) {
      cn2jpNames = data.names || {};
      renderCn2JpDict();
    }
  } catch (_) {}
}

async function persistCn2JpDict() {
  const resp = await fetch("/api/cn2jp-dict", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ names: cn2jpNames }),
  });
  const data = await resp.json();
  if (data.ok) {
    cn2jpNames = data.names || {};
    renderCn2JpDict();
    if (makerState.packRaw) {
      await convertLoadedPack(makerState.selectedIdx);
    }
  }
}

function renderCn2JpDict() {
  const keys = Object.keys(cn2jpNames);
  cn2jpCountEl.textContent = String(keys.length);
  cn2jpListEl.innerHTML = "";
  if (keys.length === 0) {
    cn2jpListEl.innerHTML = '<div class="dict-empty">暂无字段译名映射。</div>';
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
    vSpan.textContent = cn2jpNames[k];
    vSpan.style.cursor = "pointer";
    vSpan.title = "点击编辑";
    vSpan.addEventListener("click", () => {
      cn2jpKeyEl.value = k;
      cn2jpValEl.value = cn2jpNames[k];
      cn2jpValEl.focus();
    });

    const del = document.createElement("button");
    del.type = "button";
    del.className = "dict-del";
    del.title = "删除映射";
    del.textContent = "×";
    del.addEventListener("click", async () => {
      delete cn2jpNames[k];
      await persistCn2JpDict();
      showToast(`已删除映射「${k}」`);
    });

    item.append(kSpan, arrow, vSpan, del);
    cn2jpListEl.appendChild(item);
  }
}

$("cn2jp-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const k = cn2jpKeyEl.value.trim();
  const v = cn2jpValEl.value.trim();
  if (!k || !v) {
    showToast("请填写中文字段名和日文译名");
    return;
  }
  cn2jpNames[k] = v;
  cn2jpKeyEl.value = "";
  cn2jpValEl.value = "";
  await persistCn2JpDict();
  showToast(`已保存字段映射「${k} → ${v}」`);
});

/* ==================== TAB 1: DIY STUDIO -> CARDMAKER JSON ==================== */
const makerState = {
  packs: [],
  defaultExportDir: "",
  packName: "",
  packRaw: null,
  cards: [],
  selectedIdx: 0,
  cardOverrides: {}, // idx -> { template_policy? }
};

let cardEditTimer = null;

function getMakerOptions() {
  return {
    template_policy: $("template-policy").value,
    per_char: $("m-opt-per-char").checked,
    annotate_abbrevs: $("m-opt-abbrevs").checked,
    annotate_quotes: $("m-opt-quotes").checked,
    annotate_lp: $("m-opt-lp").checked,
  };
}

async function initStudioPacks() {
  try {
    const resp = await fetch("/api/studio-packs");
    const data = await resp.json();
    if (!data.ok) return;
    makerState.packs = (data.packs || []).filter((p) => p.card_count > 0);
    makerState.defaultExportDir = data.default_export_dir || "";

    const sel = $("studio-pack-select");
    sel.innerHTML = "";
    if (makerState.packs.length === 0) {
      const opt = document.createElement("option");
      opt.value = "";
      opt.textContent = "未检测到工坊卡包（可点击右侧导入 JSON）";
      sel.appendChild(opt);
      $("maker-card-list").innerHTML = '<div class="dict-empty">请导入工坊卡包 JSON 文件。</div>';
      return;
    }
    for (const p of makerState.packs) {
      const opt = document.createElement("option");
      opt.value = p.pack_name;
      opt.textContent = `${p.pack_name}（${p.card_count} 张）`;
      sel.appendChild(opt);
    }
    const savedPack = localStorage.getItem("ygo-maker-pack");
    if (savedPack && makerState.packs.some((p) => p.pack_name === savedPack)) {
      sel.value = savedPack;
    }
    await loadSelectedStudioPack();
  } catch (err) {
    showToast("读取工坊卡包列表失败");
  }
}

async function loadSelectedStudioPack() {
  const name = $("studio-pack-select").value;
  if (!name) return;
  localStorage.setItem("ygo-maker-pack", name);
  const resp = await fetch(`/api/studio-pack?name=${encodeURIComponent(name)}`);
  const data = await resp.json();
  if (!data.ok) {
    showToast(data.error || "读取卡包失败");
    return;
  }
  makerState.packName = data.pack.pack_name || name;
  makerState.packRaw = data.pack;
  makerState.cardOverrides = {};
  if (makerState.defaultExportDir) {
    const sep = makerState.defaultExportDir.includes("\\") ? "\\" : "/";
    $("export-dir-input").value = `${makerState.defaultExportDir}${sep}${makerState.packName}`;
  }
  await convertLoadedPack(0);
}

async function convertLoadedPack(keepIdx = 0) {
  if (!makerState.packRaw) return;
  const resp = await fetch("/api/convert-pack", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      pack: makerState.packRaw,
      pack_name: makerState.packName,
      ...getMakerOptions(),
    }),
  });
  const data = await resp.json();
  if (!data.ok) {
    showToast(data.error || "转换卡包失败");
    return;
  }
  makerState.cards = data.cards || [];
  const idx = Math.min(Math.max(0, keepIdx), Math.max(0, makerState.cards.length - 1));
  makerState.selectedIdx = idx;
  renderMakerCardList();
  renderSelectedCard();
}

function renderMakerCardList() {
  const listEl = $("maker-card-list");
  $("maker-card-count").textContent = String(makerState.cards.length);
  listEl.innerHTML = "";
  if (makerState.cards.length === 0) {
    listEl.innerHTML = '<div class="dict-empty">卡包中没有卡片。</div>';
    return;
  }

  makerState.cards.forEach((c, idx) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "maker-card-item" + (idx === makerState.selectedIdx ? " active" : "");

    const hasWarn = (c.unknown_kanji && c.unknown_kanji.length > 0) || (c.fallback_hits && c.fallback_hits.length > 0);
    btn.innerHTML = `
      <div class="mci-top">
        <span class="mci-name"></span>
        <span class="mci-code"></span>
      </div>
      <div class="mci-meta">
        <span class="mci-tag">${c.category}</span>
        <span class="mci-tag">${c.template_label}</span>
        ${hasWarn ? '<span class="mci-tag mci-tag-warn">待核对</span>' : ""}
      </div>
    `;
    btn.querySelector(".mci-name").textContent = c.maker_json.name || c.cn_name;
    btn.querySelector(".mci-code").textContent = c.cardpack;
    btn.addEventListener("click", () => {
      makerState.selectedIdx = idx;
      renderMakerCardList();
      renderSelectedCard();
    });
    listEl.appendChild(btn);
  });
}

function renderSelectedCard() {
  const c = makerState.cards[makerState.selectedIdx];
  if (!c) {
    $("maker-empty-state").classList.remove("hidden");
    $("maker-card-editor").classList.add("hidden");
    return;
  }
  $("maker-empty-state").classList.add("hidden");
  $("maker-card-editor").classList.remove("hidden");

  const mj = c.maker_json;
  $("ed-badge-id").textContent = `密码 ${mj.cardpass}`;
  $("ed-badge-cat").textContent = c.category;
  $("ed-badge-tpl").textContent = c.template_label;
  if (mj.card_type === 0) {
    if (mj.call_way === 7) {
      const linkVal = (mj.link_status || []).filter(Boolean).length;
      $("ed-badge-stats").textContent = `${mj.attribute} · ATK ${mj.ATK} · LINK-${linkVal}`;
    } else {
      $("ed-badge-stats").textContent = `${mj.attribute} ★${mj.level} · ATK ${mj.ATK} / DEF ${mj.DEF}`;
    }
  } else {
    $("ed-badge-stats").textContent = `mt_type=${mj.mt_type}`;
  }

  $("ed-name").value = mj.name || "";
  $("ed-cardpack").value = mj.cardpack || "";
  $("ed-tpl-override").value = makerState.cardOverrides[makerState.selectedIdx]?.template_policy || "";
  $("ed-cn-text").value = c.cn_desc || "";
  $("ed-jp-text").value = c.jp_text || "";
  $("ed-ann-text").value = c.annotated_text || "";
  $("ed-ruby-preview").innerHTML = c.ruby_html || "";

  const isPend = Boolean(c.studio_card && (Number(c.studio_card.type) & 0x1000000));
  $("ed-pend-section").classList.toggle("hidden", !isPend);
  if (isPend) {
    $("ed-jp-pend").value = c.jp_pend_text || "";
    $("ed-ann-pend").value = c.annotated_pend_text || "";
  }

  renderReviewAlerts($("ed-review-alerts"), c.fallback_hits, c.unknown_kanji);
}

async function reconvertCurrentCard(overrides = {}) {
  const idx = makerState.selectedIdx;
  const cur = makerState.cards[idx];
  if (!cur) return;

  const opts = getMakerOptions();
  const tplOverride = $("ed-tpl-override").value;
  if (tplOverride) {
    makerState.cardOverrides[idx] = { template_policy: tplOverride };
  } else {
    delete makerState.cardOverrides[idx];
  }

  const studioCard = { ...cur.studio_card, desc: $("ed-cn-text").value };
  const payload = {
    card: studioCard,
    pack_name: makerState.packName,
    index: cur.index || idx + 1,
    template_policy: tplOverride || opts.template_policy,
    per_char: opts.per_char,
    annotate_abbrevs: opts.annotate_abbrevs,
    annotate_quotes: opts.annotate_quotes,
    annotate_lp: opts.annotate_lp,
    custom_name: $("ed-name").value,
    custom_cardpack: $("ed-cardpack").value,
    ...overrides,
  };

  const resp = await fetch("/api/convert-card", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await resp.json();
  if (!data.ok) {
    showToast(data.error || "更新卡片失败");
    return;
  }
  const updated = data.card;
  updated.studio_card = studioCard;
  updated.index = cur.index || idx + 1;
  makerState.cards[idx] = updated;
  renderMakerCardList();
  renderSelectedCard();
}

$("studio-pack-select").addEventListener("change", loadSelectedStudioPack);
$("btn-reload-pack").addEventListener("click", loadSelectedStudioPack);
$("pack-file-input").addEventListener("change", async (e) => {
  const file = e.target.files?.[0];
  if (!file) return;
  try {
    const raw = JSON.parse(await file.text());
    if (!raw || !Array.isArray(raw.cards)) {
      showToast("该 JSON 不是有效的工坊卡包格式（缺少 cards 数组）");
      return;
    }
    makerState.packName = raw.pack_name || file.name.replace(/\.json$/i, "");
    makerState.packRaw = raw;
    makerState.cardOverrides = {};
    if (makerState.defaultExportDir) {
      const sep = makerState.defaultExportDir.includes("\\") ? "\\" : "/";
      $("export-dir-input").value = `${makerState.defaultExportDir}${sep}${makerState.packName}`;
    }
    await convertLoadedPack(0);
    showToast(`已导入本地卡包「${makerState.packName}」（${raw.cards.length} 张）`);
  } catch (err) {
    showToast("解析 JSON 文件失败");
  } finally {
    e.target.value = "";
  }
});

for (const id of ["template-policy", "m-opt-per-char", "m-opt-abbrevs", "m-opt-quotes", "m-opt-lp"]) {
  $(id).addEventListener("change", () => convertLoadedPack(makerState.selectedIdx));
}

$("ed-tpl-override").addEventListener("change", () => {
  reconvertCurrentCard({ custom_jp_text: $("ed-jp-text").value });
});

$("ed-name").addEventListener("input", () => {
  const c = makerState.cards[makerState.selectedIdx];
  if (!c) return;
  c.maker_json.name = $("ed-name").value;
  c.filename = `${($("ed-name").value || c.cn_name || "card").replace(/[\\/:*?"<>|]+/g, "_")}.json`;
  renderMakerCardList();
});

$("ed-cardpack").addEventListener("input", () => {
  const c = makerState.cards[makerState.selectedIdx];
  if (!c) return;
  c.maker_json.cardpack = $("ed-cardpack").value;
  c.cardpack = $("ed-cardpack").value;
  renderMakerCardList();
});

$("ed-jp-text").addEventListener("input", () => {
  clearTimeout(cardEditTimer);
  cardEditTimer = setTimeout(() => {
    reconvertCurrentCard({ custom_jp_text: $("ed-jp-text").value });
  }, 180);
});

$("ed-ann-text").addEventListener("input", () => {
  clearTimeout(cardEditTimer);
  cardEditTimer = setTimeout(async () => {
    const c = makerState.cards[makerState.selectedIdx];
    if (!c) return;
    const text = $("ed-ann-text").value;
    c.annotated_text = text;
    c.maker_json.effect_text = text;
    const resp = await fetch("/api/preview", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    });
    const data = await resp.json();
    if (data.ok) {
      c.ruby_html = data.ruby_html;
      $("ed-ruby-preview").innerHTML = data.ruby_html;
    }
  }, 150);
});

$("ed-jp-pend").addEventListener("input", () => {
  clearTimeout(cardEditTimer);
  cardEditTimer = setTimeout(() => {
    reconvertCurrentCard({
      custom_jp_text: $("ed-jp-text").value,
      custom_jp_pend_text: $("ed-jp-pend").value,
    });
  }, 180);
});

$("ed-ann-pend").addEventListener("input", () => {
  const c = makerState.cards[makerState.selectedIdx];
  if (!c) return;
  c.annotated_pend_text = $("ed-ann-pend").value;
  c.maker_json.lb_text = $("ed-ann-pend").value;
});

$("btn-retranslate-card").addEventListener("click", async () => {
  await reconvertCurrentCard({});
  showToast("已重新翻译并注音");
});

$("btn-copy-effect").addEventListener("click", () => copyText($("ed-ann-text").value, "已复制注音文本"));

$("btn-copy-json").addEventListener("click", () => {
  const c = makerState.cards[makerState.selectedIdx];
  if (!c) return;
  copyText(JSON.stringify(c.maker_json), "已复制单卡制卡器 JSON");
});

$("btn-download-json").addEventListener("click", () => {
  const c = makerState.cards[makerState.selectedIdx];
  if (!c) return;
  const byId = $("m-opt-name-by-id").checked;
  const fname = byId
    ? `${c.maker_json.cardpass}.json`
    : `${(c.maker_json.name || c.cn_name || "card").replace(/[\\/:*?"<>|]+/g, "_")}.json`;
  const blob = new Blob([JSON.stringify(c.maker_json)], { type: "application/json;charset=utf-8" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = fname;
  a.click();
  URL.revokeObjectURL(a.href);
  showToast(`已下载 ${fname}`);
});

$("btn-export-folder").addEventListener("click", async () => {
  if (!makerState.cards.length) {
    showToast("当前没有可导出的卡片");
    return;
  }
  const resp = await fetch("/api/export-folder", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      pack_name: makerState.packName,
      output_dir: $("export-dir-input").value.trim(),
      name_by_id: $("m-opt-name-by-id").checked,
      cards: makerState.cards,
    }),
  });
  const data = await resp.json();
  if (!data.ok) {
    showToast(data.error || "导出失败");
    return;
  }
  showToast(`✅ 已导出 ${data.count} 张 JSON 到 ${data.output_dir}`);
});

$("btn-export-zip").addEventListener("click", async () => {
  if (!makerState.cards.length) {
    showToast("当前没有可导出的卡片");
    return;
  }
  const resp = await fetch("/api/export-zip", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      pack_name: makerState.packName,
      name_by_id: $("m-opt-name-by-id").checked,
      cards: makerState.cards,
    }),
  });
  if (!resp.ok) {
    showToast("打包下载失败");
    return;
  }
  const blob = await resp.blob();
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `${makerState.packName || "DIY"}-cardmaker-json.zip`;
  a.click();
  URL.revokeObjectURL(a.href);
  showToast(`📦 已下载 ${makerState.packName} 整包 ZIP`);
});

/* ==================== TAB 2: STANDALONE FURIGANA TOOL ==================== */
const inputEl = $("input-text");
const outputEl = $("output-text");
const previewEl = $("ruby-preview");
const statsEl = $("stats-bar");
const alertsEl = $("review-alerts");
let debounceTimer = null;

function getFuriganaOptions() {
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
      body: JSON.stringify({ text, ...getFuriganaOptions() }),
    });
    const data = await resp.json();
    if (!data.ok) return;
    outputEl.value = data.text;
    previewEl.innerHTML = data.ruby_html;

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
    renderReviewAlerts(alertsEl, data.fallback_hits, data.unknown_kanji);
  } catch (_) {}
}

inputEl.addEventListener("input", () => {
  clearTimeout(debounceTimer);
  debounceTimer = setTimeout(runAnnotate, 120);
});

outputEl.addEventListener("input", () => {
  clearTimeout(debounceTimer);
  debounceTimer = setTimeout(async () => {
    const text = outputEl.value;
    if (!text.trim()) return;
    const resp = await fetch("/api/preview", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    });
    const data = await resp.json();
    if (data.ok) previewEl.innerHTML = data.ruby_html;
  }, 120);
});

for (const optId of ["opt-per-char", "opt-abbrevs", "opt-quotes", "opt-lp", "opt-width"]) {
  $(optId).addEventListener("change", runAnnotate);
}

$("btn-copy").addEventListener("click", () => copyText(outputEl.value));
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

/* ==================== INIT ==================== */
switchTab(localStorage.getItem("ygo-furigana-tab") || "maker");
loadDict();
loadCn2JpDict();
initStudioPacks();
