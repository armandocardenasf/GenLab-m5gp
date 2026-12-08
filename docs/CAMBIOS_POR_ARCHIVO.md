# Integración UMAD sobre GenLab con agrupamiento — paquete v3

Base revisada: `a129abd92f7d711715f9bd64f16d8fd459ecd18f`. Core: `91b66828732f5994cab3030400c7a12f638af086`.

Además de la integración inicial, esta revisión conserva el agrupamiento de corridas, lotes, presets, exportaciones y comparativos de la base reciente. El worker conserva las particiones holdout y k-fold y guarda los índices exactos de ambas. Las rutas /runs y los formularios de presets incorporan UMAD y su historial. Se actualizan dos expectativas de pruebas que seguían describiendo perfiles y campos JSON anteriores.

La lista siguiente describe el parche inicial. Para la numeración exacta de esta revisión consulte incremental/CHANGED_LINES.md del paquete v3.

# Cambios por archivo — GenLab M5GP 1.1.0

Las líneas corresponden a los archivos finales de esta entrega. Los intervalos se refieren a bloques modificados o agregados, no a la numeración anterior.

| Archivo | Líneas nuevas/modificadas | Cambio principal |
|---|---|---|
| `.github/workflows/quality.yml` | 34–44 | Agrega pruebas de backend en CPU y verificación de idiomas a CI. |
| `.gitignore` | 71–73 | Excluye Zone.Identifier generado por Windows/WSL. |
| `Makefile` | 4 | Utiliza el commit revisado predeterminado del instalador. |
| `README.md` | 1–2 | Enlaza guía de actualización, cambios y validación. |
| `backend/pyproject.toml` | 6 | Actualiza la versión de integración a 1.1.0. |
| `backend/src/genlab_api/config.py` | 27 | Publica versión predeterminada 1.1.0. |
| `backend/src/genlab_api/routers/experiments.py` | 257–259, 347–363 | Agrega consultas y descargas autorizadas, con compatibilidad para ejecuciones antiguas. |
| `backend/src/genlab_api/schemas.py` | 61–62 | Valida parámetros UMAD y conserva configuración existente. |
| `backend/src/genlab_api/services/operator_adaptation.py` | 1–115 | Nuevo contrato UMAD, validación del constructor, huellas de fuentes, historial y diagnóstico GPU. |
| `backend/src/genlab_api/worker.py` | 40–41, 56–59, 97, 113, 216, 228, 365–366, 388–389, 395–400, 413–415, 417–424, 430–454, 475–476, 508–524, 728, 743 | Transmite parámetros, registra procedencia/semillas/splits/historial, preserva null y captura R² sin offset. |
| `backend/tests/test_about.py` | 12 | Actualiza expectativa de versión publicada. |
| `backend/tests/test_umad_integration.py` | 1–223 | Nuevas pruebas de API, worker CPU, artefactos, acceso, semillas y procedencia. |
| `frontend/package-lock.json` | 3, 9 | Sincroniza versión sin cambiar dependencias. |
| `frontend/package.json` | 4 | Versión 1.1.0. |
| `frontend/src/i18n.tsx` | 11–44, 271–304 | Textos UMAD en español e inglés. |
| `frontend/src/operators.tsx` | 1–94 | Nuevos controles UMAD y análisis mediante tablas y gráficas. |
| `frontend/src/pages.tsx` | 1, 423, 427–434, 473, 628–629, 658–659, 708–712, 766–767, 779–784, 1022–1026, 1075–1087 | Integra controles, descargas, procedencia y curva de clasificación; identifica MSE cuML. |
| `frontend/src/styles.css` | 12–31 | Estilos de controles, tablas y colores de series. |
| `tools/install_core_from_github.py` | 15, 41–44, 82 | Fija commit revisado y permite checkout por SHA sin reintentar en una carpeta existente. |
| `tools/validate_classification_gpu.py` | 1–126 | Prueba real CUDA/cuML del worker con cuatro clasificadores, tres modos y repetición por semilla. |

## Documentación añadida

- `docs/INTEGRACION_UMAD.md`: instalación incremental, configuración y prueba real GPU.
- `docs/VALIDACION_UMAD.md`: evidencia y límites de las verificaciones.
- `docs/CAMBIOS_POR_ARCHIVO.md`: esta relación.
- `FILE_MANIFEST.json`: se actualizan huellas y tamaños de archivos del proyecto.

## Fuentes del Core

Los nueve módulos de `core/src/m5gp/` descargados del Core no se modifican en este parche. Su versión se identifica por `SOURCE_INFO.json` y sus huellas. Permanecen excluidos de Git en GenLab.
