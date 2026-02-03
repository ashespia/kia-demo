# Plan: YouTube Subtitle Extraction (youtube-subtitle)

> Created: 2026-02-03
> Status: Draft
> Phase: Plan

---

## 1. Overview

### 1.1 Feature Summary
YouTube 영상에서 자막(음성 텍스트)을 추출하여 AI 챗봇용 RAG 데이터로 활용할 수 있도록 메타데이터와 함께 저장하는 기능

### 1.2 Business Context
- **프로젝트**: Kia x Google Cloud AI 챗봇 대상 자산화 시스템 구축
- **RFP 참조**: 2026.01.19 RFP v2.0
- **타겟 데이터**:
  - How To Video (오너십기술정보팀, LTD)
  - 제품기술PR실 제작 영상

### 1.3 Goals
1. YouTube 영상에서 자막 텍스트 자동 추출
2. RFP 메타데이터 정책에 따른 라벨링 (유형, 출처, 지역, 차종 등)
3. GCS에 원천-메타데이터 쌍으로 저장
4. 기존 자막 없는 영상도 음성 전사로 처리

---

## 2. Requirements

### 2.1 Functional Requirements

| ID | Requirement | Priority | Source |
|----|-------------|----------|--------|
| FR-01 | YouTube URL에서 영상 정보 추출 (제목, 설명, 채널, 게시일) | Must | RFP 2.1.3 |
| FR-02 | 기존 YouTube 자막 추출 (수동 > 자동생성 우선) | Must | 현재 구현됨 |
| FR-03 | 자막 없는 영상의 음성 전사 (Speech-to-Text) | Should | RFP 2.1.1 |
| FR-04 | RFP 메타데이터 정책에 따른 자동 라벨링 | Must | RFP 2.1.2 |
| FR-05 | Google Sheets에서 YouTube URL 리스트 읽기 | Should | 사용자 요청 |
| FR-06 | 배치 처리 (다수 영상 일괄 처리) | Should | RFP 1.2 |
| FR-07 | GCS에 결과 저장 (원천 링크 + 메타데이터 JSON + 파싱 텍스트) | Must | RFP 2.1.4 |

### 2.2 Non-Functional Requirements

| ID | Requirement | Target |
|----|-------------|--------|
| NFR-01 | 처리 정확도 (자막 추출) | 90% 이상 |
| NFR-02 | 처리 시간 (영상당) | 5분 이내 |
| NFR-03 | 지원 언어 | 한국어, 영어 우선 |
| NFR-04 | 에러 처리 | 실패 시 로그 기록 및 재시도 |

### 2.3 Constraints

| Constraint | Description | Impact |
|------------|-------------|--------|
| YouTube ToS | 기아 소유 채널 영상만 처리 | 외부 영상 제외 |
| API 쿼터 | YouTube Data API v3 일일 쿼터 10,000 유닛 | 대량 처리 시 제한 |
| Speech-to-Text 비용 | $0.006/15초 | 비용 모니터링 필요 |
| Gemini 비디오 제한 | 1시간 이하 영상만 처리 가능 | 긴 영상 분할 필요 |

---

## 3. Technical Approach

### 3.1 Selected Approach: Hybrid (방법 1 + 방법 3)

```
┌─────────────────────────────────────────────────────────────┐
│  Input: Google Sheets 또는 직접 URL                          │
└─────────────────────────────────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────┐
│  Step 1: YouTube Data API v3                                │
│  - 영상 정보 조회 (제목, 설명, 채널, 게시일)                  │
│  - 자막 가용성 확인                                          │
└─────────────────────────────────────────────────────────────┘
                           │
              ┌────────────┴────────────┐
              ▼                         ▼
┌──────────────────────┐    ┌──────────────────────┐
│  자막 있음            │    │  자막 없음            │
│  youtube-transcript  │    │  Gemini 1.5 Flash    │
│  -api 사용           │    │  음성 전사 사용       │
└──────────────────────┘    └──────────────────────┘
              │                         │
              └────────────┬────────────┘
                           ▼
┌─────────────────────────────────────────────────────────────┐
│  Step 2: 메타데이터 라벨링 (Gemini 2.5 Flash)               │
│  - 유형, 출처, 지역, 국가, 차종, xEV, 연식, 언어 등          │
└─────────────────────────────────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────┐
│  Step 3: GCS 저장                                           │
│  - 원천: YouTube URL (string_link)                          │
│  - 메타데이터: JSON                                          │
│  - 파싱 데이터: 자막 텍스트 (.txt)                           │
│  - 결과 CSV: 메타데이터 요약                                 │
└─────────────────────────────────────────────────────────────┘
```

### 3.2 Why This Approach?

| 대안 | 장점 | 단점 | 선택 여부 |
|------|------|------|----------|
| **방법 1: youtube-transcript-api** | 빠름, 무료, 정확한 타임스탬프 | 자막 없는 영상 불가 | ✅ 자막 있을 때 |
| **방법 2: yt-dlp + Speech-to-Text** | 정확한 STT | YouTube ToS 위반 가능, 다운로드 필요 | ❌ 제외 |
| **방법 3: Gemini 1.5 Flash** | 다운로드 불필요, 컨텍스트 이해 | 비용, 1시간 제한 | ✅ 자막 없을 때 |

### 3.3 Technology Stack

| Component | Technology | Version |
|-----------|------------|---------|
| YouTube 정보 조회 | YouTube Data API v3 | - |
| 자막 추출 (기존) | youtube-transcript-api | 0.6.1 |
| 음성 전사 (신규) | Vertex AI Gemini 1.5 Flash | - |
| 메타데이터 생성 | Gemini 2.5 Flash | - |
| 저장소 | Google Cloud Storage | - |
| Sheets 연동 (선택) | Google Sheets API v4 | - |

---

## 4. Scope

### 4.1 In Scope

- [x] YouTube URL에서 자막 추출 (기존 구현 확장)
- [ ] 자막 없는 영상의 Gemini 기반 음성 전사
- [ ] Google Sheets URL 리스트 읽기 기능
- [ ] 배치 처리 모드 추가
- [ ] RFP 메타데이터 정책 완전 준수
- [ ] 처리 상태 추적 및 로깅

### 4.2 Out of Scope

- YouTube 영상 다운로드 (ToS 준수)
- 실시간 스트리밍 처리
- 타임스탬프 포함 SRT/VTT 생성 (RAG용 텍스트만 필요)
- 외부 채널 영상 처리

---

## 5. Risks & Mitigations

| Risk | Probability | Impact | Mitigation |
|------|-------------|--------|------------|
| 자막 없는 영상 비율 높음 | Medium | High | Gemini 전사 fallback 구현 |
| API 쿼터 초과 | Low | Medium | 쿼터 모니터링, 배치 스케줄링 |
| 음성 전사 정확도 낮음 | Medium | Medium | 수동 검토 프로세스 추가 |
| Gemini 비용 증가 | Medium | Low | 비용 모니터링 대시보드 |

---

## 6. Success Criteria

| Criteria | Target | Measurement |
|----------|--------|-------------|
| 자막 추출 성공률 | 95% 이상 | 처리 성공 / 전체 영상 |
| 메타데이터 정확도 | 90% 이상 | 사람 검토 샘플링 |
| 처리 시간 | 영상당 5분 이내 | 평균 처리 시간 |
| 배치 처리 안정성 | 100건 연속 처리 | 에러 없이 완료 |

---

## 7. Dependencies

### 7.1 Internal Dependencies
- `video_metadata_generator.py` - 기존 YouTube 처리 로직
- `metadata_generator.py` - Gemini 메타데이터 생성
- `csv_handler.py` - CSV 출력
- `gcs_utils.py` - GCS 저장

### 7.2 External Dependencies
- YouTube Data API v3 (API Key 필요)
- Vertex AI Gemini API (GCP 프로젝트 필요)
- Google Sheets API v4 (선택, OAuth 또는 서비스 계정 필요)

---

## 8. Timeline Estimate

| Phase | Tasks | Effort |
|-------|-------|--------|
| Design | 상세 설계 문서 작성 | 1일 |
| Implement | Gemini 음성 전사 통합 | 2일 |
| Implement | Sheets 연동 (선택) | 1일 |
| Implement | 배치 처리 모드 | 1일 |
| Test | 단위 테스트 + 통합 테스트 | 1일 |
| **Total** | | **5-6일** |

---

## 9. Stakeholders

| Role | Responsibility |
|------|----------------|
| AI CX팀 | 요구사항 정의, 결과 검증 |
| 오너십기술정보팀 | How To Video 제공 |
| 제품기술PR실 | 제작 영상 제공 |
| 개발팀 | 구현 및 배포 |

---

## 10. Next Steps

1. [ ] 이 Plan 문서 검토 및 승인
2. [ ] `/pdca design youtube-subtitle` 실행하여 상세 설계 작성
3. [ ] 구현 시작

---

## Appendix

### A. RFP 참조 섹션
- 2.1.1 데이터 종류 - 1st 타겟 데이터 (How To Video, 제품기술PR실 제작 영상)
- 2.1.2 데이터 라벨링 정책
- 2.1.3 라벨링 예시 (how to video)
- 2.1.4 데이터 저장 예시

### B. 기존 코드 참조
- `video_metadata_generator.py` - 현재 YouTube 자막 처리 로직
- `test_youtube_transcript_api.py` - Gemini 음성 전사 테스트 코드
