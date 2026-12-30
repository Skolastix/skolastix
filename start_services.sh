#!/bin/bash

# Configuration des répertoires et ports
BASE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$BASE_DIR/backend"
FRONTEND_DIR="$BASE_DIR/frontend"

# Ports configurables par variable d'environnement (défauts : 8000 et 3000), par exemple quand un
# autre programme occupe déjà 8000 sur la machine :
#   SKOLASTIX_BACKEND_PORT=8010 SKOLASTIX_FRONTEND_PORT=3010 ./start_services.sh start
# Les mêmes valeurs doivent être données à stop/status/restart (ou exportées une fois pour toutes,
# par exemple dans ~/.bashrc). Elles sont transmises au serveur Vite, dont le proxy /api vise
# SKOLASTIX_BACKEND_PORT (frontend/vite.config.ts).
# Anciens noms KLEPSYDRIX_* acceptés à défaut (habitudes d'avant le changement de nom).
BACKEND_PORT=${SKOLASTIX_BACKEND_PORT:-${KLEPSYDRIX_BACKEND_PORT:-8000}}
FRONTEND_PORT=${SKOLASTIX_FRONTEND_PORT:-${KLEPSYDRIX_FRONTEND_PORT:-3000}}
BACKEND_STOP_TIMEOUT=90  # secondes avant kill -9, voir stop_services

# Adresse d'écoute du backend ET du frontend (Vite relaie /api vers le backend : exposer l'un expose
# l'autre). Par défaut 127.0.0.1 : seul ce poste joint l'application. Pour l'ouvrir au réseau (VM
# jointe depuis la machine hôte, poste d'un collègue, tablette de test), le demander explicitement :
#   ./start_services.sh start --network          (ou restart --network)
#   SKOLASTIX_LISTEN_HOST=0.0.0.0 ./start_services.sh start
# Auparavant, uvicorn écoutait toujours sur 0.0.0.0 : un poste de développement joignable sur le
# réseau servait l'application à tous (audit d'architecture du 2026-12-29, SEC-5).
LISTEN_HOST=${SKOLASTIX_LISTEN_HOST:-127.0.0.1}
for arg in "${@:2}"; do
    case "$arg" in
        --network) LISTEN_HOST=0.0.0.0 ;;
    esac
done

# Marqueurs reconnaissant NOS process dans leur ligne de commande : l'interpréteur du venv de CE
# dépôt pour le backend (le parent uvicorn comme le worker --reload, lancé par multiprocessing),
# le Vite de CE dépôt pour le frontend. Un port occupé par un autre programme n'est jamais arrêté
# par ce script, et n'est jamais pris pour un Skolastix déjà démarré.
BACKEND_MARKER="$BACKEND_DIR/.venv/"
FRONTEND_MARKER="$FRONTEND_DIR/"

# Journaux du développement, regroupés dans logs/ (ignoré par git) avec les fichiers de crash JVM.
LOG_DIR="$BASE_DIR/logs"
mkdir -p "$LOG_DIR"
BACKEND_LOG="$LOG_DIR/backend.log"
# Exécuteur des calculs à part (timetable_solver.server_executor: separate) : un fichier de PID par
# port de backend, comme deux instances de développement côte à côte.
EXECUTOR_LOG="$LOG_DIR/executor-$BACKEND_PORT.log"
EXECUTOR_PID_FILE="$LOG_DIR/executor-$BACKEND_PORT.pid"
FRONTEND_LOG="$LOG_DIR/frontend.log"

show_help() {
    echo "Usage: ./start_services.sh [start|stop|status|logs|restart]"
    echo "  start   : Lance le backend FastAPI et le frontend Vite en tâche de fond"
    echo "  stop    : Arrête les services Skolastix des ports $BACKEND_PORT et $FRONTEND_PORT"
    echo "  status  : Vérifie si les services sont en cours d'exécution"
    echo "  logs    : Affiche les derniers logs des services"
    echo "  restart : Redémarre tous les services"
    echo ""
    echo "Ports : SKOLASTIX_BACKEND_PORT (défaut 8000), SKOLASTIX_FRONTEND_PORT (défaut 3000)."
    echo "Écoute : 127.0.0.1 par défaut (ce poste seulement). Sur le réseau : start --network,"
    echo "         ou SKOLASTIX_LISTEN_HOST=0.0.0.0."
}

get_pid_on_port() {
    local port=$1
    lsof -Pi :$port -sTCP:LISTEN -t
}

# PIDs à l'écoute sur `port` dont la ligne de commande contient `marker` (nos process), ou qui ne
# le contiennent pas (`foreign`) — voir BACKEND_MARKER/FRONTEND_MARKER.
pids_on_port() {
    local port=$1 marker=$2 want=$3 pid args
    for pid in $(get_pid_on_port $port); do
        args=$(ps -o args= -p $pid 2>/dev/null)
        if [[ "$args" == *"$marker"* ]]; then
            [ "$want" = "ours" ] && echo $pid
        else
            [ "$want" = "foreign" ] && echo $pid
        fi
    done
}

describe_foreign() {
    local pid
    for pid in "$@"; do
        echo "      PID $pid : $(ps -o args= -p $pid 2>/dev/null | cut -c1-110)"
    done
}

# Port vers lequel un Vite DÉJÀ lancé relaie /api : lu dans son environnement (Linux, /proc). Absent
# de son environnement = lancé sans la variable (npm run dev à la main, ancienne version de ce
# script) : vite.config.ts retombe alors sur 8000. Vide si illisible (autre système) : pas de
# vérification possible.
frontend_proxied_backend_port() {
    local pid=$1
    [ -r /proc/$pid/environ ] || return 0
    local port
    # KLEPSYDRIX_BACKEND_PORT : services lancés par ce script avant le changement de nom.
    port=$(tr '\0' '\n' < /proc/$pid/environ | sed -n 's/^\(SKOLASTIX\|KLEPSYDRIX\)_BACKEND_PORT=//p' | head -n 1)
    echo "${port:-8000}"
}

stop_frontend_pids() {
    local pid
    pid=$(echo $*)
    echo "🛑 Arrêt du frontend (PID: $pid)..."
    kill $pid 2>/dev/null
    sleep 1
    # Force kill si toujours vivant
    if kill -0 $pid 2>/dev/null; then
        kill -9 $pid 2>/dev/null
    fi
    echo "✅ Frontend arrêté."
}

start_frontend() {
    echo "🚀 Démarrage du frontend (Vite, /api relayé vers le port $BACKEND_PORT)..."
    cd "$FRONTEND_DIR" || exit 1
    SKOLASTIX_BACKEND_PORT=$BACKEND_PORT SKOLASTIX_FRONTEND_PORT=$FRONTEND_PORT \
        npm run dev -- --host "$LISTEN_HOST" --port $FRONTEND_PORT --strictPort > "$FRONTEND_LOG" 2>&1 &
    local frontend_pid=$!
    cd "$BASE_DIR" || exit 1

    sleep 2
    if ps -p $frontend_pid > /dev/null; then
        echo "✅ Frontend démarré avec succès (PID: $frontend_pid)"
    else
        echo "❌ Échec du démarrage du frontend. Consultez le fichier: logs/frontend.log"
    fi
}

# Valeur de timetable_solver.server_executor (in_web ou separate), lue par l'application elle-même.
configured_executor() {
    PYTHONPATH="$BASE_DIR" "$BACKEND_DIR/.venv/bin/python" -c \
        "from backend.app.modules.timetable_solver.models.config import solver_config; print(solver_config.server_executor)" 2>/dev/null
}

# PID de l'exécuteur à part lancé par ce script, s'il tourne encore.
executor_pid() {
    [ -f "$EXECUTOR_PID_FILE" ] || return 1
    local pid
    pid=$(cat "$EXECUTOR_PID_FILE")
    if kill -0 "$pid" 2>/dev/null && ps -o args= -p "$pid" | grep -q "timetable_solver.executor"; then
        echo "$pid"
        return 0
    fi
    return 1
}

start_executor() {
    [ "$(configured_executor)" = "separate" ] || return 0
    local pid
    if pid=$(executor_pid); then
        echo "⚠️  L'exécuteur des calculs est déjà en cours d'exécution (PID: $pid)"
        return 0
    fi
    echo "🚀 Démarrage de l'exécuteur des calculs (timetable_solver.server_executor: separate)..."
    PYTHONPATH="$BASE_DIR" "$BACKEND_DIR/.venv/bin/python" -m backend.app.modules.timetable_solver.executor > "$EXECUTOR_LOG" 2>&1 &
    pid=$!
    echo "$pid" > "$EXECUTOR_PID_FILE"
    sleep 2
    if kill -0 "$pid" 2>/dev/null; then
        echo "✅ Exécuteur des calculs démarré (PID: $pid). Sans rechargement automatique : après une"
        echo "   modification du code des calculs, ./start_services.sh restart."
    else
        echo "❌ Échec du démarrage de l'exécuteur des calculs. Consultez le fichier : $EXECUTOR_LOG"
        rm -f "$EXECUTOR_PID_FILE"
    fi
}

stop_executor() {
    local pid
    pid=$(executor_pid) || { rm -f "$EXECUTOR_PID_FILE"; return 0; }
    echo "🛑 Arrêt de l'exécuteur des calculs (PID: $pid)..."
    kill "$pid" 2>/dev/null
    # Même délai que le backend : les calculs en cours enregistrent leur meilleure solution.
    local waited=0
    while kill -0 "$pid" 2>/dev/null && [ $waited -lt $BACKEND_STOP_TIMEOUT ]; do
        sleep 1
        waited=$((waited + 1))
    done
    if kill -0 "$pid" 2>/dev/null; then
        echo "⚠️  Exécuteur toujours actif après ${BACKEND_STOP_TIMEOUT} s : arrêt forcé."
        kill -9 "$pid" 2>/dev/null
    fi
    rm -f "$EXECUTOR_PID_FILE"
    echo "✅ Exécuteur des calculs arrêté."
}

start_services() {
    echo "=========================================================="
    echo " Démarrage des services Skolastix..."
    echo "=========================================================="

    # 1. Vérification et démarrage du backend
    local ours foreign
    ours=$(pids_on_port $BACKEND_PORT "$BACKEND_MARKER" ours)
    foreign=$(pids_on_port $BACKEND_PORT "$BACKEND_MARKER" foreign)
    if [ -n "$ours" ]; then
        echo "⚠️  Le backend est déjà en cours d'exécution sur le port $BACKEND_PORT (PID: $(echo $ours))"
    elif [ -n "$foreign" ]; then
        echo "❌ Port $BACKEND_PORT occupé par un AUTRE programme — backend non démarré :"
        describe_foreign $foreign
        echo "   Choisir un port libre : SKOLASTIX_BACKEND_PORT=<port> ./start_services.sh start"
        # Le frontend relaierait /api vers ce programme étranger : l'IHM s'ouvrirait, mais chaque
        # appel d'API recevrait les réponses d'une autre application. Ne rien démarrer.
        echo "❌ Frontend non démarré non plus : il relaierait /api vers ce programme."
        echo "=========================================================="
        return 1
    else
        echo "🚀 Démarrage du backend (FastAPI)..."
        if [ -d "$BACKEND_DIR/.venv" ]; then
            source "$BACKEND_DIR/.venv/bin/activate"
        else
            echo "❌ Erreur: Environnement virtuel introuvable dans $BACKEND_DIR/.venv"
            exit 1
        fi

        PYTHONPATH="$BASE_DIR" uvicorn backend.app.main:app --host "$LISTEN_HOST" --port $BACKEND_PORT --reload --reload-dir "$BACKEND_DIR/app" > "$BACKEND_LOG" 2>&1 &
        local backend_pid=$!
        deactivate

        sleep 2
        if ps -p $backend_pid > /dev/null; then
            echo "✅ Backend démarré avec succès (PID: $backend_pid)"
        else
            echo "❌ Échec du démarrage du backend. Consultez le fichier: logs/backend.log"
        fi
    fi

    # 2. Exécuteur des calculs à part, si l'instance le demande (sinon il vit dans le backend)
    start_executor

    # 3. Vérification et démarrage du frontend
    ours=$(pids_on_port $FRONTEND_PORT "$FRONTEND_MARKER" ours)
    foreign=$(pids_on_port $FRONTEND_PORT "$FRONTEND_MARKER" foreign)
    if [ -n "$ours" ]; then
        local proxied
        proxied=$(frontend_proxied_backend_port $(echo $ours | cut -d' ' -f1))
        if [ -n "$proxied" ] && [ "$proxied" != "$BACKEND_PORT" ]; then
            # Vite lancé avec un autre port de backend (ex. un premier `start` sans l'export) : il
            # relaie /api vers le mauvais programme. Le garder tel quel donnait une IHM qui s'ouvre
            # mais dont chaque appel d'API répond 404 — on le relance avec le bon port.
            echo "🔁 Le frontend en cours relaie /api vers le port $proxied, pas $BACKEND_PORT : relance."
            stop_frontend_pids $ours
            start_frontend
        else
            echo "⚠️  Le frontend est déjà en cours d'exécution sur le port $FRONTEND_PORT (PID: $(echo $ours))"
        fi
    elif [ -n "$foreign" ]; then
        echo "❌ Port $FRONTEND_PORT occupé par un AUTRE programme — frontend non démarré :"
        describe_foreign $foreign
        echo "   Choisir un port libre : SKOLASTIX_FRONTEND_PORT=<port> ./start_services.sh start"
    else
        start_frontend
    fi

    echo "----------------------------------------------------------"
    echo " Les services sont configurés. Vous pouvez y accéder :"
    echo "  - Frontend : http://localhost:$FRONTEND_PORT"
    echo "  - Backend (Swagger UI) : http://localhost:$BACKEND_PORT/api/docs"
    echo "  - Backend (ReDoc)      : http://localhost:$BACKEND_PORT/api/redoc"
    if [ "$LISTEN_HOST" = "127.0.0.1" ]; then
        echo " Écoute sur 127.0.0.1 : ce poste seulement (réseau : ./start_services.sh restart --network)."
    else
        echo " ⚠️  Écoute sur $LISTEN_HOST : joignable depuis le réseau."
    fi
    echo "=========================================================="
}

stop_services() {
    echo "=========================================================="
    echo " Arrêt des services Skolastix..."
    echo "=========================================================="

    local stopped=false

    local pid foreign
    pid=$(pids_on_port $BACKEND_PORT "$BACKEND_MARKER" ours)
    foreign=$(pids_on_port $BACKEND_PORT "$BACKEND_MARKER" foreign)
    if [ -n "$foreign" ]; then
        echo "ℹ️  Port $BACKEND_PORT : programme étranger à Skolastix, laissé tel quel :"
        describe_foreign $foreign
    fi
    if [ -n "$pid" ]; then
        pid=$(echo $pid)
        echo "🛑 Arrêt du backend (PID: $pid)..."
        kill $pid 2>/dev/null
        # Attendre la FIN DES PROCESS, pas seulement la libération du port : à l'arrêt, le backend
        # interrompt proprement les résolutions en cours et enregistre leur meilleure solution
        # (timetable_solver.shutdown_timeout_seconds, 60 s par défaut — voir instance.example.yaml).
        # Avec --reload, le port reste d'ailleurs ouvert par le process parent pendant tout ce
        # temps : un kill -9 au bout d'une seconde perdait ce travail. kill -9 seulement au-delà de
        # BACKEND_STOP_TIMEOUT (90 s, comme TimeoutStopSec par défaut de systemd).
        local waited=0
        while kill -0 $pid 2>/dev/null && [ $waited -lt $BACKEND_STOP_TIMEOUT ]; do
            if [ $waited -eq 2 ]; then
                echo "   ⏳ Arrêt en cours (une résolution en cours est peut-être en train d'enregistrer sa meilleure solution, ${BACKEND_STOP_TIMEOUT} s max)..."
            fi
            sleep 1
            waited=$((waited + 1))
        done
        if kill -0 $pid 2>/dev/null; then
            echo "⚠️  Backend toujours actif après ${BACKEND_STOP_TIMEOUT} s : arrêt forcé."
            kill -9 $pid 2>/dev/null
        fi
        echo "✅ Backend arrêté."
        stopped=true
    else
        echo "ℹ️  Le backend n'était pas en cours d'exécution."
    fi

    stop_executor

    pid=$(pids_on_port $FRONTEND_PORT "$FRONTEND_MARKER" ours)
    foreign=$(pids_on_port $FRONTEND_PORT "$FRONTEND_MARKER" foreign)
    if [ -n "$foreign" ]; then
        echo "ℹ️  Port $FRONTEND_PORT : programme étranger à Skolastix, laissé tel quel :"
        describe_foreign $foreign
    fi
    if [ -n "$pid" ]; then
        stop_frontend_pids $pid
        stopped=true
    else
        echo "ℹ️  Le frontend n'était pas en cours d'exécution."
    fi

    echo "=========================================================="
}

status_services() {
    echo "=========================================================="
    echo " État des services Skolastix :"
    echo "----------------------------------------------------------"

    local pid foreign
    pid=$(pids_on_port $BACKEND_PORT "$BACKEND_MARKER" ours)
    foreign=$(pids_on_port $BACKEND_PORT "$BACKEND_MARKER" foreign)
    if [ -n "$pid" ]; then
        echo "Backend  [FastAPI] : EN COURS D'EXÉCUTION (Port: $BACKEND_PORT, PID: $(echo $pid))"
    elif [ -n "$foreign" ]; then
        echo "Backend  [FastAPI] : ARRÊTÉ — port $BACKEND_PORT occupé par un autre programme (PID: $(echo $foreign))"
    else
        echo "Backend  [FastAPI] : ARRÊTÉ"
    fi

    if pid=$(executor_pid); then
        echo "Exécuteur [calculs] : EN COURS D'EXÉCUTION (PID: $pid)"
    elif [ "$(configured_executor)" = "separate" ]; then
        echo "Exécuteur [calculs] : ARRÊTÉ (server_executor: separate — les calculs serveur attendent)"
    fi

    pid=$(pids_on_port $FRONTEND_PORT "$FRONTEND_MARKER" ours)
    foreign=$(pids_on_port $FRONTEND_PORT "$FRONTEND_MARKER" foreign)
    if [ -n "$pid" ]; then
        local proxied
        proxied=$(frontend_proxied_backend_port $(echo $pid | cut -d' ' -f1))
        echo "Frontend [Vite]    : EN COURS D'EXÉCUTION (Port: $FRONTEND_PORT, PID: $(echo $pid), /api → port ${proxied:-?})"
        if [ -n "$proxied" ] && [ "$proxied" != "$BACKEND_PORT" ]; then
            echo "   ⚠️  Ne relaie PAS vers le backend configuré ($BACKEND_PORT) : ./start_services.sh start le relancera."
        fi
    elif [ -n "$foreign" ]; then
        echo "Frontend [Vite]    : ARRÊTÉ — port $FRONTEND_PORT occupé par un autre programme (PID: $(echo $foreign))"
    else
        echo "Frontend [Vite]    : ARRÊTÉ"
    fi
    echo "=========================================================="
}

show_logs() {
    echo "=== 10 DERNIÈRES LIGNES DES LOGS BACKEND ($BACKEND_LOG) ==="
    if [ -f "$BACKEND_LOG" ]; then
        tail -n 10 "$BACKEND_LOG"
    else
        echo "Aucun fichier log pour le backend."
    fi

    if [ -f "$EXECUTOR_LOG" ]; then
        echo ""
        echo "=== 10 DERNIÈRES LIGNES DES LOGS DE L'EXÉCUTEUR DES CALCULS ($EXECUTOR_LOG) ==="
        tail -n 10 "$EXECUTOR_LOG"
    fi

    echo ""
    echo "=== 10 DERNIÈRES LIGNES DES LOGS FRONTEND ($FRONTEND_LOG) ==="
    if [ -f "$FRONTEND_LOG" ]; then
        tail -n 10 "$FRONTEND_LOG"
    else
        echo "Aucun fichier log pour le frontend."
    fi
}

# Analyse de l'argument principal
ACTION=${1:-"start"}

case "$ACTION" in
    start)
        start_services
        ;;
    stop)
        stop_services
        ;;
    status)
        status_services
        ;;
    logs)
        show_logs
        ;;
    restart)
        stop_services
        sleep 1
        start_services
        ;;
    *)
        show_help
        ;;
esac
