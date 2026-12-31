"""五專展示用端點：固定回傳 demo/junior_college 的資料（三年級學生，五專可選一～五年級）。"""

import base64
import json
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Depends, Header, Query, Request, Response

from utils.page_templates import render_page

router = APIRouter(prefix="/api/demo5", tags=["五專展示用端點"])
DATA = Path(__file__).resolve().parent.parent / "demo" / "junior_college"


def require_cookie_header(cookie: str = Header(..., alias="Cookie", description="登入後取得的 Cookie 標頭")):
    return cookie


@lru_cache
def load(name):
    with open(DATA / f"{name}.json", encoding="utf-8") as f:
        return json.load(f)


def success(data):
    return {"code": 200, "message": "Success.", "data": data}


def not_found(response, message):
    response.status_code = 404
    return {"code": 404, "message": message, "data": None}


def decode_exam(exam):
    """App 送出的 exam 為 base64；不是有效 base64 時視為原始值（例如 115:1:1）。"""
    try:
        # 查詢字串中未編碼的 + 會變成空白
        return base64.b64decode(exam.replace(" ", "+"), validate=True).decode("utf-8")
    except ValueError:
        return exam


@router.get("/merit_demerit", summary="展示獎懲紀錄")
async def get_merit_demerit(school_name: str, _cookie: str = Depends(require_cookie_header)):
    return success(load("merit_demerit"))


@router.get("/attendance", summary="展示出缺紀錄")
async def get_attendance(school_name: str, _cookie: str = Depends(require_cookie_header)):
    return success(load("attendance"))


@router.get("/curriculum", summary="展示課表（含早自習、午休、週六節次）")
async def get_curriculum(school_name: str, _cookie: str = Depends(require_cookie_header)):
    return success(load("curriculum"))


@router.get("/exam_menu", summary="展示考試選單")
async def get_exam_menu(school_name: str, _cookie: str = Depends(require_cookie_header)):
    return success(load("exam_menu"))


@router.get("/exam_results", summary="展示考試成績")
async def get_exam_results(response: Response, school_name: str,
                           exam: str = Query(..., description="exam_menu 回傳的 url 值（例如 115:1:1），可為原始值或其 base64"),
                           _cookie: str = Depends(require_cookie_header)):
    result = load("exam_results").get(decode_exam(exam))
    return success(result) if result else not_found(response, "Exam results are not published or unavailable.")


@router.get("/semester_scores", summary="展示一個年級的上下學期成績")
async def get_semester_scores(response: Response, school_name: str,
                              semester: int = Query(1, ge=1, le=5, description="年級：1～5"),
                              _cookie: str = Depends(require_cookie_header)):
    # 展示學生目前三年級，四、五年級回傳 404 以展示尚無資料的狀態
    result = load("semester_scores").get(str(semester))
    return success(result) if result else not_found(response, "No records for this grade.")


@router.post("/login", summary="模擬登入，回傳 Cookie")
async def login(response: Response):
    response.set_cookie(key="sessionid", value="fake-session-id-for-demo5", httponly=True, max_age=3600)
    return "done"


@router.get("/login", summary="模擬登入")
async def login_page(request: Request):
    return render_page(request, "login.html", "login")
