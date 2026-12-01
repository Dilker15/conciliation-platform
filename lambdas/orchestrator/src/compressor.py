import gzip
import time                                                                      
from pathlib import Path
import shutil
from config import SERVICE_NAME                                                  
from shared_layer.services.observability import get_logger                       

logger = get_logger(SERVICE_NAME)                                                


class Compressor:

    def __init__(self):
        pass

    def compress_files(self, pathToCompress: list[Path]) -> list[Path]:
        start = time.perf_counter()                                              
        paths_compressed: list[Path] = []

        for path in pathToCompress:
            output_path = path.with_suffix(path.suffix + ".gz")

            with open(path, "rb") as f_input:
                with gzip.open(output_path, "wb") as f_output:
                    shutil.copyfileobj(f_input, f_output)

            paths_compressed.append(output_path)

        logger.info("chunks_compressed", extra={                                 
            "files": len(paths_compressed),
            "duration_ms": int((time.perf_counter() - start) * 1000),
        })
        return paths_compressed

    def cleanup(self, paths: list[Path]) -> None:
        for path in paths:
            path.unlink(missing_ok=True)
        logger.debug("tmp_files_removed", extra={"files": len(paths)})           