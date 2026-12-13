"""KOTSA public API. Never log request URLs (keys and identity fields)."""
from datetime import datetime, timedelta, timezone
from typing import Literal
from urllib.parse import unquote
import re

import httpx
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .config import settings

ROOT = "https://apis.data.go.kr/B553881"
SERVICES = {"stats": "StatsService", "auth": "AthntService", "synth": "SynthService"}
OPERATIONS = Literal[
    "getBsnsCrrStats", "getTrfAcdntStats", "getTrfAcdntCsltsStats",
    "getLwrgVltnTypeStats", "getLcnsQlfcAdmdspStats", "getAptudInspStats",
    "getSttyEduStats", "getBizVhclRegStats", "getMnpwMvmnStats",
    "getRstHrSbmsnStats", "getAvgAgeStats"
]
REGION = dict(zip("서울 전남광주 부산 대구 인천 대전 울산 세종 경기 강원 충북 충남 전북 경북 경남 제주 미분류".split(),
                  "11 12 26 27 28 30 31 36 41 42 43 44 45 47 48 50 99".split()))
JOBS = dict(zip("버스 전세버스 고속버스 마을버스 특수여객 법인택시 개인택시 일반화물 개별화물 용달화물 미분류".split(),
                "101 102 103 104 105 106 107 108 109 110 199".split()))
AGES = dict(zip("20대 30대 40대 50대 60~64세 65~69세 70~74세 75세이상 미분류".split(),
                "20 30 40 50 60 65 70 75 99".split()))
CAREERS = {"3년 미만": {"201","202"}, "3~9년": {"203","204"}, "10년 이상": {"205"}}


class ServiceError(ValueError):
    pass


def connection(service):
    suffix = SERVICES[service]
    base = settings.ts_api_base_url.rstrip("/") or ROOT
    url = getattr(settings, f"ts_{service}_api_url").rstrip("/") or f"{base}/{suffix}"
    key = getattr(settings, f"ts_{service}_api_key") or settings.ts_api_service_key
    if url != f"{ROOT}/{suffix}" or not key.strip():
        raise ServiceError(f"{suffix} 주소와 인증키를 확인하세요.")
    return url, unquote(key.strip())


async def fetch(service, operation, **params):
    url, key = connection(service)
    query = dict(serviceKey=key, type="json", **params)
    # The high-level httpx client logs query strings at INFO.
    try:
        request = httpx.Request("GET", f"{url}/{operation}", params=query,
                                extensions={"timeout": httpx.Timeout(settings.api_timeout_seconds).as_dict()})
        async with httpx.AsyncHTTPTransport() as transport:
            response = await transport.handle_async_request(request)
            try:
                await response.aread()
            finally:
                await response.aclose()
        if response.status_code in (401, 403):
            raise ServiceError("공공데이터 인증키와 서비스별 활용 승인을 확인하세요.")
        if response.status_code == 429:
            raise ServiceError("공공데이터 호출 한도 초과입니다.")
        if not response.is_success:
            raise ServiceError(f"공공데이터 서버 오류 (HTTP {response.status_code})")
        payload = response.json()
        data = payload.get("response", payload)
        header = data["header"]
        code = str(header["resultCode"])
        if code == "03":
            return {"rows": [], "total": 0}
        if code in ("10", "11"):
            months = re.findall(r"(?<!\d)20\d{2}(?:0[1-9]|1[0-2])(?!\d)", str(header.get("resultMsg"))) if service != "auth" else []
            raise InvalidQuery("공공데이터 조회 조건을 확인하세요." + (" 응답에 표시된 연월 " + ", ".join(months) if months else ""))
        if code != "00":
            raise ServiceError("공공데이터 인증, 승인 상태 또는 호출 한도를 확인하세요.")
        body = data["body"]
        rows = body["items"]["item"]
        if isinstance(rows, dict):
            rows = [rows]
        total = int(body["totalCount"])
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows) or total < len(rows):
            raise KeyError
        if int(body["pageNo"]) != params.get("pageNo", 1):
            raise KeyError
        if service == "stats" and any(r["statsYm"] != params["statsYm"] for r in rows):
            raise KeyError
        if service == "synth" and body["crtrYm"] != params["crtrYm"]:
            raise KeyError
        return {"rows": rows, "total": total}
    except (ServiceError, InvalidQuery):
        raise
    except (httpx.HTTPError, OSError, KeyError, AttributeError, TypeError, ValueError):
        raise ServiceError("공공데이터 연결 또는 응답 형식을 확인하세요.") from None


class InvalidQuery(ValueError):
    pass


def code(mapping, value):
    if value == "전체":
        return None
    if value in mapping:
        return mapping[value]
    if value in mapping.values():
        return value
    raise ValueError("공단 분류를 선택하세요. 선택 가능 항목은 " + ", ".join(mapping))


def filters(f):
    fields = {"stdgCtpvCd": code(REGION, f.region), "tpbizCd": code(JOBS, f.job),
              "agbndCd": code(AGES, f.age.replace(" ", ""))}
    return {k:v for k,v in fields.items() if v}


SYNTH_COLUMNS = {
    "synthId":"합성ID", "ctpvNm":"시도", "tpbizNm":"업종", "agbndNm":"연령대",
    "crrDayCnt":"경력일수", "drvnLcnsKndNm":"면허종류", "anlAcdntNocs":"최근 1년 사고 건수",
    "anlVltnNocs":"최근 1년 위반 건수", "newEduYn":"신규교육 여부", "newInspYn":"신규검사 여부"
}


async def preview(f):
    if f.career != "전체":
        raise ValueError("공단 합성데이터는 경력 필터를 지원하지 않습니다.")
    page = await fetch("synth", "getDrverSynthData", crtrYm=settings.ts_month,
                       pageNo=f.page, numOfRows=20, cols=",".join(list(SYNTH_COLUMNS)[4:]), **filters(f))
    if any(not SYNTH_COLUMNS.keys() <= row.keys() for row in page["rows"]):
        raise ServiceError("합성데이터 열을 확인하세요.")
    return dict(rows=[{v:r[k] for k,v in SYNTH_COLUMNS.items()} for r in page["rows"]],
                total=page["total"], baseMonth=settings.ts_month, dataType="SYNTHETIC")


class Identity(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=100)
    brdt: str = Field(pattern=r"^[0-9]{8}$")
    srchYmd: str = Field(pattern=r"^[0-9]{8}$")
    crtfctNo: str = Field(min_length=1, max_length=50)

    @model_validator(mode="after")
    def dates(self):
        birth, day = [datetime.strptime(v,"%Y%m%d").date() for v in (self.brdt,self.srchYmd)]
        if not birth <= day <= datetime.now(timezone(timedelta(hours=9))).date():
            raise ValueError("검색일자를 확인하세요.")
        return self


async def verify(person, exam):
    op = "getAptudInspUnchkd" if exam else "getSttyEduUncmpl"
    fields = ("newInspUnchkdYn", "spclInspUnchkdYn", "qlfcMntnInspUnchkdYn") if exam else ("newEduUncmplYn","rfrshEduUncmplYn")
    page = await fetch("auth", op, **person.model_dump())
    if not page["total"]:
        return {"result":"확인 불가"}
    if page["total"] != 1 or not page["rows"] or any(page["rows"][0].get(k) not in ("Y","N") for k in fields):
        raise ServiceError("진위여부 응답을 확인하세요.")
    flags = {k:page["rows"][0][k] for k in fields}
    issue = "미수검" if exam else "미이수"
    return {"result":issue if "Y" in flags.values() else "해당 없음", **flags}
