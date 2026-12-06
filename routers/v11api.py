"""天方科技 JSP 版校務系統（大專／五專 skyweb）解析端點。"""

from fastapi import APIRouter, Depends, Header, Query, Request, Response

from utils import metrics as m
from utils import v11
from utils.http_client import HttpsClient

router = APIRouter(prefix="/api/v11", tags=["v11 天方科技（JSP 版）解析端點"])
http = HttpsClient()


class SchoolError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def require_cookie_header(cookie: str = Header(..., alias="Cookie", description="登入後取得的 Cookie 標頭")):
    return cookie


class SkywebClient:
    """每次 API 請求使用同一組登入 cookie，依序查詢；伺服器端狀態綁在 JSESSIONID。"""

    def __init__(self, request, school, school_name):
        self.cookies = request.cookies
        self.school = school
        self.school_name = school_name

    async def post(self, path, endpoint, data):
        result = await http.post(f"{self.school['api']}{path}", data, self.cookies, encoding="utf-8",
                                 school_name=self.school_name, endpoint=endpoint)
        if result.code != 200 or not isinstance(result.data, str):
            raise SchoolError(502, "Failed to fetch original data.")
        if "recheck.html" in result.data:
            raise SchoolError(403, "Session expired.")
        return result.data

    async def current_term(self):
        """fnc.jsp 會回傳帶有目前學年度（arg01）與學期（arg02）的自動送出表單。"""
        html = await self.post(self.school["route"]["entry"], "entry",
                               {"fncid": "AK010", "std_id": "", "local_ip": "", "web_sys": "web"})
        try:
            _, fields = v11.parse_entry_form(html)
        except PermissionError:
            raise SchoolError(403, "Session expired.")
        if not fields.get("arg01", "").isdigit() or not fields.get("arg02", "").isdigit():
            raise SchoolError(502, "Unexpected school response format.")
        return int(fields["arg01"]), int(fields["arg02"])

    async def merit_page(self, year, term):
        return await self.post(self.school["route"]["merit_demerit"], "merit_demerit",
                               {"arg01": str(year), "arg02": str(term)})

    async def terms(self):
        """回傳 (目前學年度, 目前學期, 學生就讀過的學期)，年級取自目前學期獎懲頁的班級名稱。"""
        year, term = await self.current_term()
        current = await self.merit_page(year, term)
        grade = v11.parse_class_grade(current)
        return year, term, current, v11.student_terms(year, term, grade)


def get_school(request, school_name):
    school = request.app.state.schools.get(school_name)
    if not school or school.get("vision") != "v11":
        raise SchoolError(400, "Unsupported school.")
    return school


async def run_query(request, response, school_name, endpoint, operation):
    m.SCHOOL_REQUESTS_TOTAL.labels(school_name=school_name, api_version="v11", data_type=endpoint).inc()
    try:
        client = SkywebClient(request, get_school(request, school_name), school_name)
        return {"code": 200, "message": "Success.", "data": await operation(client)}
    except SchoolError as exc:
        response.status_code = exc.code
        return {"code": exc.code, "message": str(exc), "data": None}
    except ValueError:
        response.status_code = 502
        return {"code": 502, "message": "Unexpected school response format.", "data": None}


def not_supported(request, response, school_name, endpoint):
    m.SCHOOL_REQUESTS_TOTAL.labels(school_name=school_name, api_version="v11", data_type=endpoint).inc()
    try:
        get_school(request, school_name)
    except SchoolError as exc:
        response.status_code = exc.code
        return {"code": exc.code, "message": str(exc), "data": None}
    response.status_code = 404
    return {"code": 404, "message": "Not supported: this school system only provides scores as PDF.", "data": None}


@router.get("/merit_demerit", summary="解析歷年獎懲紀錄")
async def get_merit_demerit(request: Request, response: Response, school_name: str,
                            _cookie: str = Depends(require_cookie_header)):
    async def operation(client):
        year, term, current, terms = await client.terms()
        pages = []
        for y, t in terms:
            html = current if (y, t) == (year, term) else await client.merit_page(y, t)
            pages.append((y, t, html))
        return v11.parse_merit_demerit_records(pages)
    return await run_query(request, response, school_name, "merit_demerit", operation)


@router.get("/attendance", summary="解析歷年缺曠請假紀錄")
async def get_attendance(request: Request, response: Response, school_name: str,
                         _cookie: str = Depends(require_cookie_header)):
    async def operation(client):
        _, _, _, terms = await client.terms()
        pages = []
        for y, t in terms:
            # 日期區間也會過濾結果，涵蓋整個學年度
            html = await client.post(client.school["route"]["attendance"], "attendance",
                                     {"yms": f"{y},{t}", "leave": "00", "spath": "",
                                      "sdate": f"{y}0801", "edate": f"{y + 1}0731"})
            pages.append((y, t, html))
        return v11.parse_absence_records(pages)
    return await run_query(request, response, school_name, "attendance", operation)


@router.get("/curriculum", summary="解析本學期課表")
async def get_curriculum(request: Request, response: Response, school_name: str,
                         _cookie: str = Depends(require_cookie_header)):
    async def operation(client):
        year, term = await client.current_term()
        html = await client.post(client.school["route"]["curriculum"], "curriculum",
                                 {"arg01": str(year), "arg02": str(term), "yms": f"{year}#{term}"})
        return v11.parse_curriculum(html)
    return await run_query(request, response, school_name, "curriculum", operation)


@router.get("/exam_menu", summary="考試選單（成績僅提供 PDF，不支援）")
async def get_exam_menu(request: Request, response: Response, school_name: str,
                        _cookie: str = Depends(require_cookie_header)):
    return not_supported(request, response, school_name, "exam_menu")


@router.get("/exam_results", summary="考試成績（成績僅提供 PDF，不支援）")
async def get_exam_results(request: Request, response: Response, school_name: str, exam: str = Query(...),
                           _cookie: str = Depends(require_cookie_header)):
    return not_supported(request, response, school_name, "exam_results")


@router.get("/semester_scores", summary="學期成績（成績僅提供 PDF，不支援）")
async def get_semester_scores(request: Request, response: Response, school_name: str, semester: int = 1,
                              _cookie: str = Depends(require_cookie_header)):
    return not_supported(request, response, school_name, "semester_scores")
