"""天方科技 JSP 版校務系統（大專／五專常見的 skyweb）：將查詢頁轉換成 demo 的資料格式。"""

import re
from datetime import date

from bs4 import BeautifulSoup

CELL_MAP = {
    "曠課": "曠", "缺曠": "曠", "病假": "病", "事假": "事", "遲到": "遲", "早退": "早退",
    "公假": "公", "喪假": "喪", "生理假": "生理", "身心調適假": "身心", "婚假": "婚",
    "產假": "產", "產前假": "產前", "流產假": "流產", "陪產假": "陪產", "育嬰假": "育嬰",
    "防疫假": "防疫", "考試假": "考",
}
PERIOD_MAP = {"自": "早"}
CHINESE_DIGITS = "〇一二三四五六七八九"
CHINESE_PERIODS = {1: "一", 2: "二", 3: "三", 4: "四", 5: "五", 6: "六", 7: "七", 8: "八",
                   9: "九", 10: "十", 11: "十一", 12: "十二", 13: "十三", 14: "十四"}
GRADES = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7}
MERITS = ("嘉獎", "小功", "大功")
DEMERITS = ("警告", "小過", "大過")
COUNTS = {1: "乙", 2: "貳", 3: "參", 4: "肆", 5: "伍", 6: "陸", 7: "柒", 8: "捌", 9: "玖"}


def _text(node):
    return node.get_text(" ", strip=True).replace("\xa0", " ").strip()


def _roc_date(value):
    match = re.search(r"(\d{2,3})[/.-](\d{1,2})[/.-](\d{1,2})", value or "")
    if not match:
        return None
    return date(int(match[1]) + 1911, int(match[2]), int(match[3]))


def parse_entry_form(html):
    """fnc.jsp 回傳自動送出的表單：回傳 (action, 欄位)。"""
    form = BeautifulSoup(html, "html.parser").find("form")
    if form is None or not form.get("action"):
        raise PermissionError("Session expired.")
    return form["action"], {i["name"]: i.get("value", "") for i in form.find_all("input") if i.get("name")}


def parse_class_grade(html):
    """從結果頁的班級名稱（例如 日五專護理科四年級四班）取得年級。"""
    match = re.search(r"([一二三四五六七])年級", BeautifulSoup(html, "html.parser").get_text())
    return GRADES[match[1]] if match else None


def student_terms(current_year, current_term, grade, semester=None):
    """依目前學年度與年級推算學生就讀過的學期；semester 指定年級時只回傳該年級的上下學期。"""
    current_year, current_term = int(current_year), int(current_term)
    first_year = current_year - (grade or 1) + 1
    years = [first_year + semester - 1] if semester else range(first_year, current_year + 1)
    return [(year, term) for year in years for term in (1, 2)
            if (year, term) <= (current_year, current_term)]


def parse_merit_demerit_records(term_pages):
    """term_pages: [(學年度, 學期, ak010.jsp HTML)]，回傳 [獎勵列表, 懲罰列表]。"""
    records = [[], []]
    for year, term, html in term_pages:
        soup = BeautifulSoup(html, "html.parser")
        table = next((t for t in soup.find_all("table")
                      if "獎懲類別" in t.get_text() and not t.find("table")), None)
        if table is None:
            continue
        rows = table.find_all("tr")
        headers = [_text(c) for c in rows[0].find_all("td")]
        for row in rows[1:]:
            values = dict(zip(headers, (_text(c) for c in row.find_all("td"))))
            kind = values.get("獎懲類別", "")
            if kind not in MERITS + DEMERITS:
                continue
            try:
                count = int(float(values.get("獎懲支數", "") or 0))
            except ValueError:
                count = 0
            approved = _roc_date(values.get("獎懲核准日期"))
            stamp = approved.strftime("%Y/%m/%d") if approved else values.get("獎懲核准日期", "")
            revoked = values.get("銷過註記", "").strip()
            revoked_date = _roc_date(revoked)
            records[0 if kind in MERITS else 1].append({
                "date_occurred": stamp,
                "date_approved": stamp,
                "reason": values.get("事由內容", ""),
                "action": f"{kind}{COUNTS.get(count, str(count))}次" if count else kind,
                "date_revoked": revoked_date.strftime("%Y/%m/%d") if revoked_date else (revoked or None),
                "year": f"{year}{term}",
            })
    return records


def parse_absence_records(term_pages):
    """term_pages: [(學年度, 學期, ak002_01.jsp HTML)]，每個缺曠節次一筆。"""
    records = []
    for _year, term, html in term_pages:
        soup = BeautifulSoup(html, "html.parser")
        table = next((t for t in soup.find_all("table")
                      if "項次" in t.get_text() and "日期" in t.get_text() and not t.find("table")), None)
        if table is None:
            continue
        rows = table.find_all("tr")
        periods = [_text(c) for c in rows[0].find_all("td")]
        for row in rows[1:]:
            cells = [_text(c) for c in row.find_all("td")]
            day = _roc_date(cells[1] if len(cells) > 1 else "")
            if not day:
                continue
            for period, value in zip(periods[2:], cells[2:]):
                if not value:
                    continue
                records.append({
                    "academic_term": "上" if int(term) == 1 else "下",
                    "date": f"{day.year}/{day.month}/{day.day}",
                    "weekday": "一二三四五六日"[day.weekday()],
                    "period": PERIOD_MAP.get(period, period),
                    "cell": CELL_MAP.get(value, value),
                })
    return records


def _clock(value):
    return f"{value[:2]}:{value[2:]}" if re.fullmatch(r"\d{4}", value or "") else ""


def parse_curriculum(html):
    """ag222.jsp 的週課表格子，格子內容為 科目<br>教師<br>教室。"""
    soup = BeautifulSoup(html, "html.parser")
    table = next((t for t in soup.find_all("table")
                  if re.search(r"第\s*1\s*節", t.get_text()) and not t.find("table")), None)
    if table is None:
        raise ValueError("Missing timetable.")
    rows = table.find_all("tr")
    weekdays = [_text(c) for c in rows[0].find_all("td")]
    curriculum = {}
    for row in rows[1:]:
        cells = row.find_all("td")
        label = cells[0].get_text("|", strip=True).split("|")
        match = re.search(r"第\s*(\d+)\s*節", label[0])
        if not match:
            continue
        number = int(match[1])
        times = label[1].split("-") if len(label) > 1 else []
        for weekday, cell in zip(weekdays[1:], cells[1:]):
            parts = [p for p in cell.get_text("|", strip=True).split("|") if p]
            if not parts:
                continue
            entry = {"weekday": weekday, "period": CHINESE_PERIODS.get(number, str(number))}
            if len(times) == 2 and _clock(times[0]):
                entry["start"], entry["end"] = _clock(times[0]), _clock(times[1])
            if len(parts) > 1:
                entry["teacher"] = parts[1]
            if len(parts) > 2:
                entry["room"] = parts[2]
            subject = curriculum.setdefault(parts[0], {"count": 0, "schedule": []})
            subject["count"] += 1
            subject["schedule"].append(entry)
    return curriculum
