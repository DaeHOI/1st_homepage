# GPU·COMPARE 🖥️

그래픽카드 스펙 & 성능 비교 웹 사이트  
TechPowerUp GPU DB + Nanoreview 크롤링 → PostgreSQL 저장 → Flask + Chart.js 대시보드

---

## 📁 프로젝트 구조

```
gpu-compare/
├── app.py            # Flask 백엔드 (API + HTML 서빙)
├── crawler.py        # 크롤러 (TechPowerUp, Nanoreview)
├── models.py         # SQLAlchemy DB 모델
├── requirements.txt  # Python 패키지
├── .env.example      # 환경변수 예시
└── templates/
    └── index.html    # 프론트엔드 (Chart.js 비교 대시보드)
```

---

## 🚀 실행 방법

### 1. PostgreSQL 준비

```bash
# macOS (Homebrew)
brew install postgresql
brew services start postgresql
createdb gpudb

# Ubuntu/Debian
sudo apt install postgresql
sudo -u postgres createdb gpudb
```

### 2. 환경 설정

```bash
cp .env.example .env
# .env 열어서 DATABASE_URL 수정 (필요 시)
```

### 3. Python 패키지 설치

```bash
pip install -r requirements.txt
```

### 4. 서버 실행

```bash
python app.py
```

브라우저에서 `http://localhost:5000` 열기

### 5. 데이터 수집

- 웹 UI의 **▶ 데이터 수집 시작** 버튼 클릭
- 또는 터미널에서 직접: `python crawler.py`
- 약 80개 GPU, 3~5분 소요

---

## 🔌 API 엔드포인트

| Method | Path | 설명 |
|--------|------|------|
| GET | `/api/gpus` | GPU 목록 (검색/필터/페이지) |
| GET | `/api/gpus/<id>` | GPU 상세 |
| GET | `/api/compare?ids=1,2,3` | 다중 GPU 비교 |
| GET | `/api/stats` | 브랜드별 통계 |
| POST | `/api/crawl` | 크롤링 시작 (백그라운드) |
| GET | `/api/crawl/status` | 크롤링 상태 확인 |

### GPU 목록 쿼리 파라미터

```
q         GPU 이름 검색
brand     NVIDIA / AMD / Intel
min_vram  최소 VRAM (GB)
max_tdp   최대 TDP (W)
sort      name | vram_gb | fp32_tflops | passmark_score | tdp_watt
order     asc | desc
page      페이지 번호 (기본: 1)
per_page  페이지 당 수 (기본: 50, 최대: 200)
```

---

## 🗃️ DB 스키마 (주요 컬럼)

| 컬럼 | 설명 |
|------|------|
| name | GPU 이름 |
| brand | NVIDIA / AMD / Intel |
| architecture | 아키텍처 (예: Ada Lovelace) |
| vram_gb | VRAM 크기 |
| vram_type | GDDR6X, HBM3 등 |
| boost_clock_mhz | 부스트 클럭 |
| tdp_watt | 전력 소비 |
| fp32_tflops | FP32 연산 성능 |
| memory_bandwidth_gbps | 메모리 대역폭 |
| passmark_score | PassMark 벤치마크 |
| time_spy_score | 3DMark Time Spy |

---

## ⚙️ 기술 스택

- **크롤링**: Python `requests` + `BeautifulSoup4`
- **백엔드**: Flask + SQLAlchemy
- **DB**: PostgreSQL
- **프론트엔드**: 순수 HTML/CSS/JS + Chart.js
- **크롤링 소스**: TechPowerUp GPU DB, Nanoreview
