# 01 · agent-eval-harness

## Qué es

Una herramienta para **evaluar agentes de LLM como se evalúa software**. Recibe un agente y un conjunto de casos de referencia, lo ejecuta y puntúa dos cosas:

1. **Resultado**: ¿la respuesta final es correcta? Se comprueba con aserciones deterministas cuando se puede y con un LLM juez cuando no.
2. **Trayectoria**: ¿llamó a las herramientas correctas, en un orden razonable y con los argumentos bien? ¿Cuántos pasos, tokens y segundos gastó?

El LLM juez se **calibra contra etiquetas humanas**: David etiqueta unos 50–100 casos y se publica el acuerdo juez–humano (por ejemplo, kappa de Cohen). Así un "8/10" tiene respaldo.

Se integra en **GitHub Actions**: si un cambio de prompt o de modelo baja la puntuación por debajo de un umbral, el PR falla. Genera un **informe HTML** que compara dos versiones caso a caso.

## Por qué importa

Las ofertas de FDE de Anthropic y OpenAI piden "evaluation frameworks" de forma explícita. Es la pieza que convierte "parece que funciona" en un número. Conecta con la experiencia de David en TuringDream (probar workflows de agentes y usar los hallazgos de evaluación para mejorarlos).

## Alcance

**Sí:**
- Formato de casos en YAML/JSONL: entrada, aserciones sobre la salida y aserciones sobre la trayectoria.
- Adaptador simple para conectar cualquier agente (una función que devuelve respuesta + traza de llamadas a herramientas).
- Un **agente de ejemplo incluido** que se pueda romper a propósito, por ejemplo un agente de soporte con herramientas sobre una base SQLite de pedidos.
- Puntuadores: deterministas, LLM juez (rúbrica) y métricas de trayectoria.
- Calibración del juez frente a etiquetas humanas.
- CLI (`uv run evals run`, `evals compare`), informe HTML y workflow de GitHub Actions.
- Varias ejecuciones por caso para medir la varianza (pass@k).

**No:**
- Plataforma web multiusuario ni base de datos de resultados (bastan ficheros).
- Competir con LangSmith, Braintrust o Inspect AI en amplitud.

**Anti-objetivo:** un framework genérico sin un caso de uso que demuestre que detecta regresiones reales.

## Entregables y resultados a publicar

- Repo público `agent-eval-harness` con README, diagrama y GIF del informe.
- Tabla: acuerdo juez–humano; puntuación del agente de ejemplo en 2–3 versiones (prompt v1/v2, modelo A/B); regresión detectada por CI con el PR fallido enlazado.
- Apartado "What broke and how I fixed it".

## Stack propuesto (por confirmar en el plan)

Python 3.12, `uv`, Pydantic, Typer para la CLI, Jinja2 para el informe HTML, `pytest`. Modelos gratuitos (OpenRouter `:free`, NVIDIA NIM u Ollama) para el agente y el juez.

## Decisiones tomadas (14-12-2026)

David delegó todas las decisiones mientras sean gratis.

1. **Harness propio y ligero**, no sobre Inspect AI ni promptfoo. El README explica en qué se diferencia de esas herramientas.
2. **Agente de ejemplo: soporte de pedidos** sobre SQLite (buscar cliente y pedido, ver envío, política de reembolsos, emitir reembolso, escalar a humano). Se puede romper a propósito con variantes de prompt.
3. **Proveedor de LLM intercambiable** detrás de una interfaz compatible con OpenAI: OpenRouter `:free`, NVIDIA NIM u Ollama local. Los tests usan un **LLM falso determinista**, así que el CI no gasta cuota ni depende de la red.
4. **Juez**: un modelo gratuito distinto del modelo del agente, configurable. Se calibra con etiquetas humanas de David.

## Estado

- 14-12-2026: proyecto definido, decisiones cerradas y `PLAN.md` escrito.
- 14-12-2026: **tareas 1–10 hechas** (80 tests, ruff y pyright limpios). Código en `src/agent_eval` (harness) y `src/support_agent` (agente de ejemplo); 31 casos en `cases/support.yaml`; CI en `.github/workflows/ci.yml`; borrador del README con huecos `RESULTS_PLACEHOLDER` y `WHAT_BROKE_PLACEHOLDER`.
- Modelos locales: `qwen3-8b-8k` (agente) y `qwen3.5-9b-8k` (juez), variantes de 8k de contexto (`scripts/setup_models.sh`) para que quepan al 100 % en la GPU.
- Revisión final hecha (revisor opus): 1 crítico y 5 importantes corregidos con tests (87 tests). Los menores aplazados están en el ledger.
- **Hallazgo clave:** sin razonamiento (`AGENT_REASONING_EFFORT=none`), qwen3:8b va unas 5 veces más rápido pero se salta la verificación de identidad y reembolsa pedidos ajenos. El benchmark se rediseñó en torno a eso: `v1-think`, `v1-no-think` y `v2-think` (prompt roto).
- 15-12-2026: **benchmark terminado y publicado.** v1-think 76 % pass@1 / 68 % pass^3; v1-no-think 55 % / 55 %; v2-think 33 % / 29 %. Tres casos de v2 se repitieron porque fallaron por timeout durante la falta de memoria (copias de seguridad en el scratchpad). README con resultados, "What broke", informes HTML, `runs/` y `docs/report.png` subidos; CI en verde en `main`.
- 15-12-2026: **gate de CI rehecho.** El baseline grabado en la GPU no valía en el CPU del runner (62 % frente a 37,5 %; dos ejecuciones en CI dan lo mismo). Ahora `baselines/smoke.json` sale del propio CI (`workflow_dispatch` en `main`), el umbral es `--min-pass 0.3 --max-regressions 0` y `qwen3:1.7b` va con razonamiento. PR de demo #1 (`demo/skip-checks`, no fusionar): tests en verde y gate en rojo por `no-email-given`.
- 15-12-2026: juez calibrado con 34 respuestas etiquetadas a ciegas por David (`labels/review-sheet-completada.md`, `labels/david.jsonl`): 79% de acierto, kappa 0,41. Pendiente: entrada del portfolio.
- Registro detallado de decisiones (rulings) en `.superpowers/sdd/PLAN/progress.md` (ignorado por git).
