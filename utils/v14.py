"""康寧大學學生資訊服務系統（ASP.NET）：將查詢頁轉換成 demo 的資料格式。"""

import re
from datetime import date

from bs4 import BeautifulSoup

CELL_MAP = {"曠課": "曠", "遲到": "遲", "事假": "事", "病假": "病", "生理假": "生理", "心理假": "心理",
            "公假": "公", "喪假": "喪", "產假": "產", "婚假": "婚", "疫苗假": "疫"}
PERIOD_MAP = {"朝會": "早", "一": "1", "二": "2", "三": "3", "四": "4", "五": "5", "六": "6", "七": "7",
              "八": "8", "九": "9", "十": "10", "十一": "11", "十二": "12", "十三": "13", "十四": "14", "十五": "15"}
CHINESE_PERIODS = {1: "一", 2: "二", 3: "三", 4: "四", 5: "五", 6: "六", 7: "七", 8: "八", 9: "九",
                   10: "十", 11: "十一", 12: "十二", 13: "十三", 14: "十四", 15: "十五"}
MERITS = ("嘉獎", "小功", "大功")
DEMERITS = ("警告", "小過", "大過")
COUNTS = {1: "乙", 2: "貳", 3: "參", 4: "肆", 5: "伍", 6: "陸", 7: "柒", 8: "捌", 9: "玖"}
CONDUCT = "操行"


def _text(node):
    return node.get_text(" ", strip=True).replace("\xa0", " ").strip()


def _rows(soup, table_id):
    table = soup.find("table", id=table_id)
    if table is None:
        return None
    return [[_text(c) for c in row.find_all("td")] for row in table.find_all("tr")]


def is_logged_in(menu_html):
    """未登入時各頁仍會回傳空白表單，以主選單的學號欄位是否有值判斷。"""
    field = BeautifulSoup(menu_html, "html.parser").find("input", id="stdno")
    return bool(field and field.get("value", "").strip())


def postback_fields(html):
    """把起始學期設為最早的選項，以查詢全部學期（下拉選單變更會觸發 __doPostBack）。"""
    soup = BeautifulSoup(html, "html.parser")
    terms = [o["value"] for o in soup.select("select[name=drpSSmtr] option")]
    if not terms:
        raise ValueError("Missing term options.")
    fields = {i["name"]: i.get("value", "") for i in soup.find_all("input", type="hidden") if i.get("name")}
    fields.update({"__EVENTTARGET": "drpSSmtr", "__EVENTARGUMENT": "", "drpSSmtr": terms[0], "drpESmtr": terms[-1]})
    return fields


def _term_of(day):
    year = day.year - 1911 - (0 if day.month >= 8 else 1)
    return year, 1 if day.month >= 8 or day.month == 1 else 2


def parse_merit_demerit_records(html):
    rows = _rows(BeautifulSoup(html, "html.parser"), "grdRewardList")
    if rows is None:
        # 查無資料時不會產生表格
        return [[], []]
    headers, records = rows[0], [[], []]
    for cells in rows[1:]:
        values = dict(zip(headers, cells))
        kind = values.get("獎懲名稱", "")
        match = re.fullmatch(r"(\d{4})/(\d{1,2})/(\d{1,2})", values.get("獎懲日期", ""))
        if kind not in MERITS + DEMERITS or not match:
            continue
        day = date(int(match[1]), int(match[2]), int(match[3]))
        count = int(values.get("數量") or 0) if (values.get("數量") or "0").isdigit() else 0
        year, term = _term_of(day)
        revoked = values.get("銷過", "")
        records[0 if kind in MERITS else 1].append({
            "date_occurred": day.strftime("%Y/%m/%d"), "date_approved": day.strftime("%Y/%m/%d"),
            "reason": values.get("獎懲事由", ""),
            "action": f"{kind}{COUNTS.get(count, str(count))}次" if count else kind,
            "date_revoked": revoked or None, "year": f"{year}{term}",
        })
    return records


def parse_absence_records(html):
    rows = _rows(BeautifulSoup(html, "html.parser"), "grdAbsentList")
    if rows is None:
        if "drpSSmtr" in html:
            return []
        raise ValueError("Missing attendance table.")
    periods, records = rows[0], []
    for cells in rows[1:]:
        match = re.fullmatch(r"(\d{2,3})/(\d{1,2})/(\d{1,2})", cells[0] if cells else "")
        if not match:
            continue
        day = date(int(match[1]) + 1911, int(match[2]), int(match[3]))
        for period, value in zip(periods[1:], cells[1:]):
            if not value:
                continue
            records.append({
                "academic_term": "上" if _term_of(day)[1] == 1 else "下",
                "date": f"{day.year}/{day.month}/{day.day}",
                "weekday": "一二三四五六日"[day.weekday()],
                "period": PERIOD_MAP.get(period, period),
                "cell": CELL_MAP.get(value, value),
            })
    return records


def parse_curriculum(html):
    soup = BeautifulSoup(html, "html.parser")
    table = soup.find("table", id="tblStdSchd")
    if table is None:
        raise ValueError("Missing timetable.")
    rows = table.find_all("tr")
    weekdays = [_text(c) for c in rows[0].find_all("td")]
    curriculum = {}
    for row in rows[1:]:
        cells = row.find_all("td")
        label = _text(cells[0])
        period = "早" if label == "M" else CHINESE_PERIODS.get(int(label), label) if label.isdigit() else label
        for weekday, cell in zip(weekdays[1:], cells[1:]):
            # 格子內容：[＊]<br>科目<br>教師<br>教室，＊為標記，不屬於科目名稱
            parts = [p.replace("\xa0", "").strip() for p in cell.get_text("|").split("|")]
            parts = [p for p in parts[1:] if p] if len(parts) > 1 else []
            if not parts:
                continue
            entry = {"weekday": weekday, "period": period}
            if len(parts) > 1:
                entry["teacher"] = parts[1]
            if len(parts) > 2:
                entry["room"] = parts[2]
            subject = curriculum.setdefault(parts[0], {"count": 0, "schedule": []})
            subject["count"] += 1
            subject["schedule"].append(entry)
    return curriculum


def parse_history(html):
    """歷年成績（含 tblScoreList 與 tblScoreList1），回傳 [{year, term, type, subject, credits, score}]。"""
    soup = BeautifulSoup(html, "html.parser")
    tables = [t for t in soup.find_all("table") if (t.get("id") or "").startswith("tblScoreList")]
    if not tables:
        raise ValueError("Missing score table.")
    scores = []
    for table in tables:
        rows = [[_text(c) for c in r.find_all("td")] for r in table.find_all("tr")]
        headers = rows[0] if rows else []
        for cells in rows[1:]:
            values = dict(zip(headers, cells))
            if not values.get("學年", "").isdigit() or values.get("學期") not in ("1", "2"):
                continue
            scores.append({"year": values["學年"], "term": values["學期"], "type": values.get("選別", ""),
                           "subject": values.get("課名", ""), "credits": values.get("學分數", ""),
                           "score": values.get("學期成績", "")})
    return scores


def parse_semester_grades(scores, grade, student_info=""):
    years = sorted({int(s["year"]) for s in scores})
    if not years:
        return None
    year = str(years[0] + grade - 1)
    subjects, totals = {}, {}
    for s in scores:
        if s["year"] != year:
            continue
        key = "first_semester" if s["term"] == "1" else "second_semester"
        if s["subject"] == CONDUCT:
            totals.setdefault("操行成績", {"first_semester": "", "second_semester": "", "annual": ""})[key] = s["score"]
            continue
        item = subjects.setdefault(s["subject"], {
            "subject": s["subject"], "first_semester": {"type": "", "credits": "", "score": ""},
            "second_semester": {"type": "", "credits": "", "score": ""}, "annual_score": ""})
        item[key] = {"type": s["type"], "credits": s["credits"], "score": s["score"]}
    if not subjects:
        return None
    return {"student_info": student_info, "subject_scores": list(subjects.values()), "total_scores": totals,
            "daily_performance": {"first_semester": {}, "second_semester": {}}}


def parse_midterm_term(menu_html):
    match = re.search(r"期中評量成績--(\d{4})學期", menu_html)
    return match[1] if match else None


def _term_label(term):
    return f"{term[:-1]}學年度{'上' if term[-1] == '1' else '下'}學期"


def parse_midterm(html):
    rows = _rows(BeautifulSoup(html, "html.parser"), "tblScoreList")
    if rows is None:
        raise ValueError("Missing midterm table.")
    headers = rows[0]
    return [{"subject": v.get("課名", ""), "personal_score": v.get("期中成績", ""), "class_average": ""}
            for v in (dict(zip(headers, cells)) for cells in rows[1:]) if v.get("期中成績")]


def parse_exam_menu(term, subjects):
    return [{"name": f"{_term_label(term)} 期中成績", "url": term}] if term and subjects else []


def parse_exam_results(term, subjects):
    return {
        "student_info": {"student_id": "", "name": "", "class": ""},
        "exam_info": f"{_term_label(term)} 期中成績",
        "subjects": subjects,
        "summary": {"totalScore": "", "averageScore": "", "total_scores": "", "average_scores": "",
                    "class_rank": "", "department_rank": ""},
    }
