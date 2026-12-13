"""Validation boundary for a future, explicitly approved single-month extract.
The public LIVE endpoints stay disabled until the provider schema has been reviewed.
"""
from pathlib import Path
import hashlib
import re
import pandas as pd
from .models import REGIONS,JOBS,AGES,YEARS


def load_approved(folder:Path, month:str, approved_sha256:str):
    if not re.fullmatch(r"20\d{2}-(0[1-9]|1[0-2])",month):
        raise ValueError("단일 기준월만 지정할 수 있습니다.")
    path=(folder/f"{month}.csv").resolve()
    if path.parent!=folder.resolve() or not approved_sha256:
        raise ValueError("승인 경로와 파일 해시가 필요합니다.")
    with path.open("rb") as file:
        if hashlib.file_digest(file,"sha256").hexdigest()!=approved_sha256:
            raise ValueError("승인 파일과 일치하지 않습니다.")
        file.seek(0)
        d=pd.read_csv(file,dtype={"기준월":str})
    allowed=set("기준월 지역 업종 나이 연령 연차 경력 사고 사고건수 사상자 위반 위반유형 교육 검사 면허 유입".split())
    if set(d)!=allowed or d.empty or d.isna().any().any() or set(d.기준월)!={month}:
        raise ValueError("단일 월 또는 승인된 내부 열 구성을 확인하세요.")
    for k,values in {"지역":REGIONS,"업종":JOBS,"연령":AGES,"경력":YEARS,"위반유형":["속도","신호","없음"],"면허":["1종 대형","1종 보통","2종 보통"]}.items():
        if not d[k].isin(values).all():raise ValueError("분류 확인 필요 · "+k)
    for k in ["교육","검사","사고","위반","유입"]:
        if not d[k].isin([0,1]).all():raise ValueError("이진 값 오류")
    for k in ["나이","연차","사고건수","사상자"]:
        if d[k].dtype.kind not in "iu" or d[k].min()<0:raise ValueError("정수 값 오류")
    return d.drop(columns=["기준월"])
