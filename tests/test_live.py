import unittest
from unittest.mock import patch
import httpx
from fastapi.testclient import TestClient
from app.main import app, settings
from app import live, public


class LiveTests(unittest.TestCase):
    def setUp(self):
        live._cache.clear()
        self.addCleanup(live._cache.clear)
        self.enterContext(patch.multiple(settings, app_mode="live", ts_month="202610",
            ts_stats_api_url="", ts_synth_api_url="", ts_auth_api_url="", ts_api_base_url=public.ROOT,
            ts_api_service_key="test%2Bkey", ts_stats_api_key="", ts_auth_api_key="", ts_synth_api_key="",
            live_openai=False))
        self.client = TestClient(app,base_url="http://localhost/api/v1/",client=("127.0.0.1",12345))
        self.send = self.enterContext(patch.object(httpx.AsyncHTTPTransport,"handle_async_request"))

    def respond(self, rows, **extra):
        self.send.return_value=httpx.Response(200,json={"response":{"header":{"resultCode":"00"},
            "body":{"pageNo":1,"totalCount":len(rows),"items":{"item":rows},**extra}}})

    def test_live(self):
        self.respond([dict(statsYm="202610",ctpvNm="서울",prctrCnt=n,acmlCrrSctnCd=c,agbndCd="65")
                      for n,c in [("11","201"),("-","202"),("없음","299")]])
        r=self.client.get("statistics/drivers").json()
        self.assertEqual(r["dataType"],"PUBLIC")
        self.assertEqual(r["metrics"]["지표값"],11)
        self.assertEqual(r["metrics"]["비공개 셀"],1)
        self.assertEqual(self.send.call_args.args[0].url.params["serviceKey"],"test+key")
        self.assertEqual(self.client.post("chat",json={"question":"65세 이상 비율"}).json()["metrics"]["지표값"],"-")
        self.send.assert_awaited_once()

    def test_statistics_month(self):
        self.respond([dict(statsYm="202609",ctpvNm="서울",prctrCnt="12")])
        for route in ("drivers","summary","regions","accidents","violations"):
            path="statistics/"+route
            self.assertEqual(self.client.get(path,params={"month":"202613"}).status_code,422)
        self.send.assert_not_called()
        result=self.client.get("statistics/drivers",params={"month":"202609","group":"지역"})
        self.assertEqual(result.status_code,200,result.text)
        self.assertEqual(result.json()["baseMonth"],"2026.09")
        self.assertEqual(self.send.call_args.args[0].url.params["statsYm"],"202609")

    def test_synthetic(self):
        self.respond([dict.fromkeys(public.SYNTH_COLUMNS,"example")],crtrYm="202610")
        r=self.client.get("synthetic/preview").json()
        self.assertEqual(r["dataType"],"SYNTHETIC")
        self.assertEqual(r["rows"][0]["합성ID"],"example")

    def test_identity(self):
        person=dict(name="가상",brdt="19800101",srchYmd="20261001",crtfctNo="000000")
        path="verification/education"
        self.assertEqual(self.client.post(path,json={**person,"brdt":"19800230"}).status_code,422)
        self.assertEqual(self.client.post(path,json={"sample":1}).status_code,422)
        self.send.assert_not_called()
        self.respond([{"newEduUncmplYn":"N","rfrshEduUncmplYn":"Y"}])
        r=self.client.post(path,json=person)
        self.assertEqual(r.json()["result"],"미이수")
        self.assertNotIn("가상",r.text)
        self.assertEqual(r.headers["cache-control"],"no-store")
        self.send.return_value=httpx.Response(200,json={"header":{"resultCode":"03"}})
        self.assertEqual(self.client.post("verification/exam",json=person).json()["result"],"확인 불가")

    def test_errors(self):
        self.send.return_value=httpx.Response(429,text="secret")
        r=self.client.get("statistics/accidents")
        self.assertEqual(r.status_code,503)
        self.assertNotIn("secret",r.text)
        self.respond([],totalCount=101)
        self.assertEqual(self.client.get("statistics/drivers").status_code,503)
        self.assertEqual(self.client.post("research/execute",json={}).status_code,503)
        with patch.object(settings,"ts_stats_api_url","https://example.org"):
            self.assertEqual(self.client.get("statistics/drivers").status_code,503)

    def test_no_demo_fallback(self):
        self.respond([dict(statsYm="202610",ctpvNm="서울",prctrCnt="10",agbndCd="65")])
        with patch.object(settings,"live_openai",True), patch("app.external.explain",side_effect=ValueError("잔액 부족")):
            r=self.client.post("chat",json={"question":"종사자 수"}).json()
        self.assertEqual(r["dataType"],"PUBLIC")
        self.assertIn("잔액 부족",r["insights"])

    def test_paging(self):
        row=dict(statsYm="202610",ctpvNm="서울",prctrCnt="3")
        def page(n,size):
            return httpx.Response(200,json={"header":{"resultCode":"00"},"body":{
                "items":{"item":[row]*size},"pageNo":n,"totalCount":1001}})
        self.send.side_effect=[page(1,1000),page(2,1)]
        result=self.client.get("statistics/drivers").json()
        self.assertEqual(result["metrics"]["지표값"],3003)
        self.assertEqual(self.send.await_count,2)

    def test_auth_key_override(self):
        self.respond([dict(newInspUnchkdYn="N",spclInspUnchkdYn="Y",qlfcMntnInspUnchkdYn="N")])
        with patch.object(settings,"ts_auth_api_key","override"):
            r=self.client.post("verification/exam",json=dict(name="가상",brdt="19800101",srchYmd="20261001",crtfctNo="000000"))
        self.assertEqual(r.json()["result"],"미수검")
        self.assertEqual(self.send.call_args.args[0].url.params["serviceKey"],"override")
