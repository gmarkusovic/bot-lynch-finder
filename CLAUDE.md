# LynchFinder — CLAUDE.md
> **Documento vivo.** Actualiza este archivo automáticamente cuando cambies arquitectura, comandos o convenciones. Es la referencia fija tras un `/clear`.

---

## 1. Contexto del Proyecto

Screener de acciones basado en **Peter Lynch** (PEG ≤ 1, EPS growth, D/E < 0.5, FCF > 0, FV ratio ≥ 1.5) combinado con **análisis técnico** (RSI 14, MACD 12-26-9, SMA50/200). Cubre **USA** (S&P 500), **Europa** (STOXX 600) y **Chile** (Bolsa de Santiago completa, ~65 empresas). Usa `yfinance` + CMF API para fundamentales chilenos. Scheduling automático vía **GitHub Actions** (cron lunes–viernes 14:47 UTC → ~11:00 AM Santiago).

**Datos y criterios (desde 2026-12-16):**
- Crecimiento = CAGR del EPS anual (`income_stmt`, ≥3 años) → si no hay, crecimiento anual CMF → si no, `earningsGrowth` trimestral. Siempre con tope 50% (`GROWTH_CAP`). La fuente queda en `growth_source`.
- `debtToEquity` de yfinance viene en %: se divide por 100. Empresas no financieras sin D/E **no** pasan Lynch.
- Bancos, aseguradoras y similares (`criteria.is_financial`): D/E y FCF no aplican; se marcan con 🏦.
- Dividend yield = `dividendRate / precio` → `trailingAnnualDividendYield` → `dividendYield / 100`.
- RSI con suavizado Wilder. Acciones ilíquidas (>50% de cierres sin cambio en 14 días) quedan sin RSI/MACD (`TechnicalData.illiquid`).

**Señales posibles:** `COMPRA_FUERTE` · `COMPRA` · `SEGUIMIENTO` · `SOBRECOMPRADA` · `VENTA` · `NEUTRAL`

---

## 2. Arquitectura

> Para planificación compleja usa `ultrathink` y referencia `@docs/architecture.md`.

**Pipeline de datos (izquierda → derecha):**
```
universe.py ──► fetcher.py ──► criteria.py ──► technical.py ──► signals.py ──► reporter.py ──► notifier.py
```

| Modo | Entrada | Salida |
|---|---|---|
| `screener` | universo de mercado completo | CSV + `print_summary` + `print_alerts` |
| `watchlist` | `watchlist.json` (lenient) | CSV + `print_watchlist_summary` |
| `all` | ambos simultáneamente | ambas salidas + mensaje Telegram |

Regla de responsabilidad única: `signals.py` = única fuente de verdad para señales. `reporter.py` = único lugar que imprime. `notifier.py` = único lugar que envía mensajes externos. `bot_commands.py` = único lugar que procesa comandos Telegram.

**Notificaciones:** Telegram vía `TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID` (GitHub Secrets). Un solo mensaje diario (HTML): conteos por mercado, cambios de señal vs el reporte anterior, compras vigentes (top 5, con comentario IA si hay) y watchlist. El estado de señales vive en `data/last_signals.json` (`signal_state.py`), commiteado por el workflow junto a `docs/index.html`.
**IA:** Groq vía `GROQ_API_KEY`; modelo por defecto `openai/gpt-oss-120b` (razonamiento `low`), sobrescribible con la variable de repo `GROQ_MODEL`.
**Bot de comandos:** `bot_listener.yml` (cron de GitHub como respaldo; para ~5 min real se dispara por `workflow_dispatch` desde cron-job.org) y procesa `/add`, `/remove`, `/list`, `/help` actualizando `watchlist.json` vía GitHub API. Offset de mensajes procesados en `data/last_update_id.txt`.

---

## 3. Comandos de Terminal

```bash
# Setup
pip install -r requirements.txt

# Watchlist — rápido, ideal para verificar cambios
python src/main.py --mode watchlist

# Screener por mercado
python src/main.py --mode screener --market chile      # ~2 min
python src/main.py --mode screener --market europe     # ~5 min
python src/main.py --mode screener --market usa        # ~15 min
python src/main.py --mode screener --market all

# Todo junto
python src/main.py --mode all --market chile

# Probar sin enviar Telegram ni guardar estado
python src/main.py --mode all --market chile --dry-run

# Tests
pip install -r requirements-dev.txt && python -m pytest -q tests

# GitHub Actions (sin computador encendido)
# → Actions tab → "Lynch Screener" → "Run workflow" (opción dry_run para probar)
```

---

## 4. Convenciones de Código

- **Python 3.11+** · type hints obligatorios en toda función pública
- **Sin comentarios** salvo que el WHY sea no obvio para un lector futuro
- **snake_case** variables/funciones · **PascalCase** clases y dataclasses
- Mutación de dataclasses: `dataclasses.replace()` — nunca asignación directa
- Manejo de errores en `fetcher.py`: silencioso — excepción → `return None` → ticker omitido
- `time.sleep(0.3)` entre llamadas fundamentales · `0.2` para historial → **nunca eliminar**
- `ThreadPoolExecutor(max_workers=5)` — no aumentar; Yahoo Finance bloquea IPs agresivas
- Sufijos de tickers: Chile `.SN` · Francia `.PA` · Alemania `.DE` · España `.MC` · UK `.L` · Italia `.MI`

---

## 5. Reglas de Comportamiento (IA)

1. **Leer antes de editar** — `Read` en cualquier archivo antes de modificarlo
2. **No refactorizar sin permiso explícito** del usuario
3. **Verificar con tests + watchlist** tras cada cambio funcional: `python -m pytest -q tests` y `python src/main.py --mode watchlist --dry-run`
4. **Nunca eliminar** los `time.sleep()` de `fetcher.py`
5. **Actualizar este archivo** si cambian comandos, arquitectura o convenciones
6. **Para tareas arquitectónicas** → activar `ultrathink` + leer `@docs/architecture.md`
7. Al agregar un mercado: actualizar `universe.py` + sección 2 de este archivo + `docs/architecture.md`
8. Al agregar un criterio Lynch: actualizar `criteria.py` + sección 1 de este archivo
9. Al agregar una señal: actualizar `signals.py` + `reporter.py` + tabla de sección 1

---

## 6. Gestión de Contexto y Memoria

**Regla del 60%:** el total de este archivo + archivos abiertos no debe superar ~120 000 tokens (60% de la ventana de 200 000). Si el contexto se satura:

```
1. Guardar progreso → docs/session_YYYY-MM-DD.md  (qué cambió, por qué, qué queda)
2. Ejecutar /clear  → reinicia el contexto de trabajo
3. Reanudar con este CLAUDE.md como referencia fija
```

**Jerarquía de CLAUDE.md:**
- `CLAUDE.md` (raíz) — reglas globales del proyecto ← este archivo
- `src/CLAUDE.md` — reglas de dominio específicas del pipeline de datos
- `docs/CLAUDE.md` — si se agrega documentación extensa
