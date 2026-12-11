"""國立臺中科技大學（ePortal 單一登入 → AIS 學生系統）：將學生系統頁面轉換成 demo 的資料格式。

解析邏輯移植自 NUTC ST HUB（wubenson0419/nutcsthub 的 public/parse.js）。
"""

import json
import re
from datetime import date

from bs4 import BeautifulSoup

# 節次時間（AIS 的 classtime.js）。key：部別代碼（開課代碼第一碼）＋ 週末加 X
CLASSTIME = {
    "1": [(810, 900), (910, 1000), (1010, 1100), (1110, 1200), (1325, 1415), (1420, 1510), (1520, 1610),
          (1615, 1705), (1710, 1800), (1810, 1900), (1910, 2000), (2010, 2100), (2110, 2200)],
    "2": [(0, 0), (0, 0), (0, 0), (0, 0), (0, 0), (1340, 1425), (1430, 1515), (1520, 1605), (1610, 1655),
          (1800, 1845), (1850, 1935), (1940, 2025), (2030, 2115), (2120, 2205)],
    "2X": [(0, 0), (0, 0), (0, 0), (0, 0), (0, 0), (1340, 1425), (1430, 1515), (1520, 1605), (1610, 1655),
           (1700, 1745), (1825, 1910), (1915, 2000), (2005, 2050), (2055, 2140)],
    "3": [(810, 855), (910, 955), (1010, 1055), (1110, 1155), (1325, 1410), (1420, 1505), (1520, 1605),
          (1615, 1700), (1710, 1755), (1800, 1845), (1850, 1935), (1940, 2025), (2030, 2115), (2120, 2205)],
    "3X": [(820, 905), (910, 955), (1005, 1050), (1055, 1140), (1250, 1335), (1340, 1425), (1430, 1515),
           (1520, 1605), (1610, 1655), (1700, 1745), (1825, 1910), (1915, 2000), (2005, 2050), (2055, 2140)],
}
CLASSTIME["1X"] = CLASSTIME["1"]
WEEKDAYS = "一二三四五六日"
CHINESE_PERIODS = {1: "一", 2: "二", 3: "三", 4: "四", 5: "五", 6: "六", 7: "七", 8: "八", 9: "九",
                   10: "十", 11: "十一", 12: "十二", 13: "十三", 14: "十四"}
# 成績代碼：-1 無成績 -2 扣考 -3 專案退選 -4 抵免 -5 免修 -6 P -7 F
SCORE_CODES = {"-1": "無成績", "-2": "扣考", "-3": "專案退選", "-4": "抵免", "-5": "免修", "-6": "P", "-7": "F"}
CELL_MAP = {"曠課": "曠", "病假": "病", "事假": "事", "公假": "公", "喪假": "喪", "遲到": "遲", "早退": "早退",
            "生理假": "生理", "產假": "產", "婚假": "婚", "防疫假": "防疫", "身心調適假": "身心", "陪產假": "陪產"}
MERITS = ("嘉獎", "小功", "大功")
DEMERITS = ("警告", "申誡", "小過", "大過")
COUNTS = {1: "乙", 2: "貳", 3: "參", 4: "肆", 5: "伍", 6: "陸", 7: "柒", 8: "捌", 9: "玖"}
CHINESE_NUMBERS = {"一": 1, "乙": 1, "二": 2, "兩": 2, "貳": 2, "三": 3, "參": 3, "四": 4, "肆": 4, "五": 5, "伍": 5,
                   "六": 6, "陸": 6, "七": 7, "柒": 7, "八": 8, "捌": 8, "九": 9, "玖": 9}


def _text(node):
    return re.sub(r"\s+", " ", node.get_text(" ") if node is not None else "").replace("\xa0", " ").strip()


def _soup(html):
    return BeautifulSoup(html, "html.parser")


def _rows(table):
    return table.find_all("tr")


def _cells(tr):
    return tr.find_all(["td", "th"], recursive=False)


def _find_table(soup, pattern, css="table"):
    for table in soup.select(css):
        rows = _rows(table)
        if rows and re.search(pattern, _text(rows[0])):
            return table
    return None


def _course_name(td):
    """課名後面可能有「(學年課)」標記，拿掉。"""
    clone = _soup(str(td))
    for tag in clone.find_all(["font", "span"]):
        if "學年課" in tag.get_text():
            tag.decompose()
    return re.sub(r"\(學年課\)$", "", _text(clone)).strip()


def is_logged_out(html):
    return len(html) < 800 and bool(re.search(r"Login\.aspx|請先登入|重新登入", html, re.I))


def score_text(raw):
    s = (raw or "").strip()
    if not s or re.fullmatch(r"-{2,}", s):
        return ""
    if re.fullmatch(r"-\d+(\.\d+)?", s):
        return SCORE_CODES.get(str(int(float(s))), s)
    return s


def _number(s):
    return float(s) if re.fullmatch(r"\d+(\.\d+)?", s or "") else None


def _fmt(n):
    return f"{n:.2f}".rstrip("0").rstrip(".") if n is not None else ""


def to_ad(text):
    """115/10/1 或 2026/10/1 → 2026/10/01。"""
    m = re.search(r"(\d{2,4})[/\-.](\d{1,2})[/\-.](\d{1,2})", text or "")
    if not m:
        return None
    y = int(m[1])
    if y < 1911:
        y += 1911
    return date(y, int(m[2]), int(m[3]))


def _ymd(d):
    return f"{d.year}/{d.month:02d}/{d.day:02d}"


def split_term(code):
    """學期代碼（1141、114-1、114 1…）→ (114, 1)。"""
    m = re.search(r"(\d{2,3})\D*([12])\b", str(code or ""))
    return (int(m[1]), int(m[2])) if m else None


def current_term(today=None):
    """學期：8 月～隔年 1 月是上學期，2～7 月是下學期。"""
    today = today or date.today()
    if today.month >= 8:
        return today.year - 1911, 1
    if today.month == 1:
        return today.year - 1912, 1
    return today.year - 1912, 2


def page_term(html):
    """頁面上的「114學年度第1學期」或學期選單（選取的那一項）。"""
    m = re.search(r"(\d{2,3})\s*學年度?\s*第?\s*([12一二上下])\s*學期", html)
    if m:
        return int(m[1]), 1 if m[2] in "1一上" else 2
    soup = _soup(html)
    option = soup.select_one("select[name=sem] option[selected]")
    return split_term(option.get("value") or option.get_text()) if option else None


# ---------- 課表 ----------
def parse_curriculum(html):
    m = re.search(r"var g_ClsTime\s*=\s*(\{[^\r\n]*\})", html)
    if not m:
        raise ValueError("Missing timetable.")
    raw = json.loads(m[1])
    curriculum = {}
    for key, value in sorted(raw.items(), key=lambda kv: tuple(int(x) for x in kv[0].split("-"))):
        day, period = (int(x) for x in key.split("-"))
        parts = (value.split("\t") + [""] * 5)[:5]
        course = re.sub(r"<[^>]+>", "", parts[1]).strip()
        if not course or not 1 <= day <= 7:
            continue
        sd = (parts[4] or "1")[0]
        table = CLASSTIME.get(sd + ("X" if day > 5 else ""), CLASSTIME["1"])
        times = table[period - 1] if 0 < period <= len(table) and table[period - 1][0] else None
        hm = lambda n: f"{n // 100:02d}:{n % 100:02d}"
        item = curriculum.setdefault(course, {"count": 0, "schedule": []})
        item["schedule"].append({
            "weekday": WEEKDAYS[day - 1],
            "period": CHINESE_PERIODS.get(period, str(period)),
            "start": hm(times[0]) if times else "",
            "end": hm(times[1]) if times else "",
            "teacher": parts[2].strip(),
            "room": parts[3].strip(),
        })
        item["count"] = len(item["schedule"])
    return curriculum


# ---------- 獎懲 ----------
def _action(text):
    kind = next((k for k in MERITS + DEMERITS if k in text), None)
    if not kind:
        return None, None
    m = re.search(r"\*\s*(\d+)|(\d+)\s*[次支]|([一乙二兩貳三參四肆五伍六陸七柒八捌九玖])\s*[次支]", text)
    count = int(m[1] or m[2]) if m and (m[1] or m[2]) else CHINESE_NUMBERS.get(m[3], 1) if m else 1
    return kind, f"{kind}{COUNTS.get(count, str(count))}次"


def parse_merit_demerit_records(html):
    soup = _soup(html)
    table = _find_table(soup, r"獎懲內容", "table.grid_view") or _find_table(soup, r"獎懲內容")
    if table is None:
        if "rp_list" in html or "獎懲" in html:
            return [[], []]
        raise ValueError("Missing merit/demerit table.")
    records = [[], []]
    for tr in _rows(table)[1:]:
        cells = [_text(c) for c in _cells(tr)]
        if len(cells) < 5:
            continue
        sem, day, what, why = cells[1], to_ad(cells[2]), cells[3], cells[4]
        kind, action = _action(what)
        if not kind or not day:
            continue
        term = split_term(sem)
        records[0 if kind in MERITS else 1].append({
            "date_occurred": _ymd(day), "date_approved": _ymd(day), "reason": why, "action": action,
            "date_revoked": None, "year": f"{term[0]}{term[1]}" if term else re.sub(r"\D", "", sem),
        })
    return records


# ---------- 缺曠 ----------
DETAIL = re.compile(r"第\s*(\d+)\s*週\s*(\d+/\d+/\d+)\s*\((.)\)\s*第\s*(\d+)\s*節\s*([^\s\[]+)")


def parse_absence_records(html, today=None):
    """缺曠清單（本學期）：每科的缺曠狀態欄 title 列出每一節（以 <br> 分隔）。"""
    soup = _soup(html)
    table = _find_table(soup, r"缺曠狀態", "table.grid_view") or _find_table(soup, r"缺曠狀態")
    if table is None:
        raise ValueError("Missing attendance table.")
    term = page_term(html) or current_term(today)
    records, seen = [], set()
    for tr in _rows(table)[1:]:
        cells = _cells(tr)
        if len(cells) < 8:
            continue
        title = cells[7].get("title") or ""
        for line in re.split(r"<\s*/?\s*br\s*/?\s*>|\n", title, flags=re.I):
            m = DETAIL.search(re.sub(r"\s+", " ", line))
            if not m:
                continue
            day = to_ad(m[2])
            key = (day, m[4], m[5])
            if not day or key in seen:
                continue
            seen.add(key)
            records.append({
                "academic_term": "上" if term[1] == 1 else "下",
                "date": _ymd(day),
                "weekday": m[3],
                "period": str(int(m[4])),
                "cell": CELL_MAP.get(m[5], m[5]),
            })
    records.sort(key=lambda r: (r["date"], int(r["period"])))
    return records


# ---------- 本學期成績（期中） ----------
def parse_current_grades(html):
    soup = _soup(html)
    table = _find_table(soup, r"期中成績")
    rows = []
    if table is None:
        return rows
    for tr in _rows(table)[1:]:
        cells = _cells(tr)
        if len(cells) < 9:
            continue
        texts = [_text(c) for c in cells]
        rows.append({"course": _course_name(cells[2]), "type": texts[4], "credits": texts[5],
                     "teacher": texts[6], "mid": score_text(texts[7]), "total": score_text(texts[8])})
    return rows


def exam_label(year, term):
    return f"{year}學年度{'上' if term == 1 else '下'}學期 期中成績"


def parse_exam_menu(html, today=None):
    rows = parse_current_grades(html)
    if not any(r["mid"] for r in rows):
        return []
    year, term = page_term(html) or current_term(today)
    return [{"name": exam_label(year, term), "url": f"{year}:{term}:1"}]


def parse_exam_results(html, today=None):
    rows = [r for r in parse_current_grades(html) if r["mid"]]
    year, term = page_term(html) or current_term(today)
    nums = [n for n in (_number(r["mid"]) for r in rows) if n is not None]
    return {
        "student_info": {"student_id": "", "name": "", "class": ""},
        "exam_info": exam_label(year, term),
        "subjects": [{"subject": r["course"], "personal_score": r["mid"], "class_average": ""} for r in rows],
        "summary": {
            "totalScore": _fmt(sum(nums)) if nums else "",
            "averageScore": f"{sum(nums) / len(nums):.2f}" if nums else "",
            "total_scores": "", "average_scores": "", "class_rank": "", "department_rank": "",
        },
    }


# ---------- 歷年成績 ----------
def parse_history(html):
    """歷年成績：學期選單 + 每科一列（tr.tr_data[data-yysem]）+ 學期摘要表（依選單順序）。"""
    soup = _soup(html)
    sems = [{"id": o.get("value", ""), "label": _text(o)} for o in soup.select("select[name=sem] option")]
    courses = []
    for tr in soup.select("tr.tr_data[data-yysem]"):
        cells = _cells(tr)
        if len(cells) < 7:
            continue
        texts = [_text(c) for c in cells]
        courses.append({"sem": tr["data-yysem"], "course": _course_name(cells[2]), "type": texts[4],
                        "credits": texts[5], "score": score_text(texts[6])})
    summary_table = _find_table(soup, r"學期平均")
    sums = []
    if summary_table is not None:
        for tr in _rows(summary_table)[1:]:
            texts = [_text(c) for c in _cells(tr)]
            if len(texts) >= 6:
                sums.append({"taken": texts[0], "failed": texts[1], "earned": texts[2], "avg": texts[3],
                             "conduct": texts[4], "rank": texts[5]})
    if not sems and not courses:
        raise ValueError("Missing grade history.")
    terms = {}
    for i, s in enumerate(sems):
        t = split_term(s["id"]) or split_term(s["label"])
        if not t:
            continue
        mine = [c for c in courses if c["sem"] == s["id"]]
        summary = sums[i] if i < len(sums) else None
        if mine or (summary and summary["taken"] not in ("", "0")):
            terms[t] = {"courses": mine, "summary": summary}
    for c in courses:  # 選單沒有、但資料列有的學期
        t = split_term(c["sem"])
        if t and t not in terms:
            terms[t] = {"courses": [x for x in courses if x["sem"] == c["sem"]], "summary": None}
    return terms


def school_years(terms):
    return sorted({y for y, _ in terms})


def parse_semester_grades(terms, year):
    first, second = terms.get((year, 1)), terms.get((year, 2))
    if not first and not second:
        return None
    empty = {"type": "", "credits": "", "score": ""}
    subjects = {}
    for key, part in (("first_semester", first), ("second_semester", second)):
        for c in (part or {}).get("courses", []):
            item = subjects.setdefault(c["course"], {"subject": c["course"], "first_semester": dict(empty),
                                                     "second_semester": dict(empty), "annual_score": ""})
            item[key] = {"type": c["type"], "credits": c["credits"], "score": c["score"]}
    for item in subjects.values():
        nums = [n for n in (_number(item["first_semester"]["score"]), _number(item["second_semester"]["score"]))
                if n is not None]
        item["annual_score"] = _fmt(sum(nums) / len(nums)) if nums else ""

    def total(field):
        a = ((first or {}).get("summary") or {}).get(field, "")
        b = ((second or {}).get("summary") or {}).get(field, "")
        return a, b

    def row(field, annual=False):
        a, b = total(field)
        nums = [n for n in (_number(a), _number(b)) if n is not None]
        return {"first_semester": a, "second_semester": b,
                "annual": _fmt(sum(nums) / len(nums)) if annual and nums else ""}

    return {
        "student_info": "",
        "subject_scores": list(subjects.values()),
        "total_scores": {"學期成績": row("avg", True), "操行成績": row("conduct", True),
                         "實得學分": row("earned"), "學期名次": row("rank")},
        "daily_performance": {"first_semester": {}, "second_semester": {}},
    }
