# Kia Data Asset Admin - MockUp UI v2.0

AI 챗봇 데이터 자산화 시스템의 Admin Console MockUp입니다.
**RFP v3.0 제안서 기준 전면 업데이트**

## 프로젝트 구조

```
admin-ui/
├── css/
│   ├── variables.css    # CSS 변수 (Kia 브랜드 컬러, 타이포그래피)
│   ├── base.css         # 기본 스타일 (Reset, 타이포그래피)
│   ├── components.css   # UI 컴포넌트 (버튼, 카드, 폼, 테이블 등)
│   └── layout.css       # 레이아웃 (사이드바, 헤더, 그리드)
├── js/
│   ├── app.js           # 메인 애플리케이션 로직
│   └── icons.js         # SVG 아이콘 라이브러리
├── login.html           # 로그인 페이지
├── index.html           # 대시보드 (메인) - RFP 운영지표 8종
├── data-list.html       # 데이터 검색/목록 + NL2SQL 자연어 검색
├── data-detail.html     # 메타데이터 상세/수정
├── upload.html          # 파일 업로드
├── master-table.html    # 마스터 테이블 관리
├── logs.html            # 인제스천 로그 모니터링
├── export.html          # [NEW] 서비스 등록/익스포트 관리
├── metrics.html         # [NEW] 운영지표 상세 대시보드
└── README.md
```

## Admin 3영역 구조 (RFP 3.5.2)

### A. 인제스천 Side
| 메뉴 | 페이지 | 기능 | RFP 근거 |
|------|--------|------|----------|
| 대시보드 | index.html | KPI 대시보드, 운영지표 8종 | RFP 2.1.7 |
| 데이터 관리 | data-list.html | 메타데이터 검색/필터링 + NL2SQL | RFP 2.1.7 a,d |
| 업로드 | upload.html | 드래그앤드롭 파일 업로드 | RFP 2.1.7 a |
| 마스터 테이블 | master-table.html | 12종+α 메타데이터 마스터 CRUD | RFP 2.1.7 b |
| 라벨링 정책 | labeling-policy.html | 유형별 DEFAULT 라벨링 규칙 | RFP 2.1.7 c |

### B. 익스포트 Side
| 메뉴 | 페이지 | 기능 | RFP 근거 |
|------|--------|------|----------|
| 서비스 등록 | export.html | 서비스 등록, API KEY 발급 | RFP 2.1.7 a |
| 익스포트 정책 | export-policy.html | 서비스별 필터 조건 설정 | RFP 2.1.7 b |
| 전송 모니터링 | transfer-logs.html | 전송 성공/실패 로그 | RFP 2.1.7 c |

### C. 시스템 운영
| 메뉴 | 페이지 | 기능 | RFP 근거 |
|------|--------|------|----------|
| 운영지표 | metrics.html | RFP 8종 운영지표 상세 대시보드 | RFP 2.1.8 |
| 로그 모니터링 | logs.html | 파이프라인 로그 | RFP 2.1.7 e |
| 사용자 관리 | users.html | RBAC + ABAC 권한 관리 | RFP 2.1.7 a |
| 설정 | settings.html | 시스템 설정 | - |

## 운영지표 (RFP 3.6)

### 데이터 양
- **저장양 (MB/TB)**: 시스템 내 저장 데이터 총량
- **수집 문서 개수**: 수집한 문서 총 건수
- **전처리 완료 Json 개수**: 전처리 완료한 Json 건수

### 활용성 및 접근성
- **데이터제공률**: 제공 데이터 / 저장 데이터 × 100
- **데이터활용율**: AI챗 로그 기반 RAG 답변 품질 80%+ 비율
- **공통데이터제공률인덱스**: Σ(서비스별 활용율) / AI 서비스 수

### 운영 효율성
- **업로드 자동화율**: 자동 업로드 / 전체 × 100
- **메타라벨링 자동화율**: 자동 라벨링 / 전체 × 100
- **데이터제공 자동화율**: 자동 제공 서비스 / 전체 × 100
- **자동화 인덱스**: (3개 자동화율 평균) × 100

## 주요 신규 기능

### 1. NL2SQL 자연어 검색 (data-list.html)
Gemini 기반 자연어 → SQL 변환 검색

```
예시 쿼리:
- "EV9 안전 기능 관련 문서 중 A등급만 보여줘"
- "인도향 EV FAQ 문서 중 최신 버전만 보여줘"
- "2024년 이후 등록된 비디오 문서 전체"
```

### 2. 서비스 등록/익스포트 관리 (export.html)
- 서비스 등록 폼 (서비스명, 방식 선택: API/Pub-Sub/직접DL)
- API KEY 발급/재발급
- 메타데이터 필터 조건 설정 (지역, 국가, 차종, 보안레벨)
- 전송 이벤트 모니터링

### 3. 운영지표 대시보드 (metrics.html)
- RFP 8종 운영지표 실시간 표시
- 기간 필터 (오늘/7일/30일/90일)
- 자동화 인덱스 강조 표시

## 디자인 시스템

### Kia 브랜드 컬러

| 색상 | HEX | 용도 |
|------|-----|------|
| Midnight Black | #05141F | 사이드바, 다크 배경 |
| Polar White | #FFFFFF | 배경, 카드 |
| Live Red | #C21A30 | Primary, 액센트 |
| Dark Red | #6D2D41 | Secondary |

### 주요 컴포넌트

- **버튼**: Primary, Secondary, Outline, Ghost, Danger
- **폼**: Input, Select, Checkbox, Textarea
- **카드**: 일반 카드, 통계 카드 (수식 표시 지원)
- **테이블**: 정렬 가능, 체크박스 선택, 페이지네이션
- **배지**: Default, Success, Warning, Error, UNKNOWN
- **모달**: 확인 다이얼로그
- **토스트**: 알림 메시지
- **프로그레스 바**: 백분율 시각화

## 사용 방법

1. admin-ui 폴더를 웹 서버에서 서빙
2. login.html에서 로그인 (아무 이메일/비밀번호 입력)
3. 대시보드 및 각 페이지 탐색

### 로컬 테스트

```bash
# Python 간이 서버
cd admin-ui
python -m http.server 8080

# 또는 VS Code Live Server 확장 사용
```

## RFP 기능 매핑 (v3.0)

### P0 (필수 기능)
- ✅ 데이터 검색: data-list.html - 메타데이터 필터링 + NL2SQL
- ✅ 라벨 수정: data-detail.html - UNKNOWN 라벨 수정
- ✅ 업로드: upload.html - 드래그앤드롭

### P1 (권장 기능)
- ✅ 마스터 테이블 관리: master-table.html - 12종+α 메타데이터 CRUD
- ✅ 인제스천 로그: logs.html - 처리 현황 모니터링
- ✅ 익스포트 관리: export.html - 서비스 등록, API KEY 발급

### P2 (운영지표 - RFP 3.6)
- ✅ 데이터 양 3종: index.html, metrics.html
- ✅ 활용성 3종: index.html, metrics.html
- ✅ 운영효율성 4종: index.html, metrics.html
- ✅ 자동화 인덱스: 강조 표시

## 다음 단계 (본 개발)

1. **백엔드 연동**: FastAPI + Cloud Run
2. **데이터베이스**: BigQuery 메타데이터 저장
3. **인증**: Firebase Auth 또는 Kia SSO
4. **실시간 업데이트**: Pub/Sub 연동
5. **NL2SQL 실제 연동**: Gemini API + BigQuery

---

**버전**: 2.0 (MockUp - RFP v3.0 대응)
**작성일**: 2026-02-11
**변경사항**:
- Admin 3영역 구조 반영
- 운영지표 8종 + 자동화인덱스 대시보드
- NL2SQL 자연어 검색 UI
- 익스포트 관리 페이지 추가
- 상세 운영지표 대시보드 추가
