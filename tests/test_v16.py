"""Synthetic fixtures only: no student data, credentials or live cookies."""

import unittest
from datetime import date

from utils import v16

WEEK = '''<script>var g_ClsTime = {"1-1":"資工一甲\\t程式設計\\t王老師\\t資401\\t1101","1-2":"資工一甲\\t程式設計\\t王老師\\t資401\\t1101","3-5":"資工一甲\\t國文\\t李老師\\t中正203\\t1202","6-2":"資工一甲\\t假日課\\t陳老師\\t\\t3301"};</script>'''

GRADE = '''<p>115學年度第1學期</p><table><tr><th>#</th><th>代碼</th><th>課程</th><th>班級</th><th>修別</th><th>學分</th><th>教師</th><th>期中成績</th><th>學期成績</th></tr>
<tr><td>1</td><td>A1</td><td>程式設計<font>(學年課)</font></td><td>一甲</td><td>必修</td><td>3</td><td>王老師</td><td>88</td><td></td></tr>
<tr><td>2</td><td>A2</td><td>國文</td><td>一甲</td><td>必修</td><td>2</td><td>李老師</td><td>-1</td><td></td></tr>
<tr><td>3</td><td>A3</td><td>英文</td><td>一甲</td><td>必修</td><td>2</td><td>張老師</td><td>71</td><td></td></tr></table>'''

HIST = '''<select name="sem"><option value="1141">114學年度第1學期</option><option value="1142">114學年度第2學期</option><option value="1151">115學年度第1學期</option></select>
<table><tr><th>#</th><th>代碼</th><th>課程</th><th>班</th><th>修別</th><th>學分</th><th>成績</th></tr>
<tr class="tr_data" data-yysem="1141"><td>1</td><td>A</td><td>國文(一)</td><td>一甲</td><td>必修</td><td>2</td><td>80</td></tr>
<tr class="tr_data" data-yysem="1142"><td>1</td><td>B</td><td>國文(二)</td><td>一甲</td><td>必修</td><td>2</td><td>-4</td></tr>
<tr class="tr_data" data-yysem="1142"><td>2</td><td>C</td><td>數學</td><td>一甲</td><td>必修</td><td>3</td><td>70</td></tr></table>
<table><tr><th>修習</th><th>不及格</th><th>實得</th><th>學期平均</th><th>操行</th><th>名次</th></tr>
<tr><td>2</td><td>0</td><td>2</td><td>80</td><td>85</td><td>3</td></tr>
<tr><td>5</td><td>0</td><td>5</td><td>70</td><td>87</td><td>5</td></tr>
<tr><td>0</td><td>0</td><td>0</td><td></td><td></td><td></td></tr></table>'''

ABSENCE = '''<table class="grid_view"><tr><th>#</th><th>代碼</th><th>課程</th><th>a</th><th>b</th><th>c</th><th>d</th><th>缺曠狀態</th></tr>
<tr><td>1</td><td>A</td><td>國文</td><td></td><td></td><td></td><td></td><td title="第3週 115/9/16(二) 第2節 曠課<br>第5週 115/9/30(二) 第1節 病假 [已核准]">2</td></tr>
<tr><td>2</td><td>B</td><td>數學</td><td></td><td></td><td></td><td></td><td title="第3週 115/9/16(二) 第2節 曠課">1</td></tr></table>'''

RP = '''<table class="grid_view"><tr><th>#</th><th>學期</th><th>日期</th><th>獎懲內容</th><th>事由</th></tr>
<tr><td>1</td><td>114-2</td><td>115/3/9</td><td>嘉獎 * 2</td><td>擔任幹部</td></tr>
<tr><td>2</td><td>115-1</td><td>2026/10/14</td><td>警告 * 1</td><td>遲到</td></tr></table>'''


class V16ParserTest(unittest.TestCase):
    def test_curriculum(self):
        data = v16.parse_curriculum(WEEK)
        self.assertEqual(data["程式設計"]["count"], 2)
        first = data["程式設計"]["schedule"][0]
        self.assertEqual((first["weekday"], first["period"], first["start"], first["end"], first["room"]),
                         ("一", "一", "08:10", "09:00", "資401"))
        self.assertEqual(data["國文"]["schedule"][0]["start"], "13:25")
        self.assertEqual(data["假日課"]["schedule"][0]["start"], "09:10")  # 3X 表

    def test_exam(self):
        menu = v16.parse_exam_menu(GRADE)
        self.assertEqual(menu, [{"name": "115學年度上學期 期中成績", "url": "115:1:1"}])
        result = v16.parse_exam_results(GRADE)
        self.assertEqual([s["subject"] for s in result["subjects"]], ["程式設計", "國文", "英文"])
        self.assertEqual(result["subjects"][1]["personal_score"], "無成績")
        self.assertEqual(result["summary"]["averageScore"], "79.50")

    def test_semester_scores(self):
        terms = v16.parse_history(HIST)
        self.assertEqual(v16.school_years(terms), [114])
        data = v16.parse_semester_grades(terms, 114)
        names = {s["subject"]: s for s in data["subject_scores"]}
        self.assertEqual(names["國文(二)"]["second_semester"]["score"], "抵免")
        self.assertEqual(data["total_scores"]["學期成績"]["annual"], "75")
        self.assertIsNone(v16.parse_semester_grades(terms, 115))

    def test_attendance(self):
        records = v16.parse_absence_records(ABSENCE)
        self.assertEqual(len(records), 2)  # 重複的節次只算一次
        self.assertEqual(records[0], {"academic_term": "上", "date": "2026/09/16", "weekday": "二",
                                      "period": "2", "cell": "曠"})
        self.assertEqual(records[1]["cell"], "病")

    def test_merit_demerit(self):
        merits, demerits = v16.parse_merit_demerit_records(RP)
        self.assertEqual((merits[0]["action"], merits[0]["year"], merits[0]["date_occurred"]),
                         ("嘉獎貳次", "1142", "2026/03/09"))
        self.assertEqual(demerits[0]["action"], "警告乙次")

    def test_terms_and_logout(self):
        self.assertEqual(v16.current_term(date(2026, 12, 7)), (115, 1))
        self.assertEqual(v16.current_term(date(2027, 3, 1)), (115, 2))
        self.assertTrue(v16.is_logged_out('<script>location="Login.aspx"</script>'))
        self.assertFalse(v16.is_logged_out(GRADE * 10))


if __name__ == "__main__":
    unittest.main()
