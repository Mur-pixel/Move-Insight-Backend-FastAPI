from typing import Literal, Any
from datetime import datetime, timezone
from uuid import uuid4
from pydantic import BaseModel, Field, ConfigDict

REGIONS="제주 경남 경북 전남 전북 충남 충북 강원 경기 세종 울산 대전 광주 인천 대구 부산 서울".split()
JOBS=["버스","택시","화물"]
AGES=["40세 미만","40~54세","55~64세","65~69세","70~74세","75세 이상"]
YEARS=["3년 미만","3~9년","10년 이상"]
MONTH="2026.08"
LIMIT="실제 개인 기록이 아닌 가상 표본입니다. 원본과 통계적 특성이 다를 수 있으며 탐색용입니다. 인과관계를 단정할 수 없고 정책 적용 전 추가 검증이 필요합니다."


class Input(BaseModel):
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)
    region:str="전체"
    job:str="전체"
    age:str="전체"
    career:str="전체"


class Plan(Input):
    metric:str="종사자 수"
    group:str="지역"
    regions:list[str]=[]


class Question(Input):
    question:str=Field(min_length=1,max_length=500)
    deep:bool=False


class Result(BaseModel):
    id:str=Field(default_factory=lambda:uuid4().hex)
    title:str
    summary:str
    type:Literal["STATISTICS","RESEARCH","SIMULATION","DEEP_RESEARCH"]="STATISTICS"
    dataType:Literal["DEMO","PUBLIC","SYNTHETIC","SIMULATED"]="DEMO"
    baseMonth:str=MONTH
    filters:dict[str,Any]
    metrics:dict[str,float|int|str]
    tables:list[list[dict]]
    charts:list[dict]=[]
    insights:list[str]=[]
    limitations:list[str]=[LIMIT]
    sources:list[str]=["MOVE INSIGHT DEMO · 2026.08 · 업체 소재지 기준"]
    createdAt:datetime=Field(default_factory=lambda:datetime.now(timezone.utc))
    tools:list[str]=[]
    code:str=""