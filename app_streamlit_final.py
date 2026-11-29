import os
import re
import html
import json
import random
import unicodedata
from datetime import datetime

from fugashi import Tagger
from kanjize import number2kanji

import streamlit as st
import streamlit.components.v1 as components

st.set_page_config(page_title="韻探し", layout="wide")

# 更新: 追加データをアプリ外の固定保存先へ永続化・旧データ自動移行 / 追加履歴・取り消し・個別削除 / 韻探し優先UI / expander開閉 / 羅列削除時の検索キー表示統一 / 韻キー色分け / TXT一括追加


def render_flying_words_background():

    # 背景演出用の関数。
    # 環境によって未定義エラーにならないよう、軽量な空実装にしています。
    # 背景演出を追加したい場合は、この関数内だけを編集してください。
    return

tagger = Tagger()

def attr_text(text):
    return html.escape(text or "", quote=True)


def install_scroll_guard():
    """Streamlit再実行時の意図しないスクロールジャンプを抑える。"""

    components.html(
        r"""
        <script>
        (() => {
          try {
            const p = window.parent;
            const KEY = "in_sagashi_scroll_y_v2";

            // DOMの高さが変わった時にブラウザが勝手にスクロール位置を
            // 補正する scroll anchoring を、アプリ全体で無効にする。
            const doc = p.document;
            if (doc && !doc.getElementById("in-sagashi-scroll-guard-style")) {
              const style = doc.createElement("style");
              style.id = "in-sagashi-scroll-guard-style";
              style.textContent = `
                html, body, [data-testid="stAppViewContainer"],
                [data-testid="stMain"], section.main {
                  overflow-anchor: none !important;
                }
              `;
              doc.head.appendChild(style);
            }

            // Streamlitのrerunをまたいで現在位置をsessionStorageへ保存する。
            if (!p.__inSagashiScrollGuardInstalled) {
              p.__inSagashiScrollGuardInstalled = true;
              let ticking = false;
              p.addEventListener("scroll", () => {
                if (ticking) return;
                ticking = true;
                p.requestAnimationFrame(() => {
                  try {
                    p.sessionStorage.setItem(KEY, String(p.scrollY || p.pageYOffset || 0));
                  } catch (_) {}
                  ticking = false;
                });
              }, { passive: true });
            }

            const saved = p.sessionStorage.getItem(KEY);
            if (saved !== null) {
              const y = Number(saved);
              if (Number.isFinite(y)) {
                const restore = () => {
                  try {
                    const now = p.scrollY || p.pageYOffset || 0;
                    if (Math.abs(now - y) > 2) {
                      p.scrollTo(0, y);
                    }
                  } catch (_) {}
                };

                // Streamlitが結果やiframeの高さを確定するタイミングが端末ごとに
                // 違うため、数回だけ同じ位置へ戻す。
                p.requestAnimationFrame(() => {
                  restore();
                  p.setTimeout(restore, 60);
                  p.setTimeout(restore, 180);
                  p.setTimeout(restore, 420);
                });
              }
            }
          } catch (_) {}
        })();
        </script>
        """,
        height=0,
        scrolling=False,
    )

def cv_num(text):

    def repl(m):
        try:
            return number2kanji(int(m.group()))
        except:
            return m.group()

    return re.sub(r"\d+", repl, text)

ALP = {
    "A":"エー","B":"ビー","C":"シー","D":"ディー","E":"イー",
    "F":"エフ","G":"ジー","H":"エイチ","I":"アイ","J":"ジェー",
    "K":"ケー","L":"エル","M":"エム","N":"エヌ","O":"オー",
    "P":"ピー","Q":"キュー","R":"アール","S":"エス","T":"ティー",
    "U":"ユー","V":"ブイ","W":"ダブリュー","X":"エックス",
    "Y":"ワイ","Z":"ゼット",
    "a":"エー","b":"ビー","c":"シー","d":"ディー","e":"イー",
    "f":"エフ","g":"ジー","h":"エイチ","i":"アイ","j":"ジェー",
    "k":"ケー","l":"エル","m":"エム","n":"エヌ","o":"オー",
    "p":"ピー","q":"キュー","r":"アール","s":"エス","t":"ティー",
    "u":"ユー","v":"ブイ","w":"ダブリュー","x":"エックス",
    "y":"ワイ","z":"ゼット",
}

def replace_alp(text):
    return "".join(ALP.get(ch, ch) for ch in text)

def knf(text):

    text = cv_num(text)

    text = text.replace("&", "アンド")
    text = text.replace("＆", "アンド")

    result = []

    for word in tagger(text):

        kana = None

        try:
            kana = word.feature.kana
        except:
            pass

        if not kana:
            try:
                kana = word.feature.kanaBase
            except:
                pass

        if kana:
            result.append(kana)
        else:
            result.append(word.surface)

    return "".join(result)


# ===========================
# Step0
# お段+う、え段+い を短縮
# ===========================

# st0用の置換表。毎回リストを作らず、1回の正規表現置換で処理する。
_ST0_ODAN_HIRA = (
    'こ', 'そ', 'と', 'の', 'ほ', 'も',
    'よ', 'ろ', 'を', 'ご', 'ぼ', 'ぽ',
    'ど', 'お', 'ぞ'
)
_ST0_ODAN_KATA = (
    'コ', 'ソ', 'ト', 'ノ', 'ホ', 'モ',
    'ヨ', 'ロ', 'ヲ', 'ゴ', 'ボ', 'ポ',
    'ド', 'オ', 'ゾ'
)
_ST0_EDAN_HIRA = (
    'え',
    'け', 'せ', 'て', 'ね', 'へ', 'め', 'れ',
    'げ', 'ぜ', 'で', 'べ', 'ぺ'
)
_ST0_EDAN_KATA = (
    'エ',
    'ケ', 'セ', 'テ', 'ネ', 'ヘ', 'メ', 'レ',
    'ゲ', 'ゼ', 'デ', 'ベ', 'ペ'
)
_ST0_PAIR_MAP = {}
_ST0_PAIR_MAP.update({kana + "う": kana + "ー" for kana in _ST0_ODAN_HIRA})
_ST0_PAIR_MAP.update({kana + "ウ": kana + "ー" for kana in _ST0_ODAN_KATA})
_ST0_PAIR_MAP.update({kana + "い": kana + "ー" for kana in _ST0_EDAN_HIRA})
_ST0_PAIR_MAP.update({kana + "イ": kana + "ー" for kana in _ST0_EDAN_KATA})
_ST0_PAIR_RE = re.compile("|".join(re.escape(k) for k in _ST0_PAIR_MAP))
_ST0_SOKUON_TRANS = str.maketrans("", "", "っッ")

def st0(word, remove_sokuon=True):

    if remove_sokuon:
        word = word.translate(_ST0_SOKUON_TRANS)

    word = word.replace("ょう", "ょ")
    word = word.replace("ョウ", "ョ")

    return _ST0_PAIR_RE.sub(
        lambda m: _ST0_PAIR_MAP[m.group(0)],
        word
    )


# ===========================
# Step1 母音化
# ===========================

vw_mp = {
    'あ':'あ','い':'い','う':'う','え':'え','お':'お',

    'か':'あ','き':'い','く':'う','け':'え','こ':'お',
    'さ':'あ','し':'い','す':'う','せ':'え','そ':'お',
    'た':'あ','ち':'い','つ':'う','て':'え','と':'お',
    'な':'あ','に':'い','ぬ':'う','ね':'え','の':'お',
    'は':'あ','ひ':'い','ふ':'う','へ':'え','ほ':'お',
    'ま':'あ','み':'い','む':'う','め':'え','も':'お',

    'や':'あ','ゆ':'う','よ':'お',

    'ら':'あ','り':'い','る':'う','れ':'え','ろ':'お',

    'わ':'あ','を':'お',

    'が':'あ','ぎ':'い','ぐ':'う','げ':'え','ご':'お',
    'ざ':'あ','じ':'い','ず':'う','ぜ':'え','ぞ':'お',
    'だ':'あ','ぢ':'い','づ':'う','で':'え','ど':'お',
    'ば':'あ','び':'い','ぶ':'う','べ':'え','ぼ':'お',
    'ぱ':'あ','ぴ':'い','ぷ':'う','ぺ':'え','ぽ':'お',

    'ん':'ん',

    'ヴ':'う',
    'ゔ':'う',

    'ア':'あ','イ':'い','ウ':'う','エ':'え','オ':'お',

    'カ':'あ','キ':'い','ク':'う','ケ':'え','コ':'お',
    'サ':'あ','シ':'い','ス':'う','セ':'え','ソ':'お',
    'タ':'あ','チ':'い','ツ':'う','テ':'え','ト':'お',
    'ナ':'あ','ニ':'い','ヌ':'う','ネ':'え','ノ':'お',
    'ハ':'あ','ヒ':'い','フ':'う','ヘ':'え','ホ':'お',
    'マ':'あ','ミ':'い','ム':'う','メ':'え','モ':'お',

    'ヤ':'あ','ユ':'う','ヨ':'お',

    'ラ':'あ','リ':'い','ル':'う','レ':'え','ロ':'お',

    'ワ':'あ','ヲ':'お',

    'ガ':'あ','ギ':'い','グ':'う','ゲ':'え','ゴ':'お',
    'ザ':'あ','ジ':'い','ズ':'う','ゼ':'え','ゾ':'お',
    'ダ':'あ','ヂ':'い','ヅ':'う','デ':'え','ド':'お',
    'バ':'あ','ビ':'い','ブ':'う','ベ':'え','ボ':'お',
    'パ':'あ','ピ':'い','プ':'う','ペ':'え','ポ':'お'
}

sm_mp = {
    'ゃ':'あ',
    'ゅ':'う',
    'ょ':'お',

    'ャ':'あ',
    'ュ':'う',
    'ョ':'お',

    'ぁ':'あ',
    'ぃ':'い',
    'ぅ':'う',
    'ぇ':'え',
    'ぉ':'お',

    'ァ':'あ',
    'ィ':'い',
    'ゥ':'う',
    'ェ':'え',
    'ォ':'お'
}


def st1(word):

    vowels = []

    i = 0

    while i < len(word):

        if i + 1 < len(word) and word[i + 1] in sm_mp:
            vowels.append(sm_mp[word[i + 1]])
            i += 2

        else:
            vowels.append(vw_mp.get(word[i], word[i]))
            i += 1

    return vowels


# ===========================
# 音節分けルール
# ④：え段+い / お段+う / う段+う を長音化
# ※ あ段+い の「い」は消さず、そのまま残す。
# rl = 4
# ===========================

def syllable_st4(word):
    """
    音節分け④：
    ・あ段+い は変換せず、「い」をそのまま残す。
    ・え段+い → 長音「ー」。
    ・お段+う / う段+う → 長音「ー」。
    """

    chars = list(word)

    for i in range(1, len(chars)):
        ch = chars[i]

        if ch not in ("い", "イ", "う", "ウ"):
            continue

        prev = chars[i - 1]

        if prev in sm_mp:
            prev_vowel = sm_mp[prev]
        else:
            prev_vowel = vw_mp.get(prev)

        if ch in ("い", "イ"):
            # あ段+い は変換しない。え段+い だけ長音化する。
            if prev_vowel == "え":
                chars[i] = "ー"

        elif ch in ("う", "ウ") and prev_vowel in ("お", "う"):
            chars[i] = "ー"

    return "".join(chars)


def syllable_st5(word):
    """音節分け⑤：母音列化。母音を持たない発音は「ー」にする。"""

    result = []
    i = 0

    while i < len(word):

        # 拗音・小書き母音は、前の文字と合わせて1音節として扱う。
        if i + 1 < len(word) and word[i + 1] in sm_mp:
            result.append(sm_mp[word[i + 1]])
            i += 2
            continue

        vowel = vw_mp.get(word[i])

        if vowel in ("あ", "い", "う", "え", "お"):
            result.append(vowel)
        else:
            # 長音、促音、撥音、記号など母音を持たない発音は「ー」。
            result.append("ー")

        i += 1

    return result


def syllable_st7(seq):
    """音節分け⑦：連続する「う」の2,4,6...文字目を「ー」にし、末尾の「ー」を削除する。"""

    seq = list(seq)
    i = 0

    while i < len(seq):

        if seq[i] != "う":
            i += 1
            continue

        j = i + 1
        while j < len(seq) and seq[j] == "う":
            j += 1

        # うう→うー、ううう→うーう、うううう→うーうー ...
        for k in range(i + 1, j, 2):
            seq[k] = "ー"

        i = j

    # 「ありがとう → あいあおー」のように末尾が長音なら削除する。
    while seq and seq[-1] == "ー":
        seq.pop()

    return seq


def syllable_st8(seq):
    """音節分け⑧：途中の「う」を長音化し、連続する「ー」を1個にまとめる。"""

    src = list(seq)
    out = list(seq)
    n = len(src)

    for i, ch in enumerate(src):

        if ch != "う":
            continue

        # 最初・最後の「う」は残す。最後から2番目は通常どおり判定する。
        if i == 0 or i == n - 1:
            continue

        # 「ー」の直前・直後にある「う」は残す。
        prev_ch = src[i - 1] if i > 0 else None
        next_ch = src[i + 1] if i + 1 < n else None

        if prev_ch == "ー" or next_ch == "ー":
            continue

        out[i] = "ー"

    # ーー、ーーー... は1個の「ー」にまとめる。
    result = []
    for ch in out:
        if ch == "ー" and result and result[-1] == "ー":
            continue
        result.append(ch)

    return result


def ext_syllable_f_red(red):
    """音節分け①〜⑧を適用した最終検索キーを返す。①〜③は prp_wd() で処理済み。"""

    word = syllable_st4(red)
    seq = syllable_st5(word)
    seq = syllable_st7(seq)
    seq = syllable_st8(seq)

    return "".join(seq)


# ===========================
# Step3
# ふつう：途中の「う」を消す
# やわめ：途中の「う」「い」を消す
# ===========================


# ===========================
# 新仕様用関数
# ===========================

def rem_dup(seq):

    while True:

        cgd = False

        i = 0

        while i < len(seq) - 1:

            if seq[i] == seq[i + 1]:

                cdd = seq[:i + 1] + seq[i + 2:]

                if len(cdd) < 4:
                    return seq, True

                seq = cdd
                cgd = True
                break

            i += 1

        if not cgd:
            return seq, False


def rem_no_vw(seq):
    return [x for x in seq if x in ["あ","い","う","え","お"]]


def keep_final_double_for_tag(raw_vowels, tag_vowels):
    """検索タグ専用：語末で同じ母音が2個以上続く場合は、末尾をちょうど2個残す。"""
    raw = list(raw_vowels)
    tag = list(tag_vowels)

    if len(raw) < 2 or raw[-1] != raw[-2]:
        return tag

    final_vowel = raw[-1]

    # タグ末尾の同一母音は一度1個にそろえ、その後もう1個足して最大2個にする。
    while len(tag) >= 2 and tag[-1] == final_vowel and tag[-2] == final_vowel:
        tag.pop()

    if tag and tag[-1] == final_vowel:
        tag.append(final_vowel)

    return tag


def rem_mid_vw(vowels, target):
    while True:
        rmd = False
        for i in range(1, len(vowels)-1):
            if vowels[i] == target:
                cdd = vowels[:i] + vowels[i+1:]
                if len(cdd) < 4:
                    return vowels, True
                vowels = cdd
                rmd = True
                break
        if not rmd:
            return vowels, False


def cmp_p_rep(vowels):

    i = 0
    while i < len(vowels) - 3:

        found = False

        for size in range(2, (len(vowels) - i)//2 + 1):

            bl = vowels[i:i+size]
            repeat = 1

            while vowels[i+repeat*size:i+(repeat+1)*size] == bl:
                repeat += 1

            if repeat >= 2:

                keep = 1 if repeat == 2 else 2

                cdd = (
                    vowels[:i]
                    + bl * keep
                    + vowels[i + repeat*size:]
                )

                if len(cdd) < 4:
                    return vowels, True

                vowels = cdd
                found = True
                break

        if not found:
            i += 1

    return vowels, False


# ===========================
# 母音抽出（新仕様）
# ===========================

def remove_unread_chars(text):
    """発音しない区切り記号・空白を検索処理から除外する。長音記号「ー」は残す。"""

    result = []

    for ch in text:
        if ch == "ー":
            result.append(ch)
            continue

        category = unicodedata.category(ch)

        # P*: 句読点・中黒・括弧・ハイフン等
        # Z*: 半角/全角スペース等
        # これらは発音しないものとして完全に無視する。
        if category.startswith("P") or category.startswith("Z"):
            continue

        result.append(ch)

    return "".join(result)


def prp_wd(word):

    word = replace_alp(word)
    red = knf(word)
    red = remove_unread_chars(red)

    return red

# 旧版で使っていた「母音以外を直前母音にする」処理は廃止。
# 現在のばりかたでは rem_no_vw() で母音以外を削除する。

def cmp_dup_vw(seq):

    # 現在のばりかた用：同一母音が4文字以上連なっている場合だけ、
    # 3文字になるまで先頭側から1文字ずつ削る。
    # 2連続・3連続はそのまま残す。
    while True:

        changed = False
        i = 0

        while i < len(seq):

            j = i + 1

            while j < len(seq) and seq[j] == seq[i]:
                j += 1

            run_len = j - i

            if run_len >= 4:

                candidate = seq[:i] + seq[i + 1:]

                if len(candidate) < 4:
                    return seq, True

                seq = candidate
                changed = True
                break

            i = j

        if not changed:
            return seq, False


def cmp_dup_vw_old_barikata(seq):

    # 旧ばりかた用：
    # 同一母音2連続は1文字まで、3連続以上は2文字まで残す。
    # 削除すると全体が4文字未満になる場合は、その削除を行わず終了する。
    runs = []

    i = 0

    while i < len(seq):

        j = i + 1

        while j < len(seq) and seq[j] == seq[i]:
            j += 1

        length = j - i

        if length == 2:
            target = 1
        elif length >= 3:
            target = 2
        else:
            target = 1

        runs.append([seq[i], length, target])
        i = j

    while True:

        changed = False

        for run in runs:

            if run[1] > run[2]:

                candidate_len = sum(r[1] for r in runs) - 1

                if candidate_len < 4:
                    result = []
                    for char, length, _ in runs:
                        result.extend([char] * length)
                    return result, True

                run[1] -= 1
                changed = True
                break

        if not changed:
            break

    result = []

    for char, length, _ in runs:
        result.extend([char] * length)

    return result, False



def othello_non_vowels_between_same_vowels(seq):

    # かため用：母音以外が「同じ母音」に挟まれている場合、
    # その母音に変換する。
    # 例：おーお → おおお / あんあ → あああ
    # 違う母音に挟まれているもの、片側しか母音がないものは後で削除する。
    vowels = {"あ", "い", "う", "え", "お"}
    seq = list(seq)
    n = len(seq)
    i = 0

    while i < n:

        if seq[i] in vowels:
            i += 1
            continue

        start = i

        while i < n and seq[i] not in vowels:
            i += 1

        end = i

        left = seq[start - 1] if start - 1 >= 0 else None
        right = seq[end] if end < n else None

        if left in vowels and right in vowels and left == right:
            for j in range(start, end):
                seq[j] = left

    return seq

def ext_old_barikata_f_red(red):

    # 「かため」用：旧ばりかたをベースにしつつ、
    # 母音以外が同じ母音に挟まれた場合はオセロ方式でその母音に変える。
    # それ以外の母音以外は削除する。
    word = st0(red, remove_sokuon=False)
    seq = st1(word)

    seq = othello_non_vowels_between_same_vowels(seq)
    seq = rem_no_vw(seq)

    seq, stop = cmp_dup_vw_old_barikata(seq)

    return "".join(seq)


def ext_old_katame_group_f_red(red, us12=True):

    # ふつう・やわめの分類タグを変えないため、
    # タグ計算だけは従来の「かため」ルールを使う。
    word = st0(red, remove_sokuon=True)
    seq = st1(word)

    seq, stop = rem_dup(seq)
    if stop:
        return "".join(rem_no_vw(seq))

    vowels = rem_no_vw(seq)

    vowels, stop = rem_dup(vowels)
    if stop:
        return "".join(vowels)

    if us12:
        vowels, stop = cmp_p_rep(vowels)

    return "".join(vowels)


def ext_group_key_f_red(red, rl=2):

    if rl == 4:
        return ext_syllable_f_red(red)

    # 分類タグ・長い形での検索用キー。
    # 最終的に検索辞書へ登録するキーとは分ける。
    #
    # 重要：ここでは「羅列削除」だけでなく、
    # ふつう/やわめの中間「う」「い」削除も行わない。
    # そのため、
    #   あおあおあう
    #   あおあおあいう
    #   あおうあおあう
    # のようなものは、ルール適用後に近い形になっても、
    # それぞれ別の分類タグとして残る。

    if rl == 0:
        return ext_f_red(red, 0, True)

    if rl == 1:
        return ext_f_red(red, 1, True)

    word = st0(red, remove_sokuon=True)
    seq = st1(word)
    raw_vowels_for_tag = rem_no_vw(seq)

    seq, stop = rem_dup(seq)
    if stop:
        tag_vowels = keep_final_double_for_tag(raw_vowels_for_tag, rem_no_vw(seq))
        return "".join(tag_vowels)

    vowels = rem_no_vw(seq)

    vowels, stop = rem_dup(vowels)
    if stop:
        tag_vowels = keep_final_double_for_tag(raw_vowels_for_tag, vowels)
        return "".join(tag_vowels)

    vowels = keep_final_double_for_tag(raw_vowels_for_tag, vowels)

    # ここで止める。
    # 中間う/い削除、最後の重複削除、羅列削除はしない。
    return "".join(vowels)


def ext_pre_rep_f_red(red, rl=2):

    if rl == 4:
        return ext_syllable_f_red(red)

    # 検索フィルタ用キー。
    # 最終キーの直前、つまり「羅列削除」だけを行う前の状態を返す。
    # ふつう/やわめの中間「う」「い」削除など、羅列削除以外のルールは通常どおり行う。
    # 例：
    #   おあおあえお       → おあおあえお → 羅列削除後は おあえお
    #   おあおあいえうお   → おあおあえお → 羅列削除後は おあえお
    #   おあいえお         → おあえお     → 羅列削除後も おあえお
    # そのため、長い羅列形で検索した場合は、同じ pre_rep を持つものだけ拾える。

    if rl == 0:
        return ext_f_red(red, 0, True)

    if rl == 1:
        return ext_f_red(red, 1, True)

    word = st0(red, remove_sokuon=True)

    seq = st1(word)

    seq, stop = rem_dup(seq)
    if stop:
        return "".join(rem_no_vw(seq))

    vowels = rem_no_vw(seq)

    vowels, stop = rem_dup(vowels)
    if stop:
        return "".join(vowels)

    if rl >= 2:
        vowels, stop = rem_mid_vw(vowels, "う")
        if stop:
            return "".join(vowels)

    if rl >= 3:
        vowels, stop = rem_mid_vw(vowels, "い")
        if stop:
            return "".join(vowels)

    vowels, stop = rem_dup(vowels)
    if stop:
        return "".join(vowels)

    # ここで止める。羅列削除 cmp_p_rep は行わない。
    return "".join(vowels)


def ext_pre_rep(word, rl=2):

    red = prp_wd(word)

    return ext_pre_rep_f_red(
        red,
        rl,
    )

def ext_vw_rule_f_red(red, rl=2, us12=True):

    if rl == 4:
        return ext_syllable_f_red(red)

    # 母音検索用：お段+う、え段+いの短縮（st0）は行わない。
    # それ以外の選択ルールは単語検索側と同じ流れで適用する。

    seq = st1(red)

    if rl == 0:
        vowels = rem_no_vw(seq)
        vowels, stop = cmp_dup_vw(vowels)
        return "".join(vowels)

    seq, stop = rem_dup(seq)
    if stop:
        return "".join(rem_no_vw(seq))

    vowels = rem_no_vw(seq)

    vowels, stop = rem_dup(vowels)
    if stop:
        return "".join(vowels)

    if rl >= 2:
        vowels, stop = rem_mid_vw(vowels, "う")
        if stop:
            return "".join(vowels)

    if rl >= 3:
        vowels, stop = rem_mid_vw(vowels, "い")
        if stop:
            return "".join(vowels)

    vowels, stop = rem_dup(vowels)
    if stop:
        return "".join(vowels)

    if us12:
        vowels, stop = cmp_p_rep(vowels)

    return "".join(vowels)


def ext_vw_pre_rep_f_red(red, rl=2):

    if rl == 4:
        return ext_syllable_f_red(red)

    # 母音検索用の羅列削除前キー。
    # st0は使わず、お段+う / え段+い は消さない。
    # 羅列削除だけを行う前の状態を返す。

    seq = st1(red)

    if rl == 0:
        vowels = rem_no_vw(seq)
        vowels, stop = cmp_dup_vw(vowels)
        return "".join(vowels)

    if rl == 1:
        # かためでは、母音検索側も表示される検索キーと内部キーを一致させる。
        # 例：あうあいあいあ → あうあいあ
        return ext_vw_rule_f_red(red, 1, True)

    seq, stop = rem_dup(seq)
    if stop:
        return "".join(rem_no_vw(seq))

    vowels = rem_no_vw(seq)

    vowels, stop = rem_dup(vowels)
    if stop:
        return "".join(vowels)

    if rl >= 2:
        vowels, stop = rem_mid_vw(vowels, "う")
        if stop:
            return "".join(vowels)

    if rl >= 3:
        vowels, stop = rem_mid_vw(vowels, "い")
        if stop:
            return "".join(vowels)

    vowels, stop = rem_dup(vowels)
    if stop:
        return "".join(vowels)

    return "".join(vowels)


def ext_vw_rule(word, rl=2, us12=True):

    red = prp_wd(word)

    return ext_vw_rule_f_red(
        red,
        rl,
        us12,
    )


def ext_vw_pre_rep(word, rl=2):

    red = prp_wd(word)

    return ext_vw_pre_rep_f_red(
        red,
        rl,
    )


def ext_f_red(
    red,
    rl=2,
    us12=True
):

    if rl == 4:
        return ext_syllable_f_red(red)

    if rl == 0:

        # 現在のばりかた：母音以外は削除。
        # 同一母音が4個以上連続している場合だけ、3個になるまで削る。
        word = st0(red, remove_sokuon=False)
        seq = st1(word)
        seq = rem_no_vw(seq)
        seq, stop = cmp_dup_vw(seq)

        return "".join(seq)

    word = st0(red, remove_sokuon=True)

    seq = st1(word)

    seq, stop = rem_dup(seq)
    if stop:
        return "".join(rem_no_vw(seq))

    vowels = rem_no_vw(seq)

    if rl != 0:

        vowels, stop = (
            rem_dup(
                vowels
            )
        )

        if stop:
            return "".join(vowels)

    if rl >= 2:
        vowels, stop = rem_mid_vw(vowels, "う")
        if stop:
            return "".join(vowels)

    if rl >= 3:
        vowels, stop = rem_mid_vw(vowels, "い")
        if stop:
            return "".join(vowels)

    if rl != 0:

        vowels, stop = (
            rem_dup(
                vowels
            )
        )

        if stop:
            return "".join(vowels)

    if rl != 0 and us12:

        vowels, stop = cmp_p_rep(vowels)

    return "".join(vowels)

def ext(
    word,
    rl=2,
    us12=True
):

    red = prp_wd(word)

    return ext_f_red(
        red,
        rl,
        us12
    )

# ===========================
# 母音検索用
# ④→⑥のみ
# ===========================

def ext_vw_sch(word):

    word = prp_wd(word)

    seq = st1(word)

    vowels = rem_no_vw(seq)

    return "".join(vowels)


def ext_keys_f_red(red, rl=2, us12=True):

    if rl == 4:
        key = ext_syllable_f_red(red)
        return key, key, key

    # 1語につき必要になる検索キー類をまとめて作る.
    # bud_dic()内で ext_f_red / ext_group_key_f_red / ext_pre_rep_f_red を
    # 別々に呼んでいた重複処理を減らすための関数。

    if rl == 0:
        key = ext_f_red(red, 0, True)
        return key, key, key

    if rl == 1:
        key = ext_f_red(red, 1, True)
        return key, key, key

    word = st0(red, remove_sokuon=True)
    seq = st1(word)
    raw_vowels_for_tag = rem_no_vw(seq)

    seq, stop = rem_dup(seq)
    if stop:
        key_vowels = rem_no_vw(seq)
        key = "".join(key_vowels)
        hard_vowel = "".join(keep_final_double_for_tag(raw_vowels_for_tag, key_vowels))
        return key, hard_vowel, key

    vowels = rem_no_vw(seq)

    vowels, stop = rem_dup(vowels)
    if stop:
        key = "".join(vowels)
        hard_vowel = "".join(keep_final_double_for_tag(raw_vowels_for_tag, vowels))
        return key, hard_vowel, key

    hard_vowel = "".join(keep_final_double_for_tag(raw_vowels_for_tag, vowels))

    if rl >= 2:
        vowels, stop = rem_mid_vw(vowels, "う")
        if stop:
            key = "".join(vowels)
            return key, hard_vowel, key

    if rl >= 3:
        vowels, stop = rem_mid_vw(vowels, "い")
        if stop:
            key = "".join(vowels)
            return key, hard_vowel, key

    vowels, stop = rem_dup(vowels)
    if stop:
        key = "".join(vowels)
        return key, hard_vowel, key

    pre_rep_vowel = "".join(vowels)

    if us12:
        vowels, stop = cmp_p_rep(vowels)

    vowel = "".join(vowels)

    return vowel, hard_vowel, pre_rep_vowel

def add_length_count(length_counts, key):

    l = len(key)

    if l <= 3:
        length_counts["3以下"] += 1
    elif l == 4:
        length_counts["4"] += 1
    elif l == 5:
        length_counts["5"] += 1
    elif l == 6:
        length_counts["6"] += 1
    else:
        length_counts["7以上"] += 1


# ===========================
# 単語辞書
# words.txt      : 基本単語帳（従来方式で差し替えてよい）
# words2.txt 以降 : 基本単語帳の分割ファイル。words.txt の続きとして
#                  番号順に読み込む（無い番号があってもよい）。
# user_words.txt : アプリから追加した単語専用。words.txt を差し替えても残る。
# ===========================

fd = os.path.dirname(os.path.abspath(__file__))
wd_fl = os.path.join(fd, "words.txt")

_WORDS_SPLIT_RE = re.compile(r"^words(\d+)\.txt$")


def base_dictionary_files():
    """基本単語帳のファイル一覧を読み込み順で返す。

    words.txt を先頭に、同じフォルダにある words2.txt, words3.txt, ...
    を番号の小さい順に続ける。分割ファイルが1つも無ければ
    従来どおり words.txt だけになる。
    """

    files = [wd_fl]
    numbered = []

    try:
        names = os.listdir(fd)
    except OSError:
        names = []

    for name in names:
        m = _WORDS_SPLIT_RE.match(name)
        if not m:
            continue
        number = int(m.group(1))
        if number < 2:
            continue
        numbered.append((number, os.path.join(fd, name)))

    numbered.sort()
    files.extend(path for _, path in numbered)
    return files

# アプリ更新で追加単語が消えないよう、ユーザー追加データは
# アプリ本体とは別の固定フォルダへ保存する。
# 必要なら環境変数 BOIN_SEARCH_DATA_DIR で保存先を変更できる。
_data_dir_env = os.environ.get("BOIN_SEARCH_DATA_DIR", "").strip()
if _data_dir_env:
    user_data_dir = os.path.abspath(os.path.expanduser(_data_dir_env))
else:
    user_data_dir = os.path.join(os.path.expanduser("~"), ".boin_search_data")

os.makedirs(user_data_dir, exist_ok=True)

user_wd_fl = os.path.join(user_data_dir, "user_words.txt")
user_history_fl = os.path.join(user_data_dir, "user_words_history.json")

# 旧版ではアプリと同じフォルダに保存していたため、
# 初回だけ旧データを固定保存先へ自動移行する。
legacy_user_wd_fl = os.path.join(fd, "user_words.txt")
legacy_user_history_fl = os.path.join(fd, "user_words_history.json")
legacy_migration_marker = os.path.join(user_data_dir, ".legacy_migrated_v1")


def migrate_legacy_user_data():
    # 旧フォルダからの移行は一度だけ。
    # 毎回統合すると、あとで削除した単語が旧ファイルから復活してしまうため。
    if os.path.exists(legacy_migration_marker):
        return
    # --- user_words.txt を重複なしで統合 ---
    merged_words = []
    seen_words = set()

    for path in (user_wd_fl, legacy_user_wd_fl):
        if os.path.abspath(path) == os.path.abspath(user_wd_fl) and path == legacy_user_wd_fl:
            continue
        try:
            with open(path, encoding="utf-8-sig") as f:
                for line in f:
                    word = line.strip()
                    if not word or word.startswith("#") or word in seen_words:
                        continue
                    seen_words.add(word)
                    merged_words.append(word)
        except FileNotFoundError:
            pass

    if merged_words:
        tmp = user_wd_fl + ".migrate.tmp"
        with open(tmp, "w", encoding="utf-8", newline="") as f:
            f.write("\n".join(merged_words) + "\n")
        os.replace(tmp, user_wd_fl)

    # --- 履歴JSONもID重複なしで統合 ---
    merged_history = []
    seen_ids = set()

    for path in (user_history_fl, legacy_user_history_fl):
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError, OSError):
            continue

        if not isinstance(data, list):
            continue

        for entry in data:
            if not isinstance(entry, dict):
                continue
            entry_id = str(entry.get("id", ""))
            # IDがない古い履歴は内容をそのまま残すため仮IDで重複判定。
            dedupe_key = entry_id or json.dumps(entry, ensure_ascii=False, sort_keys=True)
            if dedupe_key in seen_ids:
                continue
            seen_ids.add(dedupe_key)
            merged_history.append(entry)

    if merged_history:
        tmp = user_history_fl + ".migrate.tmp"
        with open(tmp, "w", encoding="utf-8", newline="") as f:
            json.dump(merged_history[-500:], f, ensure_ascii=False, indent=2)
        os.replace(tmp, user_history_fl)

    # 移行元が無い場合も含め、一度確認したことを記録する。
    with open(legacy_migration_marker, "w", encoding="utf-8") as f:
        f.write("migrated\n")


migrate_legacy_user_data()


def read_dictionary_words():
    """基本単語帳（words.txt + words2.txt 以降）+ user_words.txt を
    重複なし・登録順維持で返す。"""

    words = []
    used = set()

    for path in (*base_dictionary_files(), user_wd_fl):
        try:
            with open(path, encoding="utf-8-sig") as f:
                for line in f:
                    word = line.strip()
                    if not word or word.startswith("#"):
                        continue
                    if word in used:
                        continue
                    used.add(word)
                    words.append(word)
        except FileNotFoundError:
            # user_words.txt は初回起動時には無くてよい。
            # words.txt が無い場合も、画面上で追加できるようここでは止めない。
            continue

    return words


def dictionary_file_mtimes():
    """キャッシュ更新判定用。基本辞書（分割ファイル含む）と追加辞書の
    更新時刻を返す。分割ファイルが増えた場合もタプルの長さが変わるため
    キャッシュは作り直される。"""

    result = []
    for path in (*base_dictionary_files(), user_wd_fl):
        try:
            result.append(os.path.getmtime(path))
        except OSError:
            result.append(0)
    return tuple(result)


def bud_dic(rl, us12):

    new_dict = {}
    hard_index = {}
    reading_by_word = {}
    length_counts = {
        "3以下": 0,
        "4": 0,
        "5": 0,
        "6": 0,
        "7以上": 0,
    }
    new_ct = 0

    for word in read_dictionary_words():

        red = prp_wd(word)
        reading_by_word[word] = red

        red_len = len(red)

        # 最終キー、分類タグ、羅列削除前キーをまとめて作る。
        vowel, hard_vowel, pre_rep_vowel = ext_keys_f_red(
            red,
            rl,
            us12
        )

        if vowel not in new_dict:
            new_dict[vowel] = []

        item = (word, red_len, hard_vowel, pre_rep_vowel, red)

        new_dict[vowel].append(item)

        if hard_vowel not in hard_index:
            hard_index[hard_vowel] = []

        hard_index[hard_vowel].append(item)

        add_length_count(length_counts, vowel)

        new_ct += 1

    for key in new_dict:
        new_dict[key].sort(key=lambda x: x[1])

    for key in hard_index:
        hard_index[key].sort(key=lambda x: x[1])

    return new_dict, new_ct, hard_index, length_counts, reading_by_word



def collect_search_results(vowel_dict, key, query_pre_rep=None, hard_index=None):

    # 検索キーに一致するものを返す。
    # hard_index が渡された場合は、分類タグ一致を全辞書走査せずに拾う。

    restrict_by_pre_rep = (
        query_pre_rep is not None
        and query_pre_rep != key
    )

    results = []
    seen_words = set()

    for item in vowel_dict.get(key, []):
        word = item[0]
        item_pre_rep = item[3] if len(item) >= 4 else ""

        if restrict_by_pre_rep and item_pre_rep != query_pre_rep:
            continue

        if word not in seen_words:
            results.append(item)
            seen_words.add(word)

    # 検索語が羅列削除で短くならない場合だけ、分類タグそのものに一致する語も補助的に拾う。
    # 以前は vowel_dict 全体を走査していたが、hard_index がある場合は直接参照する。
    if not restrict_by_pre_rep:

        if hard_index is not None:
            hard_entries = hard_index.get(key, [])
        else:
            hard_entries = []
            for entries in vowel_dict.values():
                hard_entries.extend(entries)

        for item in hard_entries:
            word = item[0]
            hard_key = item[2] if len(item) >= 3 else ""

            if hard_key == key and word not in seen_words:
                results.append(item)
                seen_words.add(word)

    results.sort(key=lambda x: x[1])

    return results


def get_actual_search_display_key(final_key, pre_rep_key):
    """
    画面に出す検索キー。
    羅列削除で final_key が短くなった場合、実際の検索では pre_rep_key も
    一致条件として使うため、ユーザーに見せるキーもその実照合形へ統一する。
    """
    if pre_rep_key is not None and pre_rep_key != final_key:
        return pre_rep_key
    return final_key



# ===========================
# 表示用
# ===========================

def has_same_hard_group(entries):

    counts = {}

    for item in entries:
        if len(item) >= 3:
            hard_key = item[2]
        else:
            hard_key = ""

        counts[hard_key] = counts.get(hard_key, 0) + 1

    return any(v >= 2 for v in counts.values())


def middle_u_remove_distance(source_key, target_key, max_remove=2):

    if not source_key or not target_key:
        return None

    if source_key == target_key:
        return 0

    best = None

    def dfs(chars, removed):
        nonlocal best

        current = "".join(chars)

        if current == target_key:
            if best is None or removed < best:
                best = removed
            return

        if removed >= max_remove:
            return

        if best is not None and removed >= best:
            return

        # targetより短くなったら成立しない
        if len(chars) <= len(target_key):
            return

        for i, ch in enumerate(chars):
            # 「中間のう」だけ削除候補にする
            if ch != "う":
                continue
            if i == 0 or i == len(chars) - 1:
                continue

            nxt = chars[:i] + chars[i + 1:]
            dfs(nxt, removed + 1)

    dfs(list(source_key), 0)

    if best in (1, 2):
        return best

    return None



def display_sort_length(red):
    """
    同一検索タグ内の表示順に使う長さ。
    ・普通の文字 = 1
    ・拗音（きょ/しゃ/ちゅ 等）は2文字で1
    ・音節部分（ん/っ/ー、長音として読む後続の い/う） = 0.5
    ・最後の文字が音節部分なら、その最後の1文字は数えない
    """
    chars = list(red)
    if not chars:
        return 0.0

    syllable_flags = [False] * len(chars)

    # ん・っ・ー は音節部分。
    for i, ch in enumerate(chars):
        if ch in ("ん", "ン", "っ", "ッ", "ー"):
            syllable_flags[i] = True

    # え段+い / お段+う / う段+う の後ろ側は長音相当の音節部分。
    # 小さい仮名の直後（例：きょう）の「う」も、その小さい仮名の母音で判定する。
    for i in range(1, len(chars)):
        ch = chars[i]
        if ch not in ("い", "イ", "う", "ウ"):
            continue

        prev = chars[i - 1]
        if prev in sm_mp:
            prev_vowel = sm_mp[prev]
        else:
            prev_vowel = vw_mp.get(prev)

        if ch in ("い", "イ") and prev_vowel == "え":
            syllable_flags[i] = True
        elif ch in ("う", "ウ") and prev_vowel in ("お", "う"):
            syllable_flags[i] = True

    total = 0.0
    last_index = len(chars) - 1
    i = 0

    while i < len(chars):
        ch = chars[i]

        # 拗音・小書き仮名は、直前のかなと合わせて1文字分として数える。
        # 例：キョ = 1、シュ = 1、チャ = 1
        if i + 1 < len(chars) and chars[i + 1] in sm_mp:
            total += 1.0
            i += 2
            continue

        if syllable_flags[i]:
            # 語末の音節部分は完全に数えない。
            if i == last_index:
                i += 1
                continue
            total += 0.5
        else:
            total += 1.0

        i += 1

    return total


def tag_display_order_info(word, red, hard_key):
    """
    同じ検索タグ内の表示順を決める。
    0: 普通の同母音2連続
    1: ん・っ・ー等の音節要素を含む
    2: 語末同母音3連続
    3: 語末同母音4連続以上

    各区分内は読み文字数が短い順。
    """
    target = hard_key[-1] if hard_key else None

    # 元の読みを、検索タグ生成時に近い形へそろえる。
    normalized = st0(red, remove_sokuon=False)
    full_seq = st1(normalized)
    vowel_seq = rem_no_vw(full_seq)

    trailing_same = 0
    if target:
        for ch in reversed(vowel_seq):
            if ch == target:
                trailing_same += 1
            else:
                break

    # 「音節を含む」判定は、単語全体ではなく
    # 最後の同母音羅列の範囲だけを見る。
    #
    # 例:
    #   視界良好   ... お・ー・お・ー  → 音節あり
    #   立体音響   ... お・ん・お      → 音節あり
    # 語の前半など、最後の羅列より前にある ん/っ/ー は無視する。
    suffix_seq = []
    if target and trailing_same >= 2:
        seen_target = 0
        for ch in reversed(full_seq):
            if ch in ("あ", "い", "う", "え", "お"):
                if ch != target:
                    break
                seen_target += 1
                suffix_seq.append(ch)
                if seen_target >= trailing_same:
                    break
            else:
                # 最後の同母音羅列の間にある音節要素も保持する。
                suffix_seq.append(ch)

        suffix_seq.reverse()

    has_syllable_mark = any(
        ch in ("ん", "ン", "っ", "ッ", "ー")
        for ch in suffix_seq
    )

    # 語末同母音3連続以上は、ん・っ・ー等の音節要素より優先する。
    # 例：いたわりロボット は「っ」を含むが、語末3連続グループに入れる。
    if trailing_same >= 4:
        tier = 3
    elif trailing_same == 3:
        tier = 2
    elif has_syllable_mark:
        tier = 1
    else:
        tier = 0

    return tier, display_sort_length(red), word


def order_search_tag_groups(groups):
    """
    語末同母音2個を残した派生タグを、元の通常タグの直下へ置く。
    例：いあいお → いあいおお
    それ以外は元の出現順をなるべく維持する。
    """
    if not groups:
        return groups

    by_key = {g.get("hard_key", ""): g for g in groups}
    original_index = {g.get("hard_key", ""): i for i, g in enumerate(groups)}
    emitted = set()
    ordered = []

    for g in groups:
        key = g.get("hard_key", "")
        if key in emitted:
            continue

        # このタグ自身が「末尾同母音2個」の派生タグで、元タグが存在する場合は
        # 元タグ側の処理時に直下へ出すのでここでは飛ばす。
        if len(key) >= 2 and key[-1] == key[-2]:
            base_key = key[:-1]
            if base_key in by_key:
                continue

        ordered.append(g)
        emitted.add(key)

        # 元タグの直下に、末尾母音を1個増やした派生タグを置く。
        if key:
            derived_key = key + key[-1]
            if derived_key in by_key and derived_key not in emitted:
                ordered.append(by_key[derived_key])
                emitted.add(derived_key)

    # 念のため未出力があれば元順で末尾へ。
    for g in groups:
        key = g.get("hard_key", "")
        if key not in emitted:
            ordered.append(g)
            emitted.add(key)

    return ordered


def make_grouped_lines(entries):

    groups = []
    index = {}

    for item in entries:

        word = item[0]
        red_len = item[1] if len(item) >= 2 else 0
        hard_key = item[2] if len(item) >= 3 else ""

        if hard_key not in index:
            index[hard_key] = len(groups)
            groups.append({
                "hard_key": hard_key,
                "items": []
            })

        red = item[4] if len(item) >= 5 else prp_wd(word)

        groups[index[hard_key]]["items"].append({
            "word": word,
            "red_len": red_len,
            "red": red,
            "kind": "normal",
            "source_key": hard_key,
        })

    # 検索タグ全体の順序を整理する。
    # 語末同母音2個を残した派生タグは、元の通常タグの直下へ置く。
    groups = order_search_tag_groups(groups)

    display_items = []
    copy_words_base = []
    copy_words_all = []
    other_groups = []

    main_groups = [g for g in groups if len(g["items"]) >= 2]

    for group in groups:
        if len(group["items"]) < 2:
            other_groups.append({
                "hard_key": group["hard_key"],
                "items": group["items"],
                "attached_to": None,
                "color_type": None,
            })

    # 「その他」候補のうち、主要分類に対して中間の「う」を1つ消すと一致するものは赤、
    # 2つ消すと一致するものは紫として、その分類内に入れる。
    # ただし表示位置は分類の最後にまとめず、通常単語と同じ並びの中に混ぜる。
    attachments = {g["hard_key"]: [] for g in main_groups}
    remaining_other_items = []

    for other in other_groups:

        src_key = other["hard_key"]
        best_target = None
        best_dist = None

        for main in main_groups:
            dist = middle_u_remove_distance(src_key, main["hard_key"], 2)
            if dist is None:
                continue
            if best_dist is None or dist < best_dist:
                best_dist = dist
                best_target = main["hard_key"]

        if best_target is not None:
            color_type = "red" if best_dist == 1 else "purple"
            for item in other["items"]:
                attachments[best_target].append({
                    "word": item["word"],
                    "red_len": item.get("red_len", 0),
                    "red": item.get("red", prp_wd(item["word"])),
                    "source_key": src_key,
                    "kind": color_type,
                })
        else:
            remaining_other_items.extend(other["items"])

    # 2語以上ある分類だけ先に表示
    for group in groups:

        hard_key = group["hard_key"]
        items = group["items"]

        if len(items) >= 2:

            attached = attachments.get(hard_key, [])
            combined = []
            for item in items:
                combined.append({
                    "word": item["word"],
                    "red_len": item.get("red_len", 0),
                    "red": item.get("red", prp_wd(item["word"])),
                    "kind": "normal",
                    "source_key": hard_key,
                })
            combined.extend(attached)

            # 同じ検索タグ内は、語末構造の種類 → 読み文字数の短い順で並べる。
            # 同順位では通常→赤→紫の順。
            kind_order = {"normal": 0, "red": 1, "purple": 2}
            for x in combined:
                x["_display_tier"], x["_display_len"], x["_display_word"] = tag_display_order_info(
                    x.get("word", ""),
                    x.get("red", ""),
                    hard_key,
                )

            combined.sort(
                key=lambda x: (
                    x.get("_display_tier", 0),
                    x.get("_display_len", x.get("red_len", 0)),
                    kind_order.get(x.get("kind"), 9),
                    x.get("_display_word", x.get("word", "")),
                )
            )

            base_words = [x["word"] for x in combined if x.get("kind") == "normal"]
            all_words = [x["word"] for x in combined]

            display_items.append({
                "type": "tag",
                "text": f"ー{hard_key}ー",
                "copy_text_base": "\n".join(base_words),
                "copy_text_all": "\n".join(all_words),
            })

            prev_tier = None
            for item in combined:
                current_tier = item.get("_display_tier", 0)

                # 表示区分が切り替わるところだけ1行空ける。
                if prev_tier is not None and current_tier != prev_tier:
                    display_items.append({
                        "type": "blank",
                        "text": ""
                    })

                if item.get("kind") == "red":
                    item_type = "word_red"
                elif item.get("kind") == "purple":
                    item_type = "word_purple"
                else:
                    item_type = "word"

                display_items.append({
                    "type": item_type,
                    "text": item["word"],
                    "source_key": item.get("source_key", ""),
                })

                if item.get("kind") == "normal":
                    copy_words_base.append(item["word"])
                copy_words_all.append(item["word"])

                prev_tier = current_tier

            # グループ間だけ空ける
            display_items.append({
                "type": "blank",
                "text": ""
            })

    # 残った1語だけの分類は最後に「その他」としてまとめる
    if remaining_other_items:
        remaining_other_items.sort(key=lambda x: (x.get("red_len", 0), x.get("word", "")))
        remaining_other_words = [x["word"] for x in remaining_other_items]

        display_items.append({
            "type": "tag",
            "text": "ーその他ー",
            "copy_text_base": "\n".join(remaining_other_words),
            "copy_text_all": "\n".join(remaining_other_words),
        })

        for word in remaining_other_words:
            display_items.append({
                "type": "word",
                "text": word
            })
            copy_words_base.append(word)
            copy_words_all.append(word)

    if display_items and display_items[-1]["type"] == "blank":
        display_items.pop()

    return display_items, "\n".join(copy_words_base), "\n".join(copy_words_all)

def render_grouped_result(entries):

    display_items, copy_text_base, copy_text_all = make_grouped_lines(entries)

    body_parts = []

    for item in display_items:

        text = html.escape(item["text"])

        if item["type"] == "tag":
            tag_copy_base_attr = attr_text(item.get("copy_text_base", ""))
            tag_copy_all_attr = attr_text(item.get("copy_text_all", ""))
            body_parts.append(
                f'<div class="tag-row"><span class="tag">{text}</span>'
                f'''<button class="tag-copy-btn" data-base="{tag_copy_base_attr}" data-all="{tag_copy_all_attr}" onclick="const b=this.closest(\'.result-box\'); const inc=b.querySelector(\'.include-colored\')?.checked; navigator.clipboard.writeText(inc ? this.dataset.all : this.dataset.base); this.innerText=\'コピー済み\'; setTimeout(() => this.innerText=\'コピー\', 1200);">コピー</button>'''
                f'</div>'
            )
        elif item["type"] == "blank":
            body_parts.append('<div class="blank"></div>')
        elif item["type"] == "word_red":
            title = html.escape(item.get("source_key", ""))
            body_parts.append(f'<div class="word word-red" title="{title}">{text}</div>')
        elif item["type"] == "word_purple":
            title = html.escape(item.get("source_key", ""))
            body_parts.append(f'<div class="word word-purple" title="{title}">{text}</div>')
        else:
            body_parts.append(f'<div class="word">{text}</div>')

    # 余計なインデントや改行が表示に混ざらないように、HTMLは詰めて作る
    body_html = "".join(body_parts)
    copy_base_attr = attr_text(copy_text_base)
    copy_all_attr = attr_text(copy_text_all)

    box_html = (
        '<div class="result-box">'
        '<label class="copy-option"><input type="checkbox" class="include-colored"> 赤・紫もコピー</label>'
        f'''<button class="copy-btn" data-base="{copy_base_attr}" data-all="{copy_all_attr}" onclick="const b=this.closest(\'.result-box\'); const inc=b.querySelector(\'.include-colored\')?.checked; navigator.clipboard.writeText(inc ? this.dataset.all : this.dataset.base); this.innerText=\'コピー済み\'; setTimeout(() => this.innerText=\'コピー\', 1200);">コピー</button>'''
        f'<div class="result-body">{body_html}</div>'
        '</div>'
        '<style>'
        '.result-box{'
        'position:relative;'
        'border:1px solid rgba(49,51,63,.2);'
        'border-radius:.5rem;'
        'padding:2rem 1rem .8rem 1rem;'
        'background:rgb(250,250,250);'
        'font-family:ui-monospace,SFMono-Regular,Menlo,Monaco,Consolas,"Liberation Mono","Courier New",monospace;'
        'font-size:.95rem;'
        'line-height:1.25;'
        'white-space:normal;'
        '}'
        '.copy-option{position:absolute;top:.38rem;left:.55rem;font-size:.78rem;line-height:1.2;color:#444;display:flex;align-items:center;gap:.25rem;}'
        '.copy-option input{margin:0;}'
        '.copy-btn{'
        'position:absolute;'
        'top:.35rem;'
        'right:.45rem;'
        'border:1px solid rgba(49,51,63,.25);'
        'border-radius:.35rem;'
        'background:white;'
        'padding:.2rem .55rem;'
        'cursor:pointer;'
        'font-size:.8rem;'
        'line-height:1.2;'
        '}'
        '.copy-btn:hover{background:rgb(240,242,246);}'
        '.result-body{margin:0;padding:0;}'
        '.tag-row{display:flex;align-items:center;gap:.45rem;margin:0;padding:0;line-height:1.35;}'
        '.tag{color:#7CFC00;font-weight:700;margin:0;padding:0;line-height:1.35;}'
        '.tag-copy-btn{border:1px solid rgba(49,51,63,.25);border-radius:.32rem;background:white;padding:.08rem .42rem;cursor:pointer;font-size:.72rem;line-height:1.15;}'
        '.tag-copy-btn:hover{background:rgb(240,242,246);}'
        '.word{color:#111;margin:0;padding:0;line-height:1.35;}'
        '.word-red{color:#d90000;font-weight:700;}'
        '.word-purple{color:#8a2be2;font-weight:700;}'
        '.blank{height:.75rem;margin:0;padding:0;}'
        '</style>'
    )

    height = max(120, min(10000, 65 + len(display_items) * 22))
    components.html(box_html, height=height, scrolling=False)

# ===========================
# 母音フラッシュカード用
# ===========================

@st.cache_data
def ld_flash_dic(
    rl,
    us12
):
    return bud_dic(
        rl,
        us12
    )

def get_flash_candidates(vowel_dict, target_len, length_mode="ちょうど"):
    """指定文字数（ちょうど / 以上）に合い、2語以上ある検索キーだけを返す。"""

    candidates = []

    for key, entries in vowel_dict.items():

        key_len = len(key)

        if length_mode == "以上":
            if key_len < target_len:
                continue
        else:
            if key_len != target_len:
                continue

        if len(entries) < 2:
            continue

        candidates.append(key)

    candidates.sort(key=lambda x: (len(x), x))

    return candidates


def make_flash_answer_html(entries, output_mode, answer_key):

    display_items, copy_text_base, copy_text_all = make_grouped_lines(entries)

    body_parts = []

    if output_mode == "単語で出力" and answer_key:
        body_parts.append(
            f'<div class="flash-answer-key">母音：{html.escape(answer_key)}</div>'
        )

    for item in display_items:

        text = html.escape(item["text"])

        if item["type"] == "tag":
            tag_copy_base_attr = attr_text(item.get("copy_text_base", ""))
            tag_copy_all_attr = attr_text(item.get("copy_text_all", ""))
            body_parts.append(
                f'<div class="flash-tag-row"><span class="flash-tag">{text}</span>'
                f'''<button class="flash-tag-copy-btn" data-base="{tag_copy_base_attr}" data-all="{tag_copy_all_attr}" onclick="const b=this.closest(\'.flash-answer-box\'); const inc=b.querySelector(\'.flash-include-colored\')?.checked; navigator.clipboard.writeText(inc ? this.dataset.all : this.dataset.base); this.innerText=\'コピー済み\'; setTimeout(() => this.innerText=\'コピー\', 1200);">コピー</button>'''
                f'</div>'
            )
        elif item["type"] == "blank":
            body_parts.append('<div class="flash-blank"></div>')
        elif item["type"] == "word_red":
            title = html.escape(item.get("source_key", ""))
            body_parts.append(f'<div class="flash-word flash-word-red" title="{title}">{text}</div>')
        elif item["type"] == "word_purple":
            title = html.escape(item.get("source_key", ""))
            body_parts.append(f'<div class="flash-word flash-word-purple" title="{title}">{text}</div>')
        else:
            body_parts.append(f'<div class="flash-word">{text}</div>')

    body_html = "".join(body_parts)
    copy_base_attr = attr_text(copy_text_base)
    copy_all_attr = attr_text(copy_text_all)

    return (
        '<div class="flash-answer-box">'
        '<label class="flash-copy-option"><input type="checkbox" class="flash-include-colored"> 赤・紫もコピー</label>'
        f'''<button class="flash-copy-btn" data-base="{copy_base_attr}" data-all="{copy_all_attr}" onclick="const b=this.closest(\'.flash-answer-box\'); const inc=b.querySelector(\'.flash-include-colored\')?.checked; navigator.clipboard.writeText(inc ? this.dataset.all : this.dataset.base); this.innerText=\'コピー済み\'; setTimeout(() => this.innerText=\'コピー\', 1200);">コピー</button>'''
        f'<div class="flash-answer-body">{body_html}</div>'
        '</div>'
    )



def render_flash_html(
    display_text,
    output_mode,
    previous_text="",
    answer_entries=None,
    answer_key="",
    show_answer=False,
    animate=True,
    slide_dir="right",
):

    display_text = html.escape(display_text or "")
    previous_text = html.escape(previous_text or "")
    answer_key_raw = answer_key or ""
    answer_entries = answer_entries or []

    prev_html = ""
    if previous_text and animate:
        old_class = "flash-card-old-left" if slide_dir == "left" else "flash-card-old-right"
        prev_html = (
            f'<div class="flash-card {old_class}">'
            f'{previous_text}'
            '</div>'
        )

    if output_mode == "単語で出力":
        card_border = "#ffb000"
    else:
        card_border = "#20c878"

    answer_html = ""
    if show_answer:
        answer_html = make_flash_answer_html(
            answer_entries,
            output_mode,
            answer_key_raw,
        )

    current_class = "flash-card-current" if animate else "flash-card-current-noanim"

    block = f"""
    <div class="flash-wrap">
        {prev_html}
        <div class="flash-card {current_class}" style="border-color:{card_border};">
            {display_text}
        </div>
        {answer_html}
    </div>
    <style>
    .flash-wrap{{
        position:relative;
        overflow:hidden;
        margin:1rem 0 .8rem 0;
        width:100%;
        max-width:100%;
        box-sizing:border-box;
    }}
    .flash-card{{
        padding:1.15rem 1rem;
        border:5px solid #20c878;
        border-radius:12px;
        text-align:center;
        font-size:clamp(1.55rem, 6vw, 2.2rem);
        font-weight:800;
        color:white;
        background:rgba(0,0,0,.28);
        line-height:1.25;
        min-height:92px;
        display:flex;
        align-items:center;
        justify-content:center;
        box-sizing:border-box;
        overflow-wrap:anywhere;
        word-break:break-word;
    }}
    .flash-card-current{{
        animation:slideIn .18s ease-out both;
    }}
    .flash-card-current-noanim{{
        animation:none;
    }}
    .flash-card-old-right, .flash-card-old-left{{
        position:absolute;
        left:0;
        right:0;
        top:0;
        z-index:2;
    }}
    .flash-card-old-right{{
        animation:slideOutRight .26s ease-in both;
    }}
    .flash-card-old-left{{
        animation:slideOutLeft .26s ease-in both;
    }}
    .flash-answer-box{{
        position:relative;
        margin-top:.8rem;
        padding:2rem 1rem .85rem 1rem;
        border:3px solid #ff315f;
        border-radius:10px;
        background:rgba(255,255,255,.94);
        font-family:ui-monospace,SFMono-Regular,Menlo,Monaco,Consolas,"Liberation Mono","Courier New",monospace;
        font-size:clamp(.9rem, 3.6vw, 1rem);
        line-height:1.35;
        white-space:normal;
        color:#111;
        box-sizing:border-box;
    }}
    .flash-copy-option{{
        position:absolute;
        top:.38rem;
        left:.55rem;
        font-size:.78rem;
        line-height:1.2;
        color:#444;
        display:flex;
        align-items:center;
        gap:.25rem;
    }}
    .flash-copy-option input{{margin:0;}}
    .flash-copy-btn{{
        position:absolute;
        top:.35rem;
        right:.45rem;
        border:1px solid rgba(49,51,63,.25);
        border-radius:.35rem;
        background:white;
        padding:.2rem .55rem;
        cursor:pointer;
        font-size:.8rem;
        line-height:1.2;
        z-index:3;
    }}
    .flash-copy-btn:hover{{background:rgb(240,242,246);}}
    .flash-answer-body{{margin:0;padding:0;}}
    .flash-answer-key{{
        font-weight:800;
        margin:0 0 .4rem 0;
        padding-right:4.2rem;
        color:#ff315f;
        line-height:1.35;
    }}
    .flash-tag-row{{display:flex;align-items:center;gap:.45rem;margin:0;padding:0;line-height:1.35;}}
    .flash-tag{{color:#7CFC00;font-weight:800;margin:0;padding:0;line-height:1.35;}}
    .flash-tag-copy-btn{{border:1px solid rgba(49,51,63,.25);border-radius:.32rem;background:white;padding:.08rem .42rem;cursor:pointer;font-size:.72rem;line-height:1.15;}}
    .flash-tag-copy-btn:hover{{background:rgb(240,242,246);}}
    .flash-word{{color:#111;margin:0;padding:0;line-height:1.35;}}
    .flash-word-red{{color:#d90000;font-weight:800;}}
    .flash-word-purple{{color:#8a2be2;font-weight:800;}}
    .flash-blank{{height:.75rem;margin:0;padding:0;}}
    @keyframes slideOutRight{{
        from{{transform:translateX(0);opacity:1;}}
        to{{transform:translateX(115%);opacity:.05;}}
    }}
    @keyframes slideOutLeft{{
        from{{transform:translateX(0);opacity:1;}}
        to{{transform:translateX(-115%);opacity:.05;}}
    }}
    @keyframes slideIn{{
        from{{transform:translateX(-4%);opacity:.65;}}
        to{{transform:translateX(0);opacity:1;}}
    }}
    @media (max-width: 640px){{
        .flash-wrap{{margin:.75rem 0 .6rem 0;}}
        .flash-card{{min-height:78px;padding:.9rem .65rem;border-width:4px;}}
        .flash-answer-box{{padding:.7rem .7rem .8rem .7rem;border-width:2.5px;}}
        .flash-copy-btn{{font-size:.75rem;padding:.16rem .45rem;}}
    }}
    </style>
    """
    display_count = len(make_grouped_lines(answer_entries)[0]) if show_answer and answer_entries else 0
    base_height = 150
    if show_answer:
        base_height += 85 + display_count * 22
        if output_mode == "単語で出力":
            base_height += 28
    components.html(block, height=max(150, min(12000, base_height)), scrolling=False)


def make_history_item(display, key, entries, output_mode):

    words = [item[0] for item in entries]

    return {
        "display": display,
        "key": key,
        "words": words,
        "output_mode": output_mode,
    }


def render_flash_history(history):

    if not history:
        st.caption("履歴はまだありません。")
        return

    st.markdown("**履歴（最新5件）**")

    for idx, item in enumerate(history, start=1):
        display = html.escape(item.get("display", ""))
        key = html.escape(item.get("key", ""))
        words = item.get("words", [])
        output_mode = item.get("output_mode", "")

        word_lines = "".join(
            f'<div class="hist-word">{html.escape(word)}</div>'
            for word in words
        )

        if output_mode == "単語で出力":
            answer_head = f"母音：{key}"
        else:
            answer_head = "答え"

        hist_html = f"""
        <div class="hist-card">
            <div class="hist-no">{idx}</div>
            <div class="hist-label">お題</div>
            <div class="hist-title">{display}</div>
            <details>
                <summary>{html.escape(answer_head)}（{len(words)}語）</summary>
                <div class="hist-words">{word_lines}</div>
            </details>
        </div>
        """
        st.markdown(hist_html, unsafe_allow_html=True)

    st.markdown(
        """
        <style>
        .hist-card{
            position:relative;
            border:1px solid rgba(49,51,63,.22);
            border-radius:10px;
            background:rgba(255,255,255,.86);
            padding:.55rem .65rem .6rem 2.25rem;
            margin:0 0 .55rem 0;
            box-sizing:border-box;
        }
        .hist-no{
            position:absolute;
            top:.52rem;
            left:.55rem;
            width:1.25rem;
            height:1.25rem;
            border-radius:999px;
            background:#20c878;
            color:white;
            font-size:.78rem;
            font-weight:800;
            display:flex;
            align-items:center;
            justify-content:center;
        }
        .hist-label{font-size:.72rem;opacity:.68;line-height:1.1;}
        .hist-title{font-size:1rem;font-weight:800;line-height:1.25;overflow-wrap:anywhere;word-break:break-word;}
        .hist-card details{margin-top:.25rem;font-size:.86rem;line-height:1.3;}
        .hist-card summary{cursor:pointer;color:#ff315f;font-weight:800;}
        .hist-words{margin-top:.25rem;font-family:ui-monospace,SFMono-Regular,Menlo,Monaco,Consolas,"Liberation Mono","Courier New",monospace;}
        .hist-word{margin:0;padding:0;line-height:1.25;}
        @media (max-width: 640px){
            .hist-card{padding:.5rem .55rem .55rem 2.05rem;margin-bottom:.45rem;}
            .hist-title{font-size:.95rem;}
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_answer_button_card():
    st.markdown(
        """
        <style>
        div[data-testid="stButton"] button[kind="secondary"]{
            min-height:82px;
            border:5px solid #ff315f;
            border-radius:12px;
            background:rgba(0,0,0,.20);
            color:white;
            font-size:clamp(1.35rem, 5vw, 2rem);
            font-weight:800;
            white-space:normal;
            line-height:1.15;
        }
        div[data-testid="stButton"] button[kind="secondary"]:hover{
            border-color:#ff315f;
            color:white;
            background:rgba(0,0,0,.30);
        }
        @media (max-width: 640px){
            div[data-testid="stButton"] button[kind="secondary"]{
                min-height:68px;
                border-width:4px;
            }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_flashcard_section():

    with st.container(border=True):

        flash_rl_nm = {
            "ばりかた": 0,
            "かため": 1,
            "ふつう": 2,
            "やわめ": 3,
            "音節分け": 4,
        }

        flash_rl_lb = st.radio(
            "フラッシュカードの変換ルール",
            list(flash_rl_nm.keys()),
            horizontal=True,
            index=2,
            key="flash_rule"
        )
        flash_rl = flash_rl_nm[flash_rl_lb]
        flash_us12 = True

        output_mode = st.radio(
            "出力方法",
            ["母音で出力", "単語で出力"],
            horizontal=True,
            index=0,
            key="flash_output_mode"
        )

        st.markdown("**文字数を指定**")
        length_mode = st.radio(
            "文字数条件",
            ["ちょうど", "以上"],
            horizontal=True,
            index=0,
            key="flash_len_mode",
        )
        target_len = int(st.number_input(
            "文字数を指定",
            min_value=1,
            max_value=100,
            value=4,
            step=1,
            key="flash_len_number",
            label_visibility="collapsed"
        ))

        init_values = {
            "flash_card_key": "",
            "flash_card_words": [],
            "flash_card_entries": [],
            "flash_card_answer": False,
            "flash_card_rule": flash_rl_lb,
            "flash_card_len": target_len,
            "flash_card_len_mode": length_mode,
            "flash_card_us12": flash_us12,
            "flash_card_output_mode": output_mode,
            "flash_card_display": "",
            "flash_card_previous_display": "",
            "flash_card_anim": False,
            "flash_card_slide_dir": "right",
            "flash_card_history": [],
            "flash_card_candidate_count": None,
            "flash_card_word_count": None,
            "flash_card_no_candidates": False,
        }
        for k, v in init_values.items():
            if k not in st.session_state:
                st.session_state[k] = v

        changed_cond = (
            st.session_state.flash_card_rule != flash_rl_lb
            or st.session_state.flash_card_len != target_len
            or st.session_state.flash_card_len_mode != length_mode
            or st.session_state.flash_card_us12 != flash_us12
            or st.session_state.flash_card_output_mode != output_mode
        )
        if changed_cond:
            st.session_state.flash_card_key = ""
            st.session_state.flash_card_words = []
            st.session_state.flash_card_entries = []
            st.session_state.flash_card_answer = False
            st.session_state.flash_card_rule = flash_rl_lb
            st.session_state.flash_card_len = target_len
            st.session_state.flash_card_len_mode = length_mode
            st.session_state.flash_card_us12 = flash_us12
            st.session_state.flash_card_output_mode = output_mode
            st.session_state.flash_card_display = ""
            st.session_state.flash_card_previous_display = ""
            st.session_state.flash_card_anim = False
            st.session_state.flash_card_slide_dir = "right"
            st.session_state.flash_card_candidate_count = None
            st.session_state.flash_card_word_count = None
            st.session_state.flash_card_no_candidates = False

        flash_len_label = (
            f"{target_len}文字以上" if length_mode == "以上" else f"{target_len}文字"
        )
        candidate_count = st.session_state.get("flash_card_candidate_count")
        word_count = st.session_state.get("flash_card_word_count")
        if candidate_count is None:
            st.caption(f"条件: {flash_len_label} / 『めくる』時に対象を読み込みます。")
        else:
            st.caption(
                f"条件: {flash_len_label} / 対象母音数: {candidate_count:,} / 登録単語数: {word_count or 0:,}"
            )

        left_col, hist_col = st.columns([3.1, 1.25], gap="large")
        with left_col:
            if st.button("めくる", key="flash_flip"):
                flash_dic, flash_ct, _, _, _ = ld_flash_dic(flash_rl, flash_us12)
                candidates = get_flash_candidates(flash_dic, target_len, length_mode)
                st.session_state.flash_card_candidate_count = len(candidates)
                st.session_state.flash_card_word_count = flash_ct

                if candidates:
                    st.session_state.flash_card_no_candidates = False
                    selected_key = random.choice(candidates)
                    selected_entries = flash_dic[selected_key]
                    selected_words = [item[0] for item in selected_entries]
                    st.session_state.flash_card_previous_display = st.session_state.flash_card_display
                    st.session_state.flash_card_anim = bool(st.session_state.flash_card_display)
                    st.session_state.flash_card_slide_dir = random.choice(["left", "right"])
                    st.session_state.flash_card_key = selected_key
                    st.session_state.flash_card_words = selected_words
                    st.session_state.flash_card_entries = selected_entries
                    st.session_state.flash_card_answer = False
                    if output_mode == "単語で出力":
                        st.session_state.flash_card_display = random.choice(selected_words)
                    else:
                        st.session_state.flash_card_display = selected_key
                    new_hist = make_history_item(
                        st.session_state.flash_card_display, selected_key, selected_entries, output_mode
                    )
                    st.session_state.flash_card_history = (
                        [new_hist] + st.session_state.flash_card_history
                    )[:5]
                else:
                    st.session_state.flash_card_no_candidates = True
                    st.session_state.flash_card_key = ""
                    st.session_state.flash_card_words = []
                    st.session_state.flash_card_entries = []
                    st.session_state.flash_card_answer = False
                    st.session_state.flash_card_display = ""

            if st.session_state.get("flash_card_no_candidates"):
                st.warning("この条件に合う、2語以上ある母音がありません。")
            elif st.session_state.flash_card_key:
                render_flash_html(
                    st.session_state.flash_card_display,
                    output_mode,
                    previous_text=st.session_state.flash_card_previous_display,
                    answer_entries=st.session_state.flash_card_entries,
                    answer_key=st.session_state.flash_card_key,
                    show_answer=st.session_state.flash_card_answer,
                    animate=st.session_state.flash_card_anim and not st.session_state.flash_card_answer,
                    slide_dir=st.session_state.flash_card_slide_dir,
                )
                if not st.session_state.flash_card_answer:
                    render_answer_button_card()
                    if st.button(
                        "答えを出す", key="flash_show_answer_big", use_container_width=True
                    ):
                        st.session_state.flash_card_answer = True
                        st.session_state.flash_card_anim = False
                        st.session_state.flash_card_previous_display = ""
                        st.rerun()
            else:
                st.info("めくるボタンを押してください。")

        with hist_col:
            render_flash_history(st.session_state.flash_card_history)


# ===========================
# 韻探し
# ===========================

@st.cache_data
def ld_rhyme_finder_index(rl, dictionary_mtimes):
    """
    選択した変換ルールの韻グループを文字数別に索引化する。
    rl と words.txt / user_words.txt の更新時刻をキャッシュキーに含めることで、
    必要なルールだけを作成し、辞書更新時は自動で再構築する。
    """

    vowel_dict, word_count, _, _, _ = bud_dic(rl, True)
    groups_by_length = {}

    for key, entries in vowel_dict.items():
        # 「韻」として並べるため、同じ検索キーに2語以上あるものだけ対象にする。
        if not key or len(entries) < 2:
            continue

        # 同一単語が重複しないようにしつつ、辞書側の並び順は維持する。
        words = []
        seen = set()
        for item in entries:
            word = item[0]
            if word in seen:
                continue
            seen.add(word)
            words.append(word)

        if len(words) < 2:
            continue

        groups_by_length.setdefault(len(key), []).append((key, tuple(words)))

    for length in groups_by_length:
        groups_by_length[length].sort(key=lambda x: x[0])

    return groups_by_length, word_count


def render_rhyme_finder_section():

    with st.container(border=True):
        st.caption(
            "変換ルールと文字数を指定すると、その条件で同じ検索キーになる韻を一覧表示します。"
            "動作を軽くするため、選んだルールだけ索引を作ってキャッシュし、40グループずつ表示します。"
        )

        finder_rules = {
            "ばりかた": 0,
            "かため": 1,
            "ふつう": 2,
            "やわめ": 3,
            "音節分け": 4,
        }

        finder_rule_label = st.radio(
            "探す変換ルール",
            list(finder_rules.keys()),
            horizontal=True,
            index=0,
            key="rhyme_finder_rule",
        )
        finder_rl = finder_rules[finder_rule_label]

        length_mode = st.radio(
            "文字数条件",
            ["ちょうど", "以上"],
            horizontal=True,
            index=0,
            key="rhyme_finder_len_mode",
        )

        target_len = int(st.number_input(
            "検索キーの文字数",
            min_value=1,
            max_value=100,
            value=4,
            step=1,
            key="rhyme_finder_len",
        ))

        if st.button("この条件を表示", key="rhyme_finder_show"):
            st.session_state.rhyme_finder_active_rule_label = finder_rule_label
            st.session_state.rhyme_finder_active_rl = finder_rl
            st.session_state.rhyme_finder_active_len = target_len
            st.session_state.rhyme_finder_active_mode = length_mode

        active_rule_label = st.session_state.get("rhyme_finder_active_rule_label")
        active_rl = st.session_state.get("rhyme_finder_active_rl")
        active_len = st.session_state.get("rhyme_finder_active_len")
        active_mode = st.session_state.get("rhyme_finder_active_mode", "ちょうど")

        if active_rl is None or active_len is None:
            st.info("変換ルール・文字数・条件を指定して『この条件を表示』を押してください。")
            return

        mtimes = dictionary_file_mtimes()
        groups_by_length, word_count = ld_rhyme_finder_index(active_rl, mtimes)

        if active_mode == "以上":
            groups = []
            for length in sorted(groups_by_length):
                if length >= active_len:
                    groups.extend(groups_by_length[length])
            active_label = f"{active_len}文字以上"
        else:
            groups = groups_by_length.get(active_len, [])
            active_label = f"{active_len}文字"

        st.caption(
            f"{active_rule_label} / {active_label} / "
            f"韻グループ数: {len(groups):,} / 登録単語数: {word_count:,}"
        )

        if not groups:
            st.info(f"この条件には、2語以上ある『{active_rule_label}』の韻がありません。")
            return

        # 一度に大量のStreamlit部品を作ると重くなるため、
        # 文字列1ブロックにまとめてページ分割する。
        page_size = 40
        total_pages = (len(groups) + page_size - 1) // page_size
        page = int(st.number_input(
            "ページ",
            min_value=1,
            max_value=total_pages,
            value=1,
            step=1,
            key=f"rhyme_finder_page_{active_rl}_{active_mode}_{active_len}",
        ))

        start = (page - 1) * page_size
        end = min(start + page_size, len(groups))
        page_groups = groups[start:end]

        # 母音（検索キー）の行だけ色を変えて見分けやすくする。
        # 40グループ分を1つのHTMLにまとめ、Streamlit部品数は増やさない。
        rhyme_parts = [
            '<div class="rhyme-list">'
        ]
        for key, words in page_groups:
            rhyme_parts.append(
                f'<div class="rhyme-key">ー{html.escape(key)}ー</div>'
            )
            for word in words:
                rhyme_parts.append(
                    f'<div class="rhyme-word">{html.escape(word)}</div>'
                )
            rhyme_parts.append('<div class="rhyme-gap"></div>')

        rhyme_parts.append('</div>')
        rhyme_parts.append(
            """
            <style>
            .rhyme-list{
                border:1px solid rgba(49,51,63,.2);
                border-radius:.5rem;
                padding:.8rem 1rem;
                background:rgb(250,250,250);
                font-family:ui-monospace,SFMono-Regular,Menlo,Monaco,Consolas,"Liberation Mono","Courier New",monospace;
                font-size:.95rem;
                line-height:1.35;
            }
            .rhyme-key{color:#18a66a;font-weight:800;}
            .rhyme-word{color:#111;}
            .rhyme-gap{height:.7rem;}
            </style>
            """
        )
        st.markdown("".join(rhyme_parts), unsafe_allow_html=True)
        st.caption(
            f"{start + 1:,}〜{end:,}グループ目 / 全{len(groups):,}グループ "
            f"（{page}/{total_pages}ページ）"
        )


# ===========================
# 単語神経衰弱
# ===========================

def build_memory_cards(rl, us12=True, pair_count=6):

    mem_dic, mem_ct, _, _, _ = ld_dic(rl, us12)

    candidates = []

    for key, entries in mem_dic.items():
        words = []
        seen = set()
        for item in entries:
            word = item[0]
            if word not in seen:
                words.append(item)
                seen.add(word)
        if len(words) >= 2:
            candidates.append((key, words))

    if len(candidates) < pair_count:
        return [], len(candidates), mem_ct

    selected_groups = random.sample(candidates, pair_count)

    cards = []
    card_id = 0

    for key, entries in selected_groups:
        pair_items = random.sample(entries, 2)
        for item in pair_items:
            cards.append({
                "id": card_id,
                "word": item[0],
                "key": key,
            })
            card_id += 1

    random.shuffle(cards)

    # shuffle後もインデックスで扱えるように id を振り直す
    for i, card in enumerate(cards):
        card["id"] = i

    return cards, len(candidates), mem_ct


def start_memory_game(rl_lb, rl, us12=True):

    cards, candidate_count, mem_ct = build_memory_cards(
        rl,
        us12,
        pair_count=6,
    )

    st.session_state.memory_cards = cards
    st.session_state.memory_matched = [False] * len(cards)
    st.session_state.memory_selected = []
    st.session_state.memory_moves = 0
    st.session_state.memory_found = 0
    st.session_state.memory_rule = rl_lb
    st.session_state.memory_candidate_count = candidate_count
    st.session_state.memory_word_count = mem_ct
    st.session_state.memory_message = ""


def handle_memory_click(idx):

    cards = st.session_state.get("memory_cards", [])
    matched = st.session_state.get("memory_matched", [])
    selected = st.session_state.get("memory_selected", [])

    if not cards or idx >= len(cards):
        return

    # 前回2枚開いて外れていた場合は、次のクリックで閉じる
    if len(selected) >= 2:
        selected = []

    if matched[idx]:
        st.session_state.memory_selected = selected
        return

    if idx in selected:
        st.session_state.memory_selected = selected
        return

    selected.append(idx)

    if len(selected) == 2:
        st.session_state.memory_moves = st.session_state.get("memory_moves", 0) + 1
        a, b = selected
        if cards[a]["key"] == cards[b]["key"]:
            matched[a] = True
            matched[b] = True
            st.session_state.memory_found = st.session_state.get("memory_found", 0) + 1
            st.session_state.memory_message = f"正解！検索キー：{cards[a]['key']}"
            selected = []
        else:
            st.session_state.memory_message = "ちがいます。次のカードを押すと閉じます。"

    st.session_state.memory_matched = matched
    st.session_state.memory_selected = selected


def render_memory_card_button(card, idx):

    matched = st.session_state.get("memory_matched", [])
    selected = st.session_state.get("memory_selected", [])

    is_open = (
        idx < len(matched)
        and (
            matched[idx]
            or idx in selected
        )
    )

    if is_open:
        label = card["word"]
    else:
        label = "？"

    if idx < len(matched) and matched[idx]:
        label = "✓ " + label

    st.button(
        label,
        key=f"memory_card_{idx}_{card.get('id', idx)}",
        use_container_width=True,
        on_click=handle_memory_click,
        args=(idx,),
        disabled=(idx < len(matched) and matched[idx]),
    )


def render_memory_game_section():

    with st.container(border=True):

        st.caption("同じ検索キーになる単語ペアを6組見つけるゲームです。")

        mem_rl_nm = {
            "ばりかた": 0,
            "かため": 1,
            "ふつう": 2,
            "やわめ": 3,
            "音節分け": 4,
        }

        mem_rl_lb = st.radio(
            "神経衰弱の変換ルール",
            list(mem_rl_nm.keys()),
            horizontal=True,
            index=2,
            key="memory_rule_select",
        )

        mem_rl = mem_rl_nm[mem_rl_lb]
        mem_us12 = True

        if "memory_cards" not in st.session_state:
            st.session_state.memory_cards = []
            st.session_state.memory_matched = []
            st.session_state.memory_selected = []
            st.session_state.memory_moves = 0
            st.session_state.memory_found = 0
            st.session_state.memory_rule = mem_rl_lb
            st.session_state.memory_candidate_count = 0
            st.session_state.memory_word_count = 0
            st.session_state.memory_message = ""

        if st.session_state.get("memory_rule") != mem_rl_lb:
            st.session_state.memory_cards = []
            st.session_state.memory_matched = []
            st.session_state.memory_selected = []
            st.session_state.memory_moves = 0
            st.session_state.memory_found = 0
            st.session_state.memory_rule = mem_rl_lb
            st.session_state.memory_candidate_count = 0
            st.session_state.memory_word_count = 0
            st.session_state.memory_message = ""

        top_cols = st.columns([1, 1, 1], gap="small")
        with top_cols[0]:
            if st.button("新しいゲーム", key="memory_new", use_container_width=True):
                start_memory_game(mem_rl_lb, mem_rl, mem_us12)
                st.rerun()
        with top_cols[1]:
            st.metric("見つけたペア", f"{st.session_state.get('memory_found', 0)} / 6")
        with top_cols[2]:
            st.metric("めくった回数", st.session_state.get("memory_moves", 0))

        candidate_count = st.session_state.get("memory_candidate_count", 0)
        mem_word_count = st.session_state.get("memory_word_count", 0)
        st.caption(f"対象検索キー数: {candidate_count:,} / 登録単語数: {mem_word_count:,}")

        cards = st.session_state.get("memory_cards", [])

        if not cards:
            if st.session_state.get("memory_word_count", 0) == 0:
                st.info("『新しいゲーム』を押すとカードを読み込みます。")
            else:
                st.warning("この条件では、ペアを6組作れる検索キーが足りません。")
            return

        msg = st.session_state.get("memory_message", "")
        if msg:
            if msg.startswith("正解"):
                st.success(msg)
            else:
                st.info(msg)

        st.markdown(
            """
            <style>
            div[data-testid="stButton"] button[kind="secondary"]{
                min-height:3.4rem;
                white-space:normal;
                word-break:break-word;
                line-height:1.15;
                font-weight:800;
            }
            @media (max-width:640px){
                div[data-testid="stButton"] button[kind="secondary"]{
                    min-height:3rem;
                    font-size:.9rem;
                    padding:.35rem .25rem;
                }
            }
            </style>
            """,
            unsafe_allow_html=True,
        )

        # 12枚を3列×4段で表示。スマホでも比較的崩れにくい幅にする。
        for row_start in range(0, len(cards), 3):
            cols = st.columns(3, gap="small")
            for offset, col in enumerate(cols):
                idx = row_start + offset
                if idx < len(cards):
                    with col:
                        render_memory_card_button(cards[idx], idx)

        if st.session_state.get("memory_found", 0) >= 6:
            st.balloons()
            st.success("クリア！6ペアすべて見つけました。")

        with st.expander("答えを見る"):
            answer_groups = {}
            for card in cards:
                answer_groups.setdefault(card["key"], []).append(card["word"])

            for key, words in answer_groups.items():
                st.markdown(f"**{key}**")
                st.write(" / ".join(words))

# ===========================
# アプリ上から user_words.txt に単語追加・管理
# ===========================

def read_user_words_only():
    """user_words.txt のみを重複なし・登録順維持で返す。"""
    words = []
    seen = set()
    try:
        with open(user_wd_fl, encoding="utf-8-sig") as f:
            for line in f:
                word = line.strip()
                if not word or word.startswith("#") or word in seen:
                    continue
                seen.add(word)
                words.append(word)
    except FileNotFoundError:
        pass
    return words


def write_user_words(words):
    """user_words.txt を安全に書き直す。"""
    cleaned = []
    seen = set()
    for word in words:
        word = str(word).strip()
        if not word or word.startswith("#") or word in seen:
            continue
        seen.add(word)
        cleaned.append(word)

    tmp_path = user_wd_fl + ".tmp"
    with open(tmp_path, "w", encoding="utf-8", newline="") as f:
        if cleaned:
            f.write("\n".join(cleaned) + "\n")
    os.replace(tmp_path, user_wd_fl)


def load_word_add_history():
    """追加履歴JSONを読む。無い・壊れている場合は空履歴にする。"""
    try:
        with open(user_history_fl, encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list):
            return data
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        pass
    return []


def save_word_add_history(history):
    """追加履歴を安全に保存する。"""
    tmp_path = user_history_fl + ".tmp"
    with open(tmp_path, "w", encoding="utf-8", newline="") as f:
        json.dump(history, f, ensure_ascii=False, indent=2)
    os.replace(tmp_path, user_history_fl)


def record_word_add_history(source_label, added_words):
    """実際に追加された語だけを1回分の履歴として記録する。"""
    if not added_words:
        return
    history = load_word_add_history()
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    entry_id = datetime.now().strftime("%Y%m%d%H%M%S%f")
    history.append({
        "id": entry_id,
        "timestamp": stamp,
        "source": source_label,
        "words": list(added_words),
        "remaining_words": list(added_words),
    })
    # 履歴ファイル肥大化防止。十分多めに500回分まで保持。
    if len(history) > 500:
        history = history[-500:]
    save_word_add_history(history)


def mark_words_removed_in_history(removed_words):
    """個別削除された語を履歴側でも削除済みにする。"""
    removed = set(removed_words)
    if not removed:
        return
    history = load_word_add_history()
    changed = False
    for entry in history:
        remaining = entry.get("remaining_words")
        if not isinstance(remaining, list):
            remaining = list(entry.get("words", []))
        new_remaining = [w for w in remaining if w not in removed]
        if new_remaining != remaining:
            entry["remaining_words"] = new_remaining
            changed = True
    if changed:
        save_word_add_history(history)


def remove_user_words(words_to_remove):
    """user_words.txt から指定語だけ削除する。戻り値は実際に削除した語。"""
    targets = set(words_to_remove)
    if not targets:
        return []
    current = read_user_words_only()
    removed = [w for w in current if w in targets]
    if not removed:
        return []
    kept = [w for w in current if w not in targets]
    write_user_words(kept)
    mark_words_removed_in_history(removed)
    return removed


def undo_history_entry(entry_id):
    """指定した追加履歴のうち、まだ残っている語をまとめて取り消す。"""
    history = load_word_add_history()
    target = None
    for entry in history:
        if entry.get("id") == entry_id:
            target = entry
            break
    if target is None:
        return []

    remaining = target.get("remaining_words")
    if not isinstance(remaining, list):
        remaining = list(target.get("words", []))

    removed = remove_user_words(remaining)

    # remove_user_words() でも履歴は更新されるが、対象履歴は確実に空にする。
    history = load_word_add_history()
    for entry in history:
        if entry.get("id") == entry_id:
            entry["remaining_words"] = []
            entry["undone_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            break
    save_word_add_history(history)
    return removed


def latest_active_history_entry():
    """まだ1語以上残っている最新の追加履歴を返す。"""
    for entry in reversed(load_word_add_history()):
        remaining = entry.get("remaining_words")
        if not isinstance(remaining, list):
            remaining = list(entry.get("words", []))
        if remaining:
            return entry
    return None

def parse_word_lines(raw_text):
    """1行1語のテキストを正規化して返す。"""

    requested = []
    seen_input = set()
    duplicate_input = []
    ignored_count = 0

    for line in (raw_text or "").splitlines():
        word = line.strip()

        if not word or word.startswith("#"):
            ignored_count += 1
            continue

        if word in seen_input:
            duplicate_input.append(word)
            continue

        seen_input.add(word)
        requested.append(word)

    return requested, duplicate_input, ignored_count


def append_words_to_user_dictionary(raw_text):
    """
    入力された単語を user_words.txt に追記する。
    words.txt と user_words.txt の両方を見て重複を除外する。
    戻り値: (追加語リスト, 重複語リスト, 無視件数)
    """

    requested, duplicate_input, ignored_count = parse_word_lines(raw_text)

    if not requested:
        return [], duplicate_input, ignored_count

    existing_words = set(read_dictionary_words())
    new_words = []
    duplicate_words = list(duplicate_input)

    for word in requested:
        if word in existing_words:
            duplicate_words.append(word)
        else:
            new_words.append(word)
            existing_words.add(word)

    if new_words:
        needs_newline = False
        try:
            with open(user_wd_fl, "rb") as f:
                f.seek(0, os.SEEK_END)
                size = f.tell()
                if size > 0:
                    f.seek(-1, os.SEEK_END)
                    needs_newline = f.read(1) not in (b"\n", b"\r")
        except FileNotFoundError:
            pass

        with open(user_wd_fl, "a", encoding="utf-8", newline="") as f:
            if needs_newline:
                f.write("\n")
            f.write("\n".join(new_words))
            f.write("\n")

    return new_words, duplicate_words, ignored_count


def decode_uploaded_txt(uploaded_file):
    """アップロードされたTXTを代表的な日本語エンコーディングで読む。"""

    data = uploaded_file.getvalue()

    for encoding in ("utf-8-sig", "utf-8", "cp932", "shift_jis"):
        try:
            return data.decode(encoding), encoding
        except UnicodeDecodeError:
            continue

    raise UnicodeDecodeError("txt", data, 0, min(1, len(data)), "文字コードを判定できません")


def save_word_add_result(raw_text, source_label="入力"):
    """手入力・TXT共通の追加処理。追加後は全辞書キャッシュを更新する。"""

    added, duplicates, ignored_count = append_words_to_user_dictionary(raw_text)

    if added:
        record_word_add_history(source_label, added)

    st.cache_data.clear()

    if added:
        message = f"{source_label}から {len(added)}語を user_words.txt に追加しました。"
        if duplicates:
            message += f" 重複 {len(duplicates)}語は追加していません。"
        if ignored_count:
            message += f" 空行・コメント {ignored_count}行を無視しました。"
        st.session_state.word_add_notice = ("success", message)
    elif duplicates:
        message = f"追加された単語はありません。{len(duplicates)}語はすでに登録済みまたは入力内で重複しています。"
        if ignored_count:
            message += f" 空行・コメント {ignored_count}行を無視しました。"
        st.session_state.word_add_notice = ("info", message)
    else:
        st.session_state.word_add_notice = ("warning", "追加できる単語がありません。")

    st.rerun()


@st.dialog("本当に削除しますか？")
def confirm_history_delete(entry_id, description):
    st.warning(description)
    st.caption("削除するのはアプリから追加した単語だけです。words.txt 本体は変更しません。")

    c1, c2 = st.columns(2)
    with c1:
        if st.button("キャンセル", key=f"cancel_history_delete_{entry_id}", use_container_width=True):
            st.rerun()
    with c2:
        if st.button(
            "削除する",
            key=f"confirm_history_delete_{entry_id}",
            type="primary",
            use_container_width=True,
        ):
            try:
                removed = undo_history_entry(entry_id)
                st.cache_data.clear()
                if removed:
                    st.session_state.word_add_notice = (
                        "success",
                        f"{len(removed)}語を削除しました。"
                    )
                else:
                    st.session_state.word_add_notice = (
                        "info",
                        "削除対象の単語は現在 user_words.txt に残っていません。"
                    )
                st.rerun()
            except OSError as e:
                st.error(f"削除に失敗しました: {e}")


@st.dialog("本当に削除しますか？")
def confirm_individual_word_delete(words):
    words = list(words)
    if not words:
        st.info("削除する単語が選択されていません。")
        return

    st.warning(f"選択した {len(words)}語を削除します。")
    preview = "\n".join(words[:30])
    if len(words) > 30:
        preview += f"\n…ほか {len(words) - 30}語"
    st.code(preview)
    st.caption("削除するのは user_words.txt の単語だけです。words.txt 本体は変更しません。")

    c1, c2 = st.columns(2)
    with c1:
        if st.button("キャンセル", key="cancel_individual_word_delete", use_container_width=True):
            st.rerun()
    with c2:
        if st.button(
            "削除する",
            key="confirm_individual_word_delete",
            type="primary",
            use_container_width=True,
        ):
            try:
                removed = remove_user_words(words)
                st.cache_data.clear()
                if removed:
                    st.session_state.word_add_notice = (
                        "success",
                        f"{len(removed)}語を user_words.txt から削除しました。"
                    )
                else:
                    st.session_state.word_add_notice = (
                        "info",
                        "削除対象の単語は見つかりませんでした。"
                    )
                st.rerun()
            except OSError as e:
                st.error(f"単語の削除に失敗しました: {e}")


def render_word_add_section():
    with st.expander("単語を追加・管理", expanded=False):
        st.caption(
            "アプリから追加した単語は、アプリ本体とは別の固定保存先にある user_words.txt に保存します。"
            "そのため、Pythonファイルや words.txt を新版へ差し替えても追加分は残ります。"
        )

        notice = st.session_state.pop("word_add_notice", None)
        if notice:
            kind, message = notice
            if kind == "success":
                st.success(message)
            elif kind == "warning":
                st.warning(message)
            else:
                st.info(message)

        st.markdown("**直接入力**")
        with st.form("word_add_form", clear_on_submit=True):
            raw_words = st.text_area(
                "追加する単語（1行1語）",
                placeholder="例：\nリトル・マーメイド\n高速道路\n宇宙空間",
                height=150,
            )
            submitted = st.form_submit_button("追加", use_container_width=True)

        if submitted:
            try:
                save_word_add_result(raw_words, "直接入力")
            except OSError as e:
                st.error(f"user_words.txt に書き込めませんでした: {e}")

        st.markdown("**TXTファイルから追加**")
        with st.form("word_add_txt_form", clear_on_submit=True):
            uploaded_txt = st.file_uploader(
                "1行1語のTXTファイルを選択",
                type=["txt"],
                accept_multiple_files=False,
                key="word_add_txt_uploader",
            )
            upload_submitted = st.form_submit_button("TXTから追加", use_container_width=True)

        if upload_submitted:
            if uploaded_txt is None:
                st.warning("TXTファイルを選択してください。")
            else:
                try:
                    uploaded_text, encoding = decode_uploaded_txt(uploaded_txt)
                    save_word_add_result(uploaded_text, f"TXT: {uploaded_txt.name}（{encoding}）")
                except UnicodeDecodeError:
                    st.error("TXTの文字コードを読み取れませんでした。UTF-8 または Shift_JIS/CP932 で保存してください。")
                except OSError as e:
                    st.error(f"user_words.txt に書き込めませんでした: {e}")

        user_words = read_user_words_only()
        st.caption(f"アプリ追加単語: {len(user_words):,}語（user_words.txt）")

        if user_words:
            st.markdown("**追加した単語をまとめてコピー**")
            copy_text = "\n".join(user_words)
            copy_html = (
                '<div class="user-words-copy-box">'
                '<button class="user-words-copy-btn" onclick="const t=this.parentElement.querySelector(\'.user-words-copy-text\'); navigator.clipboard.writeText(t.value).then(() => { this.innerText=\'コピー済み\'; setTimeout(() => this.innerText=\'まとめてコピー\', 1200); });">まとめてコピー</button>'
                f'<textarea class="user-words-copy-text" readonly>{html.escape(copy_text)}</textarea>'
                '</div>'
                '<style>'
                '.user-words-copy-box{position:relative;margin:.2rem 0 .7rem 0;}'
                '.user-words-copy-btn{margin-bottom:.45rem;border:1px solid rgba(49,51,63,.25);border-radius:.45rem;background:white;padding:.35rem .75rem;cursor:pointer;font-size:.9rem;font-weight:700;}'
                '.user-words-copy-btn:hover{background:rgb(240,242,246);}'
                '.user-words-copy-text{width:100%;height:150px;box-sizing:border-box;border:1px solid rgba(49,51,63,.2);border-radius:.45rem;padding:.55rem .65rem;resize:vertical;font-family:ui-monospace,SFMono-Regular,Menlo,Monaco,Consolas,\"Liberation Mono\",\"Courier New\",monospace;font-size:.88rem;line-height:1.35;background:#fff;color:#111;}'
                '</style>'
            )
            components.html(copy_html, height=230, scrolling=False)
        else:
            st.caption("まとめてコピーできるアプリ追加単語はありません。")

        st.markdown("---")
        st.markdown("**追加の取り消し・削除**")
        st.caption("ここで削除するのは user_words.txt の単語だけです。words.txt 本体は変更しません。")

        latest = latest_active_history_entry()
        if latest:
            latest_remaining = latest.get("remaining_words")
            if not isinstance(latest_remaining, list):
                latest_remaining = list(latest.get("words", []))
            latest_source = latest.get("source", "追加")
            latest_time = latest.get("timestamp", "")
            st.caption(
                f"直前の追加: {latest_time} / {latest_source} / 残り {len(latest_remaining):,}語"
            )
            if st.button("直前の追加を取り消す", key="undo_latest_word_add", use_container_width=True):
                confirm_history_delete(
                    latest.get("id", ""),
                    f"直前の追加（{latest_source}）から、現在残っている {len(latest_remaining)}語を削除します。",
                )
        else:
            st.caption("取り消せる追加履歴はありません。")

        history = load_word_add_history()
        active_history = []
        for entry in reversed(history):
            remaining = entry.get("remaining_words")
            if not isinstance(remaining, list):
                remaining = list(entry.get("words", []))
            if remaining:
                active_history.append((entry, remaining))

        if active_history:
            history_map = {}
            labels = []
            for entry, remaining in active_history[:100]:
                label = (
                    f"{entry.get('timestamp', '')}｜{entry.get('source', '追加')}｜"
                    f"{len(remaining)}語"
                )
                # 同時刻・同名でも選択肢を一意にする。
                if label in history_map:
                    label += f"｜{entry.get('id', '')[-6:]}"
                labels.append(label)
                history_map[label] = entry

            selected_history_label = st.selectbox(
                "過去の追加履歴",
                labels,
                key="word_add_history_select",
            )
            selected_entry = history_map[selected_history_label]
            selected_remaining = selected_entry.get("remaining_words", selected_entry.get("words", []))
            with st.expander("選択した追加の単語を見る", expanded=False):
                st.code("\n".join(selected_remaining))

            if st.button("この追加をまとめて取り消す", key="undo_selected_word_add", use_container_width=True):
                confirm_history_delete(
                    selected_entry.get("id", ""),
                    f"選択した追加履歴から、現在残っている {len(selected_remaining)}語を削除します。",
                )

        user_words = read_user_words_only()
        if user_words:
            st.markdown("**追加済み単語を個別削除**")
            selected_delete_words = st.multiselect(
                "削除する単語を選択",
                user_words,
                key="user_word_delete_select",
                placeholder="単語を検索して選択",
            )
            if st.button(
                "選択した単語を削除",
                key="delete_selected_user_words",
                use_container_width=True,
                disabled=not selected_delete_words,
            ):
                confirm_individual_word_delete(tuple(selected_delete_words))
        else:
            st.caption("個別削除できるアプリ追加単語はありません。")


# ===========================
# 重い機能の開閉
# ===========================

def render_toggleable_section(title, state_key, button_key, renderer):
    """閉じている間は renderer 自体を呼ばず、重い辞書構築やUI生成を避ける。"""

    st.markdown("---")

    if state_key not in st.session_state:
        st.session_state[state_key] = False

    is_open = bool(st.session_state[state_key])

    left, right = st.columns([4, 1])
    with left:
        st.subheader(title)
    with right:
        button_label = "閉じる" if is_open else "開く"
        if st.button(button_label, key=button_key, use_container_width=True):
            st.session_state[state_key] = not is_open
            st.rerun()

    if st.session_state[state_key]:
        renderer()
    else:
        st.caption("閉じています。『開く』を押すと表示します。")


# ===========================
# GUI
# ===========================

# 検索結果や開閉UIの再描画で、特にスマホがページ下部へ勝手に飛ぶのを防ぐ。
install_scroll_guard()

rl_nm = {
    "ばりかた": 0,
    "かため": 1,
    "ふつう": 2,
    "やわめ": 3,
    "音節分け": 4,
}

rl_lb = st.radio(
    "変換ルール",
    list(rl_nm.keys()),
    horizontal=True,
    index=1
)

rl = rl_nm[rl_lb]

# 羅列削除はシステムとして常時ON。
# 画面上のチェックボックスは表示しない。
us12 = True

rl = rl_nm[rl_lb]
sch_md = st.radio(
    "検索方法",
    ["単語で検索", "母音で検索"],
    horizontal=True,
)

@st.cache_data
def ld_dic(
    rl,
    us12
):
    return bud_dic(
        rl,
        us12
    )

vw_dic, ct, hard_index, length_counts, reading_by_word = ld_dic(
    rl,
    us12
)

# 母音長ごとの登録単語数は bud_dic() 内で作成済み。
st.caption(
    f"登録単語数: {ct:,} 　"
    f"(母音の長さ "
    f"3字以下: {length_counts['3以下']:,}　 "
    f"4字: {length_counts['4']:,}　 "
    f"5字: {length_counts['5']:,}　 "
    f"6字: {length_counts['6']:,}　 "
    f"7字以上: {length_counts['7以上']:,})"
)

qu = st.text_input("検索語")

if qu:

    query_pre_rep = None

    if sch_md == "単語で検索":
        # 検索語側も通常ルールどおりに処理する。
        # ただし、検索語が羅列削除で短くなる場合は、
        # 羅列削除前の形が同じものだけを検索結果に残す。
        key = ext(
            qu,
            rl,
            us12
        )
        query_pre_rep = ext_pre_rep(
            qu,
            rl
        )
    else:
        # 母音検索では st0（お段+う、え段+いの短縮）は行わない。
        # ただし、羅列削除前キーによる絞り込みは単語検索と同じように行う。
        key = ext_vw_rule(
            qu,
            rl,
            us12
        )
        query_pre_rep = ext_vw_pre_rep(
            qu,
            rl
        )

    res = collect_search_results(vw_dic, key, query_pre_rep, hard_index)

    display_key = get_actual_search_display_key(key, query_pre_rep)
    st.write("検索キー:", display_key)
    st.write("一致件数:", len(res))

    if res:

        # 検索タグが複数ある場合も、ない場合も、同じUIで表示する。
        render_grouped_result(res)

    else:
        st.info("一致する単語はありません。")

# 単語追加・管理は検索機能の直下に置く。
render_word_add_section()

with st.expander("変換テスト"):
    t = st.text_input("テスト文字列", key="test")
    if t:
        st.write("かな:", knf(t))
        test_word_final = ext(t, rl, us12)
        test_word_pre = ext_pre_rep(t, rl)
        test_vowel_final = ext_vw_rule(t, rl, us12)
        test_vowel_pre = ext_vw_pre_rep(t, rl)

        st.write(
            "単語検索キー:",
            get_actual_search_display_key(test_word_final, test_word_pre)
        )
        st.write(
            "母音検索キー:",
            get_actual_search_display_key(test_vowel_final, test_vowel_pre)
        )


st.markdown("---")
with st.expander("韻探し", expanded=True):
    render_rhyme_finder_section()

st.markdown("---")
with st.expander("母音フラッシュカード", expanded=False):
    render_flashcard_section()

st.markdown("---")
with st.expander("単語神経衰弱", expanded=False):
    render_memory_game_section()

with st.expander("未読漢字チェック"):

    if "kanji_check_running" not in st.session_state:
        st.session_state.kanji_check_running = False

    if "kanji_check_finished" not in st.session_state:
        st.session_state.kanji_check_finished = False

    if "kanji_problems" not in st.session_state:
        st.session_state.kanji_problems = []

    if st.button("チェック開始"):

        st.session_state.kanji_check_running = True
        st.session_state.kanji_check_finished = False

        st.rerun()

    if st.session_state.kanji_check_running:

        st.info("チェック中...")

    if (
        st.session_state.kanji_check_running
        and
        not st.session_state.kanji_check_finished
    ):

        import re

        kanji_re = re.compile(
            r'[\u3400-\u4DBF\u4E00-\u9FFF]'
        )

        problems = []

        checked = set()

        for words in vw_dic.values():

            for word, *_ in words:

                if word in checked:
                    continue

                checked.add(word)

                reading = reading_by_word.get(word)

                if reading is None:
                    reading = knf(word)

                remain = "".join(
                    kanji_re.findall(reading)
                )

                if remain:

                    problems.append(
                        (
                            word,
                            reading,
                            remain
                        )
                    )

        st.session_state.kanji_problems = problems

        st.session_state.kanji_check_running = False
        st.session_state.kanji_check_finished = True

        st.rerun()

    problems = st.session_state.kanji_problems

    if st.session_state.kanji_check_finished:
        st.success("チェック終了")

    if st.session_state.kanji_check_finished:

        st.write(f"件数: {len(problems)}")

        text = "\n".join(
            f"{w} → {r} [{k}]"
            for w, r, k in problems
        )

        st.code(text)

        problem_words = {
            w for w, _, _ in problems
        }

        # 分割ファイル（words2.txt 以降）も含めた基本単語帳全体が対象。
        original_lines = []
        for dict_path in base_dictionary_files():
            try:
                with open(dict_path, encoding="utf-8") as f:
                    original_lines.extend(f.readlines())
            except FileNotFoundError:
                continue

        filtered_lines = []

        for line in original_lines:

            word = line.strip()

            if (
                word
                and not word.startswith("#")
                and word in problem_words
            ):
                continue

            filtered_lines.append(line)

        filtered_text = "".join(filtered_lines)

        st.text_area(
            "未読漢字除外版 words.txt",
            filtered_text,
            height=400
        )

        st.download_button(
            "除外版をダウンロード",
            filtered_text,
            file_name="words_filtered.txt",
            mime="text/plain"
        )

# ===========================
# 同一かなチェック（軽量版）
# ===========================

_SAME_KANA_REMOVE_RE = re.compile(r"[^ァ-ヶA-Za-zａ-ｚＡ-Ｚ]")


@st.cache_data
def build_same_kana_groups_cached(dictionary_mtimes):
    """
    words.txt + user_words.txt 全体から同一かなグループを作る。
    辞書ファイルの更新時刻をキャッシュキーに含めるため、
    単語追加・削除・辞書更新がない限り再計算しない。
    """
    del dictionary_mtimes  # キャッシュキーとしてのみ使用

    from collections import defaultdict

    kana_groups = defaultdict(list)

    for word in read_dictionary_words():
        kana = prp_wd(word)
        # 旧版と同じ判定：カタカナ・アルファベット以外を除去。
        kana = _SAME_KANA_REMOVE_RE.sub("", kana)
        if kana:
            kana_groups[kana].append(word)

    # 完全に同じ読みが2語以上あるものだけ残す。
    result = {
        kana: tuple(words)
        for kana, words in kana_groups.items()
        if len(words) >= 2
    }

    return result


def clear_samekana_page_widget_state():
    """現在ページで生成済みのラジオボタン状態だけ破棄する。"""
    for key in list(st.session_state.keys()):
        if str(key).startswith("samekana_choice_"):
            del st.session_state[key]


with st.expander("同一かなチェック"):

    if "samekana_check_finished" not in st.session_state:
        st.session_state.samekana_check_finished = False

    if "samekana_choices" not in st.session_state:
        st.session_state.samekana_choices = {}

    if "samekana_filtered_text" not in st.session_state:
        st.session_state.samekana_filtered_text = ""

    if st.button("チェック開始", key="same_kana_check"):
        # 重い計算はキャッシュされる。辞書が変わっていなければほぼ即時。
        with st.spinner("同一かなをチェック中..."):
            kana_groups = build_same_kana_groups_cached(dictionary_file_mtimes())

        # 以前のチェック結果にしか存在しない選択状態は捨てる。
        old_choices = st.session_state.get("samekana_choices", {})
        st.session_state.samekana_choices = {
            kana: choice
            for kana, choice in old_choices.items()
            if kana in kana_groups
        }
        st.session_state.samekana_check_finished = True
        st.session_state.samekana_filtered_text = ""
        clear_samekana_page_widget_state()

    if st.session_state.samekana_check_finished:

        kana_groups = build_same_kana_groups_cached(dictionary_file_mtimes())
        sorted_groups = sorted(
            kana_groups.items(),
            key=lambda x: (-len(x[1]), x[0])
        )

        st.success("チェック終了")
        st.write(f"同一かなグループ数: {len(sorted_groups):,}")

        if not sorted_groups:
            st.info("同じ読みの単語はありません。")
        else:
            choices = st.session_state.samekana_choices

            # 一括操作は全グループに対して辞書1個を書き換えるだけ。
            # 数千個のStreamlitウィジェット状態は作らない。
            col1, col2, col3 = st.columns(3)

            with col1:
                if st.button("全て除去しない", key="samekana_all_keep"):
                    st.session_state.samekana_choices = {
                        kana: "（どれも除去しない）"
                        for kana, _ in sorted_groups
                    }
                    st.session_state.samekana_filtered_text = ""
                    clear_samekana_page_widget_state()
                    st.rerun()

            with col2:
                if st.button("全て一番上を選択", key="samekana_all_first"):
                    st.session_state.samekana_choices = {
                        kana: words[0]
                        for kana, words in sorted_groups
                        if words
                    }
                    st.session_state.samekana_filtered_text = ""
                    clear_samekana_page_widget_state()
                    st.rerun()

            with col3:
                if st.button("全て一番下を選択", key="samekana_all_last"):
                    st.session_state.samekana_choices = {
                        kana: words[-1]
                        for kana, words in sorted_groups
                        if words
                    }
                    st.session_state.samekana_filtered_text = ""
                    clear_samekana_page_widget_state()
                    st.rerun()

            # 画面上に全グループ分のradioを生成するとスマホ/クラウドで落ちやすいのでページ分割。
            page_size = 20
            total_pages = max(1, (len(sorted_groups) + page_size - 1) // page_size)
            page = int(st.number_input(
                "ページ",
                min_value=1,
                max_value=total_pages,
                value=min(
                    int(st.session_state.get("samekana_page_value", 1)),
                    total_pages,
                ),
                step=1,
                key="samekana_page_value",
            ))

            start_idx = (page - 1) * page_size
            end_idx = min(start_idx + page_size, len(sorted_groups))
            page_groups = sorted_groups[start_idx:end_idx]

            st.caption(
                f"{start_idx + 1:,}〜{end_idx:,}グループ目 / "
                f"全{len(sorted_groups):,}グループ（{page}/{total_pages}ページ）"
            )

            for global_idx, (kana, words_tuple) in enumerate(
                page_groups,
                start=start_idx,
            ):
                words = list(words_tuple)
                st.markdown(f"### {kana} （{len(words)}語）")

                options = ["（どれも除去しない）"] + words
                current = choices.get(kana, "（どれも除去しない）")
                if current not in options:
                    current = "（どれも除去しない）"

                widget_key = f"samekana_choice_{global_idx}"
                # ページへ初めて表示された時だけ保存済み選択をradioへ反映。
                if widget_key not in st.session_state:
                    st.session_state[widget_key] = current

                selected = st.radio(
                    "残す単語",
                    options,
                    key=widget_key,
                    label_visibility="collapsed",
                )

                if choices.get(kana) != selected:
                    choices[kana] = selected
                    st.session_state.samekana_choices = choices
                    # 選択を変更したら以前生成した除外版は古くなるため無効化。
                    st.session_state.samekana_filtered_text = ""

            # 全単語のフィルタ処理と巨大なtext_area生成は、選択変更のたびには行わない。
            if st.button(
                "現在の選択で除外版を作成",
                key="samekana_build_filtered",
                use_container_width=True,
            ):
                word_to_kana = {}
                for kana, words_tuple in sorted_groups:
                    for word in words_tuple:
                        word_to_kana[word] = kana

                selected_map = st.session_state.samekana_choices
                filtered_words = []

                # 出力対象は基本辞書全体（words.txt + words2.txt 以降）。
                for dict_path in base_dictionary_files():
                    try:
                        with open(dict_path, encoding="utf-8-sig") as f:
                            for line in f:
                                word = line.strip()
                                if not word or word.startswith("#"):
                                    continue

                                kana = word_to_kana.get(word)
                                if kana is None:
                                    filtered_words.append(word)
                                    continue

                                selected = selected_map.get(
                                    kana,
                                    "（どれも除去しない）",
                                )

                                if selected == "（どれも除去しない）" or word == selected:
                                    filtered_words.append(word)
                    except FileNotFoundError:
                        continue

                st.session_state.samekana_filtered_text = "\n".join(filtered_words)

            filtered_text = st.session_state.get("samekana_filtered_text", "")
            if filtered_text:
                st.text_area(
                    "同一かな除外版 words.txt",
                    filtered_text,
                    height=300,
                )

                st.download_button(
                    "除外版をダウンロード",
                    filtered_text,
                    file_name="words_samekana_filtered.txt",
                    mime="text/plain",
                    key="samekana_download_filtered",
                )
