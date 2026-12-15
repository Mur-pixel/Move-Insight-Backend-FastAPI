"""Aggregate complete KOTSA pages without imputing suppressed cells."""
from collections import defaultdict
from time import monotonic
from .config import settings
from .models import Result
from .public import ServiceError, fetch, REGION, CAREERS, filters, code

DRIVERS = "getBsnsCrrStats"
VIOLATIONS = "getLwrgVltnTypeStats"
METRICS = {
    "종사자 수": (DRIVERS, ["prctrCnt"], "명"),
    "65세 이상 비율": (DRIVERS, ["prctrCnt"], "%"),
    "70세 이상 비율": (DRIVERS, ["prctrCnt"], "%"),
    "10년 이상 비율": (DRIVERS, ["prctrCnt"], "%"),
    "인명사고 건수": ("getTrfAcdntStats", ["dthAcdntCnt","sriAcdntCnt","sliAcdntCnt"], "건"),
    "사상자 수": ("getTrfAcdntCsltsStats", ["dcsdCnt","sriprCnt","sliprCnt"], "명"),
    "위반 건수": (VIOLATIONS, ["lwrgVltnNocs"], "건"),
    "속도위반": (VIOLATIONS, ["lwrgVltnNocs"], "건"),
    "신호위반": (VIOLATIONS, ["lwrgVltnNocs"], "건"),
}
GROUP = {"지역":"ctpvNm","업종":"tpbizNm","경력":"acmlCrrSctnNm","연령":"agbndNm","위반유형":"lwrgVltnTypeNm"}
_cache = {}


async def pages(op, month, params):
    key = (op, month, tuple(sorted(params.items())))
    cached = _cache.get(key)
    if cached and monotonic() < cached[0]:
        return cached[1]
    rows = []
    for n in range(1, 41):
        page = await fetch("stats", op, statsYm=month, pageNo=n, numOfRows=1000, **params)
        if n == 1:
            total = page["total"]
        if page["total"] != total or len(page["rows"]) != min(1000,total-len(rows)):
            raise ServiceError("통계 페이지가 불완전합니다. 다시 조회하세요.")
        rows.extend(page["rows"])
        if len(rows) == total:
            if len(_cache) >= 6:
                del _cache[min(_cache, key=lambda k: _cache[k][0])]
            _cache[key] = (monotonic()+600, rows)
            return rows
    raise ServiceError("조회 범위를 줄여 주세요.")


async def analyze(p, month=None):
    if p.metric not in METRICS or p.group not in GROUP:
        raise ValueError("LIVE 지원 지표는 " + ", ".join(METRICS))
    op, fields, unit = METRICS[p.metric]
    if (p.group == "경력" or p.career != "전체") and op != DRIVERS:
        raise ValueError("경력은 종사자 통계에서만 지원합니다.")
    if p.group == "위반유형" and op != VIOLATIONS:
        raise ValueError("위반유형은 위반 통계에서만 지원합니다.")
    if p.career != "전체" and p.career not in CAREERS:
        raise ValueError("경력 조건을 확인하세요.")
    params = filters(p.model_copy(update={"job":"전체"})) if p.job in ("택시","화물") else filters(p)
    jobs = {"택시":{"106","107"}, "화물":{"108","109","110"}}.get(p.job)
    regions = {code(REGION,r) for r in p.regions}
    if len(regions)==1 and p.region=="전체":
        params["stdgCtpvCd"] = next(iter(regions))
    if p.metric in ("속도위반","신호위반"):
        params["lwrgVltnTypeCd"] = "502" if p.metric=="속도위반" else "501"
    month = month or settings.ts_month
    records = await pages(op,month,params)
    groups = defaultdict(list)
    selected = []
    try:
        for r in records:
            if any(r[k] != v for k,v in params.items()):
                raise KeyError
            if regions and r["stdgCtpvCd"] not in regions:
                continue
            if jobs and r["tpbizCd"] not in jobs:
                continue
            if p.career!="전체" and r["acmlCrrSctnCd"] not in CAREERS[p.career]:
                continue
            values = [r[f] for f in fields]
            count = sum(int(v) for v in values if v not in ("-","없음"))
            above = False
            if unit == "%":
                if p.metric.startswith("10"):
                    above = r["acmlCrrSctnCd"] == "205"
                else:
                    above = int(p.metric[:2]) <= int(r["agbndCd"]) <= 75
            entry = (count, values.count("-"), count if above else 0, len(values), values.count("없음"))
            groups[r[GROUP[p.group]]].append(entry)
            selected.append(entry)
    except (KeyError, ValueError, TypeError):
        raise ServiceError("통계 응답 열 또는 수치 형식을 확인하세요.") from None
    if not selected:
        raise ValueError("조회 조건에 맞는 공공 통계가 없습니다.")

    def aggregate(items):
        count, missing, numerator, cells, unknown = map(sum, zip(*items))
        if unit == "%":
            value = round(numerator*100/count,2) if count and not (missing or unknown) else "-"
        else:
            value = count if missing + unknown < cells else "-"
        return value, missing, unknown

    rows = []
    for label, entries in groups.items():
        value, missing, unknown = aggregate(entries)
        rows.append({p.group:label,p.metric:value,"비공개 셀":missing,"값 없음":unknown})
    total, hidden, absent = aggregate(selected)
    display = f"{total:,}{unit}" if total != "-" else "산출 불가"
    title = " · ".join([*p.regions, *[v for v in (p.region,p.job,p.age,p.career) if v!="전체"], p.metric])
    note = "공개값 소계" if (hidden or absent) and unit!="%" else "집계"
    date = month[:4]+"."+month[4:]
    limits = ["시도는 업체 소재지 기준입니다. 여러 업종에 재직한 사람은 업종별로 중복될 수 있습니다."]
    if absent:
        limits.append("공단이 경력 미분류를 ‘없음’으로 표시한 셀은 합계에서 제외하며 해당 비율은 산출하지 않습니다.")
    if hidden:
        limits.append("비공개 셀이 포함된 합계는 공개값만 더한 하한입니다. 비공개 셀이 있는 비율은 산출하지 않습니다.")
    return Result(title=title, summary=f"{date} {title} {note} {display} (비공개 셀 {hidden}개, 값 없음 {absent}개)",
                  filters=p.model_dump(), metrics={"지표값":total,"비공개 셀":hidden,"값 없음":absent},
                  tables=[rows], dataType="PUBLIC", baseMonth=date, limitations=limits,
                  sources=[f"한국교통안전공단 운수종사자 통계 · {date} · {op}"],
                  tools=["공공데이터포털 통계 조회"], insights=[note+" 기준입니다."])
