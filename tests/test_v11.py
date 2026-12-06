"""Synthetic fixtures only: no student data, credentials or live cookies."""

import unittest

from utils import v11

ENTRY = '''<form id=thisform action="system/sys001_00.jsp?spath=ak_pro/ak010.jsp?" method="post">
<input type=hidden name=arg01 value="115"><input type=hidden name=arg02 value="1">
<input type=hidden name=arg03 value="S0000001"><input type=hidden name=fncid value="AK010"></form>'''


def merit_page(rows="", class_name="日五專護理科四年級一班"):
    return f'''<table width="100%"><tr><td>{class_name}</td><tr><td><table border=1>
    <tr align=center><td><font size=2>中文姓名</td><td><font size=2>學號</td><td><font size=2>獎懲類別</td>
    <td><font size=2>獎懲支數</td><td><font size=2>事由內容</td><td><font size=2>銷過註記</td>
    <td><font size=2>獎懲核准日期</td><td><font size=2>操行成績</td></tr>{rows}</table></td></tr></table>'''


def merit_row(kind, count, reason, approved, revoked="　"):
    return (f"<tr><td>王小明</td><td>S0000001</td><td>{kind}</td><td>{count}</td><td>{reason}</td>"
            f"<td>{revoked}</td><td>{approved}</td><td>90.00</td></tr>")


ATTENDANCE = '''<table><tr><td>姓名：王小明　班級：日五專護理科三年級一班</td></tr></table>
<table border="1"><tr><td>項次</td><td>日期</td><td>自</td><td>1</td><td>2</td><td>3</td><td>K</td></tr>
<tr><td>1</td><td>115/03/17（二）</td><td>&nbsp;</td><td>病假</td><td>病假</td><td>&nbsp;</td><td>&nbsp;</td></tr>
<tr><td>2</td><td>115/05/08（五）</td><td>曠課</td><td>&nbsp;</td><td>&nbsp;</td><td>公假</td><td>事假</td></tr>
</table><table><tr><td>備註：考試假須另向課務組提出申請</td></tr></table>'''

TIMETABLE = '''<table><tr><td>選課代號</td><td>所有上課時間</td></tr><tr><td>0001</td><td>(二)第一節-第二節</td></tr></table>
<table><tr><td></td><td>一</td><td>二</td><td>三</td><td>四</td><td>五</td><td>六</td><td>日</td></tr>
<tr><td>第 1 節<br/>0810-0900</td><td></td><td>病歷閱讀<br/>陳老師<br/>護理科四年一班<br/> </td>
<td></td><td></td><td></td><td></td><td></td></tr>
<tr><td>第 2 節<br/>0910-1000</td><td></td><td>病歷閱讀<br/>陳老師<br/>護理科四年一班<br/> </td>
<td>臨床技能實作<br/>林老師,張老師<br/>技能教室</td><td></td><td></td><td></td><td></td></tr>
<tr><td>第 9 節<br/>-</td><td>社團<br/></td><td></td><td></td><td></td><td></td><td></td><td></td></tr>
</table>'''


class ParserTests(unittest.TestCase):
    def test_entry_form_and_expired_session(self):
        action, fields = v11.parse_entry_form(ENTRY)
        self.assertEqual((action, fields["arg01"], fields["arg02"]),
                         ("system/sys001_00.jsp?spath=ak_pro/ak010.jsp?", "115", "1"))
        with self.assertRaises(PermissionError):
            v11.parse_entry_form("<script>location.href='recheck.html';</script>")

    def test_terms_follow_grade_and_stop_at_current_term(self):
        self.assertEqual(v11.parse_class_grade(merit_page()), 4)
        self.assertEqual(v11.student_terms(115, 1, 2), [(114, 1), (114, 2), (115, 1)])
        self.assertEqual(v11.student_terms(115, 2, 3, semester=2), [(114, 1), (114, 2)])
        self.assertEqual(v11.student_terms(115, 1, None), [(115, 1)])

    def test_merits_demerits_and_revoked(self):
        page = merit_page(merit_row("小功", "2", "協助活動", "115/03/17")
                          + merit_row("警告", "1", "遲到", "115/04/01", "115/05/01")
                          + merit_row("優點", "1", "不屬於獎懲", "115/04/02"))
        merits, demerits = v11.parse_merit_demerit_records([(114, 2, page), (115, 1, merit_page())])
        self.assertEqual(merits, [{"date_occurred": "2026/03/17", "date_approved": "2026/03/17",
                                   "reason": "協助活動", "action": "小功貳次", "date_revoked": None,
                                   "year": "1142"}])
        self.assertEqual((demerits[0]["action"], demerits[0]["date_revoked"]), ("警告乙次", "2026/05/01"))

    def test_attendance_one_record_per_period(self):
        records = v11.parse_absence_records([(114, 2, ATTENDANCE),
                                             (115, 1, "<p>查無 一一五學年度第一學期 的缺曠請假資料！</p>")])
        self.assertEqual(records[0], {"academic_term": "下", "date": "2026/3/17", "weekday": "二",
                                      "period": "1", "cell": "病"})
        self.assertEqual([(r["period"], r["cell"]) for r in records],
                         [("1", "病"), ("2", "病"), ("早", "曠"), ("3", "公"), ("K", "事")])

    def test_curriculum_grid(self):
        result = v11.parse_curriculum(TIMETABLE)
        self.assertEqual(result["病歷閱讀"]["count"], 2)
        self.assertEqual(result["病歷閱讀"]["schedule"][0],
                         {"weekday": "二", "period": "一", "start": "08:10", "end": "09:00",
                          "teacher": "陳老師", "room": "護理科四年一班"})
        self.assertEqual(result["臨床技能實作"]["schedule"][0]["teacher"], "林老師,張老師")
        self.assertEqual(result["社團"]["schedule"], [{"weekday": "一", "period": "九"}])
        with self.assertRaises(ValueError):
            v11.parse_curriculum("<table><tr><td>選課代號</td></tr></table>")


if __name__ == "__main__":
    unittest.main()
