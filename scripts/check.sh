#!/bin/sh
# check.sh: comprueba el entorno y dice EXACTAMENTE que falta. No imprime nunca valores del .env.
# Entra: nada (se ejecuta desde cualquier carpeta). Sale: una linea OK/FALTA por comprobacion;
# termina con codigo 1 si falta algo imprescindible.
# Uso:  sh scripts/check.sh
cd "$(dirname "$0")/.." || exit 1
FALTA=0
ok()    { echo "OK     $1"; }
falta() { echo "FALTA  $1"; echo "       -> $2"; FALTA=1; }

# 1) Python: usa el del venv si existe (asi se comprueban las dependencias del proyecto)
if [ -x .venv/bin/python ]; then PY=.venv/bin/python; else PY=python3; fi
if command -v "$PY" >/dev/null 2>&1; then
  if "$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)'; then
    ok "Python $("$PY" -c 'import sys; print("%d.%d" % sys.version_info[:2])') ($PY)"
  else
    falta "Python 3.9 o superior" "instala una version reciente (en macOS: brew install python)"
  fi
else
  falta "python3" "instala Python 3 (en macOS: brew install python)"
fi

# 2) Entorno virtual y dependencias
if [ -x .venv/bin/python ]; then ok "entorno virtual .venv"; else
  falta "entorno virtual .venv" "python3 -m venv .venv && .venv/bin/pip install -r requirements.txt"; fi
if "$PY" -c 'import sqlite_vec' 2>/dev/null; then ok "libreria sqlite-vec instalada"; else
  falta "libreria sqlite-vec" ".venv/bin/pip install -r requirements.txt"; fi

if "$PY" -c 'import mcp' 2>/dev/null; then ok "libreria mcp instalada (fase 4)"; else
  echo "AVISO  libreria mcp no instalada: solo hace falta para la fase 4 (.venv/bin/pip install -r requirements.txt)"; fi

# 3) sqlite3 de Python con soporte de extensiones (el Python de Apple NO lo trae)
if "$PY" -c 'import sqlite3; sqlite3.connect(":memory:").enable_load_extension' 2>/dev/null; then
  ok "sqlite3 de Python permite extensiones"; else
  falta "sqlite3 con extensiones" "usa un Python que las permita (en macOS: brew install python y recrea .venv con ese)"; fi
if "$PY" -c 'import sqlite3; db = sqlite3.connect(":memory:"); db.execute("CREATE VIRTUAL TABLE t USING fts5(x)")' 2>/dev/null; then
  ok "SQLite con FTS5"; else falta "FTS5 en SQLite" "usa un Python con SQLite reciente (brew install python)"; fi

# 4) .env: solo se comprueba que las variables existen y no estan vacias (nunca se imprime su valor)
if [ -f .env ]; then
  ok "archivo .env"
  for V in OPENCODE_GO_API_KEY RAGPRO_BASE_URL RAGPRO_MODEL RAGPRO_EMBED_BASE_URL RAGPRO_EMBED_MODEL; do
    VAL=$(grep "^$V=" .env | head -1 | cut -d= -f2-)
    if [ -z "$VAL" ]; then
      if [ "$V" = OPENCODE_GO_API_KEY ]; then falta "$V vacia en .env" "edita .env y pon tu clave"
      else echo "AVISO  $V no esta en .env (se usara el valor por defecto)"; fi
    elif [ "$V" = OPENCODE_GO_API_KEY ] && [ "$VAL" = pon_aqui_tu_clave ]; then
      falta "$V sin rellenar en .env" "edita .env y pon tu clave real"
    else ok "$V definida"; fi
  done
else
  falta "archivo .env" "cp .env.example .env   y pon tu clave en OPENCODE_GO_API_KEY"
fi

# 5) Ollama accesible y con el modelo de embeddings
MODELO=$(grep "^RAGPRO_EMBED_MODEL=" .env 2>/dev/null | cut -d= -f2-); MODELO=${MODELO:-bge-m3}
if command -v curl >/dev/null 2>&1; then
  TAGS=$(curl -s -m 3 http://127.0.0.1:11434/api/tags)
  if [ -z "$TAGS" ]; then falta "Ollama no responde en 127.0.0.1:11434" "abre otra terminal y ejecuta: ollama serve (o instala Ollama: https://ollama.com)"
  elif echo "$TAGS" | grep -q "\"$MODELO"; then ok "Ollama arriba y con el modelo $MODELO"
  else falta "modelo $MODELO en Ollama" "ollama pull $MODELO"; fi
else falta "curl" "instala curl (lo usa este script para hablar con Ollama)"; fi

# 6) Indices (se crean con la fase 2 o desde la UI)
if [ -f index/ragpro.sqlite ]; then
  CLAVES=$("$PY" -c 'import sqlite3; print(" ".join(r[0] for r in sqlite3.connect("index/ragpro.sqlite").execute("SELECT clave FROM indices_meta ORDER BY clave")))' 2>/dev/null)
  if [ -n "$CLAVES" ]; then ok "indices en index/ragpro.sqlite: $CLAVES"; else
    falta "ningun indice en index/ragpro.sqlite" ".venv/bin/python -m fase2.indexar 24   (o el boton Indexar de la UI)"; fi
else
  falta "index/ragpro.sqlite" ".venv/bin/python -m fase2.indexar 24   (o el boton Indexar de la UI)"; fi

[ $FALTA -eq 0 ] && echo "TODO LISTO" || echo "Faltan cosas (ver arriba)"
exit $FALTA
