"""
Video metadata generation module - YouTube 동영상 자막 추출 및 메타데이터 생성
YouTube Data API v3를 활용하여 동영상 정보 및 자막을 파싱
Gemini 1.5 Flash를 활용한 음성 전사 fallback 지원
"""
import os
import re
import logging
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlparse, parse_qs

from googleapiclient.discovery import build
from youtube_transcript_api import YouTubeTranscriptApi

from metadata_generator import MetadataGenerator

# Vertex AI imports for Gemini transcription
try:
    import vertexai
    from vertexai.generative_models import GenerativeModel, Part
    VERTEXAI_AVAILABLE = True
except ImportError:
    VERTEXAI_AVAILABLE = False


class VideoMetadataGenerator:
    """YouTube 동영상에서 자막을 추출하고 메타데이터를 생성

    자막이 없는 영상의 경우 Gemini 1.5 Flash를 활용한 음성 전사 지원
    """

    def __init__(self, api_key: Optional[str] = None):
        self.logger = logging.getLogger('kia_metadata.video')

        api_key = api_key or os.getenv('YOUTUBE_API_KEY') or os.getenv('GOOGLE_API_KEY')
        if not api_key:
            raise ValueError(
                "YouTube API key must be provided or set in "
                "YOUTUBE_API_KEY / GOOGLE_API_KEY environment variable"
            )

        self.youtube = build('youtube', 'v3', developerKey=api_key)
        self.metadata_generator = MetadataGenerator()

        # youtube-transcript-api 인스턴스 (v1.2.4+)
        self.transcript_api = YouTubeTranscriptApi()

        # Vertex AI 초기화 (Gemini fallback용)
        self._vertexai_initialized = False
        self.vertex_ai_location = os.getenv('VERTEX_AI_LOCATION', 'us-central1')
        self.gemini_model_name = os.getenv('GEMINI_TRANSCRIPTION_MODEL', 'gemini-1.5-flash')

    # ------------------------------------------------------------------
    # URL -> video ID 변환
    # ------------------------------------------------------------------
    @staticmethod
    def extract_video_id(url: str) -> str:
        """YouTube URL에서 video ID를 추출"""
        parsed = urlparse(url)

        if parsed.hostname in ('youtu.be',):
            return parsed.path.lstrip('/')

        if parsed.hostname in ('www.youtube.com', 'youtube.com', 'm.youtube.com'):
            if parsed.path == '/watch':
                return parse_qs(parsed.query).get('v', [''])[0]
            if parsed.path.startswith(('/embed/', '/v/')):
                return parsed.path.split('/')[2]

        raise ValueError(f"Cannot extract video ID from URL: {url}")

    # ------------------------------------------------------------------
    # YouTube Data API v3 - 동영상 정보 조회
    # ------------------------------------------------------------------
    def get_video_info(self, video_id: str) -> Dict:
        """YouTube Data API v3로 동영상 snippet 정보를 가져온다."""
        self.logger.info(f"Fetching video info for {video_id}")
        response = self.youtube.videos().list(
            part='snippet,contentDetails',
            id=video_id
        ).execute()

        items = response.get('items', [])
        if not items:
            raise ValueError(f"Video not found: {video_id}")

        snippet = items[0]['snippet']
        return {
            'title': snippet.get('title', ''),
            'description': snippet.get('description', ''),
            'channel': snippet.get('channelTitle', ''),
            'published_at': snippet.get('publishedAt', ''),
            'default_language': snippet.get('defaultLanguage', ''),
            'default_audio_language': snippet.get('defaultAudioLanguage', ''),
        }

    # ------------------------------------------------------------------
    # YouTube Data API v3 - 자막 목록 조회
    # ------------------------------------------------------------------
    def list_captions(self, video_id: str) -> list:
        """YouTube Data API v3의 captions.list 로 사용 가능한 자막 목록 조회"""
        self.logger.info(f"Listing captions for {video_id}")
        response = self.youtube.captions().list(
            part='snippet',
            videoId=video_id
        ).execute()
        return response.get('items', [])

    # ------------------------------------------------------------------
    # 자막 존재 여부 확인
    # ------------------------------------------------------------------
    def has_transcript(self, video_id: str, languages: tuple = ('ko', 'en')) -> bool:
        """YouTube 영상에 자막이 존재하는지 확인

        Args:
            video_id: YouTube video ID
            languages: 확인할 언어 목록 (기본: 한국어, 영어)

        Returns:
            bool: 자막 존재 여부
        """
        self.logger.info(f"Checking transcript availability for {video_id}")
        try:
            # youtube-transcript-api v1.2.4+ API 사용
            transcript_list = self.transcript_api.list(video_id)

            # 지정 언어 중 하나라도 있으면 True
            for lang in languages:
                for t in transcript_list:
                    if t.language_code == lang or t.language_code.startswith(lang):
                        auto_tag = "(auto)" if t.is_generated else "(manual)"
                        self.logger.info(f"Transcript found for {video_id}: {t.language} {auto_tag}")
                        return True

            # 지정 언어가 없어도 자막이 있으면 True
            if transcript_list:
                first = transcript_list[0]
                self.logger.info(f"Transcript available in {first.language} ({first.language_code})")
                return True

            self.logger.info(f"No transcript available for {video_id}")
            return False
        except Exception as e:
            self.logger.warning(f"Failed to check transcript: {e}")
            return False

    # ------------------------------------------------------------------
    # 자막 텍스트 가져오기 (youtube-transcript-api 활용)
    # ------------------------------------------------------------------
    def get_transcript(self, video_id: str, languages: tuple = ('ko', 'en')) -> str:
        """youtube_transcript_api를 사용하여 자막 전문 텍스트를 반환.

        YouTube Data API v3의 captions.download는 OAuth 인증이 필요하므로,
        공개 자막 텍스트는 youtube_transcript_api를 사용하여 가져온다.

        Args:
            video_id: YouTube video ID
            languages: 선호 언어 목록 (기본: 한국어, 영어)

        Returns:
            str: 자막 텍스트 (없으면 빈 문자열)
        """
        self.logger.info(f"Fetching transcript for {video_id} (languages={languages})")
        try:
            # youtube-transcript-api v1.2.4+ API 사용
            fetched = self.transcript_api.fetch(video_id, languages=list(languages))

            self.logger.info(f"Fetched transcript: {fetched.language} ({fetched.language_code})")

            # 텍스트 추출 (snippets 리스트에서)
            text_parts = [snippet.text for snippet in fetched.snippets]
            return '\n'.join(text_parts)

        except Exception as e:
            self.logger.warning(f"Failed to fetch transcript: {e}")
            return ''

    # ------------------------------------------------------------------
    # Gemini 기반 음성 전사 (자막 없는 영상용)
    # ------------------------------------------------------------------
    def _init_vertexai(self) -> bool:
        """Vertex AI 초기화 (lazy initialization)

        Returns:
            bool: 초기화 성공 여부
        """
        if self._vertexai_initialized:
            return True

        if not VERTEXAI_AVAILABLE:
            self.logger.error("Vertex AI SDK not available. Install with: pip install google-cloud-aiplatform")
            return False

        project_id = os.getenv('GCP_PROJECT_ID')
        if not project_id:
            self.logger.error("GCP_PROJECT_ID environment variable is required for Gemini transcription")
            return False

        try:
            vertexai.init(project=project_id, location=self.vertex_ai_location)
            self._vertexai_initialized = True
            self.logger.info(f"Vertex AI initialized: project={project_id}, location={self.vertex_ai_location}")
            return True
        except Exception as e:
            self.logger.error(f"Failed to initialize Vertex AI: {e}")
            return False

    def transcribe_with_gemini(self, gcs_video_path: str) -> str:
        """Gemini 1.5 Flash를 사용하여 GCS 영상의 음성을 전사

        Args:
            gcs_video_path: GCS에 업로드된 영상 경로 (gs://bucket/path/video.mp4)

        Returns:
            str: 전사된 텍스트 (실패 시 빈 문자열)

        Note:
            YouTube 영상을 직접 처리할 수 없으므로, 영상이 GCS에 업로드되어 있어야 함.
            YouTube URL로부터 직접 전사가 필요한 경우, 먼저 영상을 GCS에 업로드해야 함.
        """
        if not gcs_video_path or not gcs_video_path.startswith('gs://'):
            self.logger.error(f"Invalid GCS path: {gcs_video_path}. Must start with 'gs://'")
            return ''

        if not self._init_vertexai():
            return ''

        self.logger.info(f"Transcribing video with Gemini: {gcs_video_path}")

        try:
            model = GenerativeModel(self.gemini_model_name)

            # 영상 파일의 MIME 타입 추론
            mime_type = self._get_video_mime_type(gcs_video_path)
            video_part = Part.from_uri(gcs_video_path, mime_type=mime_type)

            prompt = """당신은 전문 음성 전사 시스템입니다.
첨부된 영상의 음성을 정확하게 텍스트로 변환해주세요.

규칙:
1. 모든 말을 그대로 받아 적어주세요 (Verbatim transcription)
2. '음', '어', '그'와 같은 감탄사도 포함해주세요
3. 반복되는 단어도 그대로 적어주세요
4. 문법 교정이나 수정을 하지 마세요
5. 한국어와 영어를 구분하여 처리해주세요
6. 알아듣기 어려운 부분은 [inaudible]로 표시해주세요

출력 형식:
순수 텍스트만 출력하세요. 설명이나 주석을 추가하지 마세요."""

            response = model.generate_content(
                [video_part, prompt],
                generation_config={
                    'temperature': 0.1,
                    'max_output_tokens': 8192,
                }
            )

            transcript_text = response.text.strip()
            self.logger.info(f"Gemini transcription completed: {len(transcript_text)} characters")
            return transcript_text

        except Exception as e:
            self.logger.error(f"Failed to transcribe with Gemini: {e}")
            return ''

    @staticmethod
    def _get_video_mime_type(path: str) -> str:
        """파일 경로에서 MIME 타입 추론"""
        ext = path.lower().split('.')[-1] if '.' in path else ''
        mime_map = {
            'mp4': 'video/mp4',
            'avi': 'video/x-msvideo',
            'mov': 'video/quicktime',
            'mkv': 'video/x-matroska',
            'webm': 'video/webm',
            'wmv': 'video/x-ms-wmv',
            'flv': 'video/x-flv',
        }
        return mime_map.get(ext, 'video/mp4')

    # ------------------------------------------------------------------
    # 통합 처리: URL → 자막 추출 → 메타데이터 생성
    # ------------------------------------------------------------------
    def process_video(
        self,
        youtube_url: str,
        gcs_helper=None,
        save_parsing_path: str = None,
        use_gemini_fallback: bool = True,
        gcs_video_path: Optional[str] = None
    ) -> Dict:
        """YouTube URL로부터 자막을 추출하고 메타데이터를 생성하여 반환

        자막이 없는 경우 Gemini 1.5 Flash를 활용한 음성 전사를 시도합니다.

        Args:
            youtube_url: YouTube URL
            gcs_helper: Optional GCSHelper instance for saving transcript
            save_parsing_path: Optional path to save transcript
            use_gemini_fallback: 자막 없을 때 Gemini 음성 전사 사용 여부 (기본: True)
            gcs_video_path: Gemini 전사용 GCS 영상 경로 (자막 없을 때 사용)

        Returns:
            Dict: 생성된 메타데이터
        """
        video_id = self.extract_video_id(youtube_url)
        self.logger.info(f"Processing video: {video_id} ({youtube_url})")

        # 1) 동영상 정보
        video_info = self.get_video_info(video_id)
        self.logger.info(f"Video title: {video_info['title']}")

        # 2) 자막 텍스트 추출 (기존 자막 우선)
        transcript_text = self.get_transcript(video_id)
        transcript_source = 'youtube_transcript'

        # 3) 자막 없으면 Gemini fallback 시도
        if not transcript_text and use_gemini_fallback and gcs_video_path:
            self.logger.info("No YouTube transcript; attempting Gemini transcription...")
            transcript_text = self.transcribe_with_gemini(gcs_video_path)
            if transcript_text:
                transcript_source = 'gemini_transcription'
            else:
                self.logger.warning("Gemini transcription failed; using video description as fallback")
                transcript_text = video_info.get('description', '')
                transcript_source = 'description_fallback'
        elif not transcript_text:
            self.logger.warning("No transcript available; using video description as fallback")
            transcript_text = video_info.get('description', '')
            transcript_source = 'description_fallback'

        # 4) MetadataGenerator에 전달할 extracted_data 구성
        full_text = (
            f"[Video Title] {video_info['title']}\n"
            f"[Channel] {video_info['channel']}\n"
            f"[Published] {video_info['published_at']}\n"
            f"[Transcript Source] {transcript_source}\n\n"
            f"[Transcript]\n{transcript_text}"
        )

        extracted_data = {
            'full_text': full_text,
            'gcs_uri': youtube_url,
            'transcript_source': transcript_source,
        }

        # Save transcript if requested
        if gcs_helper and save_parsing_path:
            try:
                self.logger.info(f"Saving transcript to {save_parsing_path}")
                gcs_helper.upload_from_string(
                    bucket_name=save_parsing_path.split('/')[2],  # gs://bucket/path...
                    blob_name='/'.join(save_parsing_path.split('/')[3:]),
                    content=full_text,
                    content_type='text/plain',
                    encoding='utf-8-sig'
                )
            except Exception as e:
                self.logger.error(f"Failed to save transcript: {e}")

        # 5) Gemini 기반 메타데이터 생성
        metadata = self.metadata_generator.generate_metadata(
            extracted_data, source_type='video'
        )

        # 메타데이터에 transcript_source 추가
        metadata['transcript_source'] = transcript_source

        self.logger.info(f"Video processing completed: {video_id} (source: {transcript_source})")
        return metadata

    # ------------------------------------------------------------------
    # 배치 처리: 다수 YouTube URL 일괄 처리
    # ------------------------------------------------------------------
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
        from tqdm import tqdm

        results = []
        errors = []

        self.logger.info(f"Starting batch processing for {len(youtube_urls)} videos")

        for url in tqdm(youtube_urls, desc="Processing videos"):
            try:
                video_id = self.extract_video_id(url)
                save_path = None
                if gcs_helper and output_bucket and output_path:
                    save_path = f"gs://{output_bucket}/{output_path.rstrip('/')}/parsing/{video_id}.txt"

                metadata = self.process_video(
                    youtube_url=url,
                    gcs_helper=gcs_helper,
                    save_parsing_path=save_path,
                    use_gemini_fallback=use_gemini_fallback
                )
                results.append({
                    'url': url,
                    'video_id': video_id,
                    'metadata': metadata,
                    'status': 'success'
                })
                self.logger.info(f"Successfully processed: {video_id}")

            except Exception as e:
                video_id = url.split('/')[-1] if '/' in url else url
                errors.append({
                    'url': url,
                    'video_id': video_id,
                    'error': str(e),
                    'status': 'failed'
                })
                self.logger.error(f"Failed to process {url}: {e}")

        self.logger.info(f"Batch processing completed: {len(results)} success, {len(errors)} failed")
        return results, errors
