"""Run with a filtered, single-month pandas DataFrame d. No user code execution."""
import numpy as np
import pandas as pd
from scipy import stats
from sklearn.cluster import KMeans
from sklearn.ensemble import RandomForestClassifier
from sklearn.preprocessing import StandardScaler


def calculate(d,x,y,method,controls):
    cols=[x,*controls]
    if len(set(cols+[y]))!=len(cols)+1:
        raise ValueError("독립·종속·통제 변수를 서로 다르게 지정하세요.")
    d=d[cols+[y]].dropna()
    n=len(d)
    if n<30 or any(d[k].nunique()<2 for k in [x,y]):
        raise ValueError("유효 표본 30건 이상과 변수별 두 가지 이상의 값이 필요합니다.")
    if not pd.api.types.is_numeric_dtype(d[y]):
        raise ValueError("종속변수는 수치형이어야 합니다.")
    binary=set(d[y])=={0,1}
    metrics={"표본":n}
    table=[]
    if d[x].nunique()<=25:
        for key,g in d.groupby(x):
            rate=float(g[y].mean())
            rec={x:str(key),"비율(%)" if binary else "평균":round(rate*(100 if binary else 1),3),"표본":len(g)}
            if binary:
                ci=stats.binomtest(int(g[y].sum()),len(g)).proportion_ci()
                rec.update({"경험·해당":int(g[y].sum()),"미해당":int(len(g)-g[y].sum()),"95% 하한(%)":round(100*ci.low,2),"95% 상한(%)":round(100*ci.high,2)})
            table.append(rec)
    if x=="경력":
        table.sort(key=lambda row:["3년 미만","3~9년","10년 이상"].index(row[x]))
    rows=[]
    note=""
    if method in ["교차분석","카이제곱 검정"]:
        if not binary or not table:raise ValueError("범주형 독립변수와 이진 종속변수를 선택하세요.")
        chi,p,df,e=stats.chi2_contingency(pd.crosstab(d[x],d[y]),correction=False)
        if e.min()<5:raise ValueError("기대빈도가 5 미만인 셀이 있어 검정을 제한합니다.")
        metrics.update({"χ²":round(chi,4),"자유도":df,"p":float(p),"Cramér V":round(float(np.sqrt(chi/n)),5)})
        note="집단 간 관련성이 관찰됩니다." if p<.05 else "관련성을 뒷받침할 근거가 충분하지 않습니다."
        if x=="경력":
            rates=[row["비율(%)"] for row in table]
            trend="경력이 긴 구간일수록 관측 비율이 낮습니다." if all(a>b for a,b in zip(rates,rates[1:])) else "구간별 비율이 일관되게 낮아지지 않습니다."
            note+=" "+" → ".join(f"{r}%" for r in rates)+". "+trend+" 카이제곱 검정은 추세의 방향을 검정하지 않습니다."
    elif method=="기술통계":
        metrics.update({"평균":round(d[y].mean(),4),"표준편차":round(d[y].std(),4),"중앙값":float(d[y].median())})
        rows=[{"구간":str(k),"값":float(v)} for k,v in d[y].describe().items()]
    elif method=="빈도분석":
        rows=[{x:str(k),"빈도":int(v)} for k,v in d[x].value_counts().items()]
    elif method=="상관관계":
        if not pd.api.types.is_numeric_dtype(d[x]):raise ValueError("독립변수를 나이 또는 연차 등 수치형으로 지정하세요.")
        test=stats.pearsonr(d[x],d[y])
        lo,hi=test.confidence_interval()
        metrics.update({"Pearson r":round(float(test.statistic),5),"p":float(test.pvalue),"95% 하한":float(lo),"95% 상한":float(hi)})
        rows=[{"구간":str(k),"평균":float(g[y].mean())} for k,g in d.groupby(x)]
    elif method=="t-test":
        groups=[g[y] for _,g in d.groupby(x)]
        if len(groups)!=2 or min(map(len,groups))<30 or binary or any(g.std()==0 for g in groups):
            raise ValueError("이분형 집단과 연속형 결과, 각 30건 이상 및 분산이 필요합니다.")
        t=stats.ttest_ind(*groups,equal_var=False)
        lo,hi=t.confidence_interval()
        diff=groups[0].mean()-groups[1].mean()
        pooled=np.sqrt(sum((len(g)-1)*g.var() for g in groups)/(n-2))
        metrics["Cohen d"]=float(diff/pooled)
        metrics.update({"Welch t":float(t.statistic),"p":float(t.pvalue),"차이 하한":float(lo),"차이 상한":float(hi)})
    else:
        X=pd.get_dummies(d[cols],drop_first=True,dtype=float).astype(float)
        if method=="군집분석":
            if len(X.drop_duplicates())<3:raise ValueError("서로 다른 입력 조합이 3개 이상 필요합니다.")
            labels=KMeans(n_clusters=3,n_init=5,random_state=68).fit_predict(StandardScaler().fit_transform(X))
            rows=[{"군집":str(k+1),"결과 평균":float(g[y].mean()),"표본":len(g)} for k,g in d.groupby(labels)]
        elif method=="변수 중요도":
            if not binary:raise ValueError("이진 결과가 필요합니다.")
            model=RandomForestClassifier(n_estimators=60,max_depth=7,random_state=68).fit(X,d[y])
            rows=[{"변수":k,"불순도 중요도":float(v)} for k,v in zip(X.columns,model.feature_importances_)]
        elif method in ["로지스틱 회귀","다중회귀"]:
            logistic=method=="로지스틱 회귀"
            if logistic!=binary or (not logistic and not controls):raise ValueError("로지스틱은 이진 결과, 다중회귀는 연속 결과와 통제변수가 필요합니다.")
            X.insert(0,"절편",1.)
            z=X.to_numpy()
            target=d[y].to_numpy()
            if np.linalg.matrix_rank(z)<z.shape[1] or n<=z.shape[1]*10 or (binary and min(d[y].value_counts())<10*z.shape[1]):
                raise ValueError("다중공선성 또는 표본 부족입니다.")
            try:
                import statsmodels.api as sm
                model=(sm.Logit(target,z) if logistic else sm.OLS(target,z)).fit(disp=False)
                if logistic and not model.mle_retvals["converged"]:raise ValueError("모형이 수렴하지 않습니다.")
                b,se,prob=model.params,model.bse,model.pvalues
            except ImportError:
                from scipy.special import expit
                b=np.zeros(z.shape[1])
                if logistic:
                    for _ in range(50):
                        mu=expit(z@b)
                        info=z.T@((mu*(1-mu))[:,None]*z)
                        step=np.linalg.solve(info,z.T@(target-mu))
                        b+=step
                        if np.linalg.norm(step)<1e-7:break
                    else:raise ValueError("모형이 수렴하지 않습니다.")
                    cov=np.linalg.inv(info)
                else:
                    b=np.linalg.lstsq(z,target,rcond=None)[0]
                    cov=np.linalg.inv(z.T@z)*np.sum((target-z@b)**2)/(n-len(b))
                se=np.sqrt(np.diag(cov))
                prob=2*(stats.norm.sf(abs(b/se)) if logistic else stats.t.sf(abs(b/se),n-len(b)))
            if not np.isfinite(prob).all() or max(se)>1000:raise ValueError("추정 불안정으로 결과를 제한합니다.")
            rows=[{"변수":k,"회귀계수":float(v),"p":float(p),"근사 하한":float(v-1.96*s),"근사 상한":float(v+1.96*s)} for k,v,p,s in zip(X.columns,b,prob,se)]
        else:raise ValueError("지원하지 않는 분석입니다.")
    return metrics,[r for r in [rows,table] if r],note


if __name__=="__main__":
    import json,sys,io
    try:
        request=json.load(sys.stdin)
        print(json.dumps(calculate(pd.read_csv(io.StringIO(request["csv"])),*request["args"]),allow_nan=False))
    except Exception as exc:
        print(json.dumps(str(exc) if isinstance(exc,ValueError) else "모형 계산 실패 · 변수 조합을 변경하세요."))