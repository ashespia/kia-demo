"""
GCS Video Pipeline 테스트 스크립트
환경변수 설정 없이 직접 테스트 실행
"""
import os
import sys
from pathlib import Path
from datetime import datetime

# 프로젝트 루트를 Python path에 추가
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

# 환경변수 설정
os.environ['GCS_VIDEO_PATH'] = 'gs://kia-dataplatform-demo/input_data/video/Media_KIA_003.mp4'
os.environ['GCP_PROJECT_ID'] = 'kia-gcp-ai-platform'
os.environ['GCS_OUTPUT_BUCKET'] = 'kia-dataplatform-demo'
os.environ['VERTEX_AI_LOCATION'] = 'us-central1'

import logging

def setup_simple_logger():
    """간단한 로거 설정"""
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )
    return logging.getLogger('test_gcs_video')


def get_video_mime_type(path: str) -> str:
    """Get MIME type from video file path"""
    ext = path.lower().split('.')[-1] if '.' in path else ''
    mime_map = {
        'mp4': 'video/mp4',
        'avi': 'video/x-msvideo',
        'mov': 'video/quicktime',
        'mkv': 'video/x-matroska',
        'webm': 'video/webm',
    }
    return mime_map.get(ext, 'video/mp4')


def test_gcs_video_pipeline():
    """GCS 비디오 파이프라인 테스트"""
    logger = setup_simple_logger()

    logger.info("=" * 60)
    logger.info("GCS Video Pipeline Test")
    logger.info("=" * 60)

    gcs_video_path = os.environ['GCS_VIDEO_PATH']
    project_id = os.environ['GCP_PROJECT_ID']
    output_bucket = os.environ['GCS_OUTPUT_BUCKET']

    logger.info(f"GCS Video Path: {gcs_video_path}")
    logger.info(f"Project ID: {project_id}")
    logger.info(f"Output Bucket: {output_bucket}")

    # Extract video file name
    video_file_name = gcs_video_path.split('/')[-1]
    video_name_base = video_file_name.rsplit('.', 1)[0]

    logger.info(f"Video Name: {video_name_base}")

    # Step 1: Transcribe video with Gemini
    logger.info("\n[STEP 1] Transcribing video with Gemini 2.0 Flash...")

    try:
        import google.genai as genai

        genai_client = genai.Client(
            vertexai=True,
            project=project_id,
            location=os.environ.get('VERTEX_AI_LOCATION', 'us-central1')
        )

        video_part = genai.types.Part.from_uri(
            file_uri=gcs_video_path,
            mime_type=get_video_mime_type(gcs_video_path)
        )

        prompt = """당신은 전문 음성 전사 시스템입니다.
첨부된 영상의 음성을 정확하게 텍스트로 변환해주세요.

규칙:
1. 모든 말을 그대로 받아 적어주세요 (Verbatim transcription)
2. 문법 교정이나 수정을 하지 마세요
3. 한국어와 영어를 구분하여 처리해주세요

출력 형식:
순수 텍스트만 출력하세요."""

        response = genai_client.models.generate_content(
            model='gemini-2.0-flash',
            contents=[video_part, prompt]
        )

        transcript_text = response.text.strip()
        logger.info(f"Transcription completed: {len(transcript_text)} characters")
        logger.info(f"Transcript preview: {transcript_text[:200]}...")

    except Exception as e:
        logger.error(f"Failed to transcribe video: {e}")
        import traceback
        traceback.print_exc()
        return False

    # Step 2: Save transcript to GCS parsing folder
    logger.info("\n[STEP 2] Saving transcript to GCS parsing folder...")

    try:
        from google.cloud import storage

        client = storage.Client(project=project_id)
        bucket = client.bucket(output_bucket)

        parsing_blob_path = f"output-data/parsing/{video_name_base}.txt"
        blob = bucket.blob(parsing_blob_path)

        blob.upload_from_string(
            transcript_text.encode('utf-8-sig'),
            content_type='text/plain'
        )

        parsing_gcs_uri = f"gs://{output_bucket}/{parsing_blob_path}"
        logger.info(f"Transcript saved to: {parsing_gcs_uri}")

    except Exception as e:
        logger.error(f"Failed to save transcript to GCS: {e}")
        import traceback
        traceback.print_exc()
        return False

    # Step 3: Generate metadata with Gemini
    logger.info("\n[STEP 3] Generating metadata...")

    try:
        metadata_prompt = f"""다음 영상 전사 텍스트를 분석하여 메타데이터를 JSON 형식으로 추출해주세요:

{transcript_text}

다음 형식으로 JSON만 출력하세요:
{{
    "type": "기술정보|마케팅|교육|기타 중 하나",
    "source": "VIDEO",
    "region": "DOMESTIC|GLOBAL",
    "country": "KR|US|기타",
    "model": "차량 모델명 (예: SPORTAGE, EV6)",
    "xev": "HEV|PHEV|EV|ICE|NULL",
    "year1": "연도 (예: 2024)",
    "year2": "연도 범위 끝 (없으면 빈 문자열)",
    "language": "KO|EN|기타",
    "version": "버전 정보 (없으면 빈 문자열)",
    "updated_at": "오늘 날짜 YYYY-MM-DD",
    "file_format": "VIDEO",
    "content_summary": "내용 요약 (100자 이내)"
}}"""

        metadata_response = genai_client.models.generate_content(
            model='gemini-2.0-flash',
            contents=[metadata_prompt]
        )

        metadata_text = metadata_response.text.strip()
        logger.info(f"Raw metadata response: {metadata_text}")

        # JSON 파싱
        import json
        import re

        # JSON 블록 추출
        json_match = re.search(r'\{[^{}]*\}', metadata_text, re.DOTALL)
        if json_match:
            metadata = json.loads(json_match.group())
        else:
            # 기본 메타데이터
            metadata = {
                "type": "기술정보",
                "source": "VIDEO",
                "region": "DOMESTIC",
                "country": "KR",
                "model": "",
                "xev": "",
                "year1": "",
                "year2": "",
                "language": "KO",
                "version": "",
                "updated_at": datetime.now().strftime('%Y-%m-%d'),
                "file_format": "VIDEO",
                "content_summary": transcript_text[:100]
            }

        logger.info(f"Metadata generated: {metadata}")

    except Exception as e:
        logger.error(f"Failed to generate metadata: {e}")
        import traceback
        traceback.print_exc()
        return False

    # Step 4: Create and upload CSV
    logger.info("\n[STEP 4] Creating and uploading CSV...")

    try:
        import pandas as pd
        from io import BytesIO

        df = pd.DataFrame([metadata])

        # CSV 생성
        csv_buffer = BytesIO()
        df.to_csv(csv_buffer, index=False, encoding='utf-8-sig')
        csv_content = csv_buffer.getvalue()

        # GCS에 업로드
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        csv_blob_path = f"output-data/{video_name_base}_{timestamp}_metadata.csv"

        csv_blob = bucket.blob(csv_blob_path)
        csv_blob.upload_from_string(csv_content, content_type='text/csv')

        csv_gcs_uri = f"gs://{output_bucket}/{csv_blob_path}"
        logger.info(f"CSV saved to: {csv_gcs_uri}")

    except Exception as e:
        logger.error(f"Failed to create/upload CSV: {e}")
        import traceback
        traceback.print_exc()
        return False

    # Summary
    logger.info("\n" + "=" * 60)
    logger.info("PIPELINE COMPLETED SUCCESSFULLY!")
    logger.info("=" * 60)
    logger.info(f"[SUCCESS] Transcript: {parsing_gcs_uri}")
    logger.info(f"[SUCCESS] CSV: {csv_gcs_uri}")

    return True


if __name__ == "__main__":
    success = test_gcs_video_pipeline()
    sys.exit(0 if success else 1)
