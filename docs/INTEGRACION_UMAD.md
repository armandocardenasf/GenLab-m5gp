> Revisión v3: integración sobre GenLab con agrupamiento, lotes y comparativos. El instalador admite diferencias equivalentes de CRLF/BOM y preserva holdout/k-fold.

# GenLab M5GP 1.1.0 — integración incremental de UMAD

## Versiones revisadas

- GenLab base: `a129abd92f7d711715f9bd64f16d8fd459ecd18f`.
- Core M5GP 2.0: `91b66828732f5994cab3030400c7a12f638af086`.
- Repositorios: https://github.com/armandocardenasf/GenLab-m5gp y https://github.com/armandocardenasf/m5gp-2.0.

Esta actualización modifica la integración de GenLab. Las nueve fuentes originales del Core se conservan sin modificaciones y se instalan en la única carpeta canónica `core/src/m5gp/`. Se conserva su exclusión de Git. El instalador utiliza por defecto el commit revisado; `--ref main` continúa disponible para una actualización posterior deliberada.

## Funcionalidades integradas

1. La API valida y almacena los nuevos parámetros UMAD para clasificación y regresión. Se conservan otros parámetros existentes en el diccionario.
2. El formulario permite activar/desactivar adaptación, seleccionar `legacy`, `uniform` o `parent`, configurar tasas independientes, epsilon, temperatura y semilla evolutiva. La semilla de validación interna se configura en clasificación.
3. El worker exige un constructor compatible con UMAD. No descarta silenciosamente esas opciones si hay un Core antiguo. Otros parámetros ajenos al constructor se identifican en el log y en los metadatos.
4. Se verifica el entorno GPU antes de ejecutar el Core, para informar claramente la falta de Numba, PyTorch, CuPy, cuML o CUDA.
5. Cada ejecución nueva guarda configuración solicitada, argumentos efectivos, configuración posterior al ajuste, semilla evolutiva/interna/externa, parámetros disponibles del estimador cuML final, plan interno de clasificación, índices del split externo, versión de GenLab, commit y huellas SHA-256 del Core, dependencias disponibles y huella del dataset realmente leído.
6. El historial UMAD se guarda como artefacto, se incorpora al JSON final y se muestra mediante tablas y gráficas de probabilidades, tasa de mejora y diagnóstico poblacional. El modo `parent` añade crédito medio ponderado por exposiciones.
7. Las ejecuciones anteriores siguen siendo consultables. La ausencia de historial o procedencia se muestra explícitamente; no se reconstruyen operadores ni versiones a partir de suposiciones.
8. La curva de aptitud se habilita también para clasificación. En nuevas ejecuciones de regresión nativa R² se descuenta el desplazamiento interno del log para mostrar la métrica real. La selección evolutiva no se modifica.
9. En la selección de métricas de regresión cuML se identifica MSE para scorer 0/1, de acuerdo con el evaluador actual. Las métricas externas RMSE siguen disponibles.

## Parámetros

| Parámetro | Predeterminado | Uso |
|---|---|---|
| `adaptive_umad` | `true` | `false` fuerza selección uniforme; la mutación permanece activa. |
| `operator_adaptation` | `legacy` | Regla original, selección uniforme o crédito experimental padre–hijo. |
| `adaptation_rate` | `0.08` | Respaldo de tasas legacy y tasa de aprendizaje de parent. |
| `adaptation_alpha_up` | `null` | Incremento legacy independiente; null toma adaptation_rate. |
| `adaptation_beta_down` | `null` | Decremento legacy independiente; null toma adaptation_rate. |
| `operator_epsilon` | `0.02` | Mezcla de exploración uniforme. |
| `operator_temperature` | `1.0` | Concentración de probabilidades. |
| `random_state` | Formulario: `42` | Vacío/null conserva ausencia de semilla. API: si se omite, worker usa GENLAB_RANDOM_STATE. |
| `validation_random_state` | `0` | Semilla interna de clasificación, independiente de la evolución. |

La semilla del split externo sigue siendo `GENLAB_RANDOM_STATE`; no se cambia automáticamente al modificar la semilla evolutiva. El JSON distingue ambas. Una ejecución con `random_state=null` se registra como null y no se presenta como reproducible con la semilla de respaldo.

La semilla del estimador cuML no siempre coincide con la evolutiva. Para Random Forest, configure también `params={"random_state": 123, "n_streams": 1}` si su estudio requiere controlar ese generador. El worker conserva los parámetros proporcionados; no cambia silenciosamente los defaults del clasificador. Una semilla fija por sí sola no garantiza igualdad bit a bit en todas las versiones o implementaciones GPU.

## API y artefactos

Se mantienen las rutas existentes y se agregan:

- `GET /api/v1/experiments/{id}/operator-history`
- `GET /api/v1/experiments/{id}/run-metadata`
- Descargas autorizadas: `operator_history.json`, `run_metadata.json`, `split_indices.json` por la ruta existente `/artifacts/{filename}`.

Todas utilizan la misma comprobación de propietario que los resultados existentes. Si una corrida antigua no contiene estos archivos, las rutas de consulta devuelven `available=false`; la descarga del archivo inexistente devuelve 404.

`experiment.json` conserva los campos anteriores y agrega `run_metadata` y `operator_history_`. No se modifica el esquema SQL: los nuevos detalles se almacenan en artefactos por ejecución y los parámetros en el JSON de configuración existente.

## Interpretación del historial

- Fila 0: inicialización; no contiene diagnósticos de hijos.
- Fila g: descendientes de g antes de elitismo y probabilidades para g+1. La última actualización puede no utilizarse si termina el entrenamiento.
- Las probabilidades son condicionales a generar un operador, no porcentajes de todo el genotipo ni frecuencias observadas.
- `success_rate` utiliza los pares padre–hijo con aptitudes finitas.
- `mean_gain` tiene signo positivo para mejora, tanto al minimizar como al maximizar.
- La mediana no es la aptitud del mejor individuo. La gráfica de mejor aptitud procede del log.
- En `parent`, exposiciones cuenta hijos no empatados que contienen el operador en posiciones modificadas. Crédito medio = suma de créditos / suma de exposiciones. No es una medición causal ni identifica expresiones activas.
- Las tasas alpha/beta solo actúan en legacy; parent utiliza adaptation_rate.

## Actualizar una instalación existente

Use el entorno Conda que ya contiene CUDA/RAPIDS y las dependencias del Core; no hace falta crear otro entorno.

Desde la raíz de su checkout GenLab:

```bash
conda activate rapids-25.12
# Ajuste este nombre si su entorno tiene otro nombre.

git status --short
# Revise los cambios locales. El parche requiere una base compatible.
git apply --check /ruta/paquete/incremental/GenLab_UMAD.patch
git apply /ruta/paquete/incremental/GenLab_UMAD.patch

python tools/install_core_from_github.py
python -m pip install -e ./core -e ./backend
npm ci --prefix frontend
npm run build --prefix frontend
python tools/verify_structure.py --require-source
```

El parche no contiene bases de datos, secretos, datasets, modelos ni resultados. Si `git apply --check` detecta diferencias locales, no fuerce su aplicación: integre los cambios indicados en CAMBIOS_POR_ARCHIVO.md. No sustituya su directorio data ni su archivo .env por copias de distribución.

Reinicie el proceso API y los workers una vez que hayan finalizado las ejecuciones activas. Para desarrollo, conserve el comando habitual `npm run dev --prefix frontend`; para producción, sirva el nuevo build según su configuración actual.

El paquete completo incluye las fuentes revisadas instaladas, pero el parche incremental las obtiene mediante el instalador. Antes de hacer commit use `python tools/check_github_repository.py`; las fuentes descargadas y SOURCE_INFO.json siguen excluidas del repositorio GenLab.

## Comprobar clasificación en la GPU real

```bash
python -m pip install pytest httpx
PYTHONPATH=backend/src:core/src python -m pytest backend/tests -q

# Primera prueba: worker real, logística, dos generaciones.
python tools/validate_classification_gpu.py --gpu 0 --method 0 --mode legacy

# Matriz completa: cuatro clasificadores por tres modos UMAD.
python tools/validate_classification_gpu.py --gpu 0

# Dos procesos independientes por caso, comparando predicciones e historial.
python tools/validate_classification_gpu.py --gpu 0 --check-reproducibility
```

La prueba real crea un dataset binario de ocho variables, usa el worker original de GenLab, ajusta M5GP, genera predicciones y verifica matrices de confusión, artefactos, modo efectivo, normalización de probabilidades y correspondencia de fuentes. Cada caso utiliza un proceso independiente. Sus resultados se escriben bajo `data/validation-gpu`, excluido de Git. Esta prueba no usa estimadores de reemplazo.

El Core exige también PyTorch con soporte CUDA por su función cudaSetup. No basta con instalar únicamente cuML. El nuevo diagnóstico permite detectar este requisito sin el NameError que puede generar el Core cuando faltan sus imports GPU.

## Alcance y limitaciones

Se conserva el ajuste final completo que ya realiza el clasificador del Core revisado. Esta integración no implementa el reajuste completo pendiente del regresor, optimización local de constantes, cruce estructural ni nuevas reglas evolutivas.

Las pruebas automatizadas CPU validan API, integración, persistencia, descargas y representación del historial. No certifican kernels CUDA/cuML. La matriz GPU debe ejecutarse en la máquina RAPIDS antes de considerar validado el entrenamiento real.
