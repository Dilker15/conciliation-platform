import os


# =========================
# Processing configuration
# =========================

CHUNK_SIZE = int(os.environ["CHUNK_SIZE"])

TMP_DIRECTORY = os.environ.get("TMP_DIRECTORY", "/tmp")

CHUNKS_PREFIX = os.environ.get("CHUNKS_PREFIX", "chunks")


# =========================
# AWS SQS
# =========================

QUEUE_NAME = os.environ["QUEUE_NAME"]


# =========================
# AWS S3
# =========================

BUCKET_NAME_UPLOAD_CHUNKS = os.environ["BUCKET_NAME_UPLOAD_CHUNKS"]

KEY_UPLOAD_CHUNKS = os.environ["KEY_UPLOAD_CHUNKS"]


# =========================
# AWS DynamoDB
# =========================

CONCILIATION_TABLE_NAME = os.environ["CONCILIATION_TABLE_NAME"]

CHUNK_COUNTER_TABLE_NAME = os.environ["CHUNK_COUNTER_TABLE_NAME"]

SERVICE_NAME = "conciliation-orchestrator"