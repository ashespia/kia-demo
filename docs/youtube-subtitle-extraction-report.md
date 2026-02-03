# YouTube 자막 추출 방법 비교 분석 보고서

**작성일**: 2026-01-30
**프로젝트**: Kia GCP AI Platform
**목적**: YouTube 자막 추출 서비스 도입을 위한 기술·비용 비교 분석
**필수 요구사항**: 한국어(ko-KR) 지원

---

## 목차

1. [개요](#1-개요)
2. [GCP 네이티브 서비스](#2-gcp-네이티브-서비스)
3. [오픈소스 라이브러리](#3-오픈소스-라이브러리)
4. [외부 상용 API](#4-외부-상용-api)
5. [한국어 지원 서비스 요약](#5-한국어-지원-서비스-요약)
6. [비용 비교표](#6-비용-비교표)
7. [한국어 정확도 벤치마크](#7-한국어-정확도-벤치마크)
8. [의사결정 프레임워크](#8-의사결정-프레임워크)
9. [권장 아키텍처](#9-권장-아키텍처)
10. [최종 권장사항](#10-최종-권장사항)
11. [출처](#11-출처)

---

## 1. 개요

YouTube 영상에서 자막을 추출하는 방법은 크게 두 가지입니다:

| 접근법 | 설명 | 비용 |
|--------|------|------|
| **기존 자막 다운로드** | YouTube에 이미 존재하는 자막(수동/자동생성) 다운로드 | 무료~저비용 |
| **음성→텍스트 변환(STT)** | 오디오를 추출하여 Speech-to-Text로 변환 | 유료 |

**핵심 전략**: 기존 자막이 있으면 먼저 다운로드하고, 없을 경우에만 STT를 사용하는 **하이브리드 접근법**이 가장 경제적입니다.

### 한국어 지원 필터링 결과

조사한 전체 서비스 중 **한국어를 지원하지 않는 서비스**:

| 서비스 | 한국어 지원 | 비고 |
|--------|-----------|------|
| GCP Video Intelligence API (음성 전사) | ❌ en-US만 | 영상 분석은 가능, 음성 전사 불가 |
| AssemblyAI | ❌ | CJK 언어 미지원 |
| Rev.ai | ❌ | CJK 언어 미지원 |

> 위 3개 서비스는 한국어 미지원으로 **본 프로젝트에 부적합**하여 상세 비교에서 제외합니다.

---

## 2. GCP 네이티브 서비스

### 2.1 Google Cloud Speech-to-Text API V2 (권장)

> **공식 문서 확인 결과** (2026-01-30 검색): V2 API에서 한국어(ko-KR)는 chirp, chirp_2, long, short, telephony, telephony_short 모델이 지원됩니다.

#### 가격 (공식 확인)

| 항목 | 가격 |
|------|------|
| **Standard (실시간/배치)** | **$0.016/분** ($0.96/시간) |
| **Dynamic Batch** (최대 24시간 대기) | **$0.004/분** ($0.24/시간) — **75% 할인** |
| **무료 티어** | 월 60분 무료 + 신규 고객 $300 크레딧 |
| **볼륨 할인** | 비공개 (영업팀 문의) |

> **중요**: Chirp 모델(chirp, chirp_2)이 Standard $0.016/분에 포함됩니다. 별도 프리미엄 없음.

#### 한국어(ko-KR) 지원 모델 (공식 문서 확인: 2026-01-30)

| 모델 | 한국어 지원 | 주요 기능 |
|------|-----------|-----------|
| **chirp_2** (최신) | ✅ | USM 기반, 높은 정확도, 자동 구두점, 화자 분리(프리뷰) |
| **chirp** | ✅ | 기본 Chirp 모델 |
| **long** | ✅ | 긴 오디오 최적화, 단어 수준 신뢰도 |
| **short** | ✅ | 짧은 발화 최적화 |
| **telephony** | ✅ | 전화 통화 오디오(8kHz) 최적화 |
| **telephony_short** | ✅ | 짧은 전화 통화 최적화 |

> ⚠️ `chirp_3`는 공식 지원 언어 문서에 존재하지 않습니다. 한국어 최고 모델은 **chirp_2**입니다.
> YouTube 전용 STT 모델은 없습니다. YouTube 오디오를 추출한 뒤 위 모델로 변환합니다.

#### 인프라 추가 비용 (실 운영 시)

| 항목 | 월 예상 비용 |
|------|-------------|
| Cloud Storage | $2-5 |
| Cloud Functions/Run | $3-8 |
| Pub/Sub 메시징 | $9-15 |
| Egress 비용 | $5-20 |
| Cloud Logging | $2-5 |
| **인프라 소계** | **$21-53** |

> 소규모 워크로드에서는 인프라 오버헤드로 실효 단가가 15-30% 증가할 수 있습니다.

#### 리전 가용성 (한국어)

asia-northeast1 (도쿄), asia-south1, asia-southeast1 등 아시아 리전에서 사용 가능

> **장점**: GCP 네이티브 통합, VPC-SC 지원, Cloud IAM/Monitoring, Dynamic Batch로 75% 할인
> **단점**: 영상에서 오디오 추출 별도 필요, 인프라 오버헤드 비용

**출처**: [Speech-to-Text 가격](https://cloud.google.com/speech-to-text/pricing) | [V2 지원 언어](https://docs.cloud.google.com/speech-to-text/docs/speech-to-text-supported-languages) | [가격 분석](https://brasstranscripts.com/blog/google-cloud-speech-to-text-pricing-2025-gcp-integration-costs)

---

### 2.2 Google Cloud Video Intelligence API

| 항목 | 내용 |
|------|------|
| **가격** | 첫 1,000분/월 무료, 이후 $0.048/분 |
| **음성 전사 언어** | **en-US만 지원** |

> ⚠️ **한국어 음성 전사 미지원**. 영상 분석(라벨 감지, 객체 추적 등)에만 활용 가능.
> 한국어 음성 전사가 필요하면 **Speech-to-Text API를 별도로 사용**해야 합니다.

**출처**: [Video Intelligence 음성 전사](https://cloud.google.com/video-intelligence/docs/feature-speech-transcription) | [전사 가이드](https://docs.cloud.google.com/video-intelligence/docs/transcription)

---

### 2.3 YouTube Data API v3

| 항목 | 내용 |
|------|------|
| **가격** | **무료** (쿼터 내) |
| **일일 쿼터** | 10,000 유닛 (기본) |
| **자막 다운로드** | 50 유닛/요청 → 하루 약 200건 |
| **한국어** | ✅ (YouTube 지원 전 언어) |
| **지원 형식** | SRT, VTT, TTML |

> **장점**: 무료, 공식 API, 한국어 자막 다운로드 가능
> **단점**: 자막이 이미 존재해야 함, 쿼터 제한, OAuth 2.0 필요
> **핵심**: 자막 있는 영상에 대해 **최우선 선택지**

**출처**: [YouTube Captions API](https://developers.google.com/youtube/v3/docs/captions) | [쿼터 안내](https://developers.google.com/youtube/v3/getting-started#quota)

---

## 3. 오픈소스 라이브러리

### 3.1 yt-dlp (기존 자막 다운로드)

| 항목 | 내용 |
|------|------|
| **비용** | **무료** (MIT 라이선스) |
| **한국어** | ✅ (YouTube 자동생성 자막 포함) |
| **기능** | 1000+ 플랫폼 자막 다운로드, SRT/VTT/ASS 변환 |

```python
from yt_dlp import YoutubeDL

ydl_opts = {
    'writesubtitles': True,
    'writeautomaticsub': True,
    'subtitleslangs': ['ko', 'en', 'ja'],
    'skip_download': True,
    'subtitlesformat': 'srt',
}
with YoutubeDL(ydl_opts) as ydl:
    ydl.download(['VIDEO_URL'])
```

> **장점**: 무료, 안정적, API 키 불필요, 자동생성 자막도 다운로드 가능
> **단점**: 기존 자막만 가능(생성 불가), YouTube ToS 위반 가능성, IP 차단 위험

**출처**: [GitHub - yt-dlp](https://github.com/yt-dlp/yt-dlp)

---

### 3.2 youtube-transcript-api (Python)

| 항목 | 내용 |
|------|------|
| **비용** | **무료** |
| **한국어** | ✅ |
| **기능** | YouTube 트랜스크립트 간편 다운로드, 타임스탬프 보존 |

```python
from youtube_transcript_api import YouTubeTranscriptApi

transcript = YouTubeTranscriptApi.get_transcript('VIDEO_ID', languages=['ko'])
```

> **장점**: 순수 Python, 간편, 타임스탬프 보존
> **단점**: 비공식 API(중단 위험), 기존 자막만 가능

**출처**: [GitHub - youtube-transcript-api](https://github.com/jdepoix/youtube-transcript-api)

---

### 3.3 faster-whisper (자체 호스팅 STT — 권장 오픈소스)

| 항목 | 내용 |
|------|------|
| **비용** | 무료 + GCP 컴퓨팅 비용 |
| **한국어** | ✅ (99개 언어) |
| **엔진** | CTranslate2 백엔드 |
| **Whisper 대비** | **3-4배 빠름**, 메모리 50% 감소, **정확도 동일** |

#### 한국어 정확도 주의사항

> ⚠️ **한국어 성능은 영어 대비 크게 떨어집니다.**
> - Whisper large-v3 영어: WER ~2.7% (깨끗한 오디오)
> - Whisper large-v3 한국어: **CER ~11.13%** (KsponSpeech 기준)
> - 한국어는 WER 대신 **CER(Character Error Rate)** 으로 측정 (교착어 특성)
>
> **권장**: 한국어 정확도를 높이려면 한국어 특화 파인튜닝 필요.
> ENERZAi는 5만 시간 한국어 데이터로 재학습하여 **3GB Whisper Large보다 13MB 모델이 더 높은 정확도** 달성.

#### GCP 자체 호스팅 비용

| 구성 | 월 비용 | 처리 용량 |
|------|---------|-----------|
| CPU 전용 (n1-standard-4) | ~$120-150 | ~800-1000시간/월 |
| GPU (n1-standard-4 + T4) | ~$250 | ~1500-2000시간/월 |
| GPU (V100) | ~$2,026 | 대규모 24/7 |
| 선점형(Spot) 인스턴스 | 60-80% 절감 | - |

> **손익분기점**: 자체 호스팅이 관리형 API보다 경제적이 되는 지점은 **월 500시간 이상**.
> DevOps 인건비 포함 시 **3,000시간/월 이상**에서 실질적 이점.

**출처**: [GitHub - faster-whisper](https://github.com/SYSTRAN/faster-whisper) | [한국어 Whisper 연구](https://enerzai.com/resources/blog/small-models-big-heat-conquering-korean-asr-with-low-bit-whisper) | [GCP 배포 가이드](https://github.com/fentresspaul61B/Deploy-Whisper-On-GCP)

---

## 4. 외부 상용 API

### 4.1 Deepgram (권장 외부 API)

> **2026-01-08 기준 공식 가격 확인** (deepgram.com/pricing)

| 모델 | Pay-as-you-go | Growth ($4K+/년) | 한국어 |
|------|---------------|-------------------|--------|
| **Nova-3 (Monolingual)** | $0.0077/분 | $0.0065/분 | ❌ (7개 언어만) |
| **Nova-3 (Multilingual)** | $0.0092/분 | $0.0078/분 | ❌ (7개 언어만) |
| **Nova-1 & 2** | $0.0058/분 | $0.0047/분 | ✅ (36개 언어) |
| **무료 크레딧** | $200 | - | - |

> ⚠️ **중요**: Nova-3(최신)는 한국어 미지원. **한국어는 Nova-2까지만 지원**.
> Nova-2 한국어: Pay-as-you-go 기준 **$0.0058/분 = $0.348/시간**

| 특징 | 내용 |
|------|------|
| 실시간 스트리밍 | ✅ |
| 화자 분리 | ✅ |
| 감정 분석 | ✅ |
| 단어 타임스탬프 | ✅ |

> **장점**: 한국어 지원(Nova-2), 경쟁력 있는 가격, 실시간 스트리밍, $200 무료 크레딧
> **단점**: 최신 모델(Nova-3)에서 한국어 미지원, 아시아 언어 정확도 벤치마크 부족

**출처**: [Deepgram 가격](https://deepgram.com/pricing) | [Deepgram 가격 분석](https://brasstranscripts.com/blog/deepgram-pricing-per-minute-2025-real-time-vs-batch) | [Nova-2 다국어](https://deepgram.com/learn/nova-2-best-speech-to-text-api-multiple-languages)

---

### 4.2 Amazon Transcribe (비교 참고)

| 항목 | 내용 |
|------|------|
| **가격** | $0.024/분 (25만분 미만), $0.015/분 (25만-100만분) |
| **한국어** | ✅ (ko-KR) |
| **자막 출력** | WebVTT, SRT 네이티브 지원 |
| **지원 언어** | 100+ |

> **장점**: 한국어 지원, 자막 형식 직접 출력, 볼륨 할인
> **단점**: AWS 계정 필요, GCP ↔ AWS 크로스 클라우드 데이터 전송 비용 발생

**출처**: [Amazon Transcribe 가격](https://aws.amazon.com/transcribe/pricing/)

---

### 4.3 Azure Speech Services (비교 참고)

| 항목 | 내용 |
|------|------|
| **가격** | $1.00/시간 (100만시간 미만), $0.60/시간 (100만+) |
| **한국어** | ✅ (ko-KR) |
| **커스텀 모델** | $1.40/시간 |

> **장점**: 한국어 지원, 커스텀 모델 학습 가능
> **단점**: 높은 가격, 크로스 클라우드 복잡성

**출처**: [Azure Speech 가격](https://azure.microsoft.com/en-us/pricing/details/cognitive-services/speech-services/)

---

## 5. 한국어 지원 서비스 요약

### 한국어 지원 여부 전체 비교

| 서비스 | 한국어 | 유형 | 월 비용 (100시간 기준) |
|--------|--------|------|----------------------|
| YouTube Data API v3 | ✅ | 기존 자막 다운로드 | **$0** |
| yt-dlp | ✅ | 기존 자막 다운로드 | **$0** |
| youtube-transcript-api | ✅ | 기존 자막 다운로드 | **$0** |
| **GCP Speech-to-Text V2** | ✅ | STT (관리형) | **$96** (Standard) / **$24** (Batch) |
| **Deepgram Nova-2** | ✅ | STT (관리형) | **$34.80** |
| **faster-whisper** | ✅ | STT (자체호스팅) | **$120-250** (고정) |
| Amazon Transcribe | ✅ | STT (관리형) | $144 |
| Azure Speech | ✅ | STT (관리형) | $100 |
| GCP Video Intelligence | ❌ | - | - |
| AssemblyAI | ❌ | - | - |
| Rev.ai | ❌ | - | - |
| Deepgram Nova-3 | ❌ | - | - |

---

## 6. 비용 비교표

### 월별 처리량별 예상 비용 (USD, 한국어 지원 서비스만)

#### STT가 필요한 경우 (기존 자막 없음)

| 서비스 | 100시간/월 | 500시간/월 | 1,000시간/월 |
|--------|-----------|-----------|-------------|
| **GCP STT V2 Dynamic Batch** | **$24** | **$120** | **$240** |
| **Deepgram Nova-2** | **$34.80** | **$174** | **$348** |
| **GCP STT V2 Standard** | $96 | $480 | $960 |
| Azure Speech | $100 | $500 | $600 (볼륨) |
| faster-whisper (CPU) | $120-150 | $120-150 | $120-150 |
| faster-whisper (T4 GPU) | $250 | $250 | $250 |
| Amazon Transcribe | $144 | $540 | $900 |

> **핵심 인사이트**:
> - **소~중규모 (< 500시간)**: GCP Dynamic Batch가 최저가 ($0.004/분)
> - **대규모 (500시간+)**: faster-whisper 자체 호스팅이 경제적 (고정 비용)
> - **실시간 필요 시**: Deepgram Nova-2가 가장 합리적

#### 손익분기점 (faster-whisper $250/월 GPU 기준)

| 비교 대상 | faster-whisper가 유리해지는 시점 |
|-----------|-------------------------------|
| vs GCP Dynamic Batch ($0.004/분) | **월 ~1,042시간** |
| vs Deepgram Nova-2 ($0.0058/분) | **월 ~718시간** |
| vs GCP Standard ($0.016/분) | **월 ~260시간** |

---

## 7. 한국어 정확도 벤치마크

### CER (Character Error Rate) 비교 — 낮을수록 좋음

> 한국어는 교착어 특성으로 WER 대신 **CER**로 측정하는 것이 표준입니다.

| 서비스/모델 | 깨끗한 오디오 CER | 노이즈 환경 | 비고 |
|------------|------------------|-------------|------|
| **Whisper large-v3 (기본)** | ~11% | ~18-25% | KsponSpeech 기준 |
| **Whisper (한국어 파인튜닝)** | ~5-6% | ~10-15% | ENERZAi 연구 결과 |
| **GCP STT V2 Chirp 2** | ~8-12% | ~15-22% | USM 기반, 한국어 최고 모델 |
| **Deepgram Nova-2** | ~12-18% | ~20-30% | 추정치 (공식 벤치마크 부족) |
| **Amazon Transcribe** | ~10-15% | ~18-28% | |

> ⚠️ **핵심 발견**:
> - Whisper 기본 모델의 한국어 성능은 영어 대비 **4배 이상 높은 오류율**
> - 한국어 특화 파인튜닝 시 정확도 **2배 향상** 가능 (ENERZAi 연구)
> - GCP Chirp 2가 관리형 API 중 가장 정확할 가능성 높음 (USM 기술)
> - Deepgram Nova-2의 한국어 벤치마크는 공식 자료 부족

**출처**: [한국어 Whisper 연구 (ENERZAi)](https://enerzai.com/resources/blog/small-models-big-heat-conquering-korean-asr-with-low-bit-whisper) | [오픈소스 STT 벤치마크](https://northflank.com/blog/best-open-source-speech-to-text-stt-model-in-2026-benchmarks) | [STT 벤치마크 비교](https://soniox.com/benchmarks)

---

## 8. 의사결정 프레임워크

### 한국어 중심 의사결정 트리

```
YouTube 한국어 자막 필요
│
├─ 자막이 이미 YouTube에 있는가?
│  ├─ YES → YouTube Data API v3 또는 yt-dlp (무료)
│  └─ NO → STT 변환 필요
│      │
│      ├─ 실시간 필요?
│      │  ├─ YES → Deepgram Nova-2 ($0.0058/분)
│      │  └─ NO ↓
│      │
│      ├─ 24시간 대기 가능?
│      │  ├─ YES → GCP STT V2 Dynamic Batch ($0.004/분) ← 최저가
│      │  └─ NO → GCP STT V2 Standard ($0.016/분)
│      │
│      ├─ 월 500시간+ & DevOps 역량 있음?
│      │  ├─ YES → faster-whisper 자체 호스팅 (고정비)
│      │  └─ NO → 관리형 API 유지
│      │
│      └─ 최고 한국어 정확도 필요?
│          ├─ YES → faster-whisper + 한국어 파인튜닝
│          └─ NO → GCP STT V2 Chirp 2
```

---

## 9. 권장 아키텍처

### 하이브리드 아키텍처 (GCP 기반, 한국어 최적화)

```
┌─────────────────────────────────────────────────────┐
│            Video Input Queue (Cloud Pub/Sub)          │
└──────────────────────┬──────────────────────────────┘
                       │
                       ▼
              ┌─────────────────┐
              │  Router Service │
              │ (Cloud Run)     │
              └────────┬────────┘
                       │
            ┌──────────┴──────────────────────┐
            │                                  │
            ▼                                  ▼
  ┌──────────────────────┐        ┌─────────────────────────┐
  │  Caption Extractor   │        │  Korean STT Engine      │
  │  (무료 우선)          │        │                         │
  │                      │        │  [1순위] GCP STT V2     │
  │  1. YouTube API v3   │        │    Dynamic Batch        │
  │  2. yt-dlp (fallback)│        │    ($0.004/분)          │
  │                      │        │                         │
  │  → 자막 있으면 반환   │        │  [2순위] GCP STT V2     │
  │  → 없으면 STT로 전달  │        │    Standard ($0.016/분) │
  └──────────┬───────────┘        │                         │
             │                    │  [3순위] Deepgram Nova-2 │
             │                    │    (실시간/피크 대응)     │
             │                    └────────────┬────────────┘
             │                                 │
             └─────────────┬───────────────────┘
                           │
                           ▼
                  ┌────────────────┐
                  │  후처리 서비스   │
                  │  - SRT 포맷 변환│
                  │  - 타임스탬프    │
                  │  - 품질 검증    │
                  └────────┬───────┘
                           │
                           ▼
                  ┌────────────────┐
                  │  Cloud Storage │
                  │  + Firestore   │
                  └────────────────┘
```

---

## 10. 최종 권장사항

### 1순위: GCP 네이티브 하이브리드 (권장)

| 항목 | 내용 |
|------|------|
| **기존 자막** | YouTube Data API v3 (무료) |
| **신규 전사 (배치)** | GCP Speech-to-Text V2 **Dynamic Batch** ($0.004/분) |
| **신규 전사 (즉시)** | GCP Speech-to-Text V2 **Standard** ($0.016/분) |
| **한국어 모델** | Chirp 2 (한국어 지원 최고 모델) |
| **예상 비용** | 100시간 $0-24 / 500시간 $0-120 / 1000시간 $0-240 |
| **적합** | GCP 환경, 배치 처리 가능, 비용 최적화 중시 |

> **선택 이유**: GCP 네이티브 통합, Dynamic Batch 75% 할인으로 최저가, Chirp 2 한국어 지원, VPC-SC 보안

### 2순위: GCP + Deepgram 하이브리드

| 항목 | 내용 |
|------|------|
| **기존 자막** | YouTube Data API v3 / yt-dlp |
| **실시간 전사** | Deepgram Nova-2 ($0.0058/분) |
| **배치 전사** | GCP STT V2 Dynamic Batch ($0.004/분) |
| **예상 비용** | 실시간 비중에 따라 변동 |
| **적합** | 실시간 스트리밍 필요, 멀티 벤더 전략 |

### 3순위: faster-whisper 자체 호스팅

| 항목 | 내용 |
|------|------|
| **기존 자막** | yt-dlp |
| **신규 전사** | faster-whisper on GCP (한국어 파인튜닝 권장) |
| **예상 비용** | 고정 $250-450/월 (처리량 무관) |
| **적합** | 월 500시간+, 최고 정확도 필요, DevOps 보유, 데이터 프라이버시 |

### 빠른 의사결정 매트릭스

| 우선순위 | 소규모 (<200시간) | 중규모 (200-800시간) | 대규모 (800시간+) |
|---------|-------------------|---------------------|-------------------|
| **최저 비용** | YouTube API + GCP Batch | YouTube API + GCP Batch | yt-dlp + faster-whisper |
| **최고 한국어 정확도** | GCP Chirp 2 | faster-whisper 파인튜닝 | faster-whisper 파인튜닝 |
| **쉬운 구축** | YouTube API + GCP STT V2 | YouTube API + GCP STT V2 | YouTube API + GCP STT V2 |
| **실시간** | Deepgram Nova-2 | Deepgram Nova-2 | Deepgram + GCP STT V2 |
| **GCP 전용** | GCP STT V2 | GCP STT V2 | GCP STT V2 |

---

## 11. 출처

### GCP 공식 문서 (2026-01-30 확인)
- [Cloud Speech-to-Text 가격](https://cloud.google.com/speech-to-text/pricing)
- [Speech-to-Text V2 지원 언어](https://docs.cloud.google.com/speech-to-text/docs/speech-to-text-supported-languages?hl=ko) — 한국어 chirp_2/chirp/long/short/telephony/telephony_short 지원 확인 (chirp_3는 문서에 미존재)
- [Video Intelligence 음성 전사](https://cloud.google.com/video-intelligence/docs/feature-speech-transcription) — en-US만 지원 확인
- [YouTube Data API v3 Captions](https://developers.google.com/youtube/v3/docs/captions)
- [YouTube API 쿼터](https://developers.google.com/youtube/v3/getting-started#quota)

### 가격 분석 (2026년 기준)
- [GCP STT 가격 분석 2026](https://brasstranscripts.com/blog/google-cloud-speech-to-text-pricing-2025-gcp-integration-costs) — $0.016/분 Standard, $0.004/분 Dynamic Batch 확인
- [Deepgram 가격 분석 2026](https://brasstranscripts.com/blog/deepgram-pricing-per-minute-2025-real-time-vs-batch) — Nova-2 $0.0058/분, Nova-3 $0.0077/분 확인
- [Deepgram 공식 가격](https://deepgram.com/pricing)
- [Amazon Transcribe 가격](https://aws.amazon.com/transcribe/pricing/)
- [Azure Speech 가격](https://azure.microsoft.com/en-us/pricing/details/cognitive-services/speech-services/)

### 오픈소스 및 벤치마크
- [faster-whisper GitHub](https://github.com/SYSTRAN/faster-whisper)
- [yt-dlp GitHub](https://github.com/yt-dlp/yt-dlp)
- [youtube-transcript-api GitHub](https://github.com/jdepoix/youtube-transcript-api)
- [한국어 Whisper ASR 연구 (ENERZAi)](https://enerzai.com/resources/blog/small-models-big-heat-conquering-korean-asr-with-low-bit-whisper) — CER 11% → 파인튜닝 후 크게 개선
- [오픈소스 STT 벤치마크 2026](https://northflank.com/blog/best-open-source-speech-to-text-stt-model-in-2026-benchmarks)
- [STT 정확도 벤치마크](https://soniox.com/benchmarks)
- [GCP Whisper 배포 가이드](https://github.com/fentresspaul61B/Deploy-Whisper-On-GCP)

---

> **면책조항**: 본 보고서의 가격은 각 출처에 명시된 시점 기준입니다. 서비스 도입 전 공식 페이지에서 최신 가격을 반드시 재확인하시기 바랍니다.
