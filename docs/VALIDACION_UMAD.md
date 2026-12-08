> Revisión v3: integración sobre GenLab con agrupamiento, lotes y comparativos. El instalador admite diferencias equivalentes de CRLF/BOM y preserva holdout/k-fold.

# Validación de GenLab M5GP 1.1.0

## Resultado en el entorno de revisión

- 87 pruebas de backend aprobadas: las 45 existentes, con la expectativa de versión actualizada, más 42 pruebas nuevas.
- TypeScript y build Vite: aprobados.
- Diccionarios español/inglés: verificados.
- Compilación estática Python y estructura canónica: verificadas.
- Las nueve fuentes instaladas del Core coinciden byte a byte con el commit revisado.
- Parche incremental: comprobación de aplicación y comparación de archivos realizadas sobre el commit base limpio.

## Cobertura nueva

- Parámetros UMAD válidos e inválidos en clasificación y regresión.
- Rechazo explícito de un constructor antiguo sin soporte UMAD.
- Conservación de semilla null y serialización estricta de arreglos NumPy.
- Detección de cambios locales en las fuentes mediante SHA-256.
- Traducción del desplazamiento del R² nativo al capturar el progreso.
- Worker completo con dataset, split, ajuste, predicción, persistencia SQL, artefactos y JSON: doce combinaciones de cuatro clasificadores y tres modos, y tres escenarios de regresión.
- Descarga y consulta de historial y procedencia; bloqueo de acceso de otro propietario.
- Lectura de ejecuciones sin los artefactos nuevos.

Las pruebas del worker en CPU utilizan estimadores de reemplazo scikit-learn expresamente identificados. Comprueban la integración, no el entrenamiento evolutivo ni los kernels.

## GPU: pendiente

Se intentó el caso real logística/legacy mediante `tools/validate_classification_gpu.py`. El entorno de revisión carece de Numba CUDA, PyTorch, CuPy, cuML y GPU NVIDIA. El diagnóstico detuvo la ejecución antes del entrenamiento. No se ha certificado la matriz de clasificadores en CUDA/cuML.

El script incluido permite verificar los cuatro clasificadores y tres modos en procesos separados dentro del entorno RAPIDS del usuario. La opción `--check-reproducibility` repite cada caso con la misma semilla y compara predicciones e historial completo. Un cambio de driver, precisión, biblioteca o paralelismo puede modificar la reproducibilidad y debe registrarse en el estudio.

## Compatibilidad

No se requieren migraciones SQL. No se borran funcionalidades ni se sustituyen datasets o resultados existentes al aplicar el parche. Se mantienen autenticación, datasets, reserva/liberación de GPU, aislamiento por proceso, cancelación, reejecución, eliminación, progreso, métricas, artefactos, páginas informativas, idiomas e integración SRBench del repositorio base.

Esta comprobación cubre la versión publicada indicada en la guía. Cambios locales no publicados necesitan revisión al aplicar el parche.
