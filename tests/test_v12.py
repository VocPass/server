"""Synthetic fixtures only: no student data, credentials or live cookies."""

import unittest

from utils import v12

MERITS = '''<table border=1><tr><td>學年</td><td>學期</td><td>日期</td><td>事由</td><td>功過</td></tr>
<TR ><TD>114</TD><TD>2</TD><TD>2026/4/2</TD><TD>擔任幹部</TD><TD>嘉獎2支</TD></TR>
<TR ><TD>114</TD><TD>1</TD><TD>2025/12/9</TD><TD>遲交作業</TD><TD>警告1支</TD></TR>
</Table>[ <a href=StuAwd.asp?pageNo=1>1</a> | <a href=StuAwd.asp?pageNo=2>2</a> | ]
<TABLE><TR><TD>大功</TD><TD>小功</TD><TD>嘉獎</TD><TD>大過</TD><TD>小過</TD><TD>警告</TD></TR>
<TR><TD>0</TD><TD>0</TD><TD>2</TD><TD>0</TD><TD>0</TD><TD>1</TD></TR></TABLE>'''

ATTENDANCE = '''<table><tr><td>日期</td><td>早修</td><td>一</td><td>二</td><td>午</td><td>十一</td></tr>
<TR ><TD><font size=3>2026/11/6</font></TD><TD><font color=#CCFFCC>.</font></TD><TD><font>Ｓ</font></TD>
<TD><font>病假</font></TD><TD><font>.</font></TD><TD><font>曠課＊</font></TD></TR></Table>'''

TIMETABLE = '''<table><caption>== 三甲 課程表 ==</caption>
<tr><td>節次</td><td>星期一</td><td>星期二</td></tr>
<tr><td align='center'>1</td><td><font size="3">電路學<BR><font color="#ffuu99">林老師</font></font></td>
<td><font size="3">應用數學<BR><font color="#ffuu99">陳老師</font></font></td>
<tr><td align='center'>2</td><td><font size="3">電路學<BR><font color="#ffuu99">林老師</font></font></td>
<td><font size="3"><BR><font color="#ffuu99"></font></font></td>
</table>'''


class ParserTests(unittest.TestCase):
    def test_merits_pages_and_summary_ignored(self):
        self.assertEqual(v12.page_count(MERITS), 2)
        merits, demerits = v12.parse_merit_demerit_records([MERITS])
        self.assertEqual(merits, [{"date_occurred": "2026/04/02", "date_approved": "2026/04/02",
                                   "reason": "擔任幹部", "action": "嘉獎貳次", "date_revoked": None,
                                   "year": "1142"}])
        self.assertEqual((demerits[0]["action"], demerits[0]["year"]), ("警告乙次", "1141"))

    def test_attendance_skips_dots_and_normalizes_codes(self):
        records = v12.parse_absence_records([ATTENDANCE])
        self.assertEqual([(r["period"], r["cell"]) for r in records], [("1", "S"), ("2", "病"), ("11", "曠")])
        self.assertEqual(records[0]["academic_term"], "上")
        self.assertEqual(records[0]["weekday"], "五")

    def test_curriculum_with_unclosed_rows(self):
        result = v12.parse_curriculum(TIMETABLE)
        self.assertEqual(result["電路學"], {"count": 2, "schedule": [
            {"weekday": "一", "period": "一", "teacher": "林老師"},
            {"weekday": "一", "period": "二", "teacher": "林老師"}]})
        self.assertEqual(list(result), ["電路學", "應用數學"])
        with self.assertRaises(ValueError):
            v12.parse_curriculum("<p>逾時</p>")


if __name__ == "__main__":
    unittest.main()
