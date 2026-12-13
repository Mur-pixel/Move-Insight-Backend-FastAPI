# Move-Insight-Backend-FastAPI

MOVE INSIGHT · 길 위의 데이터의 독립 FastAPI 저장소입니다. React 소스 없이도 API와 통계 모듈을 실행할 수 있습니다.

## 실행

Python 3.12 기준입니다. Windows에서 start.bat, macOS/Linux에서 bash start.sh를 실행합니다. 새 환경에서 최초 설치 시 인터넷이 필요합니다. 수동 설치는 아래와 같습니다.

```sh
python -m venv .venv
# Windows PowerShell에서는 .venv\Scripts\Activate.ps1 실행
# macOS/Linux에서는 source .venv/bin/activate 실행
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --port 8000
```

[상태 확인](http://localhost:8000/api/v1/health) · [Swagger](http://localhost:8000/docs) · [API 문서](docs/API.md) · [OpenAPI](docs/openapi.json)

## 환경과 데이터

- 기본 DEMO는 키 없이 2026.08 가상 표본 69,744행을 서버 메모리에서 생성합니다. 통계 가중치는 10이며 합성 연구는 가중치를 사용하지 않습니다. 실제 개인 기록이나 공식 통계가 아닙니다.
- .env.example을 .env로 복사해 FRONTEND_URL에 허용할 브라우저 출처를 설정합니다. 기본값은 http://localhost:5173입니다. .env와 data 디렉터리는 Git에서 제외합니다.
- HYBRID는 APP_MODE=hybrid 및 OPENAI_API_KEY와 OPENAI_MODEL이 필요합니다. LIVE 데이터는 기관 명세와 승인 결과 매핑 전까지 차단됩니다. TS_MCP_URL, TS_MCP_TRANSPORT, TS_MCP_API_KEY와 TS_API_BASE_URL, TS_API_SERVICE_KEY는 서버에서만 설정합니다. 실제 외부 연동은 미검증입니다.
- 단일 월 검증은 app/approved.py, 통계와 검정은 app/statistics.py와 app/engine.py, 외부 연결은 app/external.py에서 관리합니다. 승인 자료, 실제 키, 가상환경은 커밋하지 않습니다.

## 검증

가상환경을 활성화한 후 python -m pytest -q 또는 python -m unittest discover -s tests -v로 검사합니다. Swagger UI는 data/swagger에 로컬 자산이 없으면 기본 CDN을 사용합니다.
