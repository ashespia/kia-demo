"""
Phase 1 단위 테스트: youtube-subtitle 기능
- has_transcript() 메서드 테스트
- transcribe_with_gemini() 메서드 테스트
- process_video() Gemini fallback 통합 테스트
"""

import os
import sys
import unittest
from unittest.mock import Mock, patch, MagicMock
from pathlib import Path

# 프로젝트 루트를 Python path에 추가
project_root = Path(__file__).resolve().parent
sys.path.insert(0, str(project_root))

# 필요한 모듈들을 모킹 (의존성 없이 테스트 가능하도록)
mock_youtube_api = MagicMock()
mock_youtube_api.YouTubeTranscriptApi = MagicMock()
sys.modules['youtube_transcript_api'] = mock_youtube_api

mock_googleapiclient = MagicMock()
mock_googleapiclient.discovery = MagicMock()
mock_googleapiclient.discovery.build = MagicMock()
sys.modules['googleapiclient'] = mock_googleapiclient
sys.modules['googleapiclient.discovery'] = mock_googleapiclient.discovery

sys.modules['google'] = MagicMock()
sys.modules['google.cloud'] = MagicMock()
sys.modules['google.oauth2'] = MagicMock()
sys.modules['google.oauth2.service_account'] = MagicMock()
sys.modules['google.generativeai'] = MagicMock()
sys.modules['vertexai'] = MagicMock()
sys.modules['vertexai.generative_models'] = MagicMock()

# metadata_generator 모듈 모킹
mock_metadata_generator_module = MagicMock()
mock_metadata_generator_module.MetadataGenerator = MagicMock()
sys.modules['metadata_generator'] = mock_metadata_generator_module


class TestVideoMetadataGeneratorPhase1(unittest.TestCase):
    """Phase 1 기능 테스트: has_transcript, transcribe_with_gemini, process_video"""

    @patch('video_metadata_generator.build')
    @patch('video_metadata_generator.MetadataGenerator')
    def setUp(self, mock_metadata_gen, mock_build):
        """테스트 설정"""
        # YouTube API 모킹
        self.mock_youtube = MagicMock()
        mock_build.return_value = self.mock_youtube

        # MetadataGenerator 모킹
        self.mock_metadata_generator = MagicMock()
        mock_metadata_gen.return_value = self.mock_metadata_generator

        # 환경 변수 설정
        os.environ['YOUTUBE_API_KEY'] = 'test_api_key'
        os.environ['GCP_PROJECT_ID'] = 'test_project'

        from video_metadata_generator import VideoMetadataGenerator
        self.generator = VideoMetadataGenerator()

    def tearDown(self):
        """테스트 정리"""
        if 'YOUTUBE_API_KEY' in os.environ:
            del os.environ['YOUTUBE_API_KEY']
        if 'GCP_PROJECT_ID' in os.environ:
            del os.environ['GCP_PROJECT_ID']

    # =========================================================================
    # extract_video_id 테스트
    # =========================================================================
    def test_extract_video_id_standard_url(self):
        """표준 YouTube URL에서 video ID 추출"""
        from video_metadata_generator import VideoMetadataGenerator

        url = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
        video_id = VideoMetadataGenerator.extract_video_id(url)
        self.assertEqual(video_id, "dQw4w9WgXcQ")

    def test_extract_video_id_short_url(self):
        """단축 URL에서 video ID 추출"""
        from video_metadata_generator import VideoMetadataGenerator

        url = "https://youtu.be/dQw4w9WgXcQ"
        video_id = VideoMetadataGenerator.extract_video_id(url)
        self.assertEqual(video_id, "dQw4w9WgXcQ")

    def test_extract_video_id_embed_url(self):
        """임베드 URL에서 video ID 추출"""
        from video_metadata_generator import VideoMetadataGenerator

        url = "https://www.youtube.com/embed/dQw4w9WgXcQ"
        video_id = VideoMetadataGenerator.extract_video_id(url)
        self.assertEqual(video_id, "dQw4w9WgXcQ")

    def test_extract_video_id_invalid_url(self):
        """잘못된 URL에서 예외 발생"""
        from video_metadata_generator import VideoMetadataGenerator

        url = "https://example.com/video"
        with self.assertRaises(ValueError):
            VideoMetadataGenerator.extract_video_id(url)

    # =========================================================================
    # has_transcript 테스트
    # =========================================================================
    @patch('video_metadata_generator.YouTubeTranscriptApi')
    def test_has_transcript_manual_exists(self, mock_api):
        """수동 자막이 있는 경우 True 반환"""
        mock_transcript_list = MagicMock()
        mock_transcript_list.find_transcript.return_value = MagicMock()
        mock_api.list_transcripts.return_value = mock_transcript_list

        result = self.generator.has_transcript("test_video_id")

        self.assertTrue(result)
        mock_api.list_transcripts.assert_called_once_with("test_video_id")

    @patch('video_metadata_generator.YouTubeTranscriptApi')
    def test_has_transcript_auto_generated_exists(self, mock_api):
        """자동 생성 자막만 있는 경우 True 반환"""
        mock_transcript_list = MagicMock()
        mock_transcript_list.find_transcript.side_effect = Exception("No manual transcript")
        mock_transcript_list.find_generated_transcript.return_value = MagicMock()
        mock_api.list_transcripts.return_value = mock_transcript_list

        result = self.generator.has_transcript("test_video_id")

        self.assertTrue(result)

    @patch('video_metadata_generator.YouTubeTranscriptApi')
    def test_has_transcript_none_exists(self, mock_api):
        """자막이 없는 경우 False 반환"""
        mock_transcript_list = MagicMock()
        mock_transcript_list.find_transcript.side_effect = Exception("No transcript")
        mock_transcript_list.find_generated_transcript.side_effect = Exception("No transcript")
        mock_api.list_transcripts.return_value = mock_transcript_list

        result = self.generator.has_transcript("test_video_id")

        self.assertFalse(result)

    @patch('video_metadata_generator.YouTubeTranscriptApi')
    def test_has_transcript_api_error(self, mock_api):
        """API 에러 시 False 반환"""
        mock_api.list_transcripts.side_effect = Exception("API Error")

        result = self.generator.has_transcript("test_video_id")

        self.assertFalse(result)

    # =========================================================================
    # transcribe_with_gemini 테스트
    # =========================================================================
    def test_transcribe_with_gemini_invalid_path(self):
        """잘못된 GCS 경로에서 빈 문자열 반환"""
        result = self.generator.transcribe_with_gemini("invalid/path/video.mp4")
        self.assertEqual(result, "")

    def test_transcribe_with_gemini_empty_path(self):
        """빈 경로에서 빈 문자열 반환"""
        result = self.generator.transcribe_with_gemini("")
        self.assertEqual(result, "")

    def test_transcribe_with_gemini_none_path(self):
        """None 경로에서 빈 문자열 반환"""
        result = self.generator.transcribe_with_gemini(None)
        self.assertEqual(result, "")

    @patch('video_metadata_generator.VERTEXAI_AVAILABLE', True)
    @patch('video_metadata_generator.vertexai')
    @patch('video_metadata_generator.GenerativeModel')
    @patch('video_metadata_generator.Part')
    def test_transcribe_with_gemini_success(self, mock_part, mock_model_cls, mock_vertexai):
        """Gemini 전사 성공 테스트"""
        # 모킹 설정
        mock_model = MagicMock()
        mock_response = MagicMock()
        mock_response.text = "전사된 텍스트입니다."
        mock_model.generate_content.return_value = mock_response
        mock_model_cls.return_value = mock_model

        mock_video_part = MagicMock()
        mock_part.from_uri.return_value = mock_video_part

        # Vertex AI 초기화 모킹
        self.generator._vertexai_initialized = False

        result = self.generator.transcribe_with_gemini("gs://bucket/video.mp4")

        self.assertEqual(result, "전사된 텍스트입니다.")

    # =========================================================================
    # _get_video_mime_type 테스트
    # =========================================================================
    def test_get_video_mime_type_mp4(self):
        """MP4 파일 MIME 타입"""
        from video_metadata_generator import VideoMetadataGenerator

        result = VideoMetadataGenerator._get_video_mime_type("video.mp4")
        self.assertEqual(result, "video/mp4")

    def test_get_video_mime_type_webm(self):
        """WebM 파일 MIME 타입"""
        from video_metadata_generator import VideoMetadataGenerator

        result = VideoMetadataGenerator._get_video_mime_type("video.webm")
        self.assertEqual(result, "video/webm")

    def test_get_video_mime_type_unknown(self):
        """알 수 없는 확장자는 video/mp4 반환"""
        from video_metadata_generator import VideoMetadataGenerator

        result = VideoMetadataGenerator._get_video_mime_type("video.xyz")
        self.assertEqual(result, "video/mp4")

    # =========================================================================
    # process_video Gemini fallback 테스트
    # =========================================================================
    @patch('video_metadata_generator.YouTubeTranscriptApi')
    def test_process_video_with_transcript(self, mock_api):
        """자막이 있는 영상 처리"""
        # YouTube API 응답 모킹
        self.mock_youtube.videos().list().execute.return_value = {
            'items': [{
                'snippet': {
                    'title': '테스트 영상',
                    'description': '영상 설명',
                    'channelTitle': '테스트 채널',
                    'publishedAt': '2026-01-01T00:00:00Z',
                }
            }]
        }

        # 자막 API 모킹
        mock_transcript_list = MagicMock()
        mock_transcript = MagicMock()
        mock_transcript.fetch.return_value = [{'text': '자막 텍스트'}]
        mock_transcript_list.find_transcript.return_value = mock_transcript
        mock_api.list_transcripts.return_value = mock_transcript_list

        # 메타데이터 생성 모킹
        self.mock_metadata_generator.generate_metadata.return_value = {
            'type': '기술정보',
            'source': 'YOUTUBE'
        }

        result = self.generator.process_video("https://www.youtube.com/watch?v=test123")

        self.assertEqual(result['transcript_source'], 'youtube_transcript')
        self.mock_metadata_generator.generate_metadata.assert_called_once()

    @patch('video_metadata_generator.YouTubeTranscriptApi')
    def test_process_video_description_fallback(self, mock_api):
        """자막 없고 Gemini 미사용 시 description fallback"""
        # YouTube API 응답 모킹
        self.mock_youtube.videos().list().execute.return_value = {
            'items': [{
                'snippet': {
                    'title': '테스트 영상',
                    'description': 'Fallback 설명',
                    'channelTitle': '테스트 채널',
                    'publishedAt': '2026-01-01T00:00:00Z',
                }
            }]
        }

        # 자막 없음 모킹
        mock_api.list_transcripts.side_effect = Exception("No transcript")

        # 메타데이터 생성 모킹
        self.mock_metadata_generator.generate_metadata.return_value = {
            'type': '기술정보'
        }

        result = self.generator.process_video(
            "https://www.youtube.com/watch?v=test123",
            use_gemini_fallback=False
        )

        self.assertEqual(result['transcript_source'], 'description_fallback')


class TestVertexAIInitialization(unittest.TestCase):
    """Vertex AI 초기화 테스트"""

    @patch('video_metadata_generator.build')
    @patch('video_metadata_generator.MetadataGenerator')
    def test_init_vertexai_missing_project_id(self, mock_metadata_gen, mock_build):
        """GCP_PROJECT_ID 없을 때 초기화 실패"""
        mock_build.return_value = MagicMock()
        mock_metadata_gen.return_value = MagicMock()

        os.environ['YOUTUBE_API_KEY'] = 'test_key'
        if 'GCP_PROJECT_ID' in os.environ:
            del os.environ['GCP_PROJECT_ID']

        from video_metadata_generator import VideoMetadataGenerator
        generator = VideoMetadataGenerator()

        result = generator._init_vertexai()

        self.assertFalse(result)

        # 정리
        del os.environ['YOUTUBE_API_KEY']


def run_tests():
    """테스트 실행"""
    print("\n" + "=" * 60)
    print("Phase 1 Unit Tests: youtube-subtitle")
    print("=" * 60 + "\n")

    # 테스트 로더
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()

    # 테스트 추가
    suite.addTests(loader.loadTestsFromTestCase(TestVideoMetadataGeneratorPhase1))
    suite.addTests(loader.loadTestsFromTestCase(TestVertexAIInitialization))

    # 테스트 실행
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)

    # 결과 요약
    print("\n" + "=" * 60)
    print("Test Summary")
    print("=" * 60)
    print(f"Tests run: {result.testsRun}")
    print(f"Failures: {len(result.failures)}")
    print(f"Errors: {len(result.errors)}")
    print(f"Skipped: {len(result.skipped)}")

    if result.wasSuccessful():
        print("\n[PASS] All Phase 1 tests passed!")
        return 0
    else:
        print("\n[FAIL] Some tests failed")
        return 1


if __name__ == "__main__":
    exit_code = run_tests()
    sys.exit(exit_code)
