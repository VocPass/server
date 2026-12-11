"""國立臺中科技大學（ePortal 單一登入 → AIS 學生系統）解析端點。

App 在 ePortal（eportal.nutc.edu.tw）登入，把 ePortal 的 Cookie 傳過來；
伺服器用它向 ePortal 換一張進 AIS（ais.nutc.edu.tw/student/）的轉導網址，再查學生系統頁面。
登入流程與解析移植自 NUTC ST HUB（wubenson0419/nutcsthub）。
"""

import asyncio
import json
from contextlib import asynccontextmanager

import aiohttp
from fastapi import APIRouter, Depends, Header, Query, Request, Response
from yarl import URL

from utils import metrics as m
from utils import v16

router = APIRouter(prefix="/api/v16", tags=["v16 臺中科大 ePortal → AIS 解析端點"])
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/145.0.0.0 Safari/537.36",
    "Accept-Language": "zh-TW,zh;q=0.9",
}


class SchoolError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def require_cookie_header(cookie: str = Header(..., alias="Cookie", description="ePortal 登入後的 Cookie 標頭")):
    return cookie


def get_school(request, school_name):
    school = request.app.state.schools.get(school_name)
    if not school or school.get("vision") != "v16":
        raise SchoolError(400, "Unsupported school.")
    return school


class AisClient:
    """同一個 session：ePortal cookie → 轉導網址 → AIS cookie，依序查詢（AIS 的 ASP.NET session 會鎖）。"""

    def __init__(self, session, school):
        self.session = session
        self.school = school
        self.ais = school["logined_api"]

    async def enter(self):
        portal = self.school["api"]
        try:
            async with self.session.post(
                f"{portal}{self.school['cookie']['redirect']}",
                data={"action": "get_redirect_url", "app_id": self.school["cookie"]["app_id"]},
                headers={"X-Requested-With": "XMLHttpRequest", "Origin": portal,
                         "Referer": f"{portal}{self.school['cookie']['redirect']}?app_id={self.school['cookie']['app_id']}"},
            ) as resp:
                text = await resp.text(encoding="utf-8", errors="ignore")
            try:
                data = json.loads(text)
            except ValueError:
                raise SchoolError(403, "ePortal session expired.")
            if str(data.get("error")) != "0" or not data.get("url"):
                raise SchoolError(403, "ePortal session expired.")
            async with self.session.get(data["url"]) as resp:
                landed, body = resp.url, await resp.text(encoding="utf-8", errors="ignore")
        except (aiohttp.ClientError, asyncio.TimeoutError):
            raise SchoolError(502, "Failed to fetch original data.")
        if "login.aspx" in str(landed).lower() or v16.is_logged_out(body):
            raise SchoolError(403, "Student system refused the login.")
        # 進修部、研究所等學制會被導到別的系統，目前只支援日間部的 /student/
        if landed.host != URL(self.ais).host or not landed.path.lower().startswith("/student/"):
            raise SchoolError(400, "Only the day-division student system (ais.nutc.edu.tw/student/) is supported.")

    async def get(self, endpoint):
        url = f"{self.ais}{self.school['route'][endpoint]}"
        try:
            async with self.session.get(url, headers={"Referer": f"{self.ais}/student/home.aspx"}) as resp:
                if resp.status != 200:
                    raise SchoolError(502, "Failed to fetch original data.")
                html = await resp.text(encoding="utf-8", errors="ignore")
        except (aiohttp.ClientError, asyncio.TimeoutError):
            raise SchoolError(502, "Failed to fetch original data.")
        if v16.is_logged_out(html) or "login.aspx" in str(resp.url).lower():
            raise SchoolError(403, "Session expired.")
        return html


@asynccontextmanager
async def open_ais_client(cookies, school):
    jar = aiohttp.CookieJar()
    jar.update_cookies(cookies, response_url=URL(school["api"]))
    async with aiohttp.ClientSession(headers=HEADERS, cookie_jar=jar,
                                     timeout=aiohttp.ClientTimeout(total=60)) as session:
        client = AisClient(session, school)
        await client.enter()
        yield client


async def check_login(cookies, school):
    """供 /ping 使用：ePortal 能換到 AIS 才算登入中。"""
    async with open_ais_client(cookies, school):
        pass


async def run_query(request, response, school_name, endpoint, operation):
    m.SCHOOL_REQUESTS_TOTAL.labels(school_name=school_name, api_version="v16", data_type=endpoint).inc()
    try:
        school = get_school(request, school_name)
        async with open_ais_client(request.cookies, school) as client:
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
        return v16.parse_merit_demerit_records(await client.get("merit_demerit"))
    return await run_query(request, response, school_name, "merit_demerit", operation)


@router.get("/attendance", summary="解析本學期請假缺曠紀錄")
async def get_attendance(request: Request, response: Response, school_name: str,
                         _cookie: str = Depends(require_cookie_header)):
    async def operation(client):
        return v16.parse_absence_records(await client.get("attendance"))
    return await run_query(request, response, school_name, "attendance", operation)


@router.get("/curriculum", summary="解析本學期個人課表")
async def get_curriculum(request: Request, response: Response, school_name: str,
                         _cookie: str = Depends(require_cookie_header)):
    async def operation(client):
        return v16.parse_curriculum(await client.get("curriculum"))
    return await run_query(request, response, school_name, "curriculum", operation)


@router.get("/exam_menu", summary="解析已公布期中成績的學期（只有本學期）")
async def get_exam_menu(request: Request, response: Response, school_name: str,
                        _cookie: str = Depends(require_cookie_header)):
    async def operation(client):
        return v16.parse_exam_menu(await client.get("exam_menu"))
    return await run_query(request, response, school_name, "exam_menu", operation)


@router.get("/exam_results", summary="解析本學期期中成績")
async def get_exam_results(request: Request, response: Response, school_name: str,
                           exam: str = Query(..., pattern=r"^\d{3}:[12]:1$", description="exam_menu 回傳的 url 值，例如 115:1:1"),
                           _cookie: str = Depends(require_cookie_header)):
    async def operation(client):
        html = await client.get("exam_results")
        menu = v16.parse_exam_menu(html)
        if not any(item["url"] == exam for item in menu):
            raise SchoolError(404, "Exam results are not published or unavailable.")
        return v16.parse_exam_results(html)
    return await run_query(request, response, school_name, "exam_results", operation)


@router.get("/semester_scores", summary="解析一個年級的上下學期成績")
async def get_semester_scores(request: Request, response: Response, school_name: str,
                              semester: int = Query(1, ge=1, le=5, description="年級：1～5"),
                              _cookie: str = Depends(require_cookie_header)):
    async def operation(client):
        terms = v16.parse_history(await client.get("semester_scores"))
        years = v16.school_years(terms)
        if not years:
            raise SchoolError(404, "No school years available.")
        year = years[0] + semester - 1
        result = v16.parse_semester_grades(terms, year)
        if result is None:
            raise SchoolError(404, "No records for this grade.")
        return result
    return await run_query(request, response, school_name, "semester_scores", operation)
