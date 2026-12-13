import unittest,io,zipfile
from unittest.mock import patch
from fastapi.testclient import TestClient
from app.main import app,settings
from app.data import sample
from app.models import REGIONS

client=TestClient(app,headers={"X-Demo":"1"})
url="/api/v1"


class TestDemo(unittest.TestCase):
    def post(self,path,**params):
        r=client.post(url+path,json=params)
        self.assertEqual(r.status_code,200,r.text[:200])
        return r.json()

    def test_routes(self):
        self.assertEqual(client.get("/docs").status_code,200)
        self.assertEqual(len(app.openapi()["paths"]),27)
        for path in app.openapi()["paths"]:
            if path.startswith("/api/v1/ts/"):continue
            if "get" in app.openapi()["paths"][path]:
                self.assertEqual(client.get(path).status_code,200,path)

    def test_provider(self):
        d=sample()
        self.assertFalse(d.isna().any().any())
        self.assertEqual(len(d),69744)
        self.assertEqual(set(d.지역),set(REGIONS))
        self.assertTrue((d.사상자>=d.사고건수).all())
        for group in ["지역","업종","경력","연령"]:
            result=client.get(url+"/statistics/drivers",params={"group":group}).json()
            self.assertEqual(sum(x["종사자 수"] for x in result["tables"][0]),len(d)*10)
        self.assertEqual(client.get(url+"/statistics/regions?region=invalid").status_code,422)
        self.assertEqual(client.get(url+"/statistics/summary?metric=a").status_code,422)

    def test_questions(self):
        text="택시기사 100명 중 65세 이상은 몇 명이야?"
        r=self.post("/chat",question=text)
        self.assertEqual(r["metrics"]["분자"],84560)
        self.assertEqual(r["metrics"]["지표값"],round(84560/232480*100,2))
        self.assertEqual(r["tables"],self.post("/chat",question=text)["tables"])
        self.assertIn("data:",client.post(url+"/chat/stream",json={"question":text}).text)
        deep=self.post("/chat",question="고령화 분석",deep=True)
        self.assertEqual(len(deep["tables"][0]),17)
        self.assertIn("인명사고(건)",deep["tables"][0][0])
        self.assertEqual(len(self.post("/chat",question="서울과 부산 비교")["tables"][0]),2)

    def test_modes(self):
        with patch.object(settings,"app_mode","hybrid"),patch.object(settings,"openai_api_key",""):
            self.assertEqual(TestClient(app).get(url+"/statistics/drivers").status_code,503)
            self.assertEqual(client.get(url+"/statistics/drivers").status_code,200)
        with patch.multiple(settings,app_mode="live",ts_stats_api_key="",ts_api_service_key=""):
            self.assertEqual(TestClient(app).post(url+"/chat",json={"question":"택시"}).status_code,503)
        self.assertEqual(client.post(url+"/mcp/execute",json={"name":"unknown"}).status_code,422)
        self.assertEqual(self.post("/mcp/execute",name="demo.statistics")["dataType"],"DEMO")

    def test_budget(self):
        for part in [0,37.5,100]:
            result=self.post("/simulations/budget",participation=part)
            m=result["metrics"]
            self.assertEqual(m["대상자"],int((sample().나이>=70).sum())*10)
            self.assertEqual(m["총예산(원)"],m["예상 참여"]*50000)
            for t in result["tables"]:self.assertEqual(sum(x["예산(원)"] for x in t),m["총예산(원)"])
        for f in [{"participation":101},{"cost":0},{"minimum":-1}]:
            self.assertEqual(client.post(url+"/simulations/budget",json=f).status_code,422)
        years=self.post("/simulations/workforce",entry=500,retirement=0)["tables"][0]
        self.assertEqual(years[-1]["인원"],years[0]["인원"]+2500)

    def test_methods(self):
        for method,x,y,controls in [
            ("카이제곱 검정","경력","사고",[]),("기술통계","경력","나이",[]),("빈도분석","업종","사고",[]),
            ("교차분석","교육","위반",[]),("상관관계","연차","나이",[]),("t-test","교육","나이",[]),
            ("로지스틱 회귀","연차","사고",["나이"]),("다중회귀","나이","연차",["교육"]),
            ("군집분석","연차","사고",["나이"]),("변수 중요도","연차","사고",["나이"])]:
            with self.subTest(method=method):
                data=self.post("/research/execute",title="검증",x=x,y=y,method=method,controls=controls)
                self.assertEqual(data["metrics"]["표본"],69744)
                self.assertTrue(len(data["tables"][0]))
                if method=="카이제곱 검정":
                    self.assertAlmostEqual(data["metrics"]["χ²"],149.3351)
                    self.assertLess(data["metrics"]["p"],.001)
        self.assertEqual(client.post(url+"/research/execute",json={"title":"오류","x":"사고"}).status_code,422)

    def test_synthetic(self):
        self.assertEqual(len(client.get(url+"/synthetic/preview").json()["rows"]),20)
        self.assertIn("버스",self.post("/synthetic/analyze",group="업종")["tables"][0][0])
        self.assertEqual(client.post(url+"/verification/exam",json={"sample":6}).status_code,422)
        self.assertEqual(self.post("/verification/education",sample=2)["result"],"미이수")

    def test_articles(self):
        for topic in client.get(url+"/newsroom/topics").json():
            a=self.post("/newsroom/generate",question=topic)
            self.assertEqual(len(a["titles"]),3)
            self.assertFalse(self.post("/newsroom/fact-check",result=a["result"],body=a["body"])["errors"])
            for bad in ["2026.09","역대 최고","서울 40명","사상자 5%"]:
                self.assertTrue(self.post("/newsroom/fact-check",result=a["result"],body=a["body"]+"\n"+bad)["errors"])

    def test_files(self):
        r=self.post("/chat",question="65세 이상 택시")
        body=self.post("/reports/generate",result=r)["body"]
        for ext,magic in {"docx":b"PK","xlsx":b"PK","pptx":b"PK","pdf":b"%PDF","txt":bytes.fromhex("EF BB BF"),"csv":bytes.fromhex("EF BB BF")}.items():
            res=client.post(url+"/reports/export",json={"result":r,"body":body,"format":ext,"chart":True})
            self.assertEqual(res.status_code,200,ext)
            self.assertTrue(res.content.startswith(magic),ext)
            if magic==b"PK":self.assertIsNone(zipfile.ZipFile(io.BytesIO(res.content)).testzip())
