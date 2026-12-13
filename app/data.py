from functools import lru_cache
import pandas as pd
from .models import AGES,YEARS,JOBS,REGIONS,Input

WEIGHT=10


@lru_cache(maxsize=1)
def sample():
    seed=68
    def rnd():
        nonlocal seed
        seed=seed*16807%2147483647
        return seed/2147483647
    rows=[]
    for i,(r,n) in enumerate(zip(REGIONS,[48,178,153,107,94,123,89,87,695,18,65,78,80,181,148,240,522])):
        for j,b in enumerate(JOBS):
            for _ in range(n*[5,8,11][j]):
                age=min(82,int(27+rnd()*46+[1,8,-2][j]+i%4))
                y=int(rnd()*min(24,age-21))
                edu=int(rnd()>.14)
                v=int(rnd()<.17-.004*y+.07*(1-edu)+j*.02)
                a=int(rnd()<.057-.0016*y+j*.006)
                speed=v and rnd()<.35+j*.14
                exam=int(rnd()>.08)
                injured=a*(1+int(rnd()<.3))
                incoming=int(not y and rnd()<.1)
                license="1종 대형" if j==0 else "1종 보통" if rnd()<.72 else "2종 보통"
                rows.append((r,b,age,AGES[sum(age>=x for x in [40,55,65,70,75])],y,YEARS[(y>=3)+(y>=10)],a,a,injured,v,"속도" if speed else "신호" if v else "없음",edu,exam,license,incoming))
    return pd.DataFrame(rows,columns="지역 업종 나이 연령 연차 경력 사고 사고건수 사상자 위반 위반유형 교육 검사 면허 유입".split())


def select(f:Input):
    d=sample()
    for key,val,allowed in zip(["지역","업종","연령","경력"],[f.region,f.job,f.age,f.career],[REGIONS,JOBS,AGES,YEARS]):
        if val=="전체":continue
        if val not in allowed:raise ValueError(key+" 조건을 확인하세요.")
        d=d[d[key]==val]
    if not len(d): raise ValueError("조건에 맞는 표본이 없습니다.")
    return d