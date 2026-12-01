import time                                                                      
import boto3
from botocore.response import StreamingBody
from pathlib import Path
from config import SERVICE_NAME                                                  
from shared_layer.services.observability import get_logger                       

logger = get_logger(SERVICE_NAME)                                                


class S3Service:

    def __init__(self):
        self._client = boto3.client("s3")

    def read_stream(self, bucket: str, key: str) -> StreamingBody:

        response = self._client.get_object(
            Bucket=bucket,
            Key=key,
        )
        logger.debug("s3_stream_opened", extra={"bucket": bucket, "key": key})   
        return response["Body"]

    def upload_files(self, local_paths: list[Path], bucket_name: str, prefix: str) -> list[str]:

        start = time.perf_counter()                                              
        uploaded_keys: list[str] = []
        prefix = prefix.rstrip("/")

        for path in local_paths:
            s3_key = f"{prefix}/{path.name}"

            self._client.upload_file(
                str(path),
                bucket_name,
                s3_key,
            )
            uploaded_keys.append(s3_key)

        for key in uploaded_keys:
            logger.debug("chunk_uploaded", extra={"bucket": bucket_name, "key": key})  

        logger.info("chunks_uploaded", extra={                                   
            "bucket": bucket_name,
            "prefix": prefix,
            "files": len(uploaded_keys),
            "duration_ms": int((time.perf_counter() - start) * 1000),
        })
        return uploaded_keys