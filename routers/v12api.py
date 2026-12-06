"""新興高中（桃園）自建 ASP 學生系統解析端點。"""

from fastapi import APIRouter, Depends, Header, Query, Request, Response

from utils import metrics as m
from utils import v12
from utils.http_client import HttpsClient

router = APIRouter(prefix="/api/v12", tags=["v12 新興高中（桃園）解析端點"])
http = HttpsClient()
EXPIRED = "逾時"


class SchoolError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def require_cookie_header(cookie: str = Header(..., alias="Cookie", description="登入後取得的 Cookie 標頭")):
    return cookie


def get_school(request, school_name):
    school = request.app.state.schools.get(school_name)
    if not school or school.get("vision") != "v12":
        raise SchoolError(400, "Unsupported school.")
    return school


async def fetch(request, school, school_name, endpoint, page=None):
    url = f"{school['api']}{school['route'][endpoint]}"
    if page:
        url += f"?pageNo={page}"
    result = await http.get(url, request.cookies, encoding="big5", school_name=school_name, endpoint=endpoint)
    if result.code != 200 or not isinstance(result.data, str):
        raise SchoolError(502, "Failed to fetch original data.")
    if EXPIRED in result.data and "<table" not in result.data.lower():
        raise SchoolError(403, "Session expired.")
    return result.data


async def fetch_pages(request, school, school_name, endpoint):
    first = await fetch(request, school, school_name, endpoint)
    pages = [first]
    for page in range(2, v12.page_count(first) + 1):
        pages.append(await fetch(request, school, school_name, endpoint, page))
    return pages


async def run_query(request, response, school_name, endpoint, parse):
    m.SCHOOL_REQUESTS_TOTAL.labels(school_name=school_name, api_version="v12", data_type=endpoint).inc()
    try:
        school = get_school(request, school_name)
        return {"code": 200, "message": "Success.", "data": parse(await fetch_pages(request, school, school_name, endpoint))}
    except SchoolError as exc:
        response.status_code = exc.code
        return {"code": exc.code, "message": str(exc), "data": None}
    except ValueError:
        response.status_code = 502
        return {"code": 502, "message": "Unexpected school response format.", "data": None}


def not_supported(request, response, school_name, endpoint):
    m.SCHOOL_REQUESTS_TOTAL.labels(school_name=school_name, api_version="v12", data_type=endpoint).inc()
    try:
        get_school(request, school_name)
    except SchoolError as exc:
        response.status_code = exc.code
        return {"code": exc.code, "message": str(exc), "data": None}
    response.status_code = 404
    return {"code": 404, "message": "Not supported: this school system does not provide scores.", "data": None}


@router.get("/merit_demerit", summary="解析獎懲紀錄")
async def get_merit_demerit(request: Request, response: Response, school_name: str,
                            _cookie: str = Depends(require_cookie_header)):
    return await run_query(request, response, school_name, "merit_demerit", v12.parse_merit_demerit_records)


@router.get("/attendance", summary="解析缺曠紀錄")
async def get_attendance(request: Request, response: Response, school_name: str,
                         _cookie: str = Depends(require_cookie_header)):
    return await run_query(request, response, school_name, "attendance", v12.parse_absence_records)


@router.get("/curriculum", summary="解析班級課表")
async def get_curriculum(request: Request, response: Response, school_name: str,
                         _cookie: str = Depends(require_cookie_header)):
    return await run_query(request, response, school_name, "curriculum", lambda pages: v12.parse_curriculum(pages[0]))


@router.get("/exam_menu", summary="考試選單（系統未提供成績，不支援）")
async def get_exam_menu(request: Request, response: Response, school_name: str,
                        _cookie: str = Depends(require_cookie_header)):
    return not_supported(request, response, school_name, "exam_menu")


@router.get("/exam_results", summary="考試成績（系統未提供成績，不支援）")
async def get_exam_results(request: Request, response: Response, school_name: str, exam: str = Query(...),
                           _cookie: str = Depends(require_cookie_header)):
    return not_supported(request, response, school_name, "exam_results")


@router.get("/semester_scores", summary="學期成績（系統未提供成績，不支援）")
async def get_semester_scores(request: Request, response: Response, school_name: str, semester: int = 1,
                              _cookie: str = Depends(require_cookie_header)):
    return not_supported(request, response, school_name, "semester_scores")
