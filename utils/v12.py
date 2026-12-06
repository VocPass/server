"""新興高中（桃園）自建 ASP 學生系統：將查詢頁轉換成 demo 的資料格式。"""

import re
import unicodedata
from datetime import date

from bs4 import BeautifulSoup

CELL_MAP = {"曠課": "曠", "病假": "病", "事假": "事", "喪假": "喪", "公假": "公", "遲到": "遲"}
PERIOD_MAP = {"早修": "早", "午": "午", "一": "1", "二": "2", "三": "3", "四": "4", "五": "5", "六": "6",
              "七": "7", "八": "8", "九": "9", "十": "10", "十一": "11", "十二": "12"}
CHINESE_PERIODS = {1: "一", 2: "二", 3: "三", 4: "四", 5: "五", 6: "六", 7: "七", 8: "八", 9: "九",
                   10: "十", 11: "十一", 12: "十二"}
MERITS = ("嘉獎", "小功", "大功")
DEMERITS = ("警告", "小過", "大過")
COUNTS = {1: "乙", 2: "貳", 3: "參", 4: "肆", 5: "伍", 6: "陸", 7: "柒", 8: "捌", 9: "玖"}


def _rows(html):
    """頁面的 <tr>/<font> 常未閉合，逐列切開再解析，避免整張表被巢狀化。"""
    for chunk in re.split(r"<tr\b[^>]*>", html, flags=re.I)[1:]:
        chunk = re.split(r"</table>", chunk, flags=re.I)[0]
        cells = re.split(r"<td\b[^>]*>", chunk, flags=re.I)[1:]
        yield [BeautifulSoup(c, "html.parser").get_text("|", strip=True) for c in cells]


def _date(value):
    match = re.fullmatch(r"(\d{4})/(\d{1,2})/(\d{1,2})", value.strip())
    return date(int(match[1]), int(match[2]), int(match[3])) if match else None


def page_count(html):
    pages = [int(p) for p in re.findall(r"pageNo=(\d+)", html)]
    return max(pages) if pages else 1


def parse_merit_demerit_records(pages):
    records = [[], []]
    for html in pages:
        for cells in _rows(html):
            if len(cells) != 5 or not cells[0].isdigit():
                continue
            year, term, stamp, reason, action = cells
            match = re.fullmatch(r"(嘉獎|小功|大功|警告|小過|大過)(\d+)支", action)
            day = _date(stamp)
            if not match or not day:
                continue
            count = int(match[2])
            stamp = day.strftime("%Y/%m/%d")
            records[0 if match[1] in MERITS else 1].append({
                "date_occurred": stamp, "date_approved": stamp, "reason": reason,
                "action": f"{match[1]}{COUNTS.get(count, str(count))}次", "date_revoked": None,
                "year": f"{year}{term}",
            })
    return records


def parse_absence_records(pages):
    records = []
    for html in pages:
        periods = None
        for cells in _rows(html):
            if cells and cells[0] == "日期":
                periods = cells[1:]
                continue
            day = _date(cells[0]) if cells else None
            if not periods or not day:
                continue
            for period, value in zip(periods, cells[1:]):
                value = unicodedata.normalize("NFKC", value).strip(" .＊*")
                if not value:
                    continue
                records.append({
                    "academic_term": "上" if day.month >= 8 or day.month == 1 else "下",
                    "date": f"{day.year}/{day.month}/{day.day}",
                    "weekday": "一二三四五六日"[day.weekday()],
                    "period": PERIOD_MAP.get(period, period),
                    "cell": CELL_MAP.get(value, value),
                })
    return records


def parse_curriculum(html):
    curriculum, weekdays = {}, None
    for cells in _rows(html):
        if cells and cells[0] == "節次":
            weekdays = [c.replace("星期", "") for c in cells[1:]]
            continue
        if not weekdays or not cells or not cells[0].isdigit():
            continue
        period = CHINESE_PERIODS.get(int(cells[0]), cells[0])
        for weekday, cell in zip(weekdays, cells[1:]):
            parts = [p for p in cell.split("|") if p]
            if not parts:
                continue
            entry = {"weekday": weekday, "period": period}
            if len(parts) > 1:
                entry["teacher"] = parts[1]
            subject = curriculum.setdefault(parts[0], {"count": 0, "schedule": []})
            subject["count"] += 1
            subject["schedule"].append(entry)
    if weekdays is None:
        raise ValueError("Missing timetable.")
    return curriculum
