from .models import Plan,Result,Question,REGIONS,JOBS,AGES,YEARS
from .data import select,WEIGHT

METRICS={"종사자 수":"명","65세 이상 비율":"%","70세 이상 비율":"%","10년 이상 비율":"%","인명사고 건수":"건","사상자 수":"명","위반 경험자":"명","유입 인원":"명","사고 경험률":"%","위반 경험률":"%","미이수율":"%","미수검률":"%","속도위반":"건","신호위반":"건"}


def counts(d):
    return [len(d),(d.나이>=65).sum(),(d.나이>=70).sum(),(d.연차>=10).sum(),d.사고건수.sum(),d.사상자.sum(),d.위반.sum(),d.유입.sum(),d.사고.sum(),d.위반.sum(),len(d)-d.교육.sum(),len(d)-d.검사.sum(),(d.위반유형=="속도").sum(),(d.위반유형=="신호").sum()]


def interpret(q:Question):
    s=q.question
    p=Plan(**q.model_dump(include={"region","job","age","career"}))
    if any(word in s for word in ["증가율","감소율","전년","월별","추세","역대"]):raise ValueError("단일 기준월 데이터로 시계열 변화를 판단할 수 없습니다.")
    p.regions=[r for r in REGIONS if r in s]
    if "전국" in s or p.regions:p.region="전체"
    p.job=next((x for x in JOBS if x in s),p.job)
    for key,words in [(5,["사상"]),(12,["속도"]),(13,["신호"]),(9,["위반율","위반 경험"]),(6,["위반"]),(8,["사고율","사고 경험"]),(4,["사고"]),(7,["유입","수급"]),(10,["미이수"]),(11,["미수검"]),(2,["70세"]),(1,["65","고령","100명"]),(3,["10년"])]:
        if any(w in s for w in words):
            p.metric=list(METRICS)[key]
            break
    if "10년" in s and "가장 많은 업종" in s:
        p.career="10년 이상"
        p.metric="종사자 수"
    if "업종" in s and not p.job in JOBS:p.group="업종"
    if "유형" in s and "위반" in s:p.group="위반유형"
    return p


def analyze(p:Plan,deep=False):
    if p.metric not in METRICS or p.group not in ["지역","업종","연령","경력","위반유형"] or not set(p.regions)<=set(REGIONS):
        raise ValueError("지원하지 않는 지표 또는 분류입니다.")
    d=select(p)
    if p.regions:d=d[d.지역.isin(p.regions)]
    if p.group=="위반유형":d=d[d.위반==1]
    if not len(d):raise ValueError("해당 표본이 없습니다.")
    if deep and d.isna().any().any():raise ValueError("필수 변수에 결측이 있습니다.")
    idx=list(METRICS).index(p.metric)
    unit=METRICS[p.metric]
    def row(k,g):
        c=counts(g)
        num=int(c[idx])
        value=round(100*num/len(g),2) if unit=="%" else num*WEIGHT
        record={p.group:k,p.metric:value,"대상(명)":len(g)*WEIGHT,"표본":len(g)}
        if deep:record.update({"65세 이상(%)":round(100*c[1]/len(g),2),"인명사고(건)":int(c[4])*WEIGHT,"위반 경험(명)":int(c[6])*WEIGHT})
        return record
    rows=sorted([row(k,g) for k,g in d.groupby(p.group)],key=lambda x:-x[p.metric])
    top=rows[0]
    c=counts(d)
    n=len(d)*WEIGHT
    num=int(c[idx])*WEIGHT
    total=row("",d)[p.metric]
    context=" ".join(["·".join(p.regions) or ("전국" if p.region=="전체" else p.region)]+[x for x in [p.job,p.age,p.career] if x!="전체"])
    title=f"{context} {p.metric}"
    summary=f"{title} · {total:,}{unit}입니다."
    if unit=="%":summary+=f" {n:,}명 중 {num:,}명으로, 100명 중 약 {int(total+.5)}명입니다."
    if len(rows)>1:summary+=f" {top[p.group]}에서 {top[p.metric]:,}{unit}로 가장 높습니다."
    if len(rows)==2:summary+=f" {rows[1][p.group]}은 {rows[1][p.metric]:,}{unit}입니다."
    metrics={"종사자(명)":n,"65세 이상(%)":round(100*c[1]/len(d),2),"10년 이상(%)":round(100*c[3]/len(d),2),"인명사고(건)":int(c[4])*WEIGHT,"표본":len(d),"지표값":total,"분자":num}
    insights=[f"{num:,} ÷ {n:,} × 100 = {total}%" if unit=="%" else f"표본 합계 {num//10:,} × 가중치 10 = {num:,}{unit}"]
    if deep:
        high=[str(r[p.group]) for r in rows if r[p.metric]>total] if unit=="%" else [str(r[p.group]) for r in rows[:3]]
        insights+=["우선 검토 후보 · "+(" · ".join(high[:3]) or "비교 집단 없음")+(" (선택 범위 전체 비율 초과 순)" if unit=="%" else " (집계 상위 순)"),"지역별 교육 접근성과 운행 거리 자료를 추가로 검토하세요. 고령 비중과 전체 사고 건수로 고령자의 사고 위험을 판단할 수 없습니다."]
    return Result(title=title,summary=summary,filters=p.model_dump(),metrics=metrics,tables=[rows],charts=[{"group":p.group,"metric":p.metric,"unit":unit}],insights=insights,type="DEEP_RESEARCH" if deep else "STATISTICS",tools=["가상 표본 조회","범주 필터","그룹별 가중 집계"]+(["고령·인명사고·위반 비교"] if deep else []))