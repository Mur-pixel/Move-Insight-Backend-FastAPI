import json,asyncio
from typing import Literal,Annotated
from fastapi import FastAPI,APIRouter,Query,Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse,StreamingResponse
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel,Field
from starlette.concurrency import run_in_threadpool
from .config import settings
from .models import Input,Plan,Question,Result
from .data import sample,select
from .statistics import analyze,interpret
from . import public,live
from . import simulation,research,news,reports,external

from pathlib import Path
from fastapi.staticfiles import StaticFiles
from fastapi.openapi.docs import get_swagger_ui_html


class ErrorResponse(BaseModel):
    error:str


assets=Path(__file__).resolve().parents[1]/"data/swagger"
app=FastAPI(title="MOVE INSIGHT",version="1.0",docs_url=None if assets.is_dir() else "/docs")
if assets.is_dir():
    app.mount("/swagger",StaticFiles(directory=assets),name="swagger")

    @app.get("/docs",include_in_schema=False)
    def docs():
        return get_swagger_ui_html(openapi_url="/openapi.json",title="MOVE INSIGHT API",
            swagger_js_url="/swagger/swagger-ui-bundle.js",swagger_css_url="/swagger/swagger-ui.css",
            swagger_favicon_url="/swagger/favicon-32x32.png",swagger_ui_parameters={"validatorUrl":None})

api=APIRouter(prefix="/api/v1",responses={n:{"model":ErrorResponse} for n in (422,500,503)})
app.add_middleware(CORSMiddleware,allow_origins=[settings.frontend_url],allow_methods=["GET","POST"],allow_headers=["Content-Type","X-Demo"])


def failure(message,status=422):
    return JSONResponse({"error":message},status_code=status)


@app.exception_handler(RequestValidationError)
async def invalid(request,exc):
    return failure("요청 값을 확인하세요 · "+", ".join(str(e["loc"][-1]) for e in exc.errors()))


@app.exception_handler(public.ServiceError)
async def unavailable(request,exc):
    return failure(str(exc),503)


@app.exception_handler(ValueError)
async def bad_value(request,exc):
    return failure(str(exc))


@app.middleware("http")
async def mode(request:Request,call_next):
    m=request.state.mode="demo" if request.headers.get("X-Demo")=="1" else settings.app_mode
    path=request.url.path
    error=external.status_error(m)
    if request.method!="OPTIONS" and path.startswith("/api/v1/") and not path.endswith(("/status","/health","/mcp/tools","/mcp/execute")):
        if error:return failure(error,503)
        if m=="live" and path.startswith(("/api/v1/research/", "/api/v1/simulations/", "/api/v1/newsroom/", "/api/v1/synthetic/analyze")):
            return failure("이 기능은 DEMO 전용입니다. X-Demo: 1로 별도 요청하세요.",503)
        if m=="live" and path.startswith("/api/v1/verification/"):
            if not request.client or request.client.host not in {"127.0.0.1","::1"}:
                return failure("진위여부는 로컬에서만 조회할 수 있습니다.",403)
            if request.headers.get("origin") not in {None,settings.frontend_url,str(request.base_url).rstrip("/")}:
                return failure("허용되지 않은 출처입니다.",403)
    try:return await call_next(request)
    except Exception:return failure("처리 실패 · 입력 조건과 서버 환경을 확인하세요.",500)


@api.get("/health")
def health()->dict[str,str]:return {"status":"ok"}


@api.get("/config/status")
def status(request:Request)->dict[str,str]:
    if request.state.mode=="live":
        missing=[]
        for service in public.SERVICES:
            try:public.connection(service)
            except public.ServiceError:missing.append(service)
        return {"mode":"live","month":settings.ts_month,"openai":"on" if settings.live_openai else "off",
                "error":("설정 확인 필요 " + ", ".join(missing)) if missing else ""}
    return {"mode":request.state.mode,"error":external.status_error(request.state.mode)}


Month = Annotated[str,Field(pattern=r"^20[0-9]{2}(0[1-9]|1[0-2])$")]


class StatisticsQuery(Plan):
    month:Month|None=None


class FilterQuery(Input):
    month:Month|None=None


@api.get("/statistics/summary")
@api.get("/statistics/regions")
@api.get("/statistics/drivers")
async def drivers(f:Annotated[StatisticsQuery,Query()],request:Request)->Result:
    return await statistic(Plan(**f.model_dump(exclude={"month"})),request,f.month)


async def statistic(plan,request,month=None):
    if request.state.mode=="live":
        return await live.analyze(plan,month)
    return await run_in_threadpool(analyze,plan)


@api.get("/statistics/accidents")
async def accidents(f:Annotated[FilterQuery,Query()],request:Request)->Result:
    return await statistic(Plan(**f.model_dump(exclude={"month"}),metric="인명사고 건수"),request,f.month)


@api.get("/statistics/violations")
async def violations(f:Annotated[FilterQuery,Query()],request:Request)->Result:
    metric="위반 건수" if request.state.mode=="live" else "위반 경험자"
    return await statistic(Plan(**f.model_dump(exclude={"month"}),metric=metric),request,f.month)


@api.get("/ts/statistics/{operation}")
async def raw_stats(operation:public.OPERATIONS,request:Request,
                    statsYm:Annotated[str|None,Query(pattern=r"^20[0-9]{2}(0[1-9]|1[0-2])$")]=None,
                    pageNo:Annotated[int,Query(ge=1)]=1,numOfRows:Annotated[int,Query(ge=1,le=1000)]=20,
                    stdgCtpvCd:Annotated[str|None,Query(pattern="^[0-9]{2}$")]=None,
                    tpbizCd:Annotated[str|None,Query(pattern="^[0-9]{3}$")]=None)->dict:
    if request.state.mode!="live":
        return failure("공단 원자료는 LIVE에서만 조회합니다.",503)
    params={k:v for k,v in {"stdgCtpvCd":stdgCtpvCd,"tpbizCd":tpbizCd}.items() if v}
    return await public.fetch("stats",operation,statsYm=statsYm or settings.ts_month,
                              pageNo=pageNo,numOfRows=numOfRows,**params)


async def answer(q,mode):
    p=interpret(q)
    if mode=="live":
        if "위반" in q.question and p.metric=="위반 경험자" and "경험" not in q.question:
            p.metric="위반 건수"
        for job in public.JOBS:
            if job in q.question and len(job)>len(p.job):
                p.job=job
        if "전남광주" in q.question:
            p.regions=[r for r in p.regions if r not in ("전남","광주")]+["전남광주"]
        if "위반 경험" in q.question:
            raise ValueError("위반 경험자 중복을 제거할 수 없습니다. 위반 건수로 조회하세요.")
        result=await live.analyze(p)
        if settings.live_openai and result.metrics["지표값"] != "-":
            try:
                result.insights.append(await external.explain(result))
                result.tools.append("OpenAI 해석")
            except ValueError as exc:
                result.insights.append(str(exc))
        return result
    if mode=="hybrid":
        ai=await external.plan(q)
        p.metric,p.group=ai.metric,ai.group
        if ai.regions:p.regions=ai.regions
    result=await run_in_threadpool(analyze,p,q.deep)
    if mode=="hybrid":
        result.insights.append(await external.explain(result))
        result.tools+=["OpenAI 계획 및 해석"]
    return result


@api.post("/chat")
async def chat(q:Question,request:Request)->Result:return await answer(q,request.state.mode)


@api.post("/chat/stream",response_class=StreamingResponse,responses={200:{"content":{"text/event-stream":{}}}})
async def stream(q:Question,request:Request):
    async def events():
        yield 'data: {"status":"질문 조건 확인 및 통계 조회 중"}\n\n'
        try:
            r=await answer(q,request.state.mode)
            for i in range(0,len(r.summary),20):
                yield "data: "+json.dumps({"text":r.summary[i:i+20]})+"\n\n"
                await asyncio.sleep(0.025)
            yield "data: "+r.model_dump_json()+"\n\n"
        except ValueError as e:yield "data: "+json.dumps({"error":str(e)})+"\n\n"
    return StreamingResponse(events(),media_type="text/event-stream")


api.post("/simulations/budget")(simulation.budget)
api.post("/simulations/workforce")(simulation.workforce)
api.post("/research/design")(research.design)


@api.post("/research/execute")
async def execute(f:research.Study,request:Request)->Result:
    r=await run_in_threadpool(research.execute,f)
    if request.state.mode=="hybrid":r.insights.append(await external.explain(r))
    return r


@api.get("/synthetic/columns")
def columns(request:Request)->list[dict]:
    if request.state.mode=="live":
        return [{"이름":v,"설명":k,"유형":"수치" if k.endswith(("Cnt","Nocs")) else "범주"} for k,v in public.SYNTH_COLUMNS.items()]
    d=sample()
    desc="업체소재지 업종 만_나이 나이구간 운전경력(년) 경력구간 인명사고경험 인명사고건수 사상자인원 위반경험 대표위반 교육이수 검사수검 면허종류 신규유입".split()
    return [{"이름":k,"설명":s,"유형":"수치" if d[k].dtype.kind in "ifu" else "범주","결측":int(d[k].isna().sum())} for k,s in zip(d,desc)]


class PreviewPage(BaseModel):
    rows:list[dict]
    total:int
    baseMonth:str|None=None
    dataType:str="DEMO"


class Preview(Input):
    page:int=Query(1,ge=1,le=1000000)


@api.get("/synthetic/preview")
async def preview(f:Annotated[Preview,Query()],request:Request)->PreviewPage:
    if request.state.mode=="live":
        return PreviewPage(**await public.preview(f))
    d=select(f)
    return PreviewPage(rows=d.iloc[(f.page-1)*20:f.page*20].to_dict("records"),total=len(d))


api.post("/synthetic/analyze")(research.pivot)


@api.get("/newsroom/topics")
def topics()->list[str]:return news.TOPICS


@api.post("/newsroom/generate")
async def generate(f:news.Draft,request:Request)->news.Article:
    return await news.compose(f,request.state.mode=="hybrid")


api.post("/newsroom/rewrite")(news.rewrite)
api.post("/newsroom/fact-check")(news.check)
api.post("/reports/generate")(reports.generate)
api.post("/reports/export",response_class=reports.Response,responses={200:{"content":{"application/octet-stream":{}}}})(reports.export)


class Person(BaseModel):
    sample:Literal[0,1,2,3,4]


@api.post("/verification/exam")
@api.post("/verification/education")
async def verification(f:Person|public.Identity,request:Request)->dict[str,str]:
    if request.state.mode=="live":
        if not isinstance(f,public.Identity):
            raise ValueError("LIVE 조회에는 name, brdt, srchYmd, crtfctNo가 필요합니다.")
        result=await public.verify(f,request.url.path.endswith("exam"))
        return JSONResponse(result,headers={"Cache-Control":"no-store"})
    if not isinstance(f,Person):
        raise ValueError("DEMO는 sample만 사용하세요.")
    if f.sample==4:return {"result":"조회 오류"}
    if f.sample==3:return {"result":"확인 불가"}
    exam=request.url.path.endswith("exam")
    return {"result":("미수검" if exam else "미이수") if f.sample==(1 if exam else 2) else "정상"}


class Tool(BaseModel):
    name:str
    params:dict={}


@api.get("/mcp/tools")
async def tools(request:Request)->list[dict]:
    if request.state.mode=="live":return await external.mcp()
    return [{"name":"demo.statistics","schema":Plan.model_json_schema()}]


@api.post("/mcp/execute")
async def invoke(f:Tool,request:Request)->dict:
    if request.state.mode=="live":return await external.mcp(f.name,f.params)
    if f.name!="demo.statistics":raise ValueError("허용되지 않은 도구입니다.")
    try:plan=Plan.model_validate(f.params)
    except ValueError:raise ValueError("도구 파라미터를 확인하세요.") from None
    return analyze(plan).model_dump()


app.include_router(api)
