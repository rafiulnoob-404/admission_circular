#!/usr/bin/env python3
"""Automatic schedule & flashcard synchronizer for admission_circular.

 Keeps `index.html` flashcard rows/metadata and `data/calendar.json` application
 ISO date windows synchronized with the canonical `data/universities.json` data.

Usage:
  python3 sync_dates.py                 # Sync index.html & data/calendar.json from data/universities.json
  python3 sync_dates.py --check         # Verify zero drift across JSON, index.html, and detail pages
  python3 sync_dates.py --check-portals # Check live HTTP status of pending admission portals
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone, timedelta
import html
import json
from pathlib import Path
import re
import sys
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parent
UNI_PATH = ROOT / "data" / "universities.json"
CAL_PATH = ROOT / "data" / "calendar.json"
INDEX_PATH = ROOT / "index.html"

EXPECTED_ROW_LABELS = [
    "ফরম পূরণ / আবেদন",
    "আবেদন ফি",
    "ভর্তি পরীক্ষা",
    "যোগ্যতা",
    "আসন সংখ্যা",
    "পরীক্ষার ধরন",
]

# Mapping from university `short` in universities.json to `u` label in calendar.json `applications`
CALENDAR_APP_MAP = {
    "MED": "মেডিকেল ও ডেন্টাল (MBBS/BDS)",
    "AGRI": "কৃষি গুচ্ছ (৯ বিশ্ববিদ্যালয়)",
    "GST": "গুচ্ছ (GST) — সাধারণ ও বিজ্ঞান-প্রযুক্তি বিশ্ববিদ্যালয়সমূহ",
    "DU": "ঢাকা বিশ্ববিদ্যালয়",
    "BUET": "বুয়েট (BUET)",
    "KUET": "কুয়েট (KUET)",
    "RU": "রাজশাহী বিশ্ববিদ্যালয়",
    "CU": "চট্টগ্রাম বিশ্ববিদ্যালয়",
    "JnU": "জগন্নাথ বিশ্ববিদ্যালয়",
    "KhU": "খুলনা বিশ্ববিদ্যালয় (KU)",
    "CoU": "কুমিল্লা বিশ্ববিদ্যালয়",
    "JU": "জাহাঙ্গীরনগর বিশ্ববিদ্যালয়",
    "BUP": "বাংলাদেশ ইউনিভার্সিটি অব প্রফেশনালস (BUP)",
    "MIST": "মিস্ট (MIST)",
    "RUET": "রাজশাহী প্রকৌশল ও প্রযুক্তি বিশ্ববিদ্যালয় (RUET)",
    "CUET": "চট্টগ্রাম প্রকৌশল ও প্রযুক্তি বিশ্ববিদ্যালয় (CUET)",
    "BUTEX": "বাংলাদেশ টেক্সটাইল বিশ্ববিদ্যালয় (BUTEX)",
    "AFMC": "আর্মড ফোর্সেস, আর্মি ও নেভি মেডিকেল কলেজ (AFMC/AMC)",
    "BMU": "বাংলাদেশ মেরিটাইম ইউনিভার্সিটি (BMU)",
    "SUST": "শাহজালাল বিজ্ঞান ও প্রযুক্তি বিশ্ববিদ্যালয় (SUST)",
    "HSTU": "হাবিপ্রবি (HSTU)",
    "NITOR": "নিটোর (NITOR) — ফিজিওথেরাপি",
}

PENDING_PORTALS = [
    ("GST", "জিএসটি গুচ্ছ", "https://gstadmission.ac.bd/"),
    ("KhU", "খুলনা বিশ্ববিদ্যালয়", "https://admission.ku.ac.bd/"),
    ("NU", "জাতীয় বিশ্ববিদ্যালয়", "https://www.nu.ac.bd/"),
    ("SUST", "শাবিপ্রবি (SUST)", "https://admission.sust.edu.bd/"),
    ("HSTU", "হাবিপ্রবি (HSTU)", "https://hstu.ac.bd/"),
    ("AAUB", "এভিয়েশন ও অ্যারোস্পেস (AAUB)", "https://admission.aaub.edu.bd/"),
    ("CUET", "চুয়েট (CUET)", "https://cuet.ac.bd/"),
    ("RUET", "রুয়েট (RUET)", "https://admission.ruet.ac.bd/"),
    ("CU", "চট্টগ্রাম বিশ্ববিদ্যালয়", "https://admission.cu.ac.bd/"),
    ("CoU", "কুমিল্লা বিশ্ববিদ্যালয়", "https://www.cou.ac.bd/"),
    ("IUT", "আইইউটি (IUT)", "https://admission.iutoic-dhaka.edu/"),
    ("DCU", "ঢাকা সেন্ট্রাল ইউনিভার্সিটি", "https://dcu.ac.bd/dcu_v03/notice.php"),
    ("DUET", "ডুয়েট (DUET)", "https://www.duet.ac.bd/admission/undergraduate/notices"),
]


def canonical_rows(u: dict) -> list[tuple[str, str]]:
    apply_txt = u.get("card_apply_text") or u.get("apply_window") or ""
    fee_txt = u.get("fee") or "প্রকাশিত হয়নি (বিজ্ঞপ্তি অপেক্ষমাণ)"
    exam_txt = u.get("card_exam_text") or u.get("exam_date") or ""
    elig_txt = u.get("elig_summary") or ""
    seats_txt = u.get("seats") or ""
    type_txt = u.get("exam_type") or ""
    return [
        (EXPECTED_ROW_LABELS[0], apply_txt),
        (EXPECTED_ROW_LABELS[1], fee_txt),
        (EXPECTED_ROW_LABELS[2], exam_txt),
        (EXPECTED_ROW_LABELS[3], elig_txt),
        (EXPECTED_ROW_LABELS[4], seats_txt),
        (EXPECTED_ROW_LABELS[5], type_txt),
    ]


def canonical_meta(u: dict) -> str:
    upd = u.get("card_updated") or "১ ডিসেম্বর ২০২৬"
    src = u.get("card_meta_source")
    if not src:
        ref_date = (u.get("references") or {}).get("source_date") or "উৎসে দেখুন"
        src = f"সূত্রের তারিখ: {ref_date}"
    return f"কার্ড আপডেট: {upd} · {src}"


def build_summary_html(u: dict) -> str:
    parts = []
    for label, val in canonical_rows(u):
        parts.append(
            f'<div class="flash-row"><b>{html.escape(label, quote=False)}</b>'
            f"<p>{html.escape(val, quote=False)}</p></div>"
        )
    return '<div class="flash-summary">' + "".join(parts) + "</div>"


def build_shortlist_html(u: dict) -> str:
    text = u.get("card_shortlist_text")
    if not text:
        return ""
    return f'<div class="flash-caveat">{html.escape(text, quote=False)}</div>'


def build_notes_html(u: dict) -> str:
    """Card-only note rows: বিশেষ শর্ত · ফলাফল প্রকাশ · GPA যোগ্যতা.

    যোগ্য তালিকা স্থিতি shown only via `.flash-caveat` when real data exists —
    never as a placeholder (unknown ⇒ row absent, not "এখনো জানানো হয়নি")."""
    parts = []
    sc = (u.get("special_condition") or "").strip()
    if sc:
        parts.append(
            '<div class="flash-note special"><b>বিশেষ শর্ত</b>'
            f"<p>{html.escape(sc, quote=False)}</p></div>"
        )
    res = (u.get("result_date") or "").strip()
    if res:
        parts.append(
            '<div class="flash-note result-note"><b>ফলাফল প্রকাশ</b>'
            f"<p>{html.escape(res, quote=False)}</p></div>"
        )
    gpa = (u.get("gpa_requirement") or "").strip()
    if gpa:
        parts.append(
            '<div class="flash-note gpa-note"><b>GPA যোগ্যতা</b>'
            f"<p>{html.escape(gpa, quote=False)}</p></div>"
        )
    return "".join(parts)


def build_unit_table_html(u: dict) -> str:
    unit_list = u.get("unit_list") or []
    if not unit_list:
        return ""
    has_fee = any(r.get("fee") for r in unit_list)
    head_cells = ['<th class="uname">ইউনিট</th>', '<th class="udetail">পরীক্ষা</th>']
    if has_fee:
        head_cells.append('<th class="ufee">ফি</th>')
    rows = []
    for r in unit_list:
        detail_parts = [r.get("exam_date") or ""]
        if r.get("exam_time"):
            detail_parts.append(r["exam_time"])
        if r.get("detail"):
            detail_parts.append(r["detail"])
        detail = " · ".join(p for p in detail_parts if p)
        cells = [
            f'<td class="uname">{html.escape(r.get("name") or "", quote=False)}</td>',
            f'<td class="udetail">{html.escape(detail, quote=False)}</td>',
        ]
        if has_fee:
            cells.append(f'<td class="ufee">{html.escape(r.get("fee") or "", quote=False)}</td>')
        rows.append('<tr class="urow">' + "".join(cells) + "</tr>")
    if rows:
        rows[-1] = rows[-1].replace('<tr class="urow">', '<tr class="urow last">', 1)
    tbl_cls = "unit-table has-fee" if has_fee else "unit-table"
    return (
        f'<div class="unit-block"><table class="{tbl_cls}">'
        f'<thead><tr>{"".join(head_cells)}</tr></thead>'
        f'<tbody>{"".join(rows)}</tbody></table></div>'
    )


_CAVEAT_RE = re.compile(r'\s*<div class="flash-caveat">.*?</div>', re.S)
_UNITBLOCK_RE = re.compile(r'\s*<div class="unit-block">.*?</table></div>', re.S)
_NOTE_RE = re.compile(r'\s*<div class="flash-note (special|shortlist-note|gpa-note|result-note)\b[^>]*>.*?</p></div>', re.S)


def sync_card_blocks(u: dict, new_body: str, drifts: list[str], short: str) -> str:
    expected = build_shortlist_html(u) + build_unit_table_html(u) + build_notes_html(u)
    had_caveat = bool(_CAVEAT_RE.search(new_body))
    had_unit = bool(_UNITBLOCK_RE.search(new_body))
    if (had_caveat or had_unit) and not (build_shortlist_html(u) + build_unit_table_html(u)):
        drifts.append(f"{short}: unexpected flash-caveat/unit-block in index.html")
    new_body = _CAVEAT_RE.sub("", new_body)
    new_body = _UNITBLOCK_RE.sub("", new_body)
    new_body = _NOTE_RE.sub("", new_body)
    if expected:
        meta_match = re.search(r'\s*<div class="flash-meta">', new_body)
        if not meta_match:
            drifts.append(f"{short}: missing .flash-meta in index.html")
            return new_body
        new_body = new_body[: meta_match.start()] + expected + new_body[meta_match.start() :]
    return new_body



SITE_ICON = (
    '<span class="ic"><svg viewbox="0 0 24 24"><circle cx="12" cy="12" r="9"></circle>'
    '<path d="M3 12h18M12 3c3 3.5 3 14 0 18-3-4-3-14.5 0-18z" fill="none" '
    'stroke="#fff" stroke-width="1.4"></path></svg></span>'
)


def build_site_html(host: str) -> str:
    host = host.strip().replace("https://", "").replace("http://", "").strip("/")
    return (
        f'<div class="site">{SITE_ICON}'
        f'<a class="sitelnk" href="https://{host}/" rel="noopener" target="_blank">'
        f'<span class="en">{html.escape(host, quote=False)}</span></a></div>'
    )


def sync_site_link(u: dict, new_body: str, drifts: list[str], short: str) -> str:
    """Card must carry the admission web link (spec). Source: u['site'], else
    host of references.official_url."""
    host = (u.get("site") or "").strip()
    if not host:
        official = (u.get("references") or {}).get("official_url") or ""
        m = re.match(r'https?://([^/]+)', official)
        if m:
            host = m.group(1)
    if not host:
        drifts.append(f"{short}: no site/official_url for card web link")
        return new_body
    expected = build_site_html(host)
    m = re.search(r'<div class="site">.*?</div>', new_body, re.S)
    if not m:
        drifts.append(f"{short}: missing .site block in card")
        return new_body
    if m.group(0) != expected:
        drifts.append(f"{short}: admission web link synced")
        new_body = new_body[: m.start()] + expected + new_body[m.end():]
    return new_body


def sync_index_html(data: dict, index_text: str) -> tuple[str, list[str]]:
    drifts: list[str] = []
    updated_index = index_text

    for u in data["universities"]:
        short = u["short"]
        pattern = re.compile(
            r'(<article\b[^>]*data-file="' + re.escape(short) + r'"[^>]*>)(.*?)(</article>)',
            re.S,
        )
        match = pattern.search(updated_index)
        if not match:
            drifts.append(f"Missing card <article data-file=\"{short}\"> in index.html")
            continue

        open_tag, body, close_tag = match.groups()
        new_body = body

        # 1. Sync 5 flash-row cells
        expected_summary = build_summary_html(u)
        sum_match = re.search(
            r'<div class="flash-summary">.*?</div></div>', new_body, re.S
        )
        if sum_match:
            # Verify existing row texts semantically (unescaped) to avoid false positives on &amp;
            cur_rows = [
                (html.unescape(lbl), html.unescape(val))
                for lbl, val in re.findall(
                    r'<div class="flash-row"><b>(.*?)</b><p>(.*?)</p></div>',
                    sum_match.group(0),
                    re.S,
                )
            ]
            exp_rows = canonical_rows(u)
            if cur_rows != exp_rows:
                drifts.append(f"{short}: flash-row content differs in index.html")
                new_body = (
                    new_body[: sum_match.start()]
                    + expected_summary
                    + new_body[sum_match.end() :]
                )
        else:
            drifts.append(f"{short}: missing .flash-summary block in index.html")

        # 1b. Sync optional যোগ্য তালিকা caveat & full unit table
        new_body = sync_card_blocks(u, new_body, drifts, short)

        # 2. Sync flash-meta
        exp_meta = canonical_meta(u)
        meta_match = re.search(r'<div class="flash-meta">(.*?)</div>', new_body, re.S)
        if meta_match:
            cur_meta = html.unescape(meta_match.group(1)).strip()
            if cur_meta != exp_meta:
                drifts.append(
                    f"{short}: flash-meta '{cur_meta}' != '{exp_meta}'"
                )
                new_meta_html = f'<div class="flash-meta">{html.escape(exp_meta, quote=False)}</div>'
                new_body = (
                    new_body[: meta_match.start()]
                    + new_meta_html
                    + new_body[meta_match.end() :]
                )
        else:
            drifts.append(f"{short}: missing .flash-meta in index.html")

        # 3. Sync admission web link in card footer (spec: প্রতিটি কার্ডে ভর্তি ওয়েব লিংক)
        new_body = sync_site_link(u, new_body, drifts, short)

        # 4. Verify detail page exists and link matches
        details_page = u.get("details_page")
        if details_page:
            if not (ROOT / details_page).exists():
                drifts.append(f"{short}: details_page '{details_page}' does not exist")
            if f'href="{details_page}"' not in new_body:
                drifts.append(f"{short}: card missing href=\"{details_page}\"")

        if new_body != body:
            updated_index = (
                updated_index[: match.start()]
                + open_tag
                + new_body
                + close_tag
                + updated_index[match.end() :]
            )

    return updated_index, drifts


def sync_calendar_data(data: dict, cal: dict) -> tuple[dict, list[str]]:
    drifts: list[str] = []
    new_cal = json.loads(json.dumps(cal))
    app_by_name = {a["u"]: a for a in new_cal.get("applications", [])}

    for u in data["universities"]:
        short = u["short"]
        sched = u.get("application_schedule")
        cal_name = CALENDAR_APP_MAP.get(short)
        if sched and cal_name:
            exp_s = sched["start"][:10]
            exp_e = sched["end"][:10]
            if cal_name not in app_by_name:
                drifts.append(f"{short}: missing '{cal_name}' in calendar.json applications")
            else:
                entry = app_by_name[cal_name]
                if entry.get("s") != exp_s or entry.get("e") != exp_e:
                    drifts.append(
                        f"{short}: calendar.json dates ({entry.get('s')}..{entry.get('e')}) "
                        f"!= universities.json ({exp_s}..{exp_e})"
                    )
                    entry["s"] = exp_s
                    entry["e"] = exp_e

        admit = u.get("admit_schedule")
        if admit:
            exp_as = admit["start"][:10]
            exp_ae = admit["end"][:10]
            rows = [
                r for r in new_cal.get("admit_cards", [])
                if r.get("short") == short and r.get("s")
            ]
            if not rows:
                drifts.append(f"{short}: missing admit_cards entry in calendar.json")
            elif len(rows) == 1:
                if rows[0].get("s") != exp_as or rows[0].get("e") != exp_ae:
                    drifts.append(
                        f"{short}: calendar.json admit_cards ({rows[0].get('s')}..{rows[0].get('e')}) "
                        f"!= universities.json ({exp_as}..{exp_ae})"
                    )
                    rows[0]["s"] = exp_as
                    rows[0]["e"] = exp_ae
            else:
                min_s = min(r["s"] for r in rows)
                max_e = max(r["e"] for r in rows)
                if min_s != exp_as or max_e != exp_ae:
                    drifts.append(
                        f"{short}: calendar.json multi-unit admit span ({min_s}..{max_e}) "
                        f"!= universities.json ({exp_as}..{exp_ae})"
                    )

    return new_cal, drifts


def check_portals_live() -> int:
    bd_tz = timezone(timedelta(hours=6))
    now_bd = datetime.now(bd_tz).strftime("%Y-%m-%d %H:%M:%S BST")
    print(f"Checking pending/partial admission portals at {now_bd}...\n")
    for short, name, url in PENDING_PORTALS:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "Mozilla/5.0 (AdmissionCircularSync/1.0)"},
        )
        try:
            with urllib.request.urlopen(req, timeout=12) as resp:
                raw = resp.read(65536).decode("utf-8", errors="ignore")
                title_m = re.search(r"<title[^>]*>(.*?)</title>", raw, re.I | re.S)
                title = re.sub(r"\s+", " ", title_m.group(1)).strip() if title_m else "—"
                has_2627 = bool(re.search(r"2026\s*[-–/]\s*(?:20)?27|২০২৬\s*[-–/]\s*(?:২০)?২৭", raw))
                tag = "2026-27 text detected" if has_2627 else "no 2026-27 circular text"
                print(f"[{short:4s}] HTTP {resp.status} | {tag:24s} | {name} ({url}) — {title[:60]}")
        except urllib.error.URLError as exc:
            print(f"[{short:4s}] UNREACHABLE | {name} ({url}) — {exc}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sync admission schedule data across files.")
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify that index.html, calendar.json, and detail pages match universities.json without modifying files.",
    )
    parser.add_argument(
        "--check-portals",
        action="store_true",
        help="Check live HTTP status of pending university portals.",
    )
    args = parser.parse_args(argv)

    if args.check_portals:
        return check_portals_live()

    data = json.loads(UNI_PATH.read_text(encoding="utf-8"))
    cal = json.loads(CAL_PATH.read_text(encoding="utf-8"))
    index_text = INDEX_PATH.read_text(encoding="utf-8")

    new_index, idx_drifts = sync_index_html(data, index_text)
    new_cal, cal_drifts = sync_calendar_data(data, cal)
    all_drifts = idx_drifts + cal_drifts

    if args.check:
        if all_drifts:
            for d in all_drifts:
                print(f"DRIFT: {d}", file=sys.stderr)
            return 1
        print(
            f"OK: {len(data['universities'])} universities synchronized across "
            "universities.json, index.html, and calendar.json."
        )
        return 0

    if new_index != index_text:
        INDEX_PATH.write_text(new_index, encoding="utf-8")
    if new_cal != cal:
        CAL_PATH.write_text(
            json.dumps(new_cal, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

    print(
        f"Synced {len(data['universities'])} universities "
        f"({len(all_drifts)} drift item(s) updated)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
