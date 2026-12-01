import time
from chunker import Chunker
from compressor import Compressor
from s3_service import S3Service
from sqs_service import SqsService
from conciliation_service import ConciliationService
from utils import build_date_prefix
from config import BUCKET_NAME_UPLOAD_CHUNKS
from shared_layer.services.observability import get_logger 

logger = get_logger("conciliation-orchestrator")



class Orchestrator:

    def __init__(self,s3_service: S3Service,chunk_service: Chunker,compressor_service: Compressor,sqs_service: SqsService,conciliation_service:ConciliationService) -> None:
        self._s3_service = s3_service
        self._chunk_service = chunk_service
        self._compressor_service = compressor_service
        self._sqs_service = sqs_service
        self._conciliation_service = conciliation_service



    def process(self, bucket_name: str, key: str) -> None:
        start = time.perf_counter()
        logger.info("file_processing_started", extra={"bucket": bucket_name, "key": key})

        chunk_paths = []
        compressed_paths = []
        file_hash = None
        created = False
        try:
            stream = self._s3_service.read_stream(bucket_name, key)
            results = self._chunk_service.create_chunks(stream)

            chunk_paths = results.chunks
            chunk_numbers= len(chunk_paths)
            file_hash = results.sha256

            logger.append_keys(file_id=file_hash)
            logger.info("chunks_created", extra={"chunks": chunk_numbers})

            created = self._conciliation_service.create_conciliation(files_hash=file_hash,
                                                                     key_bucket=key,
                                                                     name_bucket=bucket_name,
                                                                     chunks=chunk_numbers
                                                                     )
            if not created:
                logger.info("file_skipped", extra={"reason": "already_processed"})
                return

            compressed_paths = self._compressor_service.compress_files(chunk_paths)

            date_prefix = build_date_prefix(key)

            uploaded_files = self._s3_service.upload_files(compressed_paths, 
                                                           bucket_name=BUCKET_NAME_UPLOAD_CHUNKS,
                                                            prefix=date_prefix)

            self._sqs_service.send_messages(bucket=BUCKET_NAME_UPLOAD_CHUNKS,
                                            keys=uploaded_files,
                                            file_id=file_hash)
            
            logger.info("chunks_enqueued", extra={
                "chunks": len(uploaded_files),
                "duration_ms": int((time.perf_counter() - start) * 1000),
            })
            
            
        except Exception:
            logger.exception("file_processing_failed", extra={"bucket": bucket_name, "key": key})
            if created:
                self._conciliation_service.mark_failed(file_id=file_hash)
            raise
        finally:
            self._compressor_service.cleanup(compressed_paths)
            self._chunk_service.cleanup(chunk_paths)
            logger.remove_keys(["file_id"])