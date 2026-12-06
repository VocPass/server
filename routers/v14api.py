"""康寧大學學生資訊服務系統解析端點。"""

import ssl

import aiohttp
from fastapi import APIRouter, Depends, Header, Query, Request, Response

from utils import metrics as m
from utils import v14

router = APIRouter(prefix="/api/v14", tags=["v14 康寧大學解析端點"])
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/145.0.0.0 Safari/537.36",
    "Accept-Language": "zh-TW,zh;q=0.9",
}
# 學校主機只提供 ECDHE-RSA-AES256-SHA 等舊式 CBC 加密套件，Python 預設清單不含這些套件
SSL_CONTEXT = ssl.create_default_context()
SSL_CONTEXT.set_ciphers("DEFAULT@SECLEVEL=1")


class SchoolError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def require_cookie_header(cookie: str = Header(..., alias="Cookie", description="登入後取得的 Cookie 標頭")):
    return cookie


def get_school(request, school_name):
    school = request.app.state.schools.get(school_name)
    if not school or school.get("vision") != "v14":
        raise SchoolError(400, "Unsupported school.")
    return school


class UknClient:
    def __init__(self, session, school):
        self.session = session
        self.school = school

    async def fetch(self, endpoint, data=None):
        url = f"{self.school['api']}{self.school['route'][endpoint]}"
        try:
            method = self.session.get(url, ssl=SSL_CONTEXT) if data is None else \
                self.session.post(url, data=data, ssl=SSL_CONTEXT)
            async with method as resp:
                if resp.status != 200:
                    raise SchoolError(502, "Failed to fetch original data.")
                return await resp.text(encoding="utf-8", errors="ignore")
        except aiohttp.ClientError:
            raise SchoolError(502, "Failed to fetch original data.")

    async def menu(self):
        html = await self.fetch("menu")
        if not v14.is_logged_in(html):
            raise SchoolError(403, "Session expired.")
        return html

    async def all_terms(self, endpoint):
        return await self.fetch(endpoint, v14.postback_fields(await self.fetch(endpoint)))


async def check_login(cookies, school):
    """供 /ping 使用：一般流程的預設 SSL 設定無法連上學校主機。"""
    async with aiohttp.ClientSession(cookies=cookies, headers=HEADERS,
                                     timeout=aiohttp.ClientTimeout(total=30)) as session:
        await UknClient(session, school).menu()


async def run_query(request, response, school_name, endpoint, operation):
    m.SCHOOL_REQUESTS_TOTAL.labels(school_name=school_name, api_version="v14", data_type=endpoint).inc()
    try:
        school = get_school(request, school_name)
        async with aiohttp.ClientSession(cookies=request.cookies, headers=HEADERS,
                                         timeout=aiohttp.ClientTimeout(total=60)) as session:
            client = UknClient(session, school)
            menu = await client.menu()
            return {"code": 200, "message": "Success.", "data": await operation(client, menu)}
    except SchoolError as exc:
        response.status_code = exc.code
        return {"code": exc.code, "message": str(exc), "data": None}
    except ValueError:
        response.status_code = 502
        return {"code": 502, "message": "Unexpected school response format.", "data": None}


@router.get("/merit_demerit", summary="解析歷年獎懲紀錄")
async def get_merit_demerit(request: Request, response: Response, school_name: str,
                            _cookie: str = Depends(require_cookie_header)):
    async def operation(client, _menu):
        return v14.parse_merit_demerit_records(await client.all_terms("merit_demerit"))
    return await run_query(request, response, school_name, "merit_demerit", operation)


@router.get("/attendance", summary="解析缺曠紀錄（系統可查詢的學期）")
async def get_attendance(request: Request, response: Response, school_name: str,
                         _cookie: str = Depends(require_cookie_header)):
    async def operation(client, _menu):
        return v14.parse_absence_records(await client.all_terms("attendance"))
    return await run_query(request, response, school_name, "attendance", operation)


@router.get("/curriculum", summary="解析本學期個人課表")
async def get_curriculum(request: Request, response: Response, school_name: str,
                         _cookie: str = Depends(require_cookie_header)):
    async def operation(client, _menu):
        return v14.parse_curriculum(await client.fetch("curriculum"))
    return await run_query(request, response, school_name, "curriculum", operation)


@router.get("/exam_menu", summary="解析本學期期中成績選單")
async def get_exam_menu(request: Request, response: Response, school_name: str,
                        _cookie: str = Depends(require_cookie_header)):
    async def operation(client, menu):
        term = v14.parse_midterm_term(menu)
        subjects = v14.parse_midterm(await client.fetch("exam_results")) if term else []
        return v14.parse_exam_menu(term, subjects)
    return await run_query(request, response, school_name, "exam_menu", operation)


@router.get("/exam_results", summary="解析本學期期中成績")
async def get_exam_results(request: Request, response: Response, school_name: str,
                           exam: str = Query(..., pattern=r"^\d{3}[12]$", description="exam_menu 回傳的 url 值，例如 1151"),
                           _cookie: str = Depends(require_cookie_header)):
    async def operation(client, menu):
        if v14.parse_midterm_term(menu) != exam:
            raise SchoolError(404, "Only the current term's midterm scores are available.")
        subjects = v14.parse_midterm(await client.fetch("exam_results"))
        if not subjects:
            raise SchoolError(404, "Exam results are not published or unavailable.")
        return v14.parse_exam_results(exam, subjects)
    return await run_query(request, response, school_name, "exam_results", operation)


@router.get("/semester_scores", summary="解析一個年級的上下學期成績")
async def get_semester_scores(request: Request, response: Response, school_name: str,
                              semester: int = Query(1, ge=1, le=5, description="年級：1～5"),
                              _cookie: str = Depends(require_cookie_header)):
    async def operation(client, _menu):
        result = v14.parse_semester_grades(v14.parse_history(await client.fetch("semester_scores")), semester)
        if result is None:
            raise SchoolError(404, "No records for this grade.")
        return result
    return await run_query(request, response, school_name, "semester_scores", operation)
