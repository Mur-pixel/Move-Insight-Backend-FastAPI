import re
from typing import Literal
from pydantic import BaseModel,Field
from .models import Result,Question,Plan,REGIONS,JOBS
from .statistics import interpret,analyze
from .external import explain

TOPICS=["택시기사 100명 중 65세 이상은 몇 명일까?","운수종사자가 가장 많은 지역은 어디일까?","버스기사의 인력 유입 현황은?","경력 10년 이상 종사자가 가장 많은 업종은?","화물 운수종사자의 주요 법규위반 유형은?"]


class Draft(BaseModel):
    question:str=Field(min_length=1,max_length=500)
    region:str="전체"
    job:str="전체"
    kind:str="데이터 분석 기사"
    tone:str="객관적"
    length:str="보통"
    reader:str="일반 독자"
    keywords:str=""
    result:Result|None=None
    revision:int=0


class Article(BaseModel):
    titles:list[str]
    body:str
    result:Result


def facts(r):
    lines=[f"{r.baseMonth} 기준 · {r.title}"]
    if r.type in ["STATISTICS","DEEP_RESEARCH"] and r.charts:
        group,metric,unit=[r.charts[0][k] for k in ("group","metric","unit")]
        lines.append(f"{r.title} 집계값은 {r.metrics['지표값']:,}{unit}입니다.")
        for row in r.tables[0][:3]:
            lines.append(f"{row[group]}의 {metric} 집계값은 {row[metric]:,}{unit}입니다.")
        if unit=="%":lines.append(f"전체 대상 {r.metrics['종사자(명)']:,}명 중 해당 인원은 {r.metrics['분자']:,}명입니다.")
    else:
        lines.append(r.summary)
        lines.extend(f"{k} · {v}" for k,v in r.metrics.items())
    return lines


async def compose(f:Draft,hybrid:bool)->Article:
    if f.result:r=f.result
    else:
        p=interpret(Question(question=f.question))
        if f.job!="전체":p.job=f.job
        if f.region!="전체":p.region=f.region;p.regions=[]
        r=analyze(p)
    evidence=facts(r)
    titles=[r.title+" 들여다보기",f"{r.title}, 무엇을 보여주나",f"데이터로 읽는 {r.title}",r.title+" 현장 점검",f"{r.title}의 의미와 한계"]
    start=f.revision%len(titles)
    prefix={"보도자료":"배포용 요약","정책 브리핑":"정책 검토 요지","SNS 게시글":"#길위의데이터","카드뉴스":"한눈에 보기","뉴스레터":"이번 호의 데이터"}.get(f.kind,"핵심 지표")
    lines=[f"[DEMO · {f.kind}] {prefix}",evidence[0],evidence[1]]
    if f.length!="짧게":
        if r.charts and r.charts[0].get("unit")=="%":
            lines.append(evidence[-1])
        lines+=evidence[2:4]
        if len(r.tables[0])>1:
            lines.append("비교 집단의 규모가 다르므로 수치와 함께 각 집단의 표본 구성도 살펴봐야 합니다.")
    if f.length=="길게":lines+=[x for x in evidence[4:] if x not in lines]+["지역별 인원 차이와 표본 구성을 함께 확인해야 합니다."]
    if f.tone=="친근하게":lines+=["우리 지역의 분포와 함께 살펴볼까요?"]
    if f.reader=="정책 담당자":lines+=["정책 반영 전 현장 수요를 별도로 검증해야 합니다."]
    if f.keywords:lines.append("주제어 · "+f.keywords[:100])
    if hybrid and not f.result:lines.append(await explain(r,True))
    lines+=["출처 · MOVE INSIGHT DEMO 가상 자료. 단일 월 비교로 추세나 인과관계를 판단할 수 없습니다."]
    return Article(titles=(titles*2)[start:start+3],body="\n\n".join(lines),result=r)


class Review(BaseModel):
    result:Result
    body:str=Field(max_length=30000)
    action:str=""
    title:str=""


class FactCheck(BaseModel):
    errors:list[str]
    evidence:list[str]


def check(f:Review)->FactCheck:
    r=f.result
    if r.type in ["STATISTICS","DEEP_RESEARCH"] and r.charts:
        p=Plan.model_validate({k:v for k,v in r.filters.items() if k in Plan.model_fields})
        r=analyze(p,r.type=="DEEP_RESEARCH")
    evidence=facts(r)
    errors=[]
    if f.title:
        extra=f.title.replace(r.title,"")
        if re.search(r"\d|역대|증가|감소|최고|최저|상승|하락",extra) or any(x in extra for x in REGIONS+JOBS):
            errors.append("제목의 지역·업종·수치 및 추세를 확인하세요.")
    for line in f.body.splitlines():
        if re.search("역대|최고|최저|증가|감소|급등|급락|상승|하락|전년|전월|늘었|줄었",line):
            errors.append("추세 근거 없음 · "+line)
        elif re.search(r"\d",line) and line.strip() not in evidence:
            errors.append("수치·단위·지역·월·지표 원문 대조 필요 · "+line)
    if evidence[0] not in f.body:errors.append("기준월 및 지표 제목을 확인하세요.")
    if evidence[1] not in f.body:errors.append("핵심 수치 근거 문장이 없습니다.")
    return FactCheck(errors=errors,evidence=evidence)


def rewrite(f:Review)->dict[str,str]:
    lines=f.body.splitlines()
    if f.action=="줄이기":body="\n".join([s for s in lines if s][:3]+[lines[-1]])
    elif f.action=="늘리기":body=f.body+"\n"+"\n".join(s for s in facts(f.result) if s not in f.body)+"\n표본 구성과 자료의 한계를 함께 고려해야 합니다."
    else:body=re.sub("[ \\t]+"," ",f.body.replace("것으로 보여집니다","것으로 보입니다").replace("할 수가 있습니다","할 수 있습니다").replace("비교 집단의 규모가 다르므로 수치와 함께 각 집단의 표본 구성도 살펴봐야 합니다.","집단마다 규모가 다릅니다. 수치를 비교할 때는 표본 구성도 확인하세요.")).strip()
    return {"body":body}