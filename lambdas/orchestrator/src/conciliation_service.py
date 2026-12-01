from datetime import datetime, timezone
from shared_layer.repositories.conciliation_repository import RepositoryConciliation
from shared_layer.models.conciliation import ConciliationData
from config import SERVICE_NAME                                                  
from shared_layer.services.observability import get_logger                       

logger = get_logger(SERVICE_NAME)                                                


class ConciliationService:

    def __init__(self, repository: RepositoryConciliation):
        self._repository = repository

    def create_conciliation(self, files_hash: str, key_bucket: str, name_bucket: str, chunks: int) -> bool:
        data = ConciliationData(
                    file_hash=files_hash,
                    file_key=key_bucket,
                    bucket_name=name_bucket,
                    total_chunks=chunks,
                    processed_chunks=0,
                    total_records=0,
                    records_successful=0,
                    records_failed=0,
                    status="CREATED",
                    updated_at=datetime.now(timezone.utc),
                    created_at=datetime.now(timezone.utc),
                )
        result = self._repository.create_conciliation(data)
        if result:                                                               
            logger.info("conciliation_created", extra={"total_chunks": chunks})  
        return result

    def mark_failed(self, file_id: str) -> None:
        self._repository.mark_failed(file_hash=file_id)
        logger.warning("conciliation_marked_failed")                             