#!/bin/bash

set -e

echo " Eliminando build anterior..."
rm -rf build
rm -f lambda.zip

echo " Creando carpeta build..."
mkdir build

echo " Instalando dependencias..."
pip3 install -r requirements.txt -t build

echo " Copiando código fuente..."
cp -R src/* build/

echo " Generando lambda.zip..."
cd build
zip -rq ../lambda.zip .

cd ..

echo "Build completado."
echo "Archivo generado: lambda.zip"