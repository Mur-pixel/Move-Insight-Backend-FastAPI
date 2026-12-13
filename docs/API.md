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

## LIVE 공공데이터

로컬 .env에서 APP_MODE=live와 TS_MONTH=202610을 설정합니다. 기준월은 YYYYMM이며 공단의 제공 월에 맞춰 변경하고 서버를 재시작합니다. 서비스별 TS_STATS_API_KEY, TS_SYNTH_API_KEY, TS_AUTH_API_KEY가 비어 있으면 TS_API_SERVICE_KEY를 사용합니다. 키는 백엔드에만 저장합니다. 공개 배포 전에는 사용자 인증 및 호출 한도 관리가 필요합니다.

- [통계 조회](https://www.data.go.kr/data/15179298/openapi.do) 원자료는 GET /ts/statistics/{operation}에서 조회합니다. Swagger에서 11종 중 하나를 선택하세요. 예를 들어 /ts/statistics/getAvgAgeStats?statsYm=202610&pageNo=1&numOfRows=20 경로는 평균 연령 통계 한 페이지를 반환합니다. 시도와 업종 코드는 stdgCtpvCd와 tpbizCd입니다.
- /statistics/drivers, /statistics/regions, /statistics/summary 및 /chat은 PUBLIC 결과를 반환합니다. 예를 들어 /statistics/drivers?region=서울&job=버스 또는 POST /chat 본문 {"question":"서울 버스 종사자 수"}를 사용합니다. 통계 페이지는 최대 1,000행씩 전부 읽고 10분간 메모리에 보관합니다. 여러 업종에 재직하면 중복 집계될 수 있습니다. 비공개(-)와 경력 미분류(없음)는 별도 표시하며 누락값이 있는 합계는 공개값 소계입니다. 해당 비율은 산출하지 않습니다. /statistics/violations는 위반 건수입니다.
- 공단의 버스는 101 코드입니다. 전세버스, 고속버스, 마을버스는 별도 업종입니다. 통계에서 택시와 화물은 각 세부 업종의 합입니다. 전남광주는 통합 코드 12를 사용합니다.
- [합성데이터](https://www.data.go.kr/data/15179306/openapi.do)는 /synthetic/columns와 /synthetic/preview?page=1에서 확인합니다. 한 페이지에 20행이며 시도, 세부 업종, 연령대 필터를 지원합니다. 실제 개인 기록이 아닙니다.
- [진위여부](https://www.data.go.kr/data/15179300/openapi.do)는 로컬에서 POST /verification/exam 또는 /verification/education으로 조회합니다. JSON 본문에 name, brdt, srchYmd, crtfctNo 문자열을 넣습니다. 생년월일과 검색일자는 YYYYMMDD입니다. 권한이 있는 경우에만 사용하세요. 공단에 전달하며 저장하거나 OpenAI에 전송하지 않습니다. Y는 해당 검사 미수검 또는 교육 미이수, N은 해당 없음입니다. 조회 결과가 없으면 확인 불가를 반환합니다. 프록시로 외부에 노출하지 마세요.
- LIVE_OPENAI=true이면 /chat에서 공공 통계 집계 숫자에 대한 해설을 요청합니다. 실패해도 집계 결과는 유지합니다. 기본값 false에서는 규칙으로 질문을 해석하며 OpenAI를 호출하지 않습니다.
- 연구, 시뮬레이션, 뉴스룸, 합성 피벗은 LIVE에서 차단됩니다. 가상 표본을 사용하려면 X-Demo 헤더를 1로 지정합니다. 아래 예시와 데모 분류는 DEMO 기준입니다.

## 예시

```python
import httpx

with httpx.Client(headers={"X-Demo":"1"}, base_url="http://localhost:8000/api/v1/", timeout=60) as api:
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
