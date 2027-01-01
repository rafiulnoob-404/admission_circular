#!/usr/bin/env python3
"""build_details.py — uniform card + detail-page generator for admission_circular.

Single source of truth: data/universities.json. This script derives, for every
university, ONE canonical model and renders it in two places so they can never
drift apart:

  * the main flash card on index.html, and
  the "বিস্তারিত" detail page (<name>-admission.html).

Front card (per spec): নাম · আবেদন/পরীক্ষার কাউন্টডাউন · আবেদনের তারিখ (range) ·
ভর্তি পরীক্ষার তারিখ (range) · ইউনিটভিত্তিক পরীক্ষার তারিখ ও ফি টেবিল · যোগ্যতা ·
GPA · যোগ্য তালিকা আছে কি না · বিশেষ শর্ত · বিস্তারিত লিংক · ভর্তি ওয়েব লিংক.

Detail page (per spec, fixed order):
  ১. প্রতিষ্ঠানের বেসিক তথ্য
  ২. ইউনিট · ডিপার্টমেন্ট ও বিষয় তালিকা
  ৩. ইউনিটভিত্তিক পরীক্ষার মানবণ্টন ও ফি   (== the card's table, same source)
  ৪. পরীক্ষার সমস্ত শর্তাবলী
  ৫. বাকি তথ্য
  ৬. রেফারেন্স লিংক (শুধু)  — in-page info only; links live here, no "see this
     link for that info" anywhere in sections ১–৫.

Design guarantees:
  * No fabricated admission facts. Genuinely-unknown fields stay blank or say
    "এখনো প্রকাশিত হয়নি / জানানো হয়নি" (project style guide rule).
  * All verified content already authored on each detail page is PRESERVED —
    it is re-distributed into the numbered sections, never deleted. Deferral
    phrases ("পোর্টালে দেখুন", "বিস্তারিত … দেখুন") are stripped from prose.
  * Idempotent: re-running reproduces identical output. Detail pages keep a
    generated marker so hand-authored content can coexist.

Usage:
    python3 build_details.py            # regenerate cards + detail sections
    python3 build_details.py --check    # exit 1 on drift, write nothing
"""
from __future__ import annotations

import argparse
import html
import json
import re
from pathlib import Path

import sync_dates

ROOT = Path(__file__).resolve().parent
UNI_PATH = ROOT / "data" / "universities.json"
INDEX_PATH = ROOT / "index.html"

GEN_START = "<!-- GENERATED:DETAIL:START -->"
GEN_END = "<!-- GENERATED:DETAIL:END -->"
AUTHORED_STORE = ROOT / "data" / "detail_authored.json"


# --------------------------------------------------------------------------- #
#  small helpers
# --------------------------------------------------------------------------- #
def esc(s) -> str:
    return html.escape(str(s), quote=False)


def has(v) -> bool:
    if v is None:
        return False
    if isinstance(v, (list, dict, tuple)):
        return len(v) > 0
    s = str(v).strip()
    return bool(s) and s not in ("-", "—")


def not_published(v: str) -> bool:
    s = str(v or "")
    return ("প্রকাশিত হয়নি" in s) or ("অপেক্ষমাণ" in s) or ("জানানো হবে" in s) or ("জানানো হয়নি" in s)


# Deferral phrases the spec forbids: "এই তথ্যের জন্য এই লিংক দেখো" and friends.
_DEFER_RES = [
    re.compile(r"\s*(পূর্ণাঙ্গ |পূর্ণ |বিস্তারিত )?(ভর্তি )?(বিজ্ঞপ্তি|নির্দেশিকা|পোর্টাল|সরকারি পোর্টাল|ওয়েবসাইট|নোটিশ|সার্কুলার)(ে|তে|-এ|েই|য়|এ)?\s*(দেখুন|দেখুন।|দেখো)\s*।?"),
    re.compile(r"\s*(বিস্তারিত|সম্পূর্ণ|পূর্ণাঙ্গ|আরও বিস্তারিত|বিস্তারিত জানতে|বিস্তারিত তথ্যের জন্য|এই তথ্যের জন্য)\s*[^।<>]*?দেখুন\s*।?"),
    re.compile(r"\s*(দেখুন|দেখো)\s*।"),
]


def strip_defer(text) -> str:
    """Remove '…দেখুন' style deferrals from prose, keep the substance.

    Accepts any value (str/int/…) and returns a string. Only rewrites when a
    deferral phrase is actually present, so clean text is returned unchanged
    (no stray punctuation added)."""
    if text is None:
        return ""
    if not isinstance(text, str):
        text = str(text)
    if not text:
        return text
    t = text
    orig = t
    for rx in _DEFER_RES:
        t = rx.sub(" ", t)
    if t == orig:
        return text  # nothing matched — leave untouched
    t = re.sub(r"\s{2,}", " ", t).strip()
    t = re.sub(r"\s+([।,;])", r"\1", t)
    t = t.strip(" ,;")
    if t and t[-1] not in "।.!?)":
        t += "।"
    return t


# --------------------------------------------------------------------------- #
#  canonical model — derived from verified JSON fields (single source of truth)
# --------------------------------------------------------------------------- #
def unit_exam_fee_rows(u: dict) -> list[dict]:
    """Unit-wise exam date / time / marks / fee rows — shared by card + detail."""
    detail = u.get("detail") or {}
    if isinstance(detail, dict) and has(detail.get("unit_exam_fee")):
        return detail["unit_exam_fee"]
    unit_list = u.get("unit_list") or []
    if unit_list:
        rows = []
        for r in unit_list:
            rows.append({
                "name": r.get("name") or "",
                "exam_date": r.get("exam_date") or "",
                "exam_time": r.get("exam_time") or "",
                "marks": r.get("detail") or r.get("marks") or "",
                "fee": r.get("fee") or "",
            })
        return rows
    # Guarantee the table exists for every university (spec: table on every card).
    name = u.get("unit") or u.get("name_bn") or ""
    marks = u.get("marks") if isinstance(u.get("marks"), str) else ""
    return [{
        "name": name,
        "exam_date": u.get("exam_date") or "",
        "exam_time": u.get("exam_time") or "",
        "marks": marks or "",
        "fee": u.get("fee") or "",
    }]


def card_unit_list(rows: list[dict]) -> list[dict]:
    out = []
    for r in rows:
        item = {"name": r.get("name") or ""}
        if has(r.get("exam_date")):
            item["exam_date"] = r["exam_date"]
        if has(r.get("exam_time")):
            item["exam_time"] = r["exam_time"]
        if has(r.get("marks")):
            item["detail"] = r["marks"]
        if has(r.get("fee")):
            item["fee"] = r["fee"]
        out.append(item)
    return out


def gpa_requirement(u: dict) -> str:
    if has(u.get("gpa_requirement")):
        return u["gpa_requirement"]
    es = u.get("elig_summary") or ""
    if (not es) or ("জানানো হবে" in es):
        return ""
    frags = re.findall(r"[^।]*GPA[^।]*", es)
    frag = "। ".join(x.strip(" ।") for x in frags if x.strip())
    return (frag + "।") if frag else strip_defer(es)


def shortlist_available(u: dict) -> tuple[bool, str]:
    if has(u.get("card_shortlist_text")):
        return True, u["card_shortlist_text"]
    if has(u.get("shortlist_date")) and not not_published(u.get("shortlist_date")):
        return True, f"যোগ্য তালিকা: {u['shortlist_date']}"
    return False, ""


def special_condition(u: dict) -> str:
    if has(u.get("special_condition")):
        return u["special_condition"]
    cand = u.get("switch_note")
    if has(cand):
        return strip_defer(cand)
    return ""


def exam_conditions(u: dict) -> list[str]:
    out = []
    if has(u.get("exam_type")):
        out.append("পরীক্ষার ধরন: " + strip_defer(u["exam_type"]))
    if has(u.get("marks")) and isinstance(u.get("marks"), str):
        out.append("মোট নম্বর: " + strip_defer(u["marks"]))
    if has(u.get("negative")):
        out.append("নেগেটিভ মার্কিং: " + strip_defer(u["negative"]))
    subj = u.get("subjects")
    if has(subj):
        if isinstance(subj, str):
            out.append("বিষয়ভিত্তিক নম্বর বণ্টন: " + strip_defer(subj))
        elif isinstance(subj, list):
            parts = []
            for s in subj:
                nm = s.get("name") or ""
                q = s.get("questions") or ""
                mk = s.get("marks") or ""
                seg = nm
                if has(q):
                    seg += f" ({q} প্রশ্ন)"
                if has(mk):
                    seg += f" — {mk} নম্বর"
                parts.append(seg)
            out.append("বিষয়ভিত্তিক নম্বর বণ্টন: " + ", ".join(parts))
    if has(u.get("pass_marks")):
        out.append("পাস নম্বর: " + strip_defer(u["pass_marks"]))
    if has(u.get("centers")):
        out.append("পরীক্ষা কেন্দ্র: " + strip_defer(u["centers"]))
    return out


def basic_info_rows(u: dict) -> list[tuple[str, str]]:
    rows = [("প্রতিষ্ঠানের নাম", u.get("name_bn") or "")]
    if has(u.get("name_en")):
        rows.append(("ইংরেজি নাম", u["name_en"]))
    if has(u.get("unit")):
        rows.append(("ইউনিট / প্রোগ্রাম", u["unit"]))
    if has(u.get("site")):
        rows.append(("ভর্তি ওয়েবসাইট", u["site"]))
    if has(u.get("apply_window")):
        rows.append(("আবেদনের সময়", u["apply_window"]))
    if has(u.get("fee")):
        rows.append(("আবেদন ফি", u["fee"]))
    if has(u.get("seats")):
        rows.append(("আসন সংখ্যা", strip_defer(u["seats"])))
    if has(u.get("result_date")):
        rows.append(("ফলাফল প্রকাশ", strip_defer(u["result_date"])))
    if has(u.get("centers")):
        rows.append(("পরীক্ষা কেন্দ্র", strip_defer(u["centers"])))
    if has(u.get("department_count")):
        rows.append(("বিভাগ সংখ্যা", u["department_count"]))
    if has(u.get("class_start")) and not not_published(u.get("class_start")):
        rows.append(("ক্লাস শুরু", u["class_start"]))
    return [(l, v) for l, v in rows if has(v)]


def other_info(u: dict) -> list[str]:
    out = []
    if has(u.get("shortlist_date")):
        out.append("যোগ্য প্রার্থীর তালিকা: " + strip_defer(u["shortlist_date"]))
    if has(u.get("result_date")):
        out.append("ফলাফল: " + strip_defer(u["result_date"]))
    if has(u.get("class_start")):
        out.append("ক্লাস শুরু: " + strip_defer(u["class_start"]))
    if has(u.get("elig_summary")) and "জানানো হবে" not in u["elig_summary"]:
        out.append("আবেদনযোগ্যতা (সারাংশ): " + strip_defer(u["elig_summary"]))
    if has(u.get("note")):
        out.append("অন্যান্য: " + strip_defer(u["note"]))
    return out


def reference_links(u: dict) -> list[tuple[str, str]]:
    refs = []
    ref = u.get("references") or {}
    src = u.get("source_url") or {}
    official = ref.get("official_url") or src.get("url")
    if has(official):
        refs.append((src.get("label") or "অফিসিয়াল ভর্তি পোর্টাল / বিজ্ঞপ্তি", official))
    if has(ref.get("news_url")):
        refs.append(("সংবাদ সূত্র", ref["news_url"]))
    return refs


def build_model(u: dict) -> dict:
    avail, lbl = shortlist_available(u)
    return {
        "basic_info": basic_info_rows(u),
        "unit_exam_fee": unit_exam_fee_rows(u),
        "exam_conditions": exam_conditions(u),
        "other_info": other_info(u),
        "refs": reference_links(u),
        "gpa_requirement": gpa_requirement(u),
        "special_condition": special_condition(u),
        "shortlist_available": avail,
        "shortlist_label": lbl,
    }


# --------------------------------------------------------------------------- #
#  HTML builders — card fragments
# --------------------------------------------------------------------------- #
# --------------------------------------------------------------------------- #
#  HTML builders — detail page fragments
# --------------------------------------------------------------------------- #
def render_basic_table(rows: list[tuple[str, str]]) -> str:
    trs = "".join(f"<tr><th>{esc(l)}</th><td>{esc(v)}</td></tr>" for l, v in rows)
    return (
        '<div class="scroll" role="region" aria-label="প্রতিষ্ঠানের বেসিক তথ্য" tabindex="0">'
        f'<table class="basic-table"><tbody>{trs}</tbody></table></div>'
    )


def render_unit_fee_table(rows: list[dict]) -> str:
    if not rows:
        return '<p class="small">ইউনিটভিত্তিক পরীক্ষার তথ্য এখনো প্রকাশিত হয়নি।</p>'
    has_fee = any(has(r.get("fee")) for r in rows)
    has_marks = any(has(r.get("marks")) for r in rows)
    has_time = any(has(r.get("exam_time")) for r in rows)
    head = ["<th>ইউনিট</th>", "<th>পরীক্ষার তারিখ</th>"]
    if has_time:
        head.append("<th>সময়</th>")
    if has_marks:
        head.append("<th>মানবণ্টন</th>")
    if has_fee:
        head.append("<th>ফি</th>")
    body = []
    for r in rows:
        cells = [
            f"<td>{esc(r.get('name') or '')}</td>",
            f"<td>{esc(r.get('exam_date') or 'জানানো হয়নি')}</td>",
        ]
        if has_time:
            cells.append(f"<td>{esc(r.get('exam_time') or '—')}</td>")
        if has_marks:
            cells.append(f"<td>{esc(r.get('marks') or '—')}</td>")
        if has_fee:
            cells.append(f"<td>{esc(r.get('fee') or '—')}</td>")
        body.append("<tr>" + "".join(cells) + "</tr>")
    return (
        '<div class="scroll" role="region" aria-label="ইউনিটভিত্তিক পরীক্ষার মানবণ্টন ও ফি" tabindex="0">'
        '<table class="unit-fee-table"><thead><tr>' + "".join(head) + "</tr></thead>"
        "<tbody>" + "".join(body) + "</tbody></table></div>"
    )


def render_list(items: list[str], empty_msg: str) -> str:
    if not items:
        return f'<p class="small">{esc(empty_msg)}</p>'
    return "<ul>" + "".join(f"<li>{esc(i)}</li>" for i in items) + "</ul>"


# --------------------------------------------------------------------------- #
#  detail page parsing / redistribution
# --------------------------------------------------------------------------- #
def _section_split(inner: str) -> list[dict]:
    """Split the inner HTML of <main> into intro + top-level <section> blocks."""
    secs = []
    i = 0
    while True:
        m = re.search(r'<section([^>]*)>', inner[i:])
        if not m:
            break
        start = i + m.start()
        d = 0
        endrel = None
        for t in re.finditer(r'<section\b|</section>', inner[start:]):
            if t.group().startswith('<section'):
                d += 1
            else:
                d -= 1
                if d == 0:
                    endrel = t.end()
                    break
        if endrel is None:
            break
        end = start + endrel
        attrs = m.group(1)
        block = inner[start:end]
        h = re.search(r'<h2[^>]*>(.*?)</h2>', block, re.S)
        title = re.sub('<[^>]+>', '', h.group(1)).strip() if h else ''
        cls_m = re.search(r'class="([^"]*)"', attrs)
        cls = cls_m.group(1) if cls_m else ''
        secs.append({'cls': cls, 'title': title, 'html': block})
        i = end
    return secs


# keyword buckets for redistributing authored content (title-based, then content)
_DEPT_KEYS = ["ডিপার্টমেন্ট", "বিভাগ", "ইউনিট ও আসন", "অনুষদ", "প্রোগ্রাম", "আসন",
              "department", "সাবজেক্ট", "ইউনিটভিত্তিক বিভাগ", "ইউনিট, বিভাগ", "মেডিকেল কলেজ"]
_COND_KEYS = ["যোগ্যতা", "শর্ত", "আবেদনের যোগ্যতা", "অংশগ্রহণের যোগ্যতা", "শিক্ষাগত",
              "সংরক্ষিত আসন", "বয়সসীমা", "GPA ও", "আবেদনযোগ্য", "বাছাই", "পাসের", "সম্পূরক",
              "আবেদন করার নিয়ম", "O-Level", "A-Level", "O/A-Level"]
_EXAM_KEYS = ["পরীক্ষা", "মানবণ্টন", "নম্বর", "সময়সূচি", "ফি", "কেন্দ্র", "আবেদন",
              "প্রবেশপত্র", "সিটপ্ল্যান", "মেধাস্কোর", "মেধা"]
_REF_KEYS = ["তথ্যসূত্র", "সূত্র", "বিস্তারিত", "পোর্টালে লিংক", "নির্দেশিকা", "সর্বশেষ পরিবর্তন"]
_BASIC_KEYS = ["সময়সূচি ও ফি", "সময়সূচি ও বিজ্ঞপ্তির অবস্থা", "গুরুত্বপূর্ণ", "তারিখ",
               "আবেদন ও পরীক্ষা", "সর্বশেষ:"]
_DEPT_ANCHORS = ["বিভাগ", "অনুষদ", "ইনস্টিটিউট", "কলেজ", "বিশ্ববিদ্যালয়ভিত্তিক", "ইউনিটভিত্তিক",
                 "ইউনিট ও", "ইউনিট,"]
_EXAM_TOKENS = ["মানবণ্টন", "প্রশ্ন", "নম্বর বণ্টন"]
_REF_TITLE_KEYS = ["তথ্যসূত্র", "সূত্র", "নির্দেশিকা", "পোর্টালে লিংক", "বিজ্ঞপ্তি"]


def _has(t: str, key: str) -> bool:
    # "ফি" also occurs inside "অফিসিয়াল" — exclude that use
    if key == "ফি":
        return "ফি" in t.replace("অফিসিয়াল", "")
    return key in t


def _classify(title: str, html_frag: str) -> str:
    t = title or ""
    # reservation-seat rules are conditions, not department tables
    if "সংরক্ষিত আসন" in t:
        return "cond"
    # department/seat tables: an আসন anchor plus a department context wins over
    # generic condition words like "শর্তাবলি" inside the title
    if "আসন" in t and any(a in t for a in _DEPT_ANCHORS):
        return "dept"
    # official-notice / reference material (but not schedule/status reports)
    if any(k in t for k in _REF_TITLE_KEYS) and "সময়সূচি" not in t:
        return "ref"
    if any(k in t for k in _COND_KEYS):
        return "cond"
    # unambiguous exam-distribution tokens
    if any(k in t for k in _EXAM_TOKENS):
        return "exam"
    if any(_has(t, k) for k in _EXAM_KEYS):
        return "exam"
    if any(k in t for k in _DEPT_KEYS):
        return "dept"
    if any(k in t for k in _BASIC_KEYS):
        return "basic"
    # fallback by content
    if "<table" in html_frag and ("বিভাগ" in html_frag or "ডিপার্টমেন্ট" in html_frag):
        return "dept"
    return "other"


def _strip_section_defer(sec_html: str) -> str:
    """Remove deferral phrases inside an authored section's text nodes only."""
    # operate on text between tags, never inside tags/attributes
    def repl(m):
        inner = m.group(0)
        return strip_defer(inner)
    # split on tags, transform text runs
    parts = re.split(r'(<[^>]+>)', sec_html)
    out = []
    for p in parts:
        if p.startswith('<'):
            out.append(p)
        else:
            out.append(strip_defer(p))
    return "".join(out)


def _inner_of_section(sec_html: str) -> tuple[str, str]:
    """Return (heading_html_without_h2, body_html) for an authored section."""
    m = re.match(r'<section[^>]*>(.*)</section>$', sec_html, re.S)
    inner = m.group(1) if m else sec_html
    # drop the leading <h2>title</h2> (we re-title in the new structure)
    inner = re.sub(r'\s*<h2[^>]*>.*?</h2>', '', inner, count=1, flags=re.S)
    return '', inner.strip()


def load_authored_store() -> dict:
    """Pristine original authored <main> inner HTML per detail page."""
    if AUTHORED_STORE.exists():
        return json.loads(AUTHORED_STORE.read_text(encoding="utf-8"))
    return {}


def transform_detail(page: str, u: dict, model: dict, store: dict) -> str:
    m = re.search(r'(<main>)(.*)(</main>)', page, re.S)
    if not m:
        return page
    open_main, inner, close_main = m.groups()

    dp = u.get("details_page") or ""
    # Idempotency: if we already transformed this page (its <main> contains our
    # generated marker), regenerate from the ORIGINAL authored inner saved in
    # the sidecar store — never from previously generated output. On the first
    # run the current inner IS the original; snapshot it into the store.
    if GEN_START in inner:
        authored_inner = store.get(dp)
        if authored_inner is None:
            raise RuntimeError(
                f"{dp}: generated block present but no saved authored source; "
                "restore the page from backup first"
            )
    else:
        authored_inner = inner
        if dp:
            store[dp] = authored_inner

    im = re.search(r'<div class="intro">.*?</div>', authored_inner, re.S)
    intro_html = im.group(0) if im else ''
    if intro_html:
        intro_html = _strip_section_defer(intro_html)
        intro_html = re.sub(r'<p>\s*সব ইউনিটের সংক্ষিপ্ত সূচি ও বিস্তারিত বিজ্ঞপ্তির লিংক।\s*</p>',
                            '<p>ঢাকা বিশ্ববিদ্যালয়ের সব ইউনিটের ভর্তি তথ্য এক পাতায়।</p>', intro_html)

    secs = _section_split(authored_inner)
    authored = []
    official_src_html_list = []
    card_history_html = ""
    for s in secs:
        if 'official-source' in s['cls'] and 'refonly' not in s['cls']:
            official_src_html_list.append(s['html'])
        elif 'card-history' in s['cls']:
            card_history_html = s['html']
        else:
            authored.append(s)

    # classify authored sections, preserving order within each bucket
    buckets = {"basic": [], "dept": [], "cond": [], "exam": [], "ref": [], "other": []}
    for s in authored:
        bucket = _classify(s['title'], s['html'])
        cleaned = _strip_section_defer(s['html'])
        _, body = _inner_of_section(cleaned)
        buckets[bucket].append((s['title'], body, s['cls']))

    def render_harvested(items: list[tuple[str, str, str]]) -> str:
        out = []
        for title, body, cls in items:
            # drop the circular's own leading "N." numbering so harvested blocks
            # don't clash with the numbered ১–৬ section headings
            title = re.sub(r'^[০-৯0-9]+[.।]\s*', '', title or '').strip()
            h2 = f"<h2>{esc(title)}</h2>" if title else ""
            cls_attr = f' class="harvested {esc(cls)}"' if cls else ' class="harvested"'
            out.append(f'<section{cls_attr}>{h2}{body}</section>')
        return "".join(out)

    parts = [intro_html]
    parts.append(f'<section class="detail-structured" data-uni="{esc(u.get("short") or "")}">')

    # ১. প্রতিষ্ঠানের বেসিক তথ্য
    parts.append("<h2>১. প্রতিষ্ঠানের বেসিক তথ্য</h2>")
    parts.append(render_basic_table(model["basic_info"]))
    if buckets["basic"]:
        parts.append(render_harvested(buckets["basic"]))

    # ২. ইউনিট · ডিপার্টমেন্ট ও বিষয় তালিকা
    parts.append("<h2>২. ইউনিট · ডিপার্টমেন্ট ও বিষয় তালিকা</h2>")
    if buckets["dept"]:
        parts.append(render_harvested(buckets["dept"]))
    else:
        parts.append('<p class="small">এই প্রতিষ্ঠানের ইউনিটভিত্তিক ডিপার্টমেন্ট ও বিষয় তালিকা '
                     'এখনো সংযোজন করা হয়নি। নির্ভরযোগ্য উৎস থেকে তথ্য পাওয়া গেলে এখানে সারণি আকারে যুক্ত হবে।</p>')

    # ৩. ইউনিটভিত্তিক পরীক্ষার মানবণ্টন ও ফি  (== card table, same source)
    parts.append("<h2>৩. ইউনিটভিত্তিক পরীক্ষার মানবণ্টন ও ফি</h2>")
    parts.append('<p class="small">এই সারণিটি মেইন ফ্ল্যাশ কার্ডেও হুবহু একইভাবে দেখানো হয়েছে।</p>')
    parts.append(render_unit_fee_table(model["unit_exam_fee"]))
    if buckets["exam"]:
        parts.append(render_harvested(buckets["exam"]))

    # ৪. পরীক্ষার সমস্ত শর্তাবলী
    parts.append("<h2>৪. পরীক্ষার সমস্ত শর্তাবলী</h2>")
    if buckets["cond"]:
        parts.append(render_harvested(buckets["cond"]))
    parts.append(render_list(model["exam_conditions"], "পরীক্ষার শর্তাবলী এখনো প্রকাশিত হয়নি।"))

    # ৫. বাকি তথ্য
    parts.append("<h2>৫. বাকি তথ্য</h2>")
    parts.append(render_list(model["other_info"], "অতিরিক্ত তথ্য এখনো প্রকাশিত হয়নি।"))
    if buckets["other"]:
        parts.append(render_harvested(buckets["other"]))

    parts.append("</section>")

    # ৬. রেফারেন্স লিংক (শুধু)
    parts.append('<section class="official-source refonly" id="reference-links">')
    parts.append("<h2>৬. রেফারেন্স লিংক (শুধু)</h2>")
    parts.append('<p class="small">উপরের ১–৫ নম্বর অংশে প্রয়োজনীয় সব তথ্য এই পৃষ্ঠাতেই দেওয়া আছে। '
                 'নিচের লিংকগুলো কেবল তথ্যসূত্র ও যাচাইয়ের জন্য রাখা হলো।</p>')
    result_sources = (u.get("references") or {}).get("result_sources") or {}
    if result_sources:
        links = [f'<a href="{esc(url)}" target="_blank" rel="noopener noreferrer">{esc(label)}</a>'
                 for label, url in result_sources.items()]
        parts.append('<h3>ফলাফলের তথ্যসূত্র</h3><ul><li>' + "</li><li>".join(links) + "</li></ul>")
    if buckets["ref"]:
        parts.append(render_harvested(buckets["ref"]))
    # keep the existing official-source + card-history blocks (tests depend on
    # these strings/links) but inside the reference-only section.
    for os_html in official_src_html_list:
        parts.append(_strip_section_defer(os_html))
    if card_history_html:
        parts.append(_strip_section_defer(card_history_html))
    parts.append("</section>")

    new_inner = GEN_START + "".join(parts) + GEN_END
    return page[:m.start()] + open_main + new_inner + close_main + page[m.end():]


# --------------------------------------------------------------------------- #
#  main
# --------------------------------------------------------------------------- #
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Build uniform card + detail content from universities.json.")
    ap.add_argument("--check", action="store_true", help="Report drift without writing files.")
    args = ap.parse_args(argv)

    data = json.loads(UNI_PATH.read_text(encoding="utf-8"))
    unis = data["universities"]
    index_text = INDEX_PATH.read_text(encoding="utf-8")
    orig_index = index_text
    drifts: list[str] = []
    authored_store = load_authored_store()

    for u in unis:
        model = build_model(u)
        # Persist derived model + keep card unit_list identical to detail table.
        u["unit_list"] = card_unit_list(model["unit_exam_fee"])
        u["special_condition"] = model["special_condition"]
        u["gpa_requirement"] = model["gpa_requirement"]
        u["detail"] = {
            "basic_info": [{"label": l, "value": v} for l, v in model["basic_info"]],
            "unit_exam_fee": model["unit_exam_fee"],
            "exam_conditions": model["exam_conditions"],
            "other_info": model["other_info"],
            "refs": [{"label": l, "url": url} for l, url in model["refs"]],
            "shortlist_available": model["shortlist_available"],
            "shortlist_label": model["shortlist_label"],
        }

        dp = u.get("details_page")
        if dp and (ROOT / dp).exists():
            page = (ROOT / dp).read_text(encoding="utf-8")
            new_page = transform_detail(page, u, model, authored_store)
            if new_page != page:
                drifts.append(f"{u['short']}: detail '{dp}' rebuilt")
                if not args.check:
                    (ROOT / dp).write_text(new_page, encoding="utf-8")
        else:
            drifts.append(f"{u['short']}: detail page '{dp}' MISSING")

    # Single card-sync pass with the full university list (one writer: sync_dates).
    index_text, card_drifts = sync_dates.sync_index_html(data, index_text)
    drifts += card_drifts

    if not args.check:
        if index_text != orig_index:
            INDEX_PATH.write_text(index_text, encoding="utf-8")
        AUTHORED_STORE.write_text(
            json.dumps(authored_store, ensure_ascii=False, indent=1) + "\n",
            encoding="utf-8",
        )
        UNI_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if args.check:
        if drifts:
            for d in drifts:
                print("DRIFT:", d)
            return 1
        print(f"OK: {len(unis)} universities in sync.")
        return 0

    print(f"Built uniform content for {len(unis)} universities ({len(drifts)} change(s)).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
