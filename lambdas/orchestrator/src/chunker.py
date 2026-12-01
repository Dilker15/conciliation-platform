from botocore.response import StreamingBody
from pathlib import Path
from models import ChunkingResult
import time
import io
import hashlib
from config import SERVICE_NAME                                                  
from shared_layer.services.observability import get_logger                       

logger = get_logger(SERVICE_NAME)                                               


class Chunker:

    WRITE_BUFFER_SIZE = 1000

    def __init__(self, chunk_size: int):
        self._chunk_size = chunk_size

    def create_chunks(self, stream: StreamingBody) -> ChunkingResult:
        start = time.perf_counter()

        chunks: list[Path] = []

        # Hash del archivo completo
        sha256 = hashlib.sha256()

        # Convierte el stream binario en stream de texto con buffering
        text_stream = io.TextIOWrapper(stream, encoding="utf-8")

        try:
            header = next(text_stream)
        except StopIteration:
            logger.warning("file_empty")                                         
            return ChunkingResult(chunks=[], sha256=sha256.hexdigest())

        # El header también forma parte del archivo
        sha256.update(header.encode("utf-8"))

        chunk_number = 1
        records_in_chunk = 0
        total_records = 0

        chunk_path = Path(f"/tmp/chunk_{chunk_number:06}.csv")

        chunk_file = chunk_path.open(
            "w",
            encoding="utf-8",
            buffering=1024 * 1024,
        )

        chunk_file.write(header)

        write_buffer: list[str] = []

        for line in text_stream:

            # Actualizar SHA-256 con los bytes originales
            sha256.update(line.encode("utf-8"))

            write_buffer.append(line)

            records_in_chunk += 1
            total_records += 1

            # Escribe cada 1000 líneas
            if len(write_buffer) >= self.WRITE_BUFFER_SIZE:
                chunk_file.writelines(write_buffer)
                write_buffer.clear()

            # Se alcanzó el tamaño del chunk
            if records_in_chunk >= self._chunk_size:

                # Escribir lo pendiente
                if write_buffer:
                    chunk_file.writelines(write_buffer)
                    write_buffer.clear()

                chunk_file.close()
                chunks.append(chunk_path)
                logger.debug("chunk_file_written", extra={                       
                    "chunk_number": chunk_number,
                    "records": records_in_chunk,
                })

                chunk_number += 1
                records_in_chunk = 0

                chunk_path = Path(
                    f"/tmp/chunk_{chunk_number:06}.csv"
                )

                chunk_file = chunk_path.open(
                    "w",
                    encoding="utf-8",
                    buffering=1024 * 1024,
                )

                chunk_file.write(header)

        # Escribir las líneas restantes
        if write_buffer:
            chunk_file.writelines(write_buffer)

        chunk_file.close()

        if records_in_chunk > 0:
            chunks.append(chunk_path)
        else:
            chunk_path.unlink(missing_ok=True)

        # Hash final del archivo completo
        file_hash = sha256.hexdigest()

        elapsed = time.perf_counter() - start

        logger.info("chunking_finished", extra={                                 
            "file_id": file_hash,
            "records_total": total_records,
            "chunks": len(chunks),
            "duration_ms": int(elapsed * 1000),
        })

        return ChunkingResult(
            chunks=chunks,
            sha256=file_hash,
        )

    def cleanup(self, paths: list[Path]) -> None:
        for path in paths:
            path.unlink(missing_ok=True)
        logger.debug("tmp_files_removed", extra={"files": len(paths)})          