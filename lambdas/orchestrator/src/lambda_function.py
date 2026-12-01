from urllib.parse import unquote_plus

from chunker import Chunker
from compressor import Compressor
from orchestrator import Orchestrator
from s3_service import S3Service
from sqs_service import SqsService
from shared_layer.repositories.conciliation_repository import RepositoryConciliation
from conciliation_service import ConciliationService
from shared_layer.services.observability import get_logger

from config import  QUEUE_NAME,CHUNK_SIZE



logger = get_logger("conciliation-orchestrator")
orchestrator = Orchestrator(

    s3_service=S3Service(),
    chunk_service=Chunker(CHUNK_SIZE),
    compressor_service=Compressor(),
    sqs_service=SqsService(queue_name=QUEUE_NAME),
    conciliation_service=ConciliationService(repository=RepositoryConciliation()),
)

@logger.inject_lambda_context(log_event=False, clear_state=True)
def lambda_handler(event, context):
    for record in event["Records"]:
        bucket_name = record["s3"]["bucket"]["name"]
        object_key = unquote_plus(record["s3"]["object"]["key"])
        
        orchestrator.process(bucket_name, object_key)