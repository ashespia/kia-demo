# Design: YouTube Subtitle Extraction (youtube-subtitle)

> Created: 2026-02-03
> Status: Draft
> Phase: Design
> Plan Reference: `docs/01-plan/features/youtube-subtitle.plan.md`

---

## 1. Architecture Overview

### 1.1 High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                              INPUT LAYER                                    │
├─────────────────────────────────────────────────────────────────────────────┤
│  ┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐         │
│  │  Single URL     │    │  Batch URLs     │    │  Google Sheets  │         │
│  │  (CLI --video)  │    │  (ENV VAR)      │    │  (Optional)     │         │
│  └────────┬────────┘    └────────┬────────┘    └────────┬────────┘         │
│           │                      │                      │                   │
│           └──────────────────────┼──────────────────────┘                   │
│                                  ▼                                          │
└─────────────────────────────────────────────────────────────────────────────┘
                                   │
                                   ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                           PROCESSING LAYER                                  │
├─────────────────────────────────────────────────────────────────────────────┤
│  ┌──────────────────────────────────────────────────────────────────────┐  │
│  │                     VideoMetadataGenerator                            │  │
│  │  ┌─────────────────────────────────────────────────────────────────┐ │  │
│  │  │  1. extract_video_id()  →  YouTube URL 파싱                     │ │  │
│  │  │  2. get_video_info()    →  YouTube Data API v3                  │ │  │
│  │  │  3. get_transcript()    →  youtube-transcript-api (기존)        │ │  │
│  │  │  4. transcribe_with_gemini() → Gemini 1.5 Flash (신규)         │ │  │
│  │  └─────────────────────────────────────────────────────────────────┘ │  │
│  └──────────────────────────────────────────────────────────────────────┘  │
│                                  │                                          │
│                                  ▼                                          │
│  ┌──────────────────────────────────────────────────────────────────────┐  │
│  │                      MetadataGenerator                                │  │
│  │  - Gemini 2.5 Flash 기반 메타데이터 라벨링                           │  │
│  │  - RFP 정책 준수 (유형, 출처, 지역, 차종 등)                         │  │
│  └──────────────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────────────┘
                                   │
                                   ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                            OUTPUT LAYER                                     │
├─────────────────────────────────────────────────────────────────────────────┤
│  ┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐         │
│  │  GCS Storage    │    │  CSV Export     │    │  Logging        │         │
│  │  - /parsing/    │    │  - metadata.csv │    │  - success/fail │         │
│  │  - /metadata/   │    │                 │    │  - statistics   │         │
│  └─────────────────┘    └─────────────────┘    └─────────────────┘         │
└─────────────────────────────────────────────────────────────────────────────┘
```

### 1.2 Component Diagram

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                               main.py                                       │
│  - CLI 엔트리포인트                                                         │
│  - --video, --video-batch, --video-sheets 모드                             │
└─────────────────────────────────────────────────────────────────────────────┘
           │
           ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                      video_metadata_generator.py                            │
├─────────────────────────────────────────────────────────────────────────────┤
│  class VideoMetadataGenerator:                                              │
│    ├── extract_video_id(url)           # URL 파싱                          │
│    ├── get_video_info(video_id)        # YouTube Data API v3               │
│    ├── get_transcript(video_id)        # youtube-transcript-api            │
│    ├── transcribe_with_gemini(video_id) # [NEW] Gemini 음성 전사           │
│    ├── has_transcript(video_id)        # [NEW] 자막 존재 확인              │
│    ├── process_video(url)              # 단일 영상 처리                    │
│    └── process_video_batch(urls)       # [NEW] 배치 처리                   │
└─────────────────────────────────────────────────────────────────────────────┘
           │
           ▼
┌──────────────────────────────┐    ┌──────────────────────────────┐
│   metadata_generator.py      │    │   sheets_handler.py [NEW]    │
├──────────────────────────────┤    ├──────────────────────────────┤
│  class MetadataGenerator:    │    │  class SheetsHandler:        │
│    └── generate_metadata()   │    │    ├── read_url_list()       │
│                              │    │    └── update_status()       │
└──────────────────────────────┘    └──────────────────────────────┘
           │                                    │
           └────────────────┬───────────────────┘
                            ▼
┌──────────────────────────────┐    ┌──────────────────────────────┐
│   csv_handler.py             │    │   gcs_utils.py               │
├──────────────────────────────┤    ├──────────────────────────────┤
│  class CSVHandler:           │    │  class GCSHelper:            │
│    ├── create_dataframe()    │    │    ├── upload_from_string()  │
│    └── save_to_gcs()         │    │    └── list_blobs()          │
└──────────────────────────────┘    └──────────────────────────────┘
```

---

## 2. Detailed Design

### 2.1 VideoMetadataGenerator 확장

#### 2.1.1 신규 메서드: `has_transcript()`

```python
def has_transcript(self, video_id: str, languages: tuple = ('ko', 'en')) -> bool:
    """YouTube 영상에 자막이 존재하는지 확인

    Args:
        video_id: YouTube video ID
        languages: 확인할 언어 목록

    Returns:
        bool: 자막 존재 여부
    """
```

**로직:**
1. `YouTubeTranscriptApi.list_transcripts(video_id)` 호출
2. 지정 언어 자막 존재 시 `True` 반환
3. 예외 발생 시 `False` 반환

#### 2.1.2 신규 메서드: `transcribe_with_gemini()`

```python
def transcribe_with_gemini(
    self,
    video_id: str,
    gcs_video_path: Optional[str] = None
) -> str:
    """Gemini 1.5 Flash를 사용하여 YouTube 영상 음성 전사

    Args:
        video_id: YouTube video ID
        gcs_video_path: GCS에 업로드된 영상 경로 (선택)

    Returns:
        str: 전사된 텍스트

    Note:
        - YouTube 영상을 직접 처리할 수 없으므로,
          영상이 GCS에 업로드되어 있어야 함
        - 또는 YouTube 영상 URL을 Gemini에 전달 (지원 여부 확인 필요)
    """
```

**로직:**
1. Vertex AI 초기화
2. `GenerativeModel('gemini-1.5-flash')` 인스턴스 생성
3. 영상 파트 생성 및 프롬프트 구성
4. `generate_content()` 호출
5. 응답 텍스트 반환

**프롬프트:**
```
첨부된 영상의 음성을 정확하게 텍스트로 변환해주세요.
- 모든 말을 그대로 받아 적어주세요 (Verbatim transcription)
- 감탄사, 반복 단어도 포함해주세요
- 문법 교정이나 수정을 하지 마세요
- 한국어와 영어를 구분하여 처리해주세요
```

#### 2.1.3 기존 메서드 수정: `process_video()`

```python
def process_video(
    self,
    youtube_url: str,
    gcs_helper=None,
    save_parsing_path: str = None,
    use_gemini_fallback: bool = True  # [NEW]
) -> Dict:
    """YouTube URL 처리 - 자막 우선, Gemini fallback

    Args:
        youtube_url: YouTube URL
        gcs_helper: GCS 헬퍼 인스턴스
        save_parsing_path: 파싱 결과 저장 경로
        use_gemini_fallback: 자막 없을 때 Gemini 사용 여부

    Returns:
        Dict: 메타데이터
    """
```

**수정된 로직:**
```
1. video_id 추출
2. 영상 정보 조회 (YouTube Data API v3)
3. 자막 추출 시도 (youtube-transcript-api)
4. IF 자막 없음 AND use_gemini_fallback:
   4.1 Gemini 음성 전사 시도
   4.2 전사 결과를 transcript_text로 사용
5. ELSE IF 자막 없음:
   5.1 description을 fallback으로 사용 (기존 로직)
6. 메타데이터 생성
7. GCS 저장
8. 결과 반환
```

#### 2.1.4 신규 메서드: `process_video_batch()`

```python
def process_video_batch(
    self,
    youtube_urls: List[str],
    gcs_helper=None,
    output_bucket: str = None,
    output_path: str = None,
    use_gemini_fallback: bool = True
) -> Tuple[List[Dict], List[Dict]]:
    """다수 YouTube URL 배치 처리

    Args:
        youtube_urls: YouTube URL 리스트
        gcs_helper: GCS 헬퍼 인스턴스
        output_bucket: 출력 버킷
        output_path: 출력 경로
        use_gemini_fallback: Gemini fallback 사용 여부

    Returns:
        Tuple[List[Dict], List[Dict]]: (성공 결과, 실패 결과)
    """
```

**로직:**
```python
results = []
errors = []
for url in tqdm(youtube_urls, desc="Processing videos"):
    try:
        metadata = self.process_video(url, gcs_helper, ...)
        results.append({'url': url, 'metadata': metadata, 'status': 'success'})
    except Exception as e:
        errors.append({'url': url, 'error': str(e), 'status': 'failed'})
        self.logger.error(f"Failed to process {url}: {e}")
return results, errors
```

---

### 2.2 SheetsHandler (신규 모듈)

#### 2.2.1 클래스 설계

```python
# sheets_handler.py (NEW)

from typing import List, Dict, Optional
from googleapiclient.discovery import build
from google.oauth2 import service_account

class SheetsHandler:
    """Google Sheets 연동 핸들러"""

    def __init__(self, credentials_path: Optional[str] = None):
        """초기화

        Args:
            credentials_path: 서비스 계정 JSON 경로
        """
        self.service = self._build_service(credentials_path)

    def _build_service(self, credentials_path: str):
        """Sheets API 서비스 빌드"""
        credentials = service_account.Credentials.from_service_account_file(
            credentials_path,
            scopes=['https://www.googleapis.com/auth/spreadsheets']
        )
        return build('sheets', 'v4', credentials=credentials)

    def read_url_list(
        self,
        spreadsheet_id: str,
        range_name: str = 'Sheet1!A:B'
    ) -> List[Dict]:
        """Sheets에서 URL 리스트 읽기

        Args:
            spreadsheet_id: 스프레드시트 ID
            range_name: 읽을 범위 (예: 'Sheet1!A:B')

        Returns:
            List[Dict]: [{'video_id': ..., 'youtube_url': ...}, ...]
        """

    def update_status(
        self,
        spreadsheet_id: str,
        row_index: int,
        status: str,
        metadata_path: str = None
    ) -> bool:
        """처리 상태 업데이트

        Args:
            spreadsheet_id: 스프레드시트 ID
            row_index: 행 인덱스
            status: 상태 (pending, processing, completed, failed)
            metadata_path: 메타데이터 GCS 경로

        Returns:
            bool: 성공 여부
        """
```

#### 2.2.2 예상 Sheets 구조

| A (video_id) | B (youtube_url) | C (status) | D (processed_at) | E (metadata_path) |
|--------------|-----------------|------------|------------------|-------------------|
| abc123 | https://youtu.be/abc123 | pending | | |
| def456 | https://youtu.be/def456 | completed | 2026-02-03 | gs://bucket/... |

---

### 2.3 main.py 확장

#### 2.3.1 신규 CLI 옵션

```python
parser.add_argument(
    '--video-batch',
    action='store_true',
    help='Process multiple YouTube videos from YOUTUBE_URLS env var (comma-separated)'
)

parser.add_argument(
    '--video-sheets',
    type=str,
    metavar='SPREADSHEET_ID',
    help='Process YouTube videos from Google Sheets'
)

parser.add_argument(
    '--no-gemini-fallback',
    action='store_true',
    help='Disable Gemini transcription fallback for videos without captions'
)
```

#### 2.3.2 신규 처리 함수

```python
def process_video_batch(settings: Settings, logger) -> bool:
    """배치 비디오 처리"""
    urls_str = os.getenv('YOUTUBE_URLS', '')
    urls = [u.strip() for u in urls_str.split(',') if u.strip()]
    # ... 배치 처리 로직

def process_video_from_sheets(settings: Settings, spreadsheet_id: str, logger) -> bool:
    """Sheets에서 URL 읽어 처리"""
    sheets_handler = SheetsHandler()
    url_list = sheets_handler.read_url_list(spreadsheet_id)
    # ... 처리 로직
```

---

### 2.4 환경 변수 설계

#### 2.4.1 기존 환경 변수

| 변수명 | 설명 | 필수 |
|--------|------|------|
| `GCP_PROJECT_ID` | GCP 프로젝트 ID | Yes |
| `GCP_CREDENTIALS_PATH` | 서비스 계정 JSON 경로 | Yes |
| `YOUTUBE_API_KEY` | YouTube Data API 키 | Yes (video mode) |
| `YOUTUBE_URL` | 단일 YouTube URL | Yes (--video) |

#### 2.4.2 신규 환경 변수

| 변수명 | 설명 | 필수 | 기본값 |
|--------|------|------|--------|
| `YOUTUBE_URLS` | 다중 URL (쉼표 구분) | No | - |
| `VERTEX_AI_LOCATION` | Vertex AI 리전 | No | us-central1 |
| `USE_GEMINI_FALLBACK` | Gemini fallback 활성화 | No | true |
| `SHEETS_CREDENTIALS_PATH` | Sheets API 인증 | No | GCP_CREDENTIALS_PATH |

---

## 3. Data Flow

### 3.1 단일 영상 처리 Flow

```
┌──────────────┐
│ YouTube URL  │
└──────┬───────┘
       │
       ▼
┌──────────────────────────────────────────────────────────────┐
│ VideoMetadataGenerator.process_video()                       │
│                                                              │
│  ┌─────────────────────────────────────────────────────────┐ │
│  │ 1. extract_video_id(url)                                │ │
│  │    → "abc123"                                           │ │
│  └─────────────────────────────────────────────────────────┘ │
│                          │                                   │
│                          ▼                                   │
│  ┌─────────────────────────────────────────────────────────┐ │
│  │ 2. get_video_info("abc123")                             │ │
│  │    → {title, description, channel, published_at}        │ │
│  └─────────────────────────────────────────────────────────┘ │
│                          │                                   │
│                          ▼                                   │
│  ┌─────────────────────────────────────────────────────────┐ │
│  │ 3. get_transcript("abc123")                             │ │
│  │    → "자막 텍스트..." OR ""                              │ │
│  └─────────────────────────────────────────────────────────┘ │
│                          │                                   │
│              ┌───────────┴───────────┐                       │
│              │                       │                       │
│        자막 있음                자막 없음                    │
│              │                       │                       │
│              ▼                       ▼                       │
│  ┌─────────────────┐    ┌─────────────────────────────────┐ │
│  │ transcript_text │    │ 4. transcribe_with_gemini()     │ │
│  │ = 자막          │    │    → Gemini 1.5 Flash 음성 전사 │ │
│  └────────┬────────┘    └──────────────┬──────────────────┘ │
│           │                            │                     │
│           └────────────┬───────────────┘                     │
│                        ▼                                     │
│  ┌─────────────────────────────────────────────────────────┐ │
│  │ 5. Build full_text                                      │ │
│  │    [Video Title] + [Channel] + [Published] + [Transcript]│ │
│  └─────────────────────────────────────────────────────────┘ │
│                          │                                   │
│                          ▼                                   │
│  ┌─────────────────────────────────────────────────────────┐ │
│  │ 6. MetadataGenerator.generate_metadata()                │ │
│  │    → Gemini 2.5 Flash 기반 메타데이터 라벨링            │ │
│  └─────────────────────────────────────────────────────────┘ │
│                          │                                   │
│                          ▼                                   │
│  ┌─────────────────────────────────────────────────────────┐ │
│  │ 7. Save to GCS                                          │ │
│  │    - /parsing/{video_id}.txt (자막 텍스트)              │ │
│  │    - /metadata/{video_id}_metadata.csv                  │ │
│  └─────────────────────────────────────────────────────────┘ │
└──────────────────────────────────────────────────────────────┘
       │
       ▼
┌──────────────┐
│   metadata   │
│   Dict       │
└──────────────┘
```

### 3.2 배치 처리 Flow

```
┌───────────────────────────────────────────────────┐
│ Input Sources                                     │
│  - YOUTUBE_URLS env var (comma-separated)         │
│  - Google Sheets (spreadsheet_id)                 │
└───────────────────────┬───────────────────────────┘
                        │
                        ▼
┌───────────────────────────────────────────────────┐
│ URL List: [url1, url2, url3, ...]                │
└───────────────────────┬───────────────────────────┘
                        │
                        ▼
┌───────────────────────────────────────────────────┐
│ for url in tqdm(urls):                           │
│   try:                                           │
│     metadata = process_video(url)                │
│     results.append(success)                      │
│   except:                                        │
│     errors.append(failure)                       │
└───────────────────────┬───────────────────────────┘
                        │
                        ▼
┌───────────────────────────────────────────────────┐
│ Aggregate Results                                │
│  - Combined CSV (all metadata)                   │
│  - Error report                                  │
│  - Statistics                                    │
└───────────────────────────────────────────────────┘
```

---

## 4. Error Handling

### 4.1 에러 유형 및 처리

| Error Type | Cause | Handling |
|------------|-------|----------|
| `VideoNotFoundError` | 잘못된 video_id | 로그 기록, 건너뛰기 |
| `TranscriptNotAvailable` | 자막 없음 | Gemini fallback 시도 |
| `QuotaExceeded` | API 쿼터 초과 | 대기 후 재시도, 알림 |
| `GeminiAPIError` | Gemini 호출 실패 | 재시도 3회, fallback to description |
| `GCSUploadError` | GCS 업로드 실패 | 재시도 3회, 로컬 저장 |

### 4.2 재시도 정책

```python
RETRY_CONFIG = {
    'max_retries': 3,
    'base_delay': 1.0,  # seconds
    'max_delay': 30.0,
    'exponential_base': 2
}
```

---

## 5. Output Specification

### 5.1 GCS 저장 구조

```
gs://{output_bucket}/{output_path}/
├── parsing/
│   ├── {video_id_1}.txt          # 자막/전사 텍스트
│   ├── {video_id_2}.txt
│   └── ...
├── metadata/
│   ├── video_{video_id_1}_{timestamp}_metadata.csv
│   └── video_batch_{timestamp}_metadata.csv    # 배치 결과
└── logs/
    └── video_processing_{timestamp}.log        # 처리 로그
```

### 5.2 메타데이터 CSV 컬럼

| Column | Type | Description |
|--------|------|-------------|
| type | string | 브랜드, 차종정보, 고객정보, 기술정보 |
| source | string | YOUTUBE |
| region | string | COMMON, A1, B1 등 |
| country | string | COMMON, Korea, US 등 |
| model | string | COMMON, MQ4 PE 등 |
| xev | string/null | NULL, Hybrid, Plugin-Hybrid |
| year1 | string/null | 시작 연식 |
| year2 | string/null | 종료 연식 |
| language | string | ko-KR, en-US 등 |
| version | string | v1.0.0 |
| updated_at | date | YYYY-MM-DD |
| file_format | string | video, string_link |
| content_summary | string | 요약 (1000자 이내) |

---

## 6. Testing Strategy

### 6.1 단위 테스트

| Test Case | Description |
|-----------|-------------|
| `test_extract_video_id_*` | 다양한 YouTube URL 형식 파싱 |
| `test_has_transcript_true` | 자막 있는 영상 확인 |
| `test_has_transcript_false` | 자막 없는 영상 확인 |
| `test_transcribe_with_gemini` | Gemini 음성 전사 |
| `test_process_video_with_transcript` | 자막 있는 영상 처리 |
| `test_process_video_gemini_fallback` | Gemini fallback 처리 |
| `test_process_video_batch` | 배치 처리 |

### 6.2 통합 테스트

| Test Case | Description |
|-----------|-------------|
| `test_e2e_single_video` | 단일 영상 전체 파이프라인 |
| `test_e2e_batch_processing` | 배치 처리 전체 파이프라인 |
| `test_e2e_sheets_integration` | Sheets 연동 테스트 |
| `test_gcs_output_structure` | GCS 출력 구조 검증 |

### 6.3 테스트 데이터

| Video Type | URL | Has Transcript | Language |
|------------|-----|----------------|----------|
| 자막 있음 (KO) | Kia How-To 채널 | Yes | ko |
| 자막 있음 (EN) | Kia How-To 채널 | Yes | en |
| 자막 없음 | 테스트 영상 | No | - |
| 비공개 영상 | - | Error | - |

---

## 7. Implementation Order

### 7.1 Phase 1: Core 기능 (Day 1-2)

1. [ ] `has_transcript()` 메서드 구현
2. [ ] `transcribe_with_gemini()` 메서드 구현
3. [ ] `process_video()` 수정 - Gemini fallback 통합
4. [ ] 단위 테스트 작성

### 7.2 Phase 2: 배치 처리 (Day 3)

1. [ ] `process_video_batch()` 메서드 구현
2. [ ] `main.py` - `--video-batch` 옵션 추가
3. [ ] 배치 결과 CSV 생성
4. [ ] 에러 리포트 생성

### 7.3 Phase 3: Sheets 연동 (Day 4, Optional)

1. [ ] `sheets_handler.py` 모듈 생성
2. [ ] `read_url_list()` 구현
3. [ ] `update_status()` 구현
4. [ ] `main.py` - `--video-sheets` 옵션 추가

### 7.4 Phase 4: 테스트 및 검증 (Day 5)

1. [ ] 통합 테스트 실행
2. [ ] 실제 영상으로 E2E 테스트
3. [ ] 문서화
4. [ ] Gap 분석 (`/pdca analyze`)

---

## 8. Configuration

### 8.1 settings.py 확장

```python
# 신규 설정
self.vertex_ai_location = os.getenv('VERTEX_AI_LOCATION', 'us-central1')
self.use_gemini_fallback = os.getenv('USE_GEMINI_FALLBACK', 'true').lower() == 'true'
self.gemini_transcription_model = os.getenv('GEMINI_TRANSCRIPTION_MODEL', 'gemini-1.5-flash')
```

### 8.2 env.template 확장

```bash
# YouTube Subtitle Processing
YOUTUBE_URL=                    # Single video URL
YOUTUBE_URLS=                   # Comma-separated URLs for batch
VERTEX_AI_LOCATION=us-central1  # Vertex AI region
USE_GEMINI_FALLBACK=true        # Enable Gemini transcription fallback

# Google Sheets (Optional)
SHEETS_SPREADSHEET_ID=          # Spreadsheet ID for URL list
```

---

## 9. Dependencies

### 9.1 신규 의존성

```
# requirements.txt 추가
google-cloud-aiplatform>=1.135.0  # Vertex AI (이미 있음)
```

### 9.2 의존성 버전 고정

| Package | Current | Required |
|---------|---------|----------|
| google-cloud-aiplatform | >=1.135.0 | >=1.135.0 |
| google-generativeai | >=0.8.0 | >=0.8.0 |
| youtube-transcript-api | 0.6.1 | 0.6.1 |
| google-api-python-client | - | >=2.0.0 |

---

## 10. Appendix

### A. Gemini 음성 전사 프롬프트 (최종)

```
당신은 전문 음성 전사 시스템입니다.
첨부된 영상의 음성을 정확하게 텍스트로 변환해주세요.

규칙:
1. 모든 말을 그대로 받아 적어주세요 (Verbatim transcription)
2. '음', '어', '그'와 같은 감탄사도 포함해주세요
3. 반복되는 단어도 그대로 적어주세요
4. 문법 교정이나 수정을 하지 마세요
5. 한국어와 영어를 구분하여 처리해주세요
6. 알아듣기 어려운 부분은 [inaudible]로 표시해주세요

출력 형식:
순수 텍스트만 출력하세요. 설명이나 주석을 추가하지 마세요.
```

### B. RFP 메타데이터 매핑

| RFP 필드 | 코드 필드 | 자동 라벨링 |
|----------|-----------|-------------|
| 유형 | type | Yes (Gemini) |
| 출처 | source | Yes (YOUTUBE 고정) |
| 지역 | region | Yes (Gemini) |
| 국가 | country | Yes (Gemini) |
| 차종 | model | Yes (Gemini) |
| xEV | xev | Yes (Gemini) |
| 연식1 | year1 | Yes (Gemini) |
| 연식2 | year2 | Yes (Gemini) |
| 언어 | language | Yes (Gemini) |
| 버전 | version | Partial (v1.0.0 기본) |
| 날짜 | updated_at | Yes (published_at 기반) |
| 파일형식 | file_format | Yes (video 고정) |
