"use strict";
/* 韻探し GitHub Pages版: 事前計算した静的索引を必要な分だけ読み込んで検索する。 */
(function () {
  const params = new URLSearchParams(location.search);
  // jsDelivr が混雑時に 403 を返すことがあるため、raw.githubusercontent を主にし、
  // 失敗時はもう一方へ切り替えながら数回リトライする。
  const DATA_BASES = params.get("data")
    ? [params.get("data")]
    : location.hostname.endsWith("github.io")
      ? [
          "https://raw.githubusercontent.com/ninnniku0811/-/main/pages-data",
          "https://cdn.jsdelivr.net/gh/ninnniku0811/-@main/pages-data",
        ]
      : ["pages-data"];

  // データの版数。データファイルを差し替えたら上げる（ブラウザ/CDNの古いキャッシュ対策）
  const DATA_VER = "20261130-2";

  // 短い音を5回以上くり返すだけの語（おらおらおら…・もしもしもし…等）は検索・韻探しとも表示しない
  // （3〜4回のくり返しや、意味のある言葉のくり返しは残す）
  function isJunkReading(red) {
    const ch = Array.from(red || "");
    const n = ch.length;
    for (const [p, mink] of [[1, 5], [2, 5], [3, 5]]) {
      let k = 0;
      while ((k + 1) * p <= n) {
        let ok = true;
        for (let j = 0; j < p; j++) if (ch[k * p + j] !== ch[j]) { ok = false; break; }
        if (!ok) break;
        k++;
      }
      if (k >= mink && n - k * p <= 2) return true;
    }
    return false;
  }

  const core = window.RhymeCore;
  const enc = new TextEncoder();
  const dec = new TextDecoder();
  const cache = new Map();

  function fnv1a(str) {
    let h = 0x811c9dc5;
    for (const b of enc.encode(str)) {
      h ^= b;
      h = Math.imul(h, 0x01000193) >>> 0;
    }
    return h >>> 0;
  }

  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  // 同時取得を絞る（バーストでCDNに制限されにくくする）
  let fetchInFlight = 0;
  const fetchWaiters = [];
  async function fetchGate() {
    if (fetchInFlight >= 10) await new Promise((r) => fetchWaiters.push(r));
    fetchInFlight++;
  }
  function fetchRelease() {
    fetchInFlight--;
    const next = fetchWaiters.shift();
    if (next) next();
  }

  async function fetchBuf(path) {
    if (cache.has(path)) return cache.get(path);
    const p = (async () => {
      let lastErr = null;
      for (let round = 0; round < 6; round++) {
        for (const base of DATA_BASES) {
          await fetchGate();
          try {
            const res = await fetch(`${base}/${path}?v=${DATA_VER}`);
            if (!res.ok) throw new Error(`${path}: HTTP ${res.status}`);
            return await res.arrayBuffer();
          } catch (e) {
            lastErr = e;
          } finally {
            fetchRelease();
          }
        }
        if (round < 5) await sleep(400 * (round + 1));
      }
      throw lastErr || new Error(`${path}: fetch failed`);
    })();
    cache.set(path, p);
    p.catch(() => cache.delete(path));
    return p;
  }
  async function fetchText(path) {
    return dec.decode(await fetchBuf(path));
  }
  async function fetchU32(path) {
    return new Uint32Array(await fetchBuf(path));
  }

  // バイト範囲だけ取る（post.bin等の巨大ファイル用）。Range非対応のCDNが
  // 200で全文を返したら、全文をキャッシュに入れてそこから切り出す。
  const rangeCache = new Map();
  async function fetchRange(path, start, end) { // [start, end) バイト
    const ck = `${path}:${start}:${end}`;
    if (rangeCache.has(ck)) return rangeCache.get(ck);
    const p = (async () => {
      if (cache.has(path)) {
        const full = await cache.get(path);
        return new Uint8Array(full.slice(start, end));
      }
      let lastErr = null;
      for (let round = 0; round < 6; round++) {
        for (const base of DATA_BASES) {
          await fetchGate();
          try {
            const res = await fetch(`${base}/${path}?v=${DATA_VER}`, { headers: { Range: `bytes=${start}-${end - 1}` } });
            if (res.status === 206) return new Uint8Array(await res.arrayBuffer());
            if (res.status === 200) {
              const full = await res.arrayBuffer();
              if (!cache.has(path)) cache.set(path, Promise.resolve(full));
              return new Uint8Array(full.slice(start, end));
            }
            throw new Error(`${path}: HTTP ${res.status}`);
          } catch (e) {
            lastErr = e;
          } finally {
            fetchRelease();
          }
        }
        if (round < 5) await sleep(400 * (round + 1));
      }
      throw lastErr || new Error(`${path}: fetch failed`);
    })();
    rangeCache.set(ck, p);
    p.catch(() => { if (rangeCache.get(ck) === p) rangeCache.delete(ck); });
    return p;
  }
  // base_off.bin で kid の範囲を引き、base.bin のその部分だけを取る
  async function postingsSlice(base, kid) {
    const offBuf = await fetchRange(`${base}_off.bin`, kid * 4, kid * 4 + 8);
    const off = new Uint32Array(offBuf.buffer, offBuf.byteOffset, 2);
    const start = off[0], end = off[1];
    if (end <= start) return [];
    const buf = await fetchRange(`${base}.bin`, start * 4, end * 4);
    return Array.from(new Uint32Array(buf.buffer, buf.byteOffset, buf.byteLength / 4));
  }

  let meta = null;
  async function loadMeta() {
    if (!meta) meta = JSON.parse(await fetchText("meta.json"));
    return meta;
  }

  // ---- 単語表 ----
  const wordShardCache = new Map();
  async function getWord(id) {
    const m = await loadMeta();
    const shard = Math.floor(id / m.shardSize);
    if (!wordShardCache.has(shard)) {
      const p = fetchText(`words/w${String(shard).padStart(4, "0")}.txt`).then((t) =>
        t.split("\n").map((line) => {
          const tab = line.indexOf("\t");
          return tab < 0 ? [line, ""] : [line.slice(0, tab), line.slice(tab + 1)];
        })
      );
      p.catch(() => {
        if (wordShardCache.get(shard) === p) wordShardCache.delete(shard);
      });
      wordShardCache.set(shard, p);
    }
    const lines = await wordShardCache.get(shard);
    return lines[id % m.shardSize];
  }
  async function getWords(ids) {
    return Promise.all(ids.map((id) => getWord(id)));
  }

  // ---- 表記→単語ID (ハッシュ索引) ----
  async function lookupWordId(surface) {
    const h = fnv1a(surface);
    const shard = (h >>> 27).toString(16).padStart(2, "0");
    const arr = await fetchU32(`hash/h${shard}.bin`);
    const ids = [];
    // 二分探索で hash の範囲を探す
    let lo = 0, hi = arr.length / 2;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (arr[mid * 2] < h) lo = mid + 1; else hi = mid;
    }
    for (let i = lo; i < arr.length / 2 && arr[i * 2] === h; i++) ids.push(arr[i * 2 + 1]);
    for (const id of ids) {
      const [s] = await getWord(id);
      if (s === surface) return id;
    }
    return null;
  }

  // ---- ルール別索引 ----
  async function findKeyId(rl, key, kind) {
    // kind: "kh" (母音キー) or "hh" (分類タグ)
    const h = fnv1a(key);
    const shard = (h >>> 28).toString(16).padStart(2, "0");
    const arr = await fetchU32(`r${rl}/${kind}/${kind}${shard}.bin`);
    const cand = [];
    let lo = 0, hi = arr.length / 2;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (arr[mid * 2] < h) lo = mid + 1; else hi = mid;
    }
    for (let i = lo; i < arr.length / 2 && arr[i * 2] === h; i++) cand.push(arr[i * 2 + 1]);
    const m = await loadMeta();
    const per = m.keysPerShard;
    const dir = kind === "kh" ? "keys" : "hkeys";
    for (const kid of cand) {
      const shardTxt = await fetchText(`r${rl}/${dir}/k${String(Math.floor(kid / per)).padStart(4, "0")}.txt`);
      const lines = shardTxt.split("\n");
      if (lines[kid % per] === key) return kid;
    }
    return null;
  }

  async function postingsFor(rl, key) {
    const kid = await findKeyId(rl, key, "kh");
    if (kid === null) return [];
    return postingsSlice(`r${rl}/post`, kid);
  }
  async function hardPostingsFor(rl, key) {
    const m = await loadMeta();
    if (!m.hardKeyCount || !(m.hardKeyCount[rl] > 0)) return [];
    const kid = await findKeyId(rl, key, "hh");
    if (kid === null) return [];
    return postingsSlice(`r${rl}/hpost`, kid);
  }

  // collect_search_results の再現
  async function collectSearchResults(rl, key, queryPreRep) {
    const restrict = queryPreRep !== null && queryPreRep !== key;
    const results = []; // {id, word, red, hard:boolean}
    const seen = new Set();
    const ids = await postingsFor(rl, key);
    const entries = await getWords(ids);
    for (let i = 0; i < ids.length; i++) {
      const [word, red] = entries[i];
      if (restrict && core.extPreRepFRed(red, rl) !== queryPreRep) continue;
      if (isJunkReading(red)) continue;
      if (seen.has(ids[i])) continue;
      seen.add(ids[i]);
      results.push({ id: ids[i], word, red, hard: false });
    }
    if (!restrict) {
      const hids = await hardPostingsFor(rl, key);
      const hentries = await getWords(hids);
      for (let i = 0; i < hids.length; i++) {
        if (seen.has(hids[i])) continue;
        seen.add(hids[i]);
        const [word, red] = hentries[i];
        if (isJunkReading(red)) continue;
        results.push({ id: hids[i], word, red, hard: true });
      }
    }
    // 元実装は最後に読み長で安定ソート
    results.sort((a, b) => a.red.length - b.red.length);
    return results;
  }

  // ---- 検索UI ----
  const $ = (id) => document.getElementById(id);
  function selected(name) {
    return document.querySelector(`input[name="${name}"]:checked`).value;
  }

  async function doSearch() {
    const rl = Number(selected("rule"));
    const mode = selected("mode");
    const qu = $("query").value.trim();
    const status = $("search-status");
    const box = $("search-result");
    box.innerHTML = "";
    if (!qu) return;
    status.textContent = "検索中…";
    try {
      let key, preRep;
      if (rl === 5) {
        // こなおとし: 単語入力・母音入力とも同じ変換。キーがそのまま一致条件。
        if (mode === "word") {
          let red = null;
          const id = await lookupWordId(qu);
          if (id !== null) red = (await getWord(id))[1];
          if (red === null) red = qu;
          key = core.konaKey(red);
        } else {
          key = core.konaKey(qu);
        }
        preRep = key;
      } else if (mode === "word") {
        let red = null;
        const id = await lookupWordId(qu);
        if (id !== null) red = (await getWord(id))[1];
        if (red === null) red = core.prpApprox(qu);
        key = core.extFRed(red, rl, true);
        preRep = core.extPreRepFRed(red, rl);
      } else {
        const red = core.prpApprox(qu);
        key = core.extVwRuleFRed(red, rl, true);
        preRep = core.extVwPreRepFRed(red, rl);
      }
      const displayKey = preRep !== null && preRep !== key ? preRep : key;
      const res = await collectSearchResults(rl, key, preRep);
      status.textContent = "";
      const head = document.createElement("div");
      head.textContent = `検索キー: ${displayKey} ／ 一致件数: ${res.length}`;
      box.appendChild(head);
      if (!res.length) {
        const p = document.createElement("p");
        p.textContent = "一致する単語はありません。";
        box.appendChild(p);
        return;
      }
      const div = document.createElement("div");
      div.className = "result-box";
      const copyBtn = document.createElement("button");
      copyBtn.className = "copy-btn";
      copyBtn.textContent = "コピー";
      copyBtn.onclick = () => {
        navigator.clipboard.writeText(res.map((r) => r.word).join("\n"));
        copyBtn.textContent = "コピー済み";
        setTimeout(() => (copyBtn.textContent = "コピー"), 1200);
      };
      div.appendChild(copyBtn);
      const MAX = 1000;
      for (const r of res.slice(0, MAX)) {
        const d = document.createElement("div");
        if (r.hard) d.className = "word-hard";
        d.textContent = `${r.word}（${r.red}）`;
        div.appendChild(d);
      }
      if (res.length > MAX) {
        const p = document.createElement("div");
        p.textContent = `…ほか ${res.length - MAX} 件（表示は先頭 ${MAX} 件まで）`;
        div.appendChild(p);
      }
      box.appendChild(div);
    } catch (e) {
      status.innerHTML = `<span class="error">エラー: ${e.message}</span>`;
    }
  }

  // ---- 韻探しUI ----
  let finderGroups = []; // [key, count]
  let finderPage = 1;
  let finderIO = null;
  const PAGE_SIZE = 40;

  async function renderFinderPage() {
    const box = $("finder-result");
    box.innerHTML = "";
    const totalPages = Math.max(1, Math.ceil(finderGroups.length / PAGE_SIZE));
    finderPage = Math.min(finderPage, totalPages);
    const start = (finderPage - 1) * PAGE_SIZE;
    const pageGroups = finderGroups.slice(start, start + PAGE_SIZE);
    const rl = Number(selected("frule"));
    // ページ情報は先に出す（単語の読み込みを待たない）
    $("finder-pager").hidden = finderGroups.length === 0;
    $("finder-page-info").textContent =
      `${finderGroups.length ? start + 1 : 0}〜${Math.min(start + PAGE_SIZE, finderGroups.length)}グループ目 / 全${finderGroups.length}グループ（${finderPage}/${totalPages}ページ）`;
    $("finder-prev").disabled = finderPage <= 1;
    $("finder-next").disabled = finderPage >= totalPages;
    const div = document.createElement("div");
    div.className = "result-box";
    box.appendChild(div);
    // 枠と「読み込み中…」を先に出し、画面に入ったグループから順に読み込む
    if (finderIO) finderIO.disconnect();
    const loadGroup = async (key, holder) => {
      try {
        const ids = await postingsFor(rl, key);
        const entries = await getWords(ids);
        holder.classList.remove("muted");
        holder.innerHTML = "";
        const seenWords = new Set();
        let prev = null;
        for (const [word, reading] of entries) {
          if (seenWords.has(word)) continue;
          if (isJunkReading(reading)) continue;
          seenWords.add(word);
          const wd = document.createElement("div");
          wd.className = "rhyme-word";
          // 直前の単語と読みが2文字以上かぶったら、この単語全体を ( ) 入りで灰色にする
          // かぶり = 同じ位置での連続一致、または末尾をそろえた連続一致（株式会社・証券取引所など）
          // （表記でなく読みで比べる。頭・文中・末尾いずれでもよい）
          let dup = false;
          const cur = reading || word;
          if (prev) {
            const a = Array.from(prev), b = Array.from(cur);
            const m = Math.min(a.length, b.length);
            let run = 0;
            for (let i = 0; i < m; i++) {
              run = a[i] === b[i] ? run + 1 : 0;
              if (run >= 2) { dup = true; break; }
            }
            if (!dup) {
              let t = 0;
              while (t < m && a[a.length - 1 - t] === b[b.length - 1 - t]) t++;
              dup = t >= 2;
            }
          }
          if (dup) {
            const sp = document.createElement("span");
            sp.className = "dup";
            sp.textContent = `(${word})`;
            wd.appendChild(sp);
          } else {
            wd.textContent = word;
          }
          holder.appendChild(wd);
          prev = cur;
        }
      } catch (e) {
        holder.textContent = "読み込みに失敗しました";
      }
    };
    finderIO = "IntersectionObserver" in window
      ? new IntersectionObserver((es) => {
          for (const e of es) {
            if (e.isIntersecting) {
              finderIO.unobserve(e.target);
              loadGroup(e.target.dataset.key, e.target);
            }
          }
        }, { rootMargin: "600px" })
      : null;
    for (const [key] of pageGroups) {
      const kd = document.createElement("div");
      kd.className = "rhyme-key";
      kd.textContent = `ー${key}ー`;
      div.appendChild(kd);
      const holder = document.createElement("div");
      holder.className = "muted";
      holder.textContent = "読み込み中…";
      holder.dataset.key = key;
      div.appendChild(holder);
      if (finderIO) finderIO.observe(holder); else loadGroup(key, holder);
    }
  }

  async function doFinder() {
    const rl = Number(selected("frule"));
    const mode = selected("fmode");
    const len = Number($("finder-len").value);
    const status = $("finder-status");
    status.textContent = "読み込み中…";
    try {
      const m = await loadMeta();
      const t = await fetchText(`r${rl}/finder.txt`);
      finderGroups = [];
      for (const line of t.split("\n")) {
        if (!line) continue;
        const parts = line.split("\t");
        const L = Number(parts[0]);
        if (mode === "exact" ? L !== len : L < len) continue;
        finderGroups.push([parts[1], Number(parts[2])]);
      }
      finderPage = 1;
      status.textContent = `韻グループ数: ${finderGroups.length} / 登録単語数: ${m.wordCount}`;
      await renderFinderPage();
    } catch (e) {
      status.innerHTML = `<span class="error">エラー: ${e.message}</span>`;
    }
  }

  $("search-btn").addEventListener("click", doSearch);
  $("query").addEventListener("keydown", (e) => { if (e.key === "Enter") doSearch(); });
  $("finder-btn").addEventListener("click", doFinder);
  $("finder-prev").addEventListener("click", async () => { if (finderPage > 1) { finderPage--; await renderFinderPage(); } });
  $("finder-next").addEventListener("click", async () => { finderPage++; await renderFinderPage(); });

  loadMeta()
    .then((m) => { $("word-count").textContent = `登録単語数: ${m.wordCount.toLocaleString()}`; })
    .catch((e) => { $("word-count").innerHTML = `<span class="error">データを読めませんでした: ${e.message}</span>`; });
})();
