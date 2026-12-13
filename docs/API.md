# HTTP API

기준 주소는 http://localhost:8000/api/v1 입니다. [Swagger](http://localhost:8000/docs)와 [생성한 OpenAPI JSON](openapi.json)에서 요청 형식을 확인합니다. 모든 경로는 이 앱의 내부 계약입니다.

GET은 쿼리, POST는 JSON입니다. 성공은 HTTP 200과 경로별 JSON 객체 또는 배열을 사용합니다. 파일은 application/octet-stream, 스트림은 text/event-stream입니다. 입력 오류는 422, 외부 설정 미비는 503, 처리 실패는 500과 error 문자열을 반환합니다. X-Demo 헤더가 1이면 해당 요청에서 DEMO를 명시적으로 선택합니다.

| 메서드 | 경로 | 입력과 결과 |
| --- | --- | --- |
| GET | /health, /config/status | 상태, 모드와 설정 오류 |
| GET | /statistics/summary, /statistics/drivers, /statistics/regions | region, job, age, career, group, metric 필터와 가중 통계 |
| GET | /statistics/accidents, /statistics/violations | 공통 필터, 인명사고 건수 또는 위반 경험자 |
| POST | /chat, /chat/stream | question, deep, 공통 필터. 스트림 이벤트는 status, text, 최종 Result 또는 error |
| GET | /mcp/tools | 도구 이름과 입력 스키마 |
| POST | /mcp/execute | name, params. DEMO는 demo.statistics만 허용 |
| POST | /research/design | question과 필터로 Study 초안 반환 |
| POST | /research/execute | title, x, y, controls, method, 공통 필터로 실제 계산 |
| POST | /simulations/budget | minimum, cost, participation, budget 및 필터 |
| POST | /simulations/workforce | entry, retirement 및 필터 |
| GET | /newsroom/topics | 가상 기사 소재 5개 |
| POST | /newsroom/generate | question, region, job, kind, tone, length, reader, keywords, 선택 result |
| POST | /newsroom/rewrite, /newsroom/fact-check | result, body, 선택 title, action. 수정 본문 또는 errors와 evidence |
| GET | /synthetic/columns, /synthetic/preview | 변수 사전 또는 page(1부터 시작)와 필터, 20행 |
| POST | /synthetic/analyze | x, y, group, 필터로 그룹별 산술평균 피벗 |
| POST | /verification/exam, /verification/education | sample 0~4 가상 대상 |
| POST | /reports/generate | result와 kind로 body 생성 |
| POST | /reports/export | result, body, chart, format으로 파일 반환 |

## 예시

```python
import httpx

with httpx.Client(base_url="http://localhost:8000/api/v1/", timeout=60) as api:
    r = api.post("chat", json={"question": "택시기사 100명 중 65세 이상은 몇 명이야?"})
    result = r.raise_for_status().json()
    print(result["summary"])
    doc = api.post("reports/generate", json={"result": result}).raise_for_status().json()
    file = api.post("reports/export", json={
        "result": result, "body": doc["body"], "chart": True, "format": "docx"
    }).raise_for_status()
    with open("move.docx", "wb") as out:
        out.write(file.content)
```

지역은 서울, 경기 등 약칭을 사용하고 전체는 ‘전체’로 보냅니다. 경력은 ‘3년 미만’, ‘3~9년’, ‘10년 이상’입니다. 연령은 ‘40세 미만’, ‘40~54세’, ‘55~64세’, ‘65~69세’, ‘70~74세’, ‘75세 이상’입니다. 인원은 명, 예산은 원, 참여율과 은퇴율은 0~100 사이의 백분율입니다.
