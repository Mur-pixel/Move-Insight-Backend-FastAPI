from pydantic import Field
from .models import Input,Result
from .data import select,WEIGHT


class Scenario(Input):
    minimum:int=Field(70,ge=0,le=82)
    cost:int=Field(50000,gt=0,le=100000000)
    participation:float=Field(100,ge=0,le=100)
    budget:int=Field(3000000000,ge=0,le=10**14)
    entry:int=Field(10000,ge=0,le=10**7)
    retirement:float=Field(5,ge=0,le=100)


def budget(f:Scenario)->Result:
    d=select(f)
    d=d[d.나이>=f.minimum]
    n=len(d)*WEIGHT
    people=int(n*f.participation/100+.5)
    cost=f.cost*people
    def allocate(k):
        rows=[]
        offset=prev=0
        for key,g in d.groupby(k):
            offset+=len(g)
            now=int(offset*people/len(d)+.5)
            rows.append({k:key,"예산(원)":(now-prev)*f.cost,"참여(명)":now-prev})
            prev=now
        return rows
    return Result(title=f"{f.minimum}세 이상 안전교육 예산",summary=f"대상 {n:,}명 중 {people:,}명 참여 시 {cost:,}원이 필요합니다.",filters=f.model_dump(),type="SIMULATION",
        metrics={"대상자":n,"예상 참여":people,"총예산(원)":cost,"부족(원)":max(0,cost-f.budget),"잔여(원)":max(0,f.budget-cost),"최대 교육 인원":min(n,f.budget//f.cost)},
        tables=[allocate("지역"),allocate("업종")],tools=["교육 대상 필터","참여 인원 반올림","누적 비례 배분"],insights=[f"{people:,}명 × {f.cost:,}원 · 사용자 가정에 따른 계산입니다."])


def workforce(f:Scenario)->Result:
    d=select(f)
    bins={int(k):int(v)*WEIGHT for k,v in d.나이.value_counts().items()}
    rows=[]
    for year in range(6):
        total=sum(bins.values())
        rows.append({"경과":f"{year}년","인원":total,"40세 미만":sum(v for k,v in bins.items() if k<40),"40~64세":sum(v for k,v in bins.items() if 40<=k<65),"65세 이상":sum(v for k,v in bins.items() if k>=65)})
        bins={k+1:v*(1-f.retirement/100) for k,v in bins.items()}
        bins[30]=bins.get(30,0)+f.entry
    for row in rows:
        for k in list(row)[2:]:row[k]=round(row[k])
        row["인원"]=sum(list(row.values())[2:])
    start,end=rows[0]["인원"],rows[-1]["인원"]
    return Result(title="5년 후 인력 구조",summary=f"현재 {start:,}명에서 5년 후 {end:,}명으로 추산됩니다.",type="SIMULATION",filters=f.model_dump(),metrics={"현재":start,"5년 후":end,"현재 대비 부족":max(0,start-end)},tables=[rows],insights=["연령별 동일 은퇴율, 매년 1세 증가, 신규 유입은 30세로 가정합니다. 실제 예측이 아닙니다."],tools=["연령별 코호트 이동"])