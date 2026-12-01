# Conciliation Platform

Sistema de conciliación de archivos de liquidaciones (*settlements*) contra transacciones propias, construido 100 % serverless sobre AWS. Procesa archivos grandes en paralelo, detecta diferencias entre lo que reporta el proveedor de pagos y lo que registró la fintech, y deja el resultado trazable por archivo.

> Proyecto personal de portafolio. Los datos usados son de prueba.

![Diagrama de arquitectura de la plataforma de conciliación](screenshots/arquitectura.png)

## Qué resuelve

Un proveedor de pagos envía un archivo con las liquidaciones del día. La plataforma lo valida, lo normaliza y lo cruza contra las transacciones de la fintech para clasificar cada registro:

| Resultado | Significado |
|---|---|
| `MATCHED` | La liquidación coincide con la transacción (monto, moneda y proveedor). |
| `MISMATCH` | Existe en ambos lados pero difiere en monto, moneda o proveedor. |
| `UNMATCHED_BANK_ONLY` | Está en la liquidación pero no hay transacción en la ventana de búsqueda. |
| `UNMATCHED_FINTECH_ONLY` | Transacción `PENDING` vencida que nunca apareció en una liquidación. |
| `DECLINED` | Liquidación con estado distinto de `SETTLED`. |

## Galería

Capturas de una ejecución real de la plataforma sobre datos de prueba. Haz clic en cualquier imagen para verla a tamaño completo.

<table>
  <tr>
    <td colspan="2" align="center">
      <a href="screenshots/stepfuncion-workflow.png">
        <img src="screenshots/stepfuncion-workflow.png" alt="Máquina de estados de conciliación en AWS Step Functions" width="100%">
      </a>
      <br>
      <sub><b>Step Functions &middot; Reconciliation Workflow</b><br>Exporta los <i>settlements</i> a Parquet, lanza las consultas en Athena, espera con <i>polling</i> (<code>WaitForAthena</code>) y aplica los resultados antes de marcar el archivo como conciliado.</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top" align="center">
      <a href="screenshots/observability-cloud-watch-1.png">
        <img src="screenshots/observability-cloud-watch-1.png" alt="Dashboard de CloudWatch con los eventos del pipeline" width="100%">
      </a>
      <br>
      <sub><b>Trazabilidad por <code>file_id</code></b><br>Eventos del orquestador, validación de registros por <i>chunk</i>, duración de la exportación a Parquet y datos escaneados por cada regla de Athena.</sub>
    </td>
    <td width="50%" valign="top" align="center">
      <a href="screenshots/observability-cloud-watch-2.png">
        <img src="screenshots/observability-cloud-watch-2.png" alt="Dashboard de CloudWatch con los resultados de conciliación" width="100%">
      </a>
      <br>
      <sub><b>Resultados y rendimiento</b><br>Conciliadas, diferencias, solo banco, solo fintech y declinadas; duraciones por <i>chunk</i> y por archivo, y el trabajo evitado gracias a la idempotencia (<code>file_skipped</code>).</sub>
    </td>
  </tr>
</table>

## Arquitectura

```
S3 (archivo) → Lambda orchestrator → S3 (chunks .csv.gz) → SQS → Lambda normalize-parser
                                                                      │
                                                                      ▼
                                                              DynamoDB (estado)
                                                                      │  último chunk completado
                                                                      ▼
                                                      EventBridge ("parserCompleted")
                                                                      │
                                                                      ▼
                                                  Step Functions · Reconciliation Workflow
```

### Flujo de punta a punta

1. Se sube un archivo a S3 (manual o automático).
2. La Lambda `orchestrator` lo lee en streaming, lo divide en *chunks* comprimidos (`.csv.gz`), los sube a S3 y publica cada uno en SQS en lotes de 10. Calcula el SHA-256 del archivo y lo usa como `file_id`.
3. `normalize-parser` consume cada chunk, lo descomprime en streaming, valida y normaliza las filas, y guarda *settlements* válidos y errores en DynamoDB.
4. El chunk que completa el archivo dispara un evento `parserCompleted` en EventBridge, que inicia la máquina de estados.
5. Step Functions exporta los *settlements* a Parquet, lanza las consultas en Athena, espera con polling, aplica los resultados y marca el archivo como conciliado.

### Máquina de estados

La definición está versionada en [`infra/statemachine/template.yaml`](infra/statemachine/template.yaml) (CloudFormation):

```
ExportParquetFile → StartAthenaQueries → CheckAthenaQueriesStatus → CheckAthenaStatus (Choice)
                                                                      ├─ SUCCEEDED → ApplyResults → MarkFileReconciled → End
                                                                      ├─ RUNNING   → WaitForAthena (10 s) → CheckAthenaQueriesStatus
                                                                      └─ FAILED / Default → AthenaFailed (Fail)
```

Cada tarea Lambda tiene política de *retry* con backoff exponencial (`IntervalSeconds: 5`, `BackoffRate: 2`; 3 reintentos en la exportación y 2 en el resto). El rol de ejecución solo puede invocar las cinco Lambdas del flujo.

## Componentes

| Carpeta | Función | Empaquetado |
|---|---|---|
| `lambdas/orchestrator` | Se dispara con el evento de S3: parte el archivo en *chunks*, los comprime y sube, y los encola en SQS. Registra el archivo en DynamoDB. | ZIP |
| `lambdas/normalize-parser` | Procesa chunks desde SQS: descomprime, parsea, valida y persiste. Publica el evento al finalizar el archivo. | Imagen de contenedor (ECR) |
| `lambdas/exporter-parquet` | Lee los *settlements* del archivo desde DynamoDB (paginado) y escribe un Parquet en S3. | Imagen de contenedor (ECR) |
| `lambdas/start-queries-athena` | Lanza las 4 consultas de conciliación en Athena. | ZIP |
| `lambdas/check-athena-queries-status` | Consolida el estado de las consultas en `RUNNING`, `SUCCEEDED` o `FAILED`. | ZIP |
| `lambdas/apply-results` | Descarga los CSV de resultados de Athena y los escribe en DynamoDB. | ZIP |
| `lambdas/mark-file-reconciled` | Valida totales y marca el archivo como `RECONCILED`. | ZIP |

Runtime: Python 3.14 en las Lambdas empaquetadas como ZIP; las imágenes de contenedor usan 3.13 (`normalize-parser`) y 3.12 (`exporter-parquet`). Dependencias principales: `boto3`, `pyarrow`, `aws-lambda-powertools`.

## Idempotencia y consistencia

Reprocesar el mismo archivo, o recibir un mensaje de SQS duplicado, no duplica resultados:

- **Registro de chunks con lease.** Un chunk solo se procesa si no existe, si falló, o si su procesamiento quedó abandonado (más de 300 s sin actualizar). Se garantiza con una escritura condicional en DynamoDB. Un chunk ya `COMPLETED` o en curso se omite.
- **Escrituras determinísticas.** Las claves de los *settlements* y de los resultados de conciliación se derivan de sus IDs (`SETTLEMENT#<id>`, `RECONCILIATION#<regla>#…`), así que reescribirlos sobrescribe el mismo ítem.
- **Cierre del chunk en una transacción.** Marcar el chunk como `COMPLETED` y sumar los totales del archivo ocurre en una sola `TransactWriteItems`.
- **Finalización exactamente una vez.** El archivo pasa de `CREATED` a `COMPLETED` con una condición (`processed_chunks = total_chunks`); solo el chunk que lo logra publica el evento.
- **Control de totales.** `mark-file-reconciled` solo marca el archivo si la cantidad de registros clasificados coincide con `records_successful`. Si no, falla con `TotalsMismatchError`.

## Modelo de datos (DynamoDB, tabla única)

| PK | SK | Contenido |
|---|---|---|
| `FILE#<file_id>` | `INFO` | Estado del archivo, totales, contadores de conciliación |
| `FILE#<file_id>` | `CHUNK#<chunk_id>` | Estado del chunk (`PROCESSING`, `COMPLETED`, `FAILED`), intentos, último error |
| `FILE#<file_id>` | `SETTLEMENT#<settlement_id>` | Liquidación normalizada |
| `FILE#<file_id>` | `RECONCILIATION#<regla>#<TXN\|SETTLEMENT>#<id>` | Resultado de una regla de conciliación |

## Reglas de conciliación (Athena)

`start-queries-athena` ejecuta cuatro consultas por archivo sobre las tablas `settlements` (Parquet) y `transactions` (particionada por `year/month/day`):

- `unmatched_bank_only`, `unmatched_fintech_only`, `mismatch` y `summary`.
- **Ventana de búsqueda:** fecha de la liquidación y los 7 días anteriores (`LOOKBACK_DAYS = 7`).
- **Tolerancia de monto:** diferencias mayores a `0.005` se consideran discrepancia.
- El estado consolidado es `FAILED` si alguna consulta falló o fue cancelada, `SUCCEEDED` si todas terminaron, y `RUNNING` en cualquier otro caso (incluye `QUEUED`).

## Formato de entrada

Archivos CSV comprimidos (`.csv.gz`) con estas columnas:

`settlement_id`, `transaction_reference`, `provider_name`, `currency`, `settlement_status`, `settled_amount`, `settlement_date` (`YYYY-MM-DD HH:MM:SS`).

Las claves de S3 siguen el prefijo `year=YYYY/month=MM/day=DD/…`, del que se obtiene la fecha de liquidación. Las filas inválidas no detienen el proceso: se guardan como errores junto con su fila de origen y su número de fila.

## Variables de entorno

| Variable | Usada por | Descripción |
|---|---|---|
| `CONCILIATION_TABLE_NAME` | todas las Lambdas con DynamoDB | Tabla principal |
| `CHUNK_SIZE` | `orchestrator` | Filas por *chunk* |
| `QUEUE_NAME` | `orchestrator` | URL de la cola SQS de chunks |
| `BUCKET_NAME_UPLOAD_CHUNKS` | `orchestrator` | Bucket donde se suben los *chunks* comprimidos |
| `CHUNK_COUNTER_TABLE_NAME` | `orchestrator` | Tabla de contadores de *chunks* |
| `BUS_EVENT` | `normalize-parser` | Bus de EventBridge donde se publica `parserCompleted` |
| `BUCKET_NAME` | `exporter-parquet` | Bucket de destino de los Parquet |
| `ATHENA_DATABASE` | `start-queries-athena` | Base de datos de Athena |
| `ATHENA_OUTPUT_LOCATION` | `start-queries-athena` | Ubicación S3 de resultados de Athena |
| `ATHENA_RESULTS_PREFIX` | `apply-results` | Bucket de resultados (por defecto `conciliation-parquet-files`) |
| `TMP_DIRECTORY` | `apply-results` | Directorio temporal (por defecto `/tmp`) |

## Observabilidad

Logs estructurados en JSON con AWS Lambda Powertools. Cada ejecución incluye `file_id` como clave de correlación, y se registran eventos como `chunk_processed`, `file_finalized`, `athena_queries_started`, `rule_applied` y `file_reconciled`, con duraciones, conteos y bytes escaneados por Athena. Todo se consulta en CloudWatch Logs, con un dashboard que resume el pipeline de punta a punta (ver [Galería](#galería)).

## Despliegue

### Máquina de estados

Se despliega con CloudFormation. Los ARNs de las Lambdas se resuelven con `AWS::Region` y `AWS::AccountId`, así que la plantilla sirve en cualquier cuenta donde ya existan las funciones con esos nombres:

```bash
aws cloudformation deploy \
  --template-file infra/statemachine/template.yaml \
  --stack-name conciliation-reconciliation-workflow \
  --capabilities CAPABILITY_NAMED_IAM \
  --region us-east-1
```

El resto de la infraestructura (tabla de DynamoDB, cola SQS, buckets, la regla de EventBridge que inicia el flujo y las propias Lambdas) todavía se crea a mano; ver [Estado y próximos pasos](#estado-y-próximos-pasos).

### Código compartido (Lambda Layer)

El código común a varias Lambdas —modelos, repositorios de DynamoDB y la configuración de
observabilidad— vive en un solo lugar:

```
layers/shared/
  requirements.txt        aws-lambda-powertools
  scripts/build.sh        genera shared_layer.zip
  python/shared_layer/    models/ · repositories/ · services/ · utils/
```

La carpeta `python/` no es opcional: es la estructura que Lambda espera en una Layer de Python
para que `shared_layer` quede importable desde el código de la función.

Se consume de dos formas distintas, según cómo esté empaquetada cada Lambda:

| Empaquetado | Lambdas | Cómo recibe el código |
|---|---|---|
| ZIP | `orchestrator`, `start-queries-athena`, `check-athena-queries-status`, `apply-results`, `mark-file-reconciled` | Lambda Layer adjunta a la función |
| Imagen de contenedor | `normalize-parser`, `exporter-parquet` | `COPY` dentro de la imagen |

Las imágenes no aparecen en la primera fila porque **Lambda no admite Layers en funciones de tipo
`Image`**. No es una omisión: es una restricción de la plataforma, y por eso esas dos llevan el
código compartido dentro de la propia imagen.

> **Pendiente.** Hoy los `Dockerfile` de `normalize-parser` y `exporter-parquet` copian una réplica
> propia de `shared_layer/` que vive dentro de cada carpeta, no `layers/shared/`. Mientras eso siga
> así, un cambio en `layers/shared/` debe replicarse a mano en ambas o las versiones divergen.

Como consecuencia, los `requirements.txt` de las cinco Lambdas ZIP son mínimos o están vacíos:
`aws-lambda-powertools` y `shared_layer` llegan por la Layer, no por el paquete.

#### Publicar una versión nueva

```bash
cd layers/shared
./scripts/build.sh          # -> layers/shared/shared_layer.zip

aws lambda publish-layer-version \
  --layer-name conciliation_shared_layer_with_observability_v2 \
  --zip-file fileb://shared_layer.zip \
  --compatible-runtimes python3.14 \
  --region us-east-1 \
  --query Version --output text
```

#### Adjuntarla a las funciones

**Publicar no basta.** Las versiones de Layer son inmutables y cada función apunta a una versión
fija, así que una Layer recién publicada no cambia nada hasta que se re-apunta cada función. Si se
omite este paso, las Lambdas siguen ejecutando el código de la versión anterior sin registrar
ningún error: el fallo es silencioso.

Con el número de versión devuelto por el comando anterior:

```bash
VERSION=3   # reemplazar por el número que devolvió publish-layer-version
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
LAYER_ARN="arn:aws:lambda:us-east-1:$ACCOUNT:layer:conciliation_shared_layer_with_observability_v2:$VERSION"

for FN in Orchestrator \
          conciliation-startAthenaQueries \
          conciliation-check-athenaQueries-status \
          conciliation-applyReconciliation-results \
          conciliation-markFile-reconciled; do
  aws lambda update-function-configuration \
    --function-name "$FN" \
    --layers "$LAYER_ARN" \
    --region us-east-1
done
```

Conviene verificar el resultado:

```bash
aws lambda list-functions --region us-east-1 \
  --query 'Functions[?PackageType==`Zip`].{Fn:FunctionName,Layers:Layers[].Arn}' --output table
```

Desplegar código de una Lambda con `aws lambda update-function-code` **no** modifica sus Layers, así
que los workflows de despliegue habituales no requieren repetir este paso.

#### Crear las funciones desde cero

Al recrear el entorno en una cuenta o región nueva, las cinco Lambdas ZIP nacen sin Layer y fallan
en el primer arranque con `ImportError: No module named 'shared_layer'`. Hay que publicar la Layer y
adjuntarla antes de la primera invocación.

### Lambdas

Cada Lambda incluye un workflow de GitHub Actions (`deployment.yaml.disabled`) para desplegar en `us-east-1`. Están desactivados; para usarlos, renómbralos a `.yaml`, configura `AWS_ACCESS_KEY_ID` y `AWS_SECRET_ACCESS_KEY` como *secrets* del repositorio y revisa los nombres de funciones y repositorios ECR.

`normalize-parser` y `exporter-parquet` se construyen como imágenes Docker:

```bash
cd lambdas/normalize-parser
docker build -t conciliation-worker .
```

## próximos pasos

- Timeout global y límite de reintentos para el polling de Athena
- Cola de mensajes fallidos (DLQ) en SQS
- Alarmas en CloudWatch (fallos de la máquina de estados, DLQ, errores de Lambda)
- Resto de la infraestructura como código (DynamoDB, SQS, S3, EventBridge y Lambdas) con SAM, CDK o Terraform
- Publicar y adjuntar la Layer desde CI en vez de a mano
- Tests unitarios
