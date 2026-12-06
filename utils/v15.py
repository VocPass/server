"""樹人醫護管理專科學校（漢龍資訊 ASP.NET MVC 校務系統）：將查詢頁轉換成 demo 的資料格式。"""

import re
from datetime import date

from bs4 import BeautifulSoup

CELL_MAP = {"曠課": "曠", "病假": "病", "事假": "事", "公假": "公", "喪假": "喪", "遲到": "遲", "早退": "早退",
            "生理假": "生理", "產假": "產", "婚假": "婚", "防疫假": "防疫", "身心調適假": "身心"}
CHINESE_PERIODS = {1: "一", 2: "二", 3: "三", 4: "四", 5: "五", 6: "六", 7: "七", 8: "八", 9: "九",
                   10: "十", 11: "十一", 12: "十二"}
# 第 13 節為中午時段（12:10-12:50）
SPECIAL_PERIODS = {13: "午"}
MERITS = ("嘉獎", "小功", "大功")
DEMERITS = ("警告", "小過", "大過")
COUNTS = {1: "乙", 2: "貳", 3: "參", 4: "肆", 5: "伍", 6: "陸", 7: "柒", 8: "捌", 9: "玖"}
TOTALS = {"學期成績": "學期成績", "操行成績": "操行成績", "軍訓成績": "軍訓成績", "體育成績": "體育成績",
          "總修學分": "應得學分", "實得學分": "實得學分", "必修學分": "必修學分", "選修學分": "選修學分",
          "累計學分": "實得累計"}


def _text(node):
    return node.get_text(" ", strip=True).replace("\xa0", " ").strip()


def _tables(html):
    soup = BeautifulSoup(html, "html.parser")
    result = []
    for table in soup.find_all("table"):
        rows = [[re.sub(r"\s+", "", c.get_text()) if r is table.find("tr") else _text(c)
                 for c in r.find_all(["td", "th"])] for r in table.find_all("tr")]
        result.append(rows)
    return result


def _table_with(html, header):
    return next((rows for rows in _tables(html) if rows and header in rows[0]), None)


def form_token(html):
    field = BeautifulSoup(html, "html.parser").find("input", attrs={"name": "__RequestVerificationToken"})
    if field is None:
        raise ValueError("Missing request verification token.")
    return field["value"]


def parse_years(html):
    """成績查詢的學年選單只列出學生就讀過的學年。"""
    soup = BeautifulSoup(html, "html.parser")
    return sorted(int(o["value"]) for o in soup.select("select[name=qYear] option") if o.get("value", "").isdigit())


def _count_action(text):
    match = re.fullmatch(r"(嘉獎|小功|大功|警告|小過|大過)\s*(\d+)\s*[次支]", text)
    if not match:
        return None, None
    count = int(match[2])
    return match[1], f"{match[1]}{COUNTS.get(count, str(count))}次"


def parse_merit_demerit_records(html):
    rows = _table_with(html, "獎懲記錄")
    if rows is None:
        raise ValueError("Missing merit/demerit table.")
    records = [[], []]
    for cells in rows[1:]:
        values = dict(zip(rows[0], cells))
        kind, action = _count_action(values.get("獎懲記錄", ""))
        term = re.fullmatch(r"(\d+)\s*\((\d)\)", values.get("學年學期", ""))
        day = re.fullmatch(r"(\d{4})/(\d{1,2})/(\d{1,2})", values.get("發生日期", ""))
        if not kind or not term or not day:
            continue
        stamp = f"{day[1]}/{day[2].zfill(2)}/{day[3].zfill(2)}"
        records[0 if kind in MERITS else 1].append({
            "date_occurred": stamp, "date_approved": stamp, "reason": values.get("事由", ""),
            "action": action, "date_revoked": None, "year": f"{term[1]}{term[2]}",
        })
    return records


def parse_absence_records(term_pages):
    """term_pages: [(學年度, 學期, 查詢結果 HTML)]，每個缺曠節次一筆。"""
    records = []
    for _year, term, html in term_pages:
        rows = _table_with(html, "假別")
        if rows is None:
            raise ValueError("Missing attendance table.")
        for cells in rows[1:]:
            values = dict(zip(rows[0], cells))
            match = re.fullmatch(r"(\d{4})/(\d{1,2})/(\d{1,2})", values.get("日期", ""))
            if not match:
                continue
            day = date(int(match[1]), int(match[2]), int(match[3]))
            for period in re.findall(r"\[(\w+)\]", values.get("節次", "")):
                records.append({
                    "academic_term": "上" if int(term) == 1 else "下",
                    "date": f"{day.year}/{day.month}/{day.day}",
                    "weekday": "一二三四五六日"[day.weekday()],
                    "period": str(int(period)) if period.isdigit() else period,
                    "cell": CELL_MAP.get(values.get("假別", ""), values.get("假別", "")),
                })
    return records


def parse_curriculum(html):
    # 課表的表頭原始碼為 <tr'>，先修正才不會讓表頭消失
    soup = BeautifulSoup(re.sub(r"<tr'+", "<tr", html), "html.parser")
    codes = {}
    for cell in soup.find_all("td"):
        match = re.fullmatch(r"(.+?)\s*\((\w+)\)", _text(cell))
        header = cell.find_previous_sibling("th")
        if match and header and _text(header) == "科目名稱":
            codes[match[2]] = match[1]
    table = next((t for t in soup.find_all("table") if re.sub(r"\s+", "", _text(t.find("tr") or t)).startswith("星期")), None)
    if table is None:
        raise ValueError("Missing timetable.")
    rows = table.find_all("tr")
    headers = [_text(c).replace("星期", "") for c in rows[0].find_all(["td", "th"])]
    curriculum = {}
    for row in rows[1:]:
        cells = row.find_all(["td", "th"])
        label = cells[0].get_text("|", strip=True).split("|")
        if not label or not label[0].isdigit():
            continue
        number = int(label[0])
        times = [t for t in label[1:] if re.fullmatch(r"\d{1,2}:\d{2}", t)]
        for weekday, cell in zip(headers[1:], cells[1:]):
            if weekday not in "一二三四五六日" or not weekday:
                continue
            parts = [p for p in cell.get_text("|", strip=True).split("|") if p]
            if not parts:
                continue
            code = next((c for c in codes if parts[0].startswith(c)), None)
            subject = codes[code] if code else parts[0]
            entry = {"weekday": weekday, "period": SPECIAL_PERIODS.get(number) or CHINESE_PERIODS.get(number, str(number))}
            if len(times) == 2:
                entry["start"], entry["end"] = times[0].zfill(5), times[1].zfill(5)
            if len(parts) > 2:
                entry["teacher"] = parts[2]
            if len(parts) > 1:
                entry["room"] = parts[1]
            item = curriculum.setdefault(subject, {"count": 0, "schedule": []})
            item["count"] += 1
            item["schedule"].append(entry)
    return curriculum


def parse_scores(html):
    """成績查詢結果：回傳 (科目列表, 學期總分)。成績前的 * 表示不及格。"""
    rows = _table_with(html, "科目名稱")
    if rows is None:
        raise ValueError("Missing score table.")
    subjects = []
    for cells in rows[1:]:
        values = dict(zip(rows[0], cells))
        if not values.get("學年", "").isdigit():
            continue
        subjects.append({"subject": values.get("科目名稱", ""), "type": values.get("選修別", ""),
                         "credits": re.sub(r"\.0$", "", values.get("學分數", "")),
                         "score": values.get("成績", "").lstrip("*")})
    totals = {}
    total_rows = _table_with(html, "操行成績")
    for cells in (total_rows or [])[1:]:
        if cells and cells[0].isdigit():
            totals = {TOTALS.get(k, k): v for k, v in zip(total_rows[0][2:], cells[2:])}
    return subjects, totals


def _term_label(year, term):
    return f"{year}學年度{'上' if str(term) == '1' else '下'}學期"


def parse_exam_menu(term_pages):
    return [{"name": f"{_term_label(y, t)} 期中成績", "url": f"{y}:{t}"}
            for y, t, html in term_pages if any(s["score"] for s in parse_scores(html)[0])]


def parse_exam_results(html, year, term):
    subjects, _ = parse_scores(html)
    return {
        "student_info": {"student_id": "", "name": "", "class": ""},
        "exam_info": f"{_term_label(year, term)} 期中成績",
        "subjects": [{"subject": s["subject"], "personal_score": s["score"], "class_average": ""}
                     for s in subjects if s["score"]],
        "summary": {"totalScore": "", "averageScore": "", "total_scores": "", "average_scores": "",
                    "class_rank": "", "department_rank": ""},
    }


def parse_semester_grades(first_html, second_html, student_info=""):
    subjects, totals = {}, {}
    for key, html in (("first_semester", first_html), ("second_semester", second_html)):
        items, summary = parse_scores(html)
        for s in items:
            item = subjects.setdefault(s["subject"], {
                "subject": s["subject"], "first_semester": {"type": "", "credits": "", "score": ""},
                "second_semester": {"type": "", "credits": "", "score": ""}, "annual_score": ""})
            item[key] = {"type": s["type"], "credits": s["credits"], "score": s["score"]}
        for label, value in summary.items():
            totals.setdefault(label, {"first_semester": "", "second_semester": "", "annual": ""})[key] = value
    if not subjects:
        return None
    return {"student_info": student_info, "subject_scores": list(subjects.values()), "total_scores": totals,
            "daily_performance": {"first_semester": {}, "second_semester": {}}}
