import boto3
import json
from config import SERVICE_NAME                                                  
from shared_layer.services.observability import get_logger                       

logger = get_logger(SERVICE_NAME)                                                


class SqsService:

    def __init__(self, queue_name: str):
        self._client = boto3.client('sqs')
        self._queue_url = queue_name

    def send_messages(self, bucket: str, keys: list[str], file_id: str) -> list[str]:
        total_chunks = len(keys)
        failed_entries: list[dict] = []

        for start in range(0, total_chunks, 10):
            batch = keys[start:start + 10]
            entries = []

            for offset, key in enumerate(batch):
                chunk_index = start + offset
                entries.append({
                    "Id": str(offset),
                    "MessageBody": json.dumps({
                        "file_id": file_id,
                        "bucket": bucket,
                        "key": key,
                        "chunk_index": chunk_index,
                        "total_chunks": total_chunks
                    })
                })

            response = self._client.send_message_batch(
                QueueUrl=self._queue_url,
                Entries=entries
            )
            logger.debug("sqs_batch_sent", extra={"batch_start": start, "batch_size": len(batch)})  

            if response.get("Failed"):
                logger.error("sqs_batch_partial_failure", extra={                
                    "batch_start": start,
                    "failed_count": len(response["Failed"]),
                    "failed": response["Failed"],
                })
                failed_entries.extend(response["Failed"])

        logger.info("sqs_send_finished", extra={                                 
            "total_chunks": total_chunks,
            "failed": len(failed_entries),
        })

        if failed_entries:
            raise RuntimeError(
                f"{len(failed_entries)} chunks no se pudieron encolar para batch {file_id}"
            )