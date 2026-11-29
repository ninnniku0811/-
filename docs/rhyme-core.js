"use strict";
/* 韻探しのコア計算: アプリ本体 (app_streamlit_final.py) の
   ext_keys_f_red / ext_f_red / ext_pre_rep_f_red /
   ext_vw_rule_f_red / ext_vw_pre_rep_f_red を JavaScript へ移植したもの。
   検証は vectors.json (Python実測) と node で突き合わせて行う。 */
(function (global) {
  const MAPS = global.RHYME_MAPS || (typeof require !== "undefined" ? require("./maps.json") : {});
  const vw_mp = MAPS.vw_mp || {};
  const sm_mp = MAPS.sm_mp || {};
  const ALP = MAPS.ALP || {};
  const ST0_PAIR_MAP = MAPS.ST0_PAIR_MAP || {};
  const VOWELS = ["あ", "い", "う", "え", "お"];

  const chars = (s) => Array.from(s);
  const has = (obj, k) => Object.prototype.hasOwnProperty.call(obj, k);

  function replaceAlp(text) {
    return chars(text).map((ch) => (has(ALP, ch) ? ALP[ch] : ch)).join("");
  }

  const UNREAD_RE = /\p{P}|\p{Z}/u;
  function removeUnreadChars(text) {
    const out = [];
    for (const ch of text) {
      if (ch === "ー") { out.push(ch); continue; }
      if (UNREAD_RE.test(ch)) continue;
      out.push(ch);
    }
    return out.join("");
  }

  // prp_wd の近似: かな入力なら読みはそのまま (fugashi は使えないため)
  function prpApprox(text) {
    return removeUnreadChars(replaceAlp(text));
  }

  function st0(word, removeSokuon) {
    let w = word;
    if (removeSokuon) w = w.replace(/[っッ]/g, "");
    w = w.replace(/ょう/g, "ょ").replace(/ョウ/g, "ョ");
    const cs = chars(w);
    const out = [];
    for (let i = 0; i < cs.length; i++) {
      if (i + 1 < cs.length && has(ST0_PAIR_MAP, cs[i] + cs[i + 1])) {
        out.push(ST0_PAIR_MAP[cs[i] + cs[i + 1]]);
        i++;
      } else {
        out.push(cs[i]);
      }
    }
    return out.join("");
  }

  function st1(word) {
    const cs = chars(word);
    const vowels = [];
    let i = 0;
    while (i < cs.length) {
      if (i + 1 < cs.length && has(sm_mp, cs[i + 1])) {
        vowels.push(sm_mp[cs[i + 1]]);
        i += 2;
      } else {
        vowels.push(has(vw_mp, cs[i]) ? vw_mp[cs[i]] : cs[i]);
        i += 1;
      }
    }
    return vowels;
  }

  function remDup(seq) {
    seq = seq.slice();
    while (true) {
      let changed = false;
      for (let i = 0; i < seq.length - 1; i++) {
        if (seq[i] === seq[i + 1]) {
          const cand = seq.slice(0, i + 1).concat(seq.slice(i + 2));
          if (cand.length < 4) return [seq, true];
          seq = cand;
          changed = true;
          break;
        }
      }
      if (!changed) return [seq, false];
    }
  }

  function remNoVw(seq) {
    return seq.filter((x) => VOWELS.includes(x));
  }

  function keepFinalDoubleForTag(rawVowels, tagVowels) {
    const raw = rawVowels.slice();
    const tag = tagVowels.slice();
    if (raw.length < 2 || raw[raw.length - 1] !== raw[raw.length - 2]) return tag;
    const finalVowel = raw[raw.length - 1];
    while (tag.length >= 2 && tag[tag.length - 1] === finalVowel && tag[tag.length - 2] === finalVowel) tag.pop();
    if (tag.length && tag[tag.length - 1] === finalVowel) tag.push(finalVowel);
    return tag;
  }

  function remMidVw(vowels, target) {
    vowels = vowels.slice();
    while (true) {
      let removed = false;
      for (let i = 1; i < vowels.length - 1; i++) {
        if (vowels[i] === target) {
          const cand = vowels.slice(0, i).concat(vowels.slice(i + 1));
          if (cand.length < 4) return [vowels, true];
          vowels = cand;
          removed = true;
          break;
        }
      }
      if (!removed) return [vowels, false];
    }
  }

  function cmpPRep(vowels) {
    vowels = vowels.slice();
    let i = 0;
    while (i < vowels.length - 3) {
      let found = false;
      for (let size = 2; size <= Math.floor((vowels.length - i) / 2); size++) {
        const bl = vowels.slice(i, i + size);
        let repeat = 1;
        while (true) {
          const seg = vowels.slice(i + repeat * size, i + (repeat + 1) * size);
          if (seg.length === bl.length && seg.every((v, j) => v === bl[j])) repeat++;
          else break;
        }
        if (repeat >= 2) {
          const keep = repeat === 2 ? 1 : 2;
          let cand = vowels.slice(0, i);
          for (let k = 0; k < keep; k++) cand = cand.concat(bl);
          cand = cand.concat(vowels.slice(i + repeat * size));
          if (cand.length < 4) return [vowels, true];
          vowels = cand;
          found = true;
          break;
        }
      }
      if (!found) i++;
    }
    return [vowels, false];
  }

  function cmpDupVw(seq) {
    seq = seq.slice();
    while (true) {
      let changed = false;
      let i = 0;
      while (i < seq.length) {
        let j = i + 1;
        while (j < seq.length && seq[j] === seq[i]) j++;
        const runLen = j - i;
        if (runLen >= 4) {
          const cand = seq.slice(0, i).concat(seq.slice(i + 1));
          if (cand.length < 4) return [seq, true];
          seq = cand;
          changed = true;
          break;
        }
        i = j;
      }
      if (!changed) return [seq, false];
    }
  }

  function syllableSt4(word) {
    const cs = chars(word);
    for (let i = 1; i < cs.length; i++) {
      const ch = cs[i];
      if (!["い", "イ", "う", "ウ"].includes(ch)) continue;
      const prev = cs[i - 1];
      const prevVowel = has(sm_mp, prev) ? sm_mp[prev] : (has(vw_mp, prev) ? vw_mp[prev] : undefined);
      if (ch === "い" || ch === "イ") {
        if (prevVowel === "え") cs[i] = "ー";
      } else if (prevVowel === "お" || prevVowel === "う") {
        cs[i] = "ー";
      }
    }
    return cs.join("");
  }

  function syllableSt5(word) {
    const cs = chars(word);
    const result = [];
    let i = 0;
    while (i < cs.length) {
      if (i + 1 < cs.length && has(sm_mp, cs[i + 1])) {
        result.push(sm_mp[cs[i + 1]]);
        i += 2;
        continue;
      }
      const vowel = has(vw_mp, cs[i]) ? vw_mp[cs[i]] : undefined;
      result.push(VOWELS.includes(vowel) ? vowel : "ー");
      i += 1;
    }
    return result;
  }

  function syllableSt7(seq) {
    seq = seq.slice();
    let i = 0;
    while (i < seq.length) {
      if (seq[i] !== "う") { i++; continue; }
      let j = i + 1;
      while (j < seq.length && seq[j] === "う") j++;
      for (let k = i + 1; k < j; k += 2) seq[k] = "ー";
      i = j;
    }
    while (seq.length && seq[seq.length - 1] === "ー") seq.pop();
    return seq;
  }

  function syllableSt8(seq) {
    const src = seq.slice();
    const out = seq.slice();
    const n = src.length;
    for (let i = 0; i < n; i++) {
      if (src[i] !== "う") continue;
      if (i === 0 || i === n - 1) continue;
      const prev = src[i - 1];
      const next = src[i + 1];
      if (prev === "ー" || next === "ー") continue;
      out[i] = "ー";
    }
    const result = [];
    for (const ch of out) {
      if (ch === "ー" && result.length && result[result.length - 1] === "ー") continue;
      result.push(ch);
    }
    return result;
  }

  function extSyllableFRed(red) {
    const word = syllableSt4(red);
    let seq = syllableSt5(word);
    seq = syllableSt7(seq);
    seq = syllableSt8(seq);
    return seq.join("");
  }

  function extFRed(red, rl, us12) {
    if (rl === 4) return extSyllableFRed(red);
    if (rl === 0) {
      const word = st0(red, false);
      let seq = st1(word);
      seq = remNoVw(seq);
      const r = cmpDupVw(seq);
      return r[0].join("");
    }
    const word = st0(red, true);
    let seq = st1(word);
    let stop;
    [seq, stop] = remDup(seq);
    if (stop) return remNoVw(seq).join("");
    let vowels = remNoVw(seq);
    if (rl !== 0) {
      [vowels, stop] = remDup(vowels);
      if (stop) return vowels.join("");
    }
    if (rl >= 2) {
      [vowels, stop] = remMidVw(vowels, "う");
      if (stop) return vowels.join("");
    }
    if (rl >= 3) {
      [vowels, stop] = remMidVw(vowels, "い");
      if (stop) return vowels.join("");
    }
    if (rl !== 0) {
      [vowels, stop] = remDup(vowels);
      if (stop) return vowels.join("");
    }
    if (rl !== 0 && us12) {
      [vowels, stop] = cmpPRep(vowels);
    }
    return vowels.join("");
  }

  function extPreRepFRed(red, rl) {
    if (rl === 4) return extSyllableFRed(red);
    if (rl === 0 || rl === 1) return extFRed(red, rl, true);
    const word = st0(red, true);
    let seq = st1(word);
    let stop;
    [seq, stop] = remDup(seq);
    if (stop) return remNoVw(seq).join("");
    let vowels = remNoVw(seq);
    [vowels, stop] = remDup(vowels);
    if (stop) return vowels.join("");
    if (rl >= 2) {
      [vowels, stop] = remMidVw(vowels, "う");
      if (stop) return vowels.join("");
    }
    if (rl >= 3) {
      [vowels, stop] = remMidVw(vowels, "い");
      if (stop) return vowels.join("");
    }
    [vowels, stop] = remDup(vowels);
    if (stop) return vowels.join("");
    return vowels.join("");
  }

  function extVwRuleFRed(red, rl, us12) {
    if (rl === 4) return extSyllableFRed(red);
    let seq = st1(red);
    if (rl === 0) {
      let vowels = remNoVw(seq);
      const r = cmpDupVw(vowels);
      return r[0].join("");
    }
    let stop;
    [seq, stop] = remDup(seq);
    if (stop) return remNoVw(seq).join("");
    let vowels = remNoVw(seq);
    [vowels, stop] = remDup(vowels);
    if (stop) return vowels.join("");
    if (rl >= 2) {
      [vowels, stop] = remMidVw(vowels, "う");
      if (stop) return vowels.join("");
    }
    if (rl >= 3) {
      [vowels, stop] = remMidVw(vowels, "い");
      if (stop) return vowels.join("");
    }
    [vowels, stop] = remDup(vowels);
    if (stop) return vowels.join("");
    if (us12) {
      [vowels, stop] = cmpPRep(vowels);
    }
    return vowels.join("");
  }

  function extVwPreRepFRed(red, rl) {
    if (rl === 4) return extSyllableFRed(red);
    let seq = st1(red);
    if (rl === 0) {
      let vowels = remNoVw(seq);
      const r = cmpDupVw(vowels);
      return r[0].join("");
    }
    if (rl === 1) return extVwRuleFRed(red, 1, true);
    let stop;
    [seq, stop] = remDup(seq);
    if (stop) return remNoVw(seq).join("");
    let vowels = remNoVw(seq);
    [vowels, stop] = remDup(vowels);
    if (stop) return vowels.join("");
    if (rl >= 2) {
      [vowels, stop] = remMidVw(vowels, "う");
      if (stop) return vowels.join("");
    }
    if (rl >= 3) {
      [vowels, stop] = remMidVw(vowels, "い");
      if (stop) return vowels.join("");
    }
    [vowels, stop] = remDup(vowels);
    if (stop) return vowels.join("");
    return vowels.join("");
  }

  function extKeysFRed(red, rl, us12) {
    if (rl === 4) {
      const key = extSyllableFRed(red);
      return [key, key, key];
    }
    if (rl === 0) {
      const key = extFRed(red, 0, true);
      return [key, key, key];
    }
    if (rl === 1) {
      const key = extFRed(red, 1, true);
      return [key, key, key];
    }
    const word = st0(red, true);
    let seq = st1(word);
    const rawVowelsForTag = remNoVw(seq);
    let stop;
    [seq, stop] = remDup(seq);
    if (stop) {
      const keyVowels = remNoVw(seq);
      const key = keyVowels.join("");
      const hard = keepFinalDoubleForTag(rawVowelsForTag, keyVowels).join("");
      return [key, hard, key];
    }
    let vowels = remNoVw(seq);
    [vowels, stop] = remDup(vowels);
    if (stop) {
      const key = vowels.join("");
      const hard = keepFinalDoubleForTag(rawVowelsForTag, vowels).join("");
      return [key, hard, key];
    }
    const hardVowel = keepFinalDoubleForTag(rawVowelsForTag, vowels).join("");
    if (rl >= 2) {
      [vowels, stop] = remMidVw(vowels, "う");
      if (stop) {
        const key = vowels.join("");
        return [key, hardVowel, key];
      }
    }
    if (rl >= 3) {
      [vowels, stop] = remMidVw(vowels, "い");
      if (stop) {
        const key = vowels.join("");
        return [key, hardVowel, key];
      }
    }
    [vowels, stop] = remDup(vowels);
    if (stop) {
      const key = vowels.join("");
      return [key, hardVowel, key];
    }
    const preRepVowel = vowels.join("");
    if (us12) {
      [vowels, stop] = cmpPRep(vowels);
    }
    return [vowels.join(""), hardVowel, preRepVowel];
  }

  // ---- こなおとし (rl=5): 2026-11-29 マニュアル (末尾処理の訂正版) ----
  const KONA_SMALL = {
    "ャ": "あ", "ァ": "あ", "ィ": "い", "ュ": "う", "ゥ": "う",
    "ェ": "え", "ョ": "お", "ォ": "お",
  };
  const KONA_VOWEL = {};
  for (const [row, v] of [
    ["あかさたなはまやらわがざだばぱ", "あ"],
    ["いきしちにひみりゐぎじぢびぴ", "い"],
    ["うくすつぬふむゆるぐずづぶぷゔ", "う"],
    ["えけせてねへめれゑげぜでべぺ", "え"],
    ["おこそとのほもよろをごぞどぼぽ", "お"],
    ["アカサタナハマヤラワガザダバパ", "あ"],
    ["イキシチニヒミリヰギジヂビピ", "い"],
    ["ウクスツヌフムユルグズヅブプヴ", "う"],
    ["エケセテネヘメレヱゲゼデベペ", "え"],
    ["オコソトノホモヨロヲゴゾドボポ", "お"],
  ]) {
    for (const ch of row) KONA_VOWEL[ch] = v;
  }

  function konaNormalize(text) {
    const nfkc = text.normalize("NFKC");
    const out = [];
    for (const rawCh of nfkc) {
      let ch = rawCh;
      const o = ch.codePointAt(0);
      if (o >= 0x3041 && o <= 0x3096) ch = String.fromCodePoint(o + 0x60);
      if (ch === "ー") { out.push(ch); continue; }
      if (UNREAD_RE.test(ch)) continue;
      out.push(ch);
    }
    return out.join("");
  }

  function konaKey(rawRed) {
    const red = chars(konaNormalize(rawRed));
    const out = [];
    let i = 0;
    while (i < red.length) {
      const ch = red[i];
      if (i + 1 < red.length && has(KONA_SMALL, red[i + 1])) {
        out.push(KONA_SMALL[red[i + 1]]);
        i += 2;
        continue;
      }
      const prev = out.length ? out[out.length - 1] : null;
      if (ch === "イ" && prev === "え") { out.push("ー"); i++; continue; }
      if (ch === "ウ" && (prev === "お" || prev === "う")) { out.push("ー"); i++; continue; }
      if (has(KONA_SMALL, ch)) out.push(KONA_SMALL[ch]);
      else if (has(KONA_VOWEL, ch)) out.push(KONA_VOWEL[ch]);
      else out.push("ー");
      i++;
    }
    while (out.length && out[out.length - 1] === "ー") out.pop();
    return out.join("");
  }

  const api = {
    replaceAlp, removeUnreadChars, prpApprox, st0, st1,
    extFRed, extPreRepFRed, extVwRuleFRed, extVwPreRepFRed, extKeysFRed,
    extSyllableFRed, konaKey, konaNormalize,
  };
  global.RhymeCore = api;
  if (typeof module !== "undefined") module.exports = api;
})(typeof window !== "undefined" ? window : globalThis);
