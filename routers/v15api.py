"""樹人醫護管理專科學校（漢龍資訊校務系統）解析端點。"""

import aiohttp
from fastapi import APIRouter, Depends, Header, Query, Request, Response

from utils import metrics as m
from utils import v15

router = APIRouter(prefix="/api/v15", tags=["v15 漢龍資訊（樹人醫專）解析端點"])
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/145.0.0.0 Safari/537.36",
    "Accept-Language": "zh-TW,zh;q=0.9",
}


class SchoolError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def require_cookie_header(cookie: str = Header(..., alias="Cookie", description="登入後取得的 Cookie 標頭")):
    return cookie


def get_school(request, school_name):
    school = request.app.state.schools.get(school_name)
    if not school or school.get("vision") != "v15":
        raise SchoolError(400, "Unsupported school.")
    return school


class HanlongClient:
    """同一個 session 依序查詢：表單需要先取得防偽 token。

    登入 cookie（ufszmc）的值含有 = & % 等字元，交給 aiohttp cookie jar 會被加上引號而失效，
    因此原樣轉送 App 的 Cookie 標頭，學校回應新設定的 cookie 再附加上去。
    """

    def __init__(self, session, school, cookie_header):
        self.session = session
        self.school = school
        self.cookies = dict(p.strip().split("=", 1) for p in cookie_header.split(";") if "=" in p)

    async def fetch(self, path, data=None):
        url = f"{self.school['api']}{path}"
        headers = {"Cookie": "; ".join(f"{k}={v}" for k, v in self.cookies.items())}
        try:
            method = self.session.get(url, headers=headers, allow_redirects=False) if data is None else \
                self.session.post(url, data=data, headers=headers, allow_redirects=False)
            async with method as resp:
                # 未登入或逾時會轉址回登入頁
                if resp.status in (301, 302, 303):
                    raise SchoolError(403, "Session expired.")
                if resp.status != 200:
                    raise SchoolError(502, "Failed to fetch original data.")
                self.cookies.update({k: v.value for k, v in resp.cookies.items()})
                return await resp.text(encoding="utf-8", errors="ignore")
        except aiohttp.ClientError:
            raise SchoolError(502, "Failed to fetch original data.")

    async def query(self, endpoint, fields):
        page, action = self.school["route"][endpoint], self.school["route"].get(f"{endpoint}_post")
        token = v15.form_token(await self.fetch(page))
        return await self.fetch(action or page, {"__RequestVerificationToken": token, **fields})

    async def years(self):
        years = v15.parse_years(await self.fetch(self.school["route"]["semester_scores"]))
        if not years:
            raise SchoolError(404, "No school years available.")
        return years

    async def scores(self, kind, year, term):
        # kind：1 學期成績、0 期中成績
        return await self.query("semester_scores", {"qType": str(kind), "qYear": str(year), "qTerm": str(term)})


async def run_query(request, response, school_name, endpoint, operation):
    m.SCHOOL_REQUESTS_TOTAL.labels(school_name=school_name, api_version="v15", data_type=endpoint).inc()
    try:
        school = get_school(request, school_name)
        async with aiohttp.ClientSession(headers=HEADERS, cookie_jar=aiohttp.DummyCookieJar(),
                                         timeout=aiohttp.ClientTimeout(total=90)) as session:
            client = HanlongClient(session, school, request.headers.get("cookie", ""))
            return {"code": 200, "message": "Success.", "data": await operation(client)}
    except SchoolError as exc:
        response.status_code = exc.code
        return {"code": exc.code, "message": str(exc), "data": None}
    except ValueError:
        response.status_code = 502
        return {"code": 502, "message": "Unexpected school response format.", "data": None}


@router.get("/merit_demerit", summary="解析歷年獎懲紀錄")
async def get_merit_demerit(request: Request, response: Response, school_name: str,
                            _cookie: str = Depends(require_cookie_header)):
    async def operation(client):
        years = await client.years()
        # 查詢結果固定列出所有學期的獎懲
        html = await client.query("merit_demerit", {"searchYears": str(years[-1]), "searchTerm": "1"})
        return v15.parse_merit_demerit_records(html)
    return await run_query(request, response, school_name, "merit_demerit", operation)


@router.get("/attendance", summary="解析歷年請假缺曠紀錄")
async def get_attendance(request: Request, response: Response, school_name: str,
                         _cookie: str = Depends(require_cookie_header)):
    async def operation(client):
        pages = []
        for year in await client.years():
            for term in (1, 2):
                html = await client.query("attendance", {"searchYears": str(year), "searchTerm": str(term)})
                pages.append((year, term, html))
        return v15.parse_absence_records(pages)
    return await run_query(request, response, school_name, "attendance", operation)


@router.get("/curriculum", summary="解析本學期個人課表")
async def get_curriculum(request: Request, response: Response, school_name: str,
                         _cookie: str = Depends(require_cookie_header)):
    async def operation(client):
        return v15.parse_curriculum(await client.fetch(client.school["route"]["curriculum"]))
    return await run_query(request, response, school_name, "curriculum", operation)


@router.get("/exam_menu", summary="解析已公布期中成績的學期")
async def get_exam_menu(request: Request, response: Response, school_name: str,
                        _cookie: str = Depends(require_cookie_header)):
    async def operation(client):
        pages = []
        for year in sorted(await client.years(), reverse=True):
            for term in (2, 1):
                pages.append((year, term, await client.scores(0, year, term)))
        return v15.parse_exam_menu(pages)
    return await run_query(request, response, school_name, "exam_menu", operation)


@router.get("/exam_results", summary="解析期中成績")
async def get_exam_results(request: Request, response: Response, school_name: str,
                           exam: str = Query(..., pattern=r"^\d{3}:[12]$", description="exam_menu 回傳的 url 值，例如 115:1"),
                           _cookie: str = Depends(require_cookie_header)):
    async def operation(client):
        year, term = exam.split(":")
        if int(year) not in await client.years():
            raise SchoolError(400, "Invalid exam selection.")
        result = v15.parse_exam_results(await client.scores(0, year, term), year, term)
        if not result["subjects"]:
            raise SchoolError(404, "Exam results are not published or unavailable.")
        return result
    return await run_query(request, response, school_name, "exam_results", operation)


@router.get("/semester_scores", summary="解析一個年級的上下學期成績")
async def get_semester_scores(request: Request, response: Response, school_name: str,
                              semester: int = Query(1, ge=1, le=5, description="年級：1～5"),
                              _cookie: str = Depends(require_cookie_header)):
    async def operation(client):
        years = await client.years()
        year = years[0] + semester - 1
        if year not in years:
            raise SchoolError(404, "No records for this grade.")
        result = v15.parse_semester_grades(await client.scores(1, year, 1), await client.scores(1, year, 2))
        if result is None:
            raise SchoolError(404, "Semester scores are not published or unavailable.")
        return result
    return await run_query(request, response, school_name, "semester_scores", operation)
