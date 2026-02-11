"""
Main execution script for Kia Metadata Generator
"""
import argparse
import os
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from config import Settings
from utils import setup_logger, GCSHelper
from modules import TextExtractor, MetadataGenerator, CSVHandler, VideoMetadataGenerator
from tqdm import tqdm
from datetime import datetime


def _list_input_files(settings: Settings, gcs_helper: GCSHelper, logger) -> list[str]:
    """
    Resolve input sources into a list of GCS URIs.

    Supported:
    - GCS_INPUT_BUCKET (+ optional GCS_INPUT_PREFIX): bucket-wide batch
    - legacy GCS_INPUT_FOLDER (gs://bucket/prefix): prefix batch
    - GCS_INPUT_PATH with wildcard like gs://bucket/prefix/* : treated as prefix batch
    """
    # 1) Preferred: bucket + prefix
    if getattr(settings, "gcs_input_bucket", ""):
        bucket_name = settings.gcs_input_bucket
        prefix = getattr(settings, "gcs_input_prefix", "") or ""
        logger.info(f"\n[LISTING] Files in gs://{bucket_name}/{prefix}")
        return gcs_helper.list_blobs(bucket_name=bucket_name, prefix=prefix, suffix="")

    # 2) Legacy folder URI: gs://bucket/prefix
    if settings.gcs_input_folder:
        bucket_name, prefix = settings.parse_gcs_uri(settings.gcs_input_folder)
        logger.info(f"\n[LISTING] Files in gs://{bucket_name}/{prefix}")
        return gcs_helper.list_blobs(bucket_name=bucket_name, prefix=prefix, suffix="")

    # 3) Wildcard path: gs://bucket/prefix/*
    if settings.gcs_input_path and "*" in settings.gcs_input_path:
        base = settings.gcs_input_path.split("*", 1)[0]
        bucket_name, prefix = settings.parse_gcs_uri(base)
        logger.info(f"\n[LISTING] Files in gs://{bucket_name}/{prefix}")
        return gcs_helper.list_blobs(bucket_name=bucket_name, prefix=prefix, suffix="")

    return []


def process_single_file(settings: Settings, logger) -> bool:
    """Process a single file from GCS
    
    Args:
        settings: Settings instance
        logger: Logger instance
        
    Returns:
        True if successful, False otherwise
    """
    try:
        logger.info("=" * 60)
        logger.info("Starting Kia Metadata Generator - Single File Mode")
        logger.info("=" * 60)
        
        # Initialize components
        logger.info("Initializing components...")
        text_extractor = TextExtractor(
            project_id=settings.gcp_project_id,
            location=settings.documentai_location,
            processor_id=settings.documentai_processor_id
        )
        
        metadata_generator = MetadataGenerator()
        
        gcs_helper = GCSHelper(project_id=settings.gcp_project_id)
        csv_handler = CSVHandler(gcs_helper=gcs_helper)
        
        # Check file size
        size_bytes = gcs_helper.get_blob_size(settings.gcs_input_path)
        
        if size_bytes > settings.documentai_max_sync_bytes:
            logger.info(f"[WARNING] File size ({size_bytes} bytes) exceeds sync limit. Switching to async batch processing.")
            
            # Generate temporary output prefix
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            temp_output_prefix = f"gs://{settings.gcs_output_bucket}/temp_async_output/{timestamp}/"
            
            extracted_data = text_extractor.batch_process_document(
                gcs_uri=settings.gcs_input_path,
                gcs_output_uri_prefix=temp_output_prefix,
                gcs_helper=gcs_helper
            )
        else:
            extracted_data = text_extractor.extract_text_from_gcs(
                gcs_uri=settings.gcs_input_path
            )
        
        # Save extracted text to parsing folder
        try:
            input_file_name_base = settings.gcs_input_path.split('/')[-1]
            parsing_file_name = f"{input_file_name_base}.txt"
            # Construct parsing output path: output/metadata/parsing/filename.txt
            parsing_blob_path = f"{settings.gcs_output_path.rstrip('/')}/parsing/{parsing_file_name}"
            
            logger.info(f"\n[SAVING] Saving extracted text to {parsing_blob_path}...")
            csv_handler.gcs_helper.upload_from_string(
                bucket_name=settings.gcs_output_bucket,
                blob_name=parsing_blob_path,
                content=extracted_data.get('full_text', ''),
                content_type='text/plain',
                encoding='utf-8-sig'
            )
        except Exception as e:
            logger.error(f"[ERROR] Failed to save extracted text: {e}")

        # Generate metadata
        logger.info("\n[PROCESSING] Generating metadata...")
        metadata = metadata_generator.generate_metadata(extracted_data)
        
        # Create DataFrame and save to GCS
        logger.info("\n[SAVING] Saving metadata to GCS...")
        df = csv_handler.create_dataframe([metadata])
        
        # Generate output file name from input file name
        input_file_name = settings.gcs_input_path.split('/')[-1]
        output_file_name = f"{input_file_name.rsplit('.', 1)[0]}_metadata.csv"
        
        gcs_uri = csv_handler.save_to_gcs(
            df=df,
            bucket_name=settings.gcs_output_bucket,
            blob_path=settings.gcs_output_path,
            file_name=output_file_name
        )
        
        # Optional: Save locally as backup
        # local_output_path = project_root / 'data' / 'local_output' / output_file_name
        # csv_handler.save_locally(df, str(local_output_path))
        
        # Generate and display report
        logger.info("\n" + "=" * 60)
        logger.info("PROCESSING COMPLETE")
        logger.info("=" * 60)
        report = csv_handler.generate_report(df)
        print(report)
        
        logger.info(f"\n[SUCCESS] CSV saved to GCS: {gcs_uri}")
        # logger.info(f"[SUCCESS] CSV saved locally: {local_output_path}")
        
        return True
    
    except Exception as e:
        logger.error(f"\n[ERROR] Error processing file: {str(e)}")
        import traceback
        traceback.print_exc()
        return False


def process_video(settings: Settings, logger) -> bool:
    """Process a YouTube video: extract captions and generate metadata CSV

    Reads YOUTUBE_URL from environment variables.

    Args:
        settings: Settings instance
        logger: Logger instance

    Returns:
        True if successful, False otherwise
    """
    try:
        logger.info("=" * 60)
        logger.info("Starting Kia Metadata Generator - Video Mode")
        logger.info("=" * 60)

        youtube_url = os.getenv('YOUTUBE_URL')
        if not youtube_url:
            logger.error("YOUTUBE_URL environment variable is not set")
            return False

        logger.info(f"YouTube URL: {youtube_url}")

        # Initialize components
        video_gen = VideoMetadataGenerator()
        gcs_helper = GCSHelper(project_id=settings.gcp_project_id)
        csv_handler = CSVHandler(gcs_helper=gcs_helper)

        # Process video
        video_id = VideoMetadataGenerator.extract_video_id(youtube_url)
        parsing_blob_path = f"gs://{settings.gcs_output_bucket}/{settings.gcs_output_path.rstrip('/')}/parsing/{video_id}.txt"
        
        metadata = video_gen.process_video(
            youtube_url, 
            gcs_helper=gcs_helper,
            save_parsing_path=parsing_blob_path
        )

        # Create DataFrame and save to GCS
        logger.info("\n[SAVING] Saving video metadata to GCS...")
        df = csv_handler.create_dataframe([metadata])

        video_id = VideoMetadataGenerator.extract_video_id(youtube_url)
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        output_file_name = f"video_{video_id}_{timestamp}_metadata.csv"

        gcs_uri = csv_handler.save_to_gcs(
            df=df,
            bucket_name=settings.gcs_output_bucket,
            blob_path=settings.gcs_output_path,
            file_name=output_file_name
        )

        logger.info("\n" + "=" * 60)
        logger.info("VIDEO PROCESSING COMPLETE")
        logger.info("=" * 60)
        report = csv_handler.generate_report(df)
        print(report)

        logger.info(f"\n[SUCCESS] CSV saved to GCS: {gcs_uri}")
        return True

    except Exception as e:
        logger.error(f"\n[ERROR] Error processing video: {str(e)}")
        import traceback
        traceback.print_exc()
        return False


def process_video_batch_mode(settings: Settings, logger, use_gemini_fallback: bool = True) -> bool:
    """Process multiple YouTube videos from YOUTUBE_URLS environment variable

    Args:
        settings: Settings instance
        logger: Logger instance
        use_gemini_fallback: Whether to use Gemini transcription for videos without captions

    Returns:
        True if successful, False otherwise
    """
    try:
        logger.info("=" * 60)
        logger.info("Starting Kia Metadata Generator - Video Batch Mode")
        logger.info("=" * 60)

        youtube_urls_str = os.getenv('YOUTUBE_URLS', '')
        if not youtube_urls_str:
            logger.error("YOUTUBE_URLS environment variable is not set")
            return False

        youtube_urls = [url.strip() for url in youtube_urls_str.split(',') if url.strip()]
        if not youtube_urls:
            logger.error("No valid YouTube URLs found in YOUTUBE_URLS")
            return False

        logger.info(f"Found {len(youtube_urls)} YouTube URLs to process")

        # Initialize components
        video_gen = VideoMetadataGenerator()
        gcs_helper = GCSHelper(project_id=settings.gcp_project_id)
        csv_handler = CSVHandler(gcs_helper=gcs_helper)

        # Process videos in batch
        results, errors = video_gen.process_video_batch(
            youtube_urls=youtube_urls,
            gcs_helper=gcs_helper,
            output_bucket=settings.gcs_output_bucket,
            output_path=settings.gcs_output_path,
            use_gemini_fallback=use_gemini_fallback
        )

        if not results:
            logger.error("No videos were successfully processed")
            return False

        # Create DataFrame with all successful metadata
        all_metadata = [r['metadata'] for r in results]
        logger.info(f"\n[SAVING] Saving batch metadata for {len(all_metadata)} videos to GCS...")
        df = csv_handler.create_dataframe(all_metadata)

        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        output_file_name = f"video_batch_{timestamp}_metadata.csv"

        gcs_uri = csv_handler.save_to_gcs(
            df=df,
            bucket_name=settings.gcs_output_bucket,
            blob_path=settings.gcs_output_path,
            file_name=output_file_name
        )

        # Generate and display report
        logger.info("\n" + "=" * 60)
        logger.info("VIDEO BATCH PROCESSING COMPLETE")
        logger.info("=" * 60)
        logger.info(f"Total: {len(youtube_urls)} | Success: {len(results)} | Failed: {len(errors)}")

        if errors:
            logger.warning("\nFailed videos:")
            for err in errors:
                logger.warning(f"  - {err['url']}: {err['error']}")

        report = csv_handler.generate_report(df)
        print(report)

        logger.info(f"\n[SUCCESS] Batch CSV saved to GCS: {gcs_uri}")
        return True

    except Exception as e:
        logger.error(f"\n[ERROR] Error processing video batch: {str(e)}")
        import traceback
        traceback.print_exc()
        return False


def process_gcs_video(settings: Settings, logger) -> bool:
    """Process a GCS video: transcribe with Gemini and generate metadata CSV

    Pipeline:
    1. Transcribe video from GCS using Gemini 2.0 Flash
    2. Save transcript to output-data/parsing/{video_name}.txt
    3. Generate metadata using MetadataGenerator
    4. Create CSV using CSVHandler
    5. Upload CSV to output-data/{video_name}_metadata.csv

    Reads GCS_VIDEO_PATH from environment variables.

    Args:
        settings: Settings instance
        logger: Logger instance

    Returns:
        True if successful, False otherwise
    """
    try:
        logger.info("=" * 60)
        logger.info("Starting Kia Metadata Generator - GCS Video Mode")
        logger.info("=" * 60)

        gcs_video_path = os.getenv('GCS_VIDEO_PATH')
        if not gcs_video_path:
            logger.error("GCS_VIDEO_PATH environment variable is not set")
            return False

        if not gcs_video_path.startswith('gs://'):
            logger.error(f"Invalid GCS path: {gcs_video_path}. Must start with 'gs://'")
            return False

        logger.info(f"GCS Video Path: {gcs_video_path}")

        # Initialize components
        logger.info("Initializing components...")
        gcs_helper = GCSHelper(project_id=settings.gcp_project_id)
        csv_handler = CSVHandler(gcs_helper=gcs_helper)
        metadata_generator = MetadataGenerator()

        # Extract video file name
        video_file_name = gcs_video_path.split('/')[-1]
        video_name_base = video_file_name.rsplit('.', 1)[0] if '.' in video_file_name else video_file_name

        logger.info(f"Processing video: {video_file_name}")

        # Step 1: Transcribe video with Gemini
        logger.info("\n[STEP 1] Transcribing video with Gemini 2.0 Flash...")

        try:
            import google.genai as genai

            # Initialize Gemini client
            genai_client = genai.Client(
                vertexai=True,
                project=settings.gcp_project_id,
                location=os.getenv('VERTEX_AI_LOCATION', 'us-central1')
            )

            # Create video part from GCS URI
            video_part = genai.types.Part.from_uri(
                file_uri=gcs_video_path,
                mime_type=_get_video_mime_type(gcs_video_path)
            )

            # Transcription prompt
            prompt = """당신은 전문 음성 전사 시스템입니다.
첨부된 영상의 음성을 정확하게 텍스트로 변환해주세요.

규칙:
1. 모든 말을 그대로 받아 적어주세요 (Verbatim transcription)
2. 문법 교정이나 수정을 하지 마세요
3. 한국어와 영어를 구분하여 처리해주세요
4. 알아듣기 어려운 부분은 [inaudible]로 표시해주세요

출력 형식:
순수 텍스트만 출력하세요. 설명이나 주석을 추가하지 마세요."""

            response = genai_client.models.generate_content(
                model='gemini-2.0-flash',
                contents=[video_part, prompt]
            )

            transcript_text = response.text.strip()
            logger.info(f"Transcription completed: {len(transcript_text)} characters")

        except Exception as e:
            logger.error(f"Failed to transcribe video with Gemini: {e}")
            return False

        # Step 2: Save transcript to parsing folder
        logger.info("\n[STEP 2] Saving transcript to GCS parsing folder...")

        parsing_file_name = f"{video_name_base}.txt"
        parsing_blob_path = f"output-data/parsing/{parsing_file_name}"

        parsing_gcs_uri = gcs_helper.upload_from_string(
            bucket_name=settings.gcs_output_bucket,
            blob_name=parsing_blob_path,
            content=transcript_text,
            content_type='text/plain',
            encoding='utf-8-sig'
        )
        logger.info(f"Transcript saved to: {parsing_gcs_uri}")

        # Step 3: Generate metadata
        logger.info("\n[STEP 3] Generating metadata...")

        full_text = (
            f"[Video File] {video_file_name}\n"
            f"[GCS Path] {gcs_video_path}\n"
            f"[Transcript Source] gemini_transcription\n\n"
            f"[Transcript]\n{transcript_text}"
        )

        extracted_data = {
            'full_text': full_text,
            'gcs_uri': gcs_video_path,
            'transcript_source': 'gemini_transcription',
        }

        metadata = metadata_generator.generate_metadata(extracted_data, source_type='video')
        metadata['transcript_source'] = 'gemini_transcription'

        logger.info("Metadata generation completed")

        # Step 4: Create CSV
        logger.info("\n[STEP 4] Creating CSV file...")

        df = csv_handler.create_dataframe([metadata])

        # Step 5: Upload CSV to GCS
        logger.info("\n[STEP 5] Uploading CSV to GCS...")

        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        output_file_name = f"{video_name_base}_{timestamp}_metadata.csv"

        gcs_uri = csv_handler.save_to_gcs(
            df=df,
            bucket_name=settings.gcs_output_bucket,
            blob_path="output-data",
            file_name=output_file_name
        )

        # Generate and display report
        logger.info("\n" + "=" * 60)
        logger.info("GCS VIDEO PROCESSING COMPLETE")
        logger.info("=" * 60)
        report = csv_handler.generate_report(df)
        print(report)

        logger.info(f"\n[SUCCESS] Transcript saved to: {parsing_gcs_uri}")
        logger.info(f"[SUCCESS] CSV saved to GCS: {gcs_uri}")

        return True

    except Exception as e:
        logger.error(f"\n[ERROR] Error processing GCS video: {str(e)}")
        import traceback
        traceback.print_exc()
        return False


def _get_video_mime_type(path: str) -> str:
    """Get MIME type from video file path"""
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


def process_batch_files(settings: Settings, logger) -> bool:
    """Process multiple files from GCS folder
    
    Args:
        settings: Settings instance
        logger: Logger instance
        
    Returns:
        True if successful, False otherwise
    """
    try:
        logger.info("=" * 60)
        logger.info("Starting Kia Metadata Generator - Batch Mode")
        logger.info("=" * 60)
        
        # Initialize components
        logger.info("Initializing components...")
        text_extractor = TextExtractor(
            project_id=settings.gcp_project_id,
            location=settings.documentai_location,
            processor_id=settings.documentai_processor_id
        )
        
        metadata_generator = MetadataGenerator()
        
        gcs_helper = GCSHelper(project_id=settings.gcp_project_id)
        csv_handler = CSVHandler(gcs_helper=gcs_helper)
        
        # Get list of files from GCS
        all_uris = _list_input_files(settings, gcs_helper, logger)
        supported_exts = (".pptx", ".pdf", ".docx")
        file_uris = [u for u in all_uris if u.lower().endswith(supported_exts)]
        
        if not file_uris:
            logger.warning("No files found to process")
            return False
        
        logger.info(f"Found {len(file_uris)} files to process")
        
        # Process each file
        all_metadata = []
        
        for file_uri in tqdm(file_uris, desc="Processing files"):
            try:
                logger.info(f"\n📄 Processing: {file_uri}")

                # Guard: Document AI sync API has a size limit; skip oversized files to keep batch running
                try:
                    size_bytes = gcs_helper.get_blob_size(file_uri)
                except Exception as e:
                    logger.warning(f"[WARNING] Could not get size for {file_uri}: {e}. Will try processing anyway.")
                    size_bytes = 0

                if size_bytes and size_bytes > settings.documentai_max_sync_bytes:
                    logger.info(
                        f"⚠️ File size ({size_bytes} bytes) exceeds sync limit. Switching to async batch processing."
                    )
                    # Generate temporary output prefix
                    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
                    file_name = file_uri.split('/')[-1]
                    temp_output_prefix = f"gs://{settings.gcs_output_bucket}/temp_async_output/{timestamp}/{file_name}/"
                    
                    extracted_data = text_extractor.batch_process_document(
                        gcs_uri=file_uri,
                        gcs_output_uri_prefix=temp_output_prefix,
                        gcs_helper=gcs_helper
                    )
                else:
                    # Extract text (Sync)
                    extracted_data = text_extractor.extract_text_from_gcs(gcs_uri=file_uri)
                
                # Save extracted text to parsing folder
                try:
                    input_file_name_base = file_uri.split('/')[-1]
                    parsing_file_name = f"{input_file_name_base}.txt"
                    parsing_blob_path = f"{settings.gcs_output_path.rstrip('/')}/parsing/{parsing_file_name}"
                    
                    logger.info(f"Saving extracted text to {parsing_blob_path}...")
                    csv_handler.gcs_helper.upload_from_string(
                        bucket_name=settings.gcs_output_bucket,
                        blob_name=parsing_blob_path,
                        content=extracted_data.get('full_text', ''),
                        content_type='text/plain',
                        encoding='utf-8-sig'
                    )
                except Exception as e:
                    logger.error(f"Failed to save extracted text: {e}")

                # Generate metadata
                metadata = metadata_generator.generate_metadata(extracted_data)
                all_metadata.append(metadata)
                
                logger.info(f"[SUCCESS] Successfully processed: {file_uri.split('/')[-1]}")
                
            except Exception as e:
                logger.error(f"[ERROR] Error processing {file_uri}: {str(e)}")
                continue
        
        if not all_metadata:
            logger.error("No metadata generated from any files")
            return False
        
        # Create DataFrame and save to GCS
        logger.info(f"\n[SAVING] Saving metadata for {len(all_metadata)} files to GCS...")
        df = csv_handler.create_dataframe(all_metadata)
        
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        output_file_name = f"kia_batch_metadata_{timestamp}.csv"
        
        gcs_uri = csv_handler.save_to_gcs(
            df=df,
            bucket_name=settings.gcs_output_bucket,
            blob_path=settings.gcs_output_path,
            file_name=output_file_name
        )
        
        # Optional: Save locally as backup
        # local_output_path = project_root / 'data' / 'local_output' / output_file_name
        # csv_handler.save_locally(df, str(local_output_path))
        
        # Generate and display report
        logger.info("\n" + "=" * 60)
        logger.info("BATCH PROCESSING COMPLETE")
        logger.info("=" * 60)
        report = csv_handler.generate_report(df)
        print(report)
        
        logger.info(f"\n[SUCCESS] CSV saved to GCS: {gcs_uri}")
        # logger.info(f"[SUCCESS] CSV saved locally: {local_output_path}")
        
        return True
    
    except Exception as e:
        logger.error(f"\n[ERROR] Error in batch processing: {str(e)}")
        import traceback
        traceback.print_exc()
        return False


def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(
        description='Kia Metadata Generator - Extract and generate metadata from documents'
    )
    parser.add_argument(
        '--batch',
        action='store_true',
        help='Process all files in input bucket (batch mode)'
    )
    parser.add_argument(
        '--video',
        action='store_true',
        help='Process YouTube video from YOUTUBE_URL env var (video mode)'
    )
    parser.add_argument(
        '--gcs-video',
        action='store_true',
        help='Process GCS video from GCS_VIDEO_PATH env var (GCS video mode with Gemini transcription)'
    )
    parser.add_argument(
        '--video-batch',
        action='store_true',
        help='Process multiple YouTube videos from YOUTUBE_URLS env var (comma-separated)'
    )
    parser.add_argument(
        '--no-gemini-fallback',
        action='store_true',
        help='Disable Gemini transcription fallback for videos without captions'
    )
    parser.add_argument(
        '--verbose',
        action='store_true',
        help='Enable verbose logging'
    )
    
    args = parser.parse_args()
    
    # Setup logger
    import logging
    log_level = logging.DEBUG if args.verbose else logging.INFO
    logger = setup_logger(level=log_level)
    
    # Load settings
    logger.info("Loading settings from .env file...")
    settings = Settings()
    
    # Validate settings
    if not settings.validate():
        logger.error("Settings validation failed. Please check your .env file.")
        sys.exit(1)
    
    # Determine Gemini fallback setting
    use_gemini_fallback = not getattr(args, 'no_gemini_fallback', False)

    # Process files
    if args.gcs_video:
        success = process_gcs_video(settings, logger)
    elif args.video_batch:
        success = process_video_batch_mode(settings, logger, use_gemini_fallback=use_gemini_fallback)
    elif args.video:
        success = process_video(settings, logger)
    elif args.batch:
        success = process_batch_files(settings, logger)
    else:
        # If user provided wildcard like gs://bucket/prefix/*, treat it as batch automatically
        if settings.gcs_input_path and "*" in settings.gcs_input_path:
            logger.info("Detected wildcard in GCS_INPUT_PATH; switching to batch processing.")
            success = process_batch_files(settings, logger)
        else:
            if not settings.gcs_input_path:
                logger.error("GCS_INPUT_PATH must be set in .env for single file mode")
                sys.exit(1)
            success = process_single_file(settings, logger)
    
    # Exit with appropriate code
    sys.exit(0 if success else 1)


if __name__ == '__main__':
    main()
