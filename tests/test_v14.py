"""Synthetic fixtures only: no student data, credentials or live cookies."""

import unittest

from utils import v14

MENU = '''<a href="javascript:QueryPool('43','./stdSelBtn.asp','3');">查期中評量成績--1151學期**</a>
<input type="hidden" name="stdno" id="stdno" value="S0000001">'''

QUERY = '''<form action="./reward_query.aspx"><input type="hidden" name="__VIEWSTATE" value="abc">
<input type="hidden" name="__EVENTVALIDATION" value="def">
<select name="drpSSmtr"><option value="1141">1141</option><option selected value="1151">1151</option></select>
<select name="drpESmtr"><option value="1141">1141</option><option selected value="1151">1151</option></select></form>'''

REWARDS = '''<table id="grdRewardList"><tr><td>學號</td><td>姓名</td><td>獎懲日期</td><td>獎懲名稱</td><td>數量</td>
<td>獎懲事由</td><td>銷過</td></tr>
<tr><td>S0000001</td><td>王小明</td><td>2026/06/17</td><td>嘉獎</td><td>2</td><td>擔任小老師</td><td>&nbsp;</td></tr>
<tr><td>S0000001</td><td>王小明</td><td>2025/12/22</td><td>小過</td><td>1</td><td>違規</td><td>已銷過</td></tr></table>'''

ABSENT = QUERY + '''<table id="grdAbsentList"><tr><td>日期</td><td>朝會</td><td>一</td><td>二</td><td>十五</td></tr>
<tr><td>115/10/02</td><td>朝會未到</td><td>病假</td><td>&nbsp;</td><td>曠課</td></tr></table>
<table id="grdAbsentCount"><tr><td>項目</td><td>病假</td></tr><tr><td>合計</td><td>1</td></tr></table>'''

SCHEDULE = '''<table id="tblStdSchd"><tr><td>&nbsp;</td><td>一</td><td>二</td></tr>
<tr><td>M</td><td>&nbsp;<br>自主學習<br>陳老師<br>C5080</td><td>&nbsp;</td></tr>
<tr><td>1</td><td>&nbsp;<br>國文<br>林老師<br>C5080</td><td>＊&nbsp;<br>視光新知<br>陳老師<br>C5030</td></tr>
</table>'''

HISTORY = '''<table id="tblScoreList"><tr><td>學年</td><td>學期</td><td>選別</td><td>課號</td><td>課名</td><td>學分數</td>
<td>學期成績</td></tr>
<tr><td>114</td><td>1</td><td>共同必修</td><td>CR101</td><td>操行</td><td>0</td><td>97</td></tr>
<tr><td>114</td><td>1</td><td>一般科目</td><td>A1</td><td>國文</td><td>2</td><td>90</td></tr>
<tr><td>115</td><td>1</td><td>一般科目</td><td>A2</td><td>二年國文</td><td>2</td><td>88</td></tr></table>
<table id="tblScoreList1"><tr><td>學年</td><td>學期</td><td>選別</td><td>課號</td><td>課名</td><td>學分數</td>
<td>學期成績</td></tr><tr><td>114</td><td>2</td><td>專業選修</td><td>B1</td><td>中英文輸入</td><td>2</td><td>87</td></tr></table>'''

MIDTERM = '''<table id="tblScoreList"><tr><td>選別</td><td>課號</td><td>開課班別</td><td>課名</td><td>學分數</td><td>期中成績</td></tr>
<tr><td>一般科目</td><td>A2</td><td>B</td><td>二年國文</td><td>2</td><td>100</td></tr>
<tr><td>一般科目</td><td>A3</td><td>B</td><td>自主學習</td><td>0</td><td></td></tr></table>'''


class ParserTests(unittest.TestCase):
    def test_login_and_postback_fields(self):
        self.assertTrue(v14.is_logged_in(MENU))
        self.assertFalse(v14.is_logged_in('<input type="hidden" name="stdno" id="stdno" value="">'))
        fields = v14.postback_fields(QUERY)
        self.assertEqual({k: fields[k] for k in ("__EVENTTARGET", "drpSSmtr", "drpESmtr", "__VIEWSTATE")},
                         {"__EVENTTARGET": "drpSSmtr", "drpSSmtr": "1141", "drpESmtr": "1151", "__VIEWSTATE": "abc"})

    def test_merits(self):
        merits, demerits = v14.parse_merit_demerit_records(REWARDS)
        self.assertEqual(merits, [{"date_occurred": "2026/06/17", "date_approved": "2026/06/17", "reason": "擔任小老師",
                                   "action": "嘉獎貳次", "date_revoked": None, "year": "1142"}])
        self.assertEqual((demerits[0]["action"], demerits[0]["date_revoked"], demerits[0]["year"]),
                         ("小過乙次", "已銷過", "1141"))
        self.assertEqual(v14.parse_merit_demerit_records(QUERY), [[], []])

    def test_attendance(self):
        records = v14.parse_absence_records(ABSENT)
        self.assertEqual([(r["period"], r["cell"]) for r in records], [("早", "朝會未到"), ("1", "病"), ("15", "曠")])
        self.assertEqual((records[0]["date"], records[0]["weekday"], records[0]["academic_term"]), ("2026/10/2", "五", "上"))
        self.assertEqual(v14.parse_absence_records(QUERY), [])

    def test_curriculum_strips_marker(self):
        result = v14.parse_curriculum(SCHEDULE)
        self.assertEqual(result["自主學習"]["schedule"], [{"weekday": "一", "period": "早", "teacher": "陳老師", "room": "C5080"}])
        self.assertEqual(result["視光新知"]["schedule"], [{"weekday": "二", "period": "一", "teacher": "陳老師", "room": "C5030"}])
        self.assertEqual(sorted(result), ["國文", "自主學習", "視光新知"])

    def test_scores(self):
        scores = v14.parse_history(HISTORY)
        first = v14.parse_semester_grades(scores, 1)
        self.assertEqual([s["subject"] for s in first["subject_scores"]], ["國文", "中英文輸入"])
        self.assertEqual(first["total_scores"]["操行成績"]["first_semester"], "97")
        self.assertEqual(first["subject_scores"][1]["second_semester"], {"type": "專業選修", "credits": "2", "score": "87"})
        self.assertIsNone(v14.parse_semester_grades(scores, 3))
        term = v14.parse_midterm_term(MENU)
        subjects = v14.parse_midterm(MIDTERM)
        self.assertEqual(v14.parse_exam_menu(term, subjects), [{"name": "115學年度上學期 期中成績", "url": "1151"}])
        self.assertEqual(v14.parse_exam_results(term, subjects)["subjects"],
                         [{"subject": "二年國文", "personal_score": "100", "class_average": ""}])


if __name__ == "__main__":
    unittest.main()
