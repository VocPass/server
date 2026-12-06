"""亞東科技大學個人入口網站（Portal）解析端點。"""

from fastapi import APIRouter, Depends, Header, Query, Request, Response

from utils import metrics as m
from utils import v13
from utils.http_client import HttpsClient

router = APIRouter(prefix="/api/v13", tags=["v13 亞東科技大學 Portal 解析端點"])
http = HttpsClient()


class SchoolError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def require_cookie_header(cookie: str = Header(..., alias="Cookie", description="登入後取得的 Cookie 標頭")):
    return cookie


def get_school(request, school_name):
    school = request.app.state.schools.get(school_name)
    if not school or school.get("vision") != "v13":
        raise SchoolError(400, "Unsupported school.")
    return school


async def fetch(request, school, school_name, endpoint, data=None):
    url = f"{school['api']}{school['route'][endpoint]}"
    if data is None:
        result = await http.get(url, request.cookies, encoding="utf-8", school_name=school_name, endpoint=endpoint)
    else:
        result = await http.post(url, data, request.cookies, encoding="utf-8", school_name=school_name, endpoint=endpoint)
    if result.code != 200 or not isinstance(result.data, str):
        raise SchoolError(502, "Failed to fetch original data.")
    if not v13.is_logged_in(result.data):
        raise SchoolError(403, "Session expired.")
    return result.data


async def run_query(request, response, school_name, endpoint, operation):
    m.SCHOOL_REQUESTS_TOTAL.labels(school_name=school_name, api_version="v13", data_type=endpoint).inc()
    try:
        school = get_school(request, school_name)
        result = await operation(lambda ep, data=None: fetch(request, school, school_name, ep, data))
        return {"code": 200, "message": "Success.", "data": result}
    except SchoolError as exc:
        response.status_code = exc.code
        return {"code": exc.code, "message": str(exc), "data": None}
    except ValueError:
        response.status_code = 502
        return {"code": 502, "message": "Unexpected school response format.", "data": None}


@router.get("/merit_demerit", summary="解析獎懲紀錄")
async def get_merit_demerit(request: Request, response: Response, school_name: str,
                            _cookie: str = Depends(require_cookie_header)):
    async def operation(get):
        # 預設只列出選定學期，以涵蓋全部的日期區間查詢
        html = await get("merit_demerit", {"smtr": "", "srap_obtainTime": "2000/01/01", "srap_endTime": "2099/12/31"})
        return v13.parse_merit_demerit_records(html)
    return await run_query(request, response, school_name, "merit_demerit", operation)


@router.get("/attendance", summary="解析出缺勤紀錄")
async def get_attendance(request: Request, response: Response, school_name: str,
                         _cookie: str = Depends(require_cookie_header)):
    async def operation(get):
        return v13.parse_absence_records(await get("attendance"))
    return await run_query(request, response, school_name, "attendance", operation)


@router.get("/curriculum", summary="解析本學期課表")
async def get_curriculum(request: Request, response: Response, school_name: str,
                         _cookie: str = Depends(require_cookie_header)):
    async def operation(get):
        return v13.parse_curriculum(await get("curriculum"))
    return await run_query(request, response, school_name, "curriculum", operation)


@router.get("/exam_menu", summary="解析已公布期中成績的學期")
async def get_exam_menu(request: Request, response: Response, school_name: str,
                        _cookie: str = Depends(require_cookie_header)):
    async def operation(get):
        return v13.parse_exam_menu(v13.parse_scores(await get("semester_scores")))
    return await run_query(request, response, school_name, "exam_menu", operation)


@router.get("/exam_results", summary="解析期中成績")
async def get_exam_results(request: Request, response: Response, school_name: str,
                           exam: str = Query(..., pattern=r"^\d{3}[1-4]$", description="exam_menu 回傳的 url 值，例如 1151"),
                           _cookie: str = Depends(require_cookie_header)):
    async def operation(get):
        html = await get("semester_scores")
        result = v13.parse_exam_results(v13.parse_scores(html), exam, v13.parse_student_name(html))
        if not result["subjects"]:
            raise SchoolError(404, "Exam results are not published or unavailable.")
        return result
    return await run_query(request, response, school_name, "exam_results", operation)


@router.get("/semester_scores", summary="解析一個年級的上下學期成績")
async def get_semester_scores(request: Request, response: Response, school_name: str,
                              semester: int = Query(1, ge=1, le=5, description="年級：1～5"),
                              _cookie: str = Depends(require_cookie_header)):
    async def operation(get):
        html = await get("semester_scores")
        result = v13.parse_semester_grades(v13.parse_scores(html), semester, v13.parse_student_name(html))
        if result is None:
            raise SchoolError(404, "No records for this grade.")
        return result
    return await run_query(request, response, school_name, "semester_scores", operation)
