"""Synthetic fixtures only: no student data, credentials or live cookies."""

import unittest

from routers.v15api import HanlongClient
from utils import v15

GRADES_FORM = '''<form role="form" method="post"><input name="__RequestVerificationToken" type="hidden" value="tok123">
<select id="qType" name="qType"><option selected="selected" value="1">學期</option><option value="0">期中</option></select>
<select id="qYear" name="qYear"><option value="115">115</option><option value="114">114</option></select></form>'''

MERITS = '''<table class="table"><tr><th>項次</th><th>學年學期</th><th>發生日期</th><th>獎懲記錄</th><th>事由</th></tr>
<tr><td>1</td><td>115 (1)</td><td>2026/10/14</td><td>嘉獎1次</td><td>整潔競賽優勝</td></tr>
<tr><td>2</td><td>114 (2)</td><td>2026/3/9</td><td>警告2次</td><td>遲到</td></tr></table>'''

ABSENCE = '''<table class="table"><tr><th>項次</th><th>日期</th><th>星期</th><th>科目名稱</th><th>節次</th><th>假別</th></tr>
<tr><td>1</td><td>2024/12/25</td><td>星期三</td><td>社團</td><td>[07] [08]</td><td>公假</td></tr>
<tr><td>2</td><td>2024/12/26</td><td>星期四</td><td>國文</td><td>[01]</td><td>曠課</td></tr></table>'''

TIMETABLE = '''<table class="table" id="A@item_4.week@item_4.sections"><thead>
<tr><th>開課班級</th><td>三１</td></tr><tr><th>科目名稱</th><td>管理學 (553105)</td></tr></thead></table>
<table class="table" id="A@item_4.week@item_4.sections"><thead>
<tr><th>科目名稱</th><td>勞作教育(五) 3I1 (MC1185)</td></tr></thead></table>
<table class='table'><thead><tr'><th>星期<br>節次</th><th>星期一</th><th>星期二</th><th>星期<br>節次</th><th>星期六</th></tr></thead>
<tr><td><font size='2'>01</font><br>08:10<br>|<br>09:00</td><td>553105管理學<br>A408<br>陳老師<br><!--A101--></td>
<td></td><td><font size='2'>01</font><br>08:10<br>|<br>09:00</td><td></td></tr>
<tr><td><font size='2'>13</font><br>12:10<br>|<br>12:50</td><td></td><td>MC1185勞作教育(五) 3I1<br>P000</td>
<td><font size='2'>13</font><br>12:10<br>|<br>12:50</td><td></td></tr></table>'''


def scores(rows, totals=""):
    return f'''<table class="table"><tr><th>學年</th><th>學期</th><th>開課班級</th><th>科目代碼</th><th>科目名稱</th>
    <th>選修別</th><th>學分數</th><th>成績</th></tr>{rows}</table>
    <table class="table"><tr><th>學年</th><th>學期</th><th>學期<br>成績</th><th>操行<br>成績</th><th>總修<br>學分</th>
    <th>累計<br>學分</th></tr>{totals}</table>'''


FIRST = scores('<tr><td>114</td><td>1</td><td>二１</td><td>A1</td><td>國文(三)</td><td>必修</td><td>2.0</td><td>*57</td></tr>',
               '<tr><td>114</td><td>1</td><td>73.12</td><td>92.5</td><td>27.5</td><td>25.5</td></tr>')
SECOND = scores('<tr><td>114</td><td>2</td><td>二１</td><td>A2</td><td>國文(四)</td><td>必修</td><td>2.0</td><td>62</td></tr>')
EMPTY = scores('<tr><td colspan="8">查無資料</td></tr>')


class ParserTests(unittest.TestCase):
    def test_token_and_years(self):
        self.assertEqual(v15.form_token(GRADES_FORM), "tok123")
        self.assertEqual(v15.parse_years(GRADES_FORM), [114, 115])
        with self.assertRaises(ValueError):
            v15.form_token("<p>no form</p>")

    def test_merits(self):
        merits, demerits = v15.parse_merit_demerit_records(MERITS)
        self.assertEqual(merits, [{"date_occurred": "2026/10/14", "date_approved": "2026/10/14", "reason": "整潔競賽優勝",
                                   "action": "嘉獎乙次", "date_revoked": None, "year": "1151"}])
        self.assertEqual((demerits[0]["action"], demerits[0]["date_occurred"], demerits[0]["year"]),
                         ("警告貳次", "2026/03/09", "1142"))

    def test_attendance(self):
        records = v15.parse_absence_records([(113, 1, ABSENCE)])
        self.assertEqual([(r["period"], r["cell"]) for r in records], [("7", "公"), ("8", "公"), ("1", "曠")])
        self.assertEqual((records[0]["date"], records[0]["weekday"], records[0]["academic_term"]), ("2024/12/25", "三", "上"))

    def test_curriculum_with_malformed_header(self):
        result = v15.parse_curriculum(TIMETABLE)
        self.assertEqual(result["管理學"]["schedule"], [{"weekday": "一", "period": "一", "start": "08:10", "end": "09:00",
                                                       "teacher": "陳老師", "room": "A408"}])
        self.assertEqual(result["勞作教育(五) 3I1"]["schedule"], [{"weekday": "二", "period": "午", "start": "12:10",
                                                                 "end": "12:50", "room": "P000"}])

    def test_scores_menu_and_grades(self):
        self.assertEqual(v15.parse_exam_menu([(115, 1, EMPTY), (114, 2, SECOND)]),
                         [{"name": "114學年度下學期 期中成績", "url": "114:2"}])
        self.assertEqual(v15.parse_exam_results(FIRST, "114", "1")["subjects"],
                         [{"subject": "國文(三)", "personal_score": "57", "class_average": ""}])
        result = v15.parse_semester_grades(FIRST, SECOND)
        self.assertEqual(result["subject_scores"][0]["first_semester"], {"type": "必修", "credits": "2", "score": "57"})
        self.assertEqual(result["total_scores"]["學期成績"], {"first_semester": "73.12", "second_semester": "", "annual": ""})
        self.assertEqual(result["total_scores"]["實得累計"]["first_semester"], "25.5")
        self.assertIsNone(v15.parse_semester_grades(EMPTY, EMPTY))

    def test_cookie_header_kept_verbatim(self):
        client = HanlongClient(None, {}, "ASP.NET_SessionId=abc;ufszmc=fAccount=S1&PID=%E7%8E%8B&fEdu06=5")
        self.assertEqual(client.cookies, {"ASP.NET_SessionId": "abc", "ufszmc": "fAccount=S1&PID=%E7%8E%8B&fEdu06=5"})


if __name__ == "__main__":
    unittest.main()
