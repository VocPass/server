"""亞東科技大學個人入口網站（Portal）：將查詢頁轉換成 demo 的資料格式。"""

import re
from datetime import date

from bs4 import BeautifulSoup

CELL_MAP = {"曠課": "曠", "缺曠": "曠", "病假": "病", "事假": "事", "公假": "公", "喪假": "喪", "遲到": "遲",
            "早退": "早退", "產假": "產", "生理假": "生理", "婚假": "婚", "陪產假": "陪產", "防疫假": "防疫"}
CHINESE_PERIODS = {1: "一", 2: "二", 3: "三", 4: "四", 5: "五", 6: "六", 7: "七", 8: "八", 9: "九",
                   10: "十", 11: "十一", 12: "十二", 13: "十三", 14: "十四"}
# COSTIME_{星期}{節次}_{cos_sn}：星期 1～6 為一～六，7 為日
WEEKDAYS = {"1": "一", "2": "二", "3": "三", "4": "四", "5": "五", "6": "六", "7": "日"}
MERITS = ("嘉獎", "小功", "大功")
DEMERITS = ("警告", "小過", "大過")
COUNTS = {1: "乙", 2: "貳", 3: "參", 4: "肆", 5: "伍", 6: "陸", 7: "柒", 8: "捌", 9: "玖"}


def _text(node):
    return node.get_text(" ", strip=True).replace("\xa0", " ").strip()


def _date(value):
    match = re.search(r"(\d{4})[/-](\d{1,2})[/-](\d{1,2})", value or "")
    return date(int(match[1]), int(match[2]), int(match[3])) if match else None


def _term_of(day):
    """學年度與學期（1 上、2 下），8 月起為新學年度。"""
    year = day.year - 1911 - (0 if day.month >= 8 else 1)
    return year, 1 if day.month >= 8 or day.month == 1 else 2


def is_logged_in(html):
    # 未登入時只回傳「請先登入個人Portal！」的提示腳本
    return "登出" in html


def parse_curriculum(html):
    soup = BeautifulSoup(html, "html.parser")
    names = {}
    for link in soup.select("a[href*='mode=news'][href*='cos_sn=']"):
        sn = re.search(r"cos_sn=(\d+)", link["href"])[1]
        names[sn] = re.sub(r"^\d+\s*[：:]\s*>\s*", "", _text(link))
    times = {}
    for cell in soup.select("div[id^='CELL_0']"):
        match = re.search(r"第\s*(\d+)\s*節.*?(\d{1,2}:\d{2})\s*-\s*(\d{1,2}:\d{2})", _text(cell))
        if match:
            times[int(match[1])] = (match[2].zfill(5), match[3].zfill(5))
    if not times and not soup.select("div[id^='COSTIME_']"):
        raise ValueError("Missing timetable.")
    curriculum = {}
    for cell in soup.select("div[id^='COSTIME_']"):
        match = re.fullmatch(r"COSTIME_(\d)(\d{2})_(\d+)", cell["id"])
        if not match:
            continue
        parts = [p for p in cell.get_text("|", strip=True).split("|") if p]
        number = int(match[2])
        entry = {"weekday": WEEKDAYS.get(match[1], match[1]), "period": CHINESE_PERIODS.get(number, str(number))}
        if number in times:
            entry["start"], entry["end"] = times[number]
        if len(parts) > 2:
            entry["room"] = parts[2]
        subject = curriculum.setdefault(names.get(match[3], parts[0] if parts else match[3]),
                                        {"count": 0, "schedule": []})
        subject["count"] += 1
        subject["schedule"].append(entry)
    return curriculum


def _periods(value):
    value = value.strip()
    match = re.fullmatch(r"(\d+)\s*-\s*(\d+)", value)
    if match:
        return [str(p) for p in range(int(match[1]), int(match[2]) + 1)]
    return [p.lstrip("0") or "0" if p.isdigit() else p for p in re.split(r"[,，、\s]+", value) if p]


def parse_absence_records(html):
    soup = BeautifulSoup(html, "html.parser")
    box = soup.find(id="stdProfile1")
    if box is None:
        raise ValueError("Missing attendance list.")
    records = []
    for row in box.select("div[class^='StdProfile_Absent_Tr']"):
        cells = {re.sub(r"\D", "", " ".join(c.get("class", []))): _text(c)
                 for c in row.find_all("div", recursive=False)}
        day = _date(cells.get("1"))
        if not day:
            continue
        for period in _periods(cells.get("5", "")):
            records.append({
                "academic_term": "上" if _term_of(day)[1] == 1 else "下",
                "date": f"{day.year}/{day.month}/{day.day}",
                "weekday": "一二三四五六日"[day.weekday()],
                "period": period,
                "cell": CELL_MAP.get(cells.get("7", ""), cells.get("7", "")),
            })
    return records


def parse_merit_demerit_records(html):
    soup = BeautifulSoup(html, "html.parser")
    table = next((t for t in soup.select("table") if "獎懲類型" in t.get_text()), None)
    if table is None:
        raise ValueError("Missing merit/demerit table.")
    rows = table.find_all("tr")
    headers = [_text(c) for c in rows[0].find_all("td")]
    records = [[], []]
    for row in rows[1:]:
        values = dict(zip(headers, (_text(c) for c in row.find_all("td"))))
        kinds = re.findall(r"(嘉獎|小功|大功|警告|小過|大過)\s*[/／]?\s*(\d+)", values.get("獎懲類型/支數", ""))
        day = _date(values.get("輸入日期"))
        if not kinds or not day:
            continue
        stamp = day.strftime("%Y/%m/%d")
        year, term = _term_of(day)
        for kind, count in kinds:
            count = int(count)
            records[0 if kind in MERITS else 1].append({
                "date_occurred": stamp, "date_approved": stamp,
                "reason": values.get("獎懲條款") or values.get("備註", ""),
                "action": f"{kind}{COUNTS.get(count, str(count))}次", "date_revoked": None,
                "year": f"{year}{term}",
            })
    return records


def parse_scores(html):
    """歷年學業成績：回傳 [{term, type, subject, credits, midterm, score}]，term 如 1151。"""
    soup = BeautifulSoup(html, "html.parser")
    table = soup.select_one("table.ScoreHistory_Table")
    if table is None:
        raise ValueError("Missing score table.")
    rows = table.find_all("tr")
    headers = [re.sub(r"\s+", "", c.get_text()) for c in rows[0].find_all("td")]
    scores = []
    for row in rows[1:]:
        values = dict(zip(headers, (_text(c) for c in row.find_all("td"))))
        if not re.fullmatch(r"\d{4}", values.get("學期", "")):
            continue
        clean = lambda v: "" if v in ("--", "-") else v
        scores.append({"term": values["學期"], "type": values.get("選修別", ""), "subject": values.get("課程名稱", ""),
                       "credits": values.get("學分數", ""), "midterm": clean(values.get("期中成績", "")),
                       "score": clean(values.get("學期成績", ""))})
    return scores


def _term_label(term):
    return f"{term[:-1]}學年度{'上' if term[-1] == '1' else '下'}學期"


def parse_exam_menu(scores):
    terms = sorted({s["term"] for s in scores if s["midterm"]}, reverse=True)
    return [{"name": f"{_term_label(t)} 期中成績", "url": t} for t in terms]


def parse_exam_results(scores, term, student_info=""):
    return {
        "student_info": {"student_id": "", "name": student_info, "class": ""},
        "exam_info": f"{_term_label(term)} 期中成績",
        "subjects": [{"subject": s["subject"], "personal_score": s["midterm"], "class_average": ""}
                     for s in scores if s["term"] == term and s["midterm"]],
        "summary": {"totalScore": "", "averageScore": "", "total_scores": "", "average_scores": "",
                    "class_rank": "", "department_rank": ""},
    }


def parse_student_name(html):
    soup = BeautifulSoup(html, "html.parser")
    label = soup.find("div", string=re.compile(r"^\s*學生姓名\s*$"))
    sibling = label.find_next_sibling("div") if label else None
    return _text(sibling) if sibling else ""


def parse_semester_grades(scores, grade, student_info=""):
    years = sorted({int(s["term"][:-1]) for s in scores})
    if not years:
        return None
    year = str(years[0] + grade - 1)
    subjects = {}
    for s in scores:
        if s["term"][:-1] != year or s["term"][-1] not in "12":
            continue
        key = "first_semester" if s["term"][-1] == "1" else "second_semester"
        item = subjects.setdefault(s["subject"], {
            "subject": s["subject"], "first_semester": {"type": "", "credits": "", "score": ""},
            "second_semester": {"type": "", "credits": "", "score": ""}, "annual_score": ""})
        item[key] = {"type": s["type"], "credits": s["credits"], "score": s["score"]}
    if not subjects:
        return None
    return {"student_info": student_info, "subject_scores": list(subjects.values()), "total_scores": {},
            "daily_performance": {"first_semester": {}, "second_semester": {}}}
