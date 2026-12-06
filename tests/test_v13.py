"""Synthetic fixtures only: no student data, credentials or live cookies."""

import unittest

from utils import v13

LOGGED_IN = '<a href="?sid=Logout">登出</a>'

TIMETABLE = LOGGED_IN + '''
<a href="?sid=prt&mode=news&cos_sn=1001&pname=LearningFile_Std">1151：> 問題解決與設計(核通)</a>
<a href="?sid=prt&mode=news&cos_sn=1002&pname=LearningFile_Std">1151：> 國文</a>
<div id="CELL_001_{cos_sn}" class="StdCosTable_Td_T_1">第1節<br>(08:10 - 09:00)<br><br></div>
<div id="CELL_701_{cos_sn}" class="StdCosTable_Td_T_3"><br><br></div>
<div id="COSTIME_301_1001" class="StdCosTable_Td_T_2">問題解決與...<br>日四技通識<br>10407 </div>
<div id="COSTIME_501_1002" class="StdCosTable_Td_T_2">國文<br>日四技通識<br>10413 </div>
<div id="CELL_002_{cos_sn}" class="StdCosTable_Td_T_1">第2節<br>(09:10 - 10:00)<br><br></div>
<div id="COSTIME_702_1002" class="StdCosTable_Td_T_2">國文<br>日四技通識<br>10413 </div>'''

ATTENDANCE = LOGGED_IN + '''<div id="stdProfile1"><div class="StdProfile_Absent_Table">
<div class="StdProfile_Absent_TitleTr"><div class="StdProfile_Absent_Td_1">缺課日期</div></div>
<div class="StdProfile_Absent_Tr_1"><div class="StdProfile_Absent_Td_1">2026/12/22</div>
<div class="StdProfile_Absent_Td_2">1CC1996</div><div class="StdProfile_Absent_Td_3">國防</div>
<div class="StdProfile_Absent_Td_4">陳老師&nbsp;</div><div class="StdProfile_Absent_Td_5">05 - 06</div>
<div class="StdProfile_Absent_Td_6">2</div><div class="StdProfile_Absent_Td_7">公假</div>
<div class="StdProfile_Absent_Td_8">2026/12/04 08:26:00</div></div>
<div class="StdProfile_Absent_Tr_2"><div class="StdProfile_Absent_Td_1">2027/03/03</div>
<div class="StdProfile_Absent_Td_2">1CE1005</div><div class="StdProfile_Absent_Td_3">物理</div>
<div class="StdProfile_Absent_Td_4">林老師</div><div class="StdProfile_Absent_Td_5">01</div>
<div class="StdProfile_Absent_Td_6">1</div><div class="StdProfile_Absent_Td_7">曠課</div>
<div class="StdProfile_Absent_Td_8">2027/03/04 10:00:00</div></div></div></div>'''

MERITS = LOGGED_IN + '''<table class="base_Table"><tr><td>編號</td><td>獎懲類型/支數</td><td>獎懲條款</td>
<td>備註</td><td>輸入日期</td><td>管理</td></tr>
<tr><td>1</td><td>嘉獎/2</td><td>擔任幹部</td><td></td><td>2026/10/01</td><td></td></tr>
<tr><td>2</td><td>警告 1</td><td>遲到</td><td></td><td>2027/03/01</td><td></td></tr>
<tr><td colspan="6">總計</td></tr></table>'''

SCORES = LOGGED_IN + '''<div class="ScoreHistory_ProfileBoxright_tr"><div class="ScoreHistory_ProfileBoxright_td_1">學生姓名</div>
<div class="ScoreHistory_ProfileBoxright_td_2">王小明</div></div>
<table class="ScoreHistory_Table"><tr><td>學期</td><td>選修別</td><td>課號</td><td>冊別</td><td>開課方向</td>
<td>課程名稱</td><td>學分數</td><td>期中<br>成績</td><td>學期<br>成績</td></tr>
<tr><td>1141</td><td>專業必修 </td><td>A1</td><td>1</td><td></td><td>微積分</td><td>3</td><td>60</td><td>70</td></tr>
<tr><td>1142</td><td>專業必修 </td><td>A2</td><td>2</td><td></td><td>微積分</td><td>3</td><td>--</td><td>80</td></tr>
<tr><td>1151</td><td>基礎通識 </td><td>B1</td><td>1</td><td></td><td>國文</td><td>2</td><td>83</td><td>--</td></tr>
</table>'''


class ParserTests(unittest.TestCase):
    def test_login_marker(self):
        self.assertTrue(v13.is_logged_in(TIMETABLE))
        self.assertFalse(v13.is_logged_in("<script>base_alertMsg('請先登入個人Portal！')</script>"))

    def test_curriculum_uses_full_names_and_times(self):
        result = v13.parse_curriculum(TIMETABLE)
        self.assertEqual(result["問題解決與設計(核通)"]["schedule"],
                         [{"weekday": "三", "period": "一", "start": "08:10", "end": "09:00", "room": "10407"}])
        self.assertEqual([(s["weekday"], s["period"]) for s in result["國文"]["schedule"]], [("五", "一"), ("日", "二")])

    def test_attendance_expands_period_ranges(self):
        records = v13.parse_absence_records(ATTENDANCE)
        self.assertEqual([(r["period"], r["cell"], r["academic_term"]) for r in records],
                         [("5", "公", "上"), ("6", "公", "上"), ("1", "曠", "下")])
        self.assertEqual(records[0]["weekday"], "二")

    def test_merits(self):
        merits, demerits = v13.parse_merit_demerit_records(MERITS)
        self.assertEqual(merits, [{"date_occurred": "2026/10/01", "date_approved": "2026/10/01", "reason": "擔任幹部",
                                   "action": "嘉獎貳次", "date_revoked": None, "year": "1151"}])
        self.assertEqual((demerits[0]["action"], demerits[0]["year"]), ("警告乙次", "1152"))

    def test_scores_menu_results_and_grades(self):
        scores = v13.parse_scores(SCORES)
        self.assertEqual(v13.parse_exam_menu(scores), [{"name": "115學年度上學期 期中成績", "url": "1151"},
                                                       {"name": "114學年度上學期 期中成績", "url": "1141"}])
        result = v13.parse_exam_results(scores, "1151", v13.parse_student_name(SCORES))
        self.assertEqual((result["student_info"]["name"], result["subjects"]),
                         ("王小明", [{"subject": "國文", "personal_score": "83", "class_average": ""}]))
        grade = v13.parse_semester_grades(scores, 1)
        self.assertEqual(grade["subject_scores"], [{"subject": "微積分",
                                                    "first_semester": {"type": "專業必修", "credits": "3", "score": "70"},
                                                    "second_semester": {"type": "專業必修", "credits": "3", "score": "80"},
                                                    "annual_score": ""}])
        self.assertIsNone(v13.parse_semester_grades(scores, 3))


if __name__ == "__main__":
    unittest.main()
