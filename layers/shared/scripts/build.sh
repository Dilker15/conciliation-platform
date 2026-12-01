
#!/usr/bin/env bash
set -euo pipefail

# Directorio raíz del proyecto, independientemente de dónde se ejecute.
PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

BUILD_DIR="$PROJECT_ROOT/build"
LAYER_DIR="$BUILD_DIR/python"
ZIP_FILE="$PROJECT_ROOT/shared_layer.zip"

echo "==> Limpiando build anterior..."
rm -rf "$BUILD_DIR"
rm -f "$ZIP_FILE"

echo "==> Preparando estructura de la Layer..."
mkdir -p "$LAYER_DIR"

echo "==> Copiando código compartido..."
cp -R "$PROJECT_ROOT/python/shared_layer" "$LAYER_DIR/"

echo "==> Instalando dependencias en build/python..."
python3 -m pip install \
  -r "$PROJECT_ROOT/requirements.txt" \
  -t "$LAYER_DIR"

echo "==> Generando ZIP..."
(
  cd "$BUILD_DIR"
  zip -qr "$ZIP_FILE" python
)

echo "==> Verificando estructura del ZIP..."
unzip -l "$ZIP_FILE" | head -30

echo "==> Build finalizado: $ZIP_FILE"