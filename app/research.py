from pathlib import Path
import json,subprocess
from pydantic import Field
from .models import Input,Result,Question
from .data import select,sample


class Study(Input):
    title:str=Field(min_length=1,max_length=500)
    x:str="경력"
    y:str="사고"
    controls:list[str]=Field(default_factory=list,max_length=5)
    method:str="카이제곱 검정"


def design(q:Question)->Study:
    s=q.question
    f=q.model_dump(exclude={"question","deep"})
    for job in ["택시","버스","화물"]:
        if job in s:f["job"]=job
    if "교육" in s:return Study(title=s,x="교육",y="위반",**f)
    if "업종" in s:
        if "동일 연령" in s and f["age"]=="전체":f["age"]="55~64세"
        return Study(title=s,x="업종",**f)
    if "고령" in s or "65세" in s:return Study(title=s,x="연령",**f)
    if "변수" in s:return Study(title=s,x="연차",controls=["나이"],method="로지스틱 회귀",**f)
    return Study(title=s,**f)


def execute(f:Study)->Result:
    d=select(f)
    fields=[f.x,f.y,*f.controls]
    if not set(fields)<=set(d.columns):raise ValueError("변수 이름을 확인하세요.")
    if f.controls and f.method not in ["로지스틱 회귀","다중회귀","군집분석","변수 중요도"]:
        raise ValueError("통제변수는 회귀, 군집, 중요도 분석에서만 지원합니다.")
    args=[f.x,f.y,f.method,f.controls]
    engine=Path(__file__).with_name("engine.py")
    try:
        from .engine import calculate
    except ImportError:
        worker=engine.parents[1]/".venv-stats/Scripts/python.exe"
        if not worker.exists():raise ValueError("SciPy와 scikit-learn을 설치하세요.")
        request=json.dumps({"csv":d[list(dict.fromkeys(fields))].to_csv(index=False),"args":args})
        run=subprocess.run([worker,"-X","utf8",engine],input=request,text=True,capture_output=True,timeout=60,check=True)
        result=json.loads(run.stdout)
        if isinstance(result,str):raise ValueError(result)
    else:
        result=calculate(d,*args)
    metrics,tables,note=result
    code=engine.read_text(encoding="utf8").split('if __name__')[0]+f"\nfrom app.data import select\nfrom app.models import Input\nd=select(Input(**{f.model_dump(include=set(Input.model_fields))!r}))\nprint(calculate(d,*{args!r}))"
    best=max(tables[0],key=lambda row:list(row.values())[1])
    description=" · ".join(f"{k} {v}" for k,v in list(best.items())[:2])
    return Result(title=f.title,type="RESEARCH",summary=f"{f.method} · 표본 {len(d):,}건. {note} 비교표 최댓값은 {description}입니다.",filters=f.model_dump(),metrics=metrics,tables=tables,insights=["표본 단위 분석 · 가중치 미적용. 독립 표본을 가정합니다.","후속 연구 · 업종과 연령을 통제해도 관계가 유지되는지 비교하세요."],tools=["단일 월 표본 선택","결측 및 변수 검증",f.method],code=code)


class Pivot(Input):
    x:str="경력"
    y:str="사고"
    group:str="전체"


def pivot(f:Pivot)->Result:
    d=select(f)
    if not {f.x,f.y}<=set(d) or d[f.y].dtype.kind not in "ifu" or (f.group!="전체" and (f.group not in d or d[f.group].nunique()>17 or f.x==f.group)):
        raise ValueError("수치형 Y축과 X축과 다른 범주형 그룹을 선택하세요.")
    rows=[]
    for key,g in d.groupby(f.x):
        row={f.x:str(key),"평균":round(g[f.y].mean(),4),"표본":len(g)}
        if f.group!="전체":row.update({str(k):round(v[f.y].mean(),4) for k,v in g.groupby(f.group)})
        rows.append(row)
    return Result(title=f"{f.x}별 {f.y} 평균",summary=f"표본 {len(d):,}건 · {f.y} 평균 {d[f.y].mean():.4f}",filters=f.model_dump(),metrics={"표본":len(d)},tables=[rows],tools=["그룹별 표본 평균"])