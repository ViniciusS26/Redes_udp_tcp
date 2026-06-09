#!/usr/bin/env bash
# ============================================================
# run_tests.sh — Automação dos cenários A, B e C
#
# Uso:
#   bash run_tests.sh [--scenario A|B|C|all] [--file <arquivo>]
#                     [--server <ip>] [--iface <interface>]
#                     [--runs <numero>]
#
# Exemplos:
#   bash run_tests.sh --scenario A
#   bash run_tests.sh --scenario B --runs 10
#   bash run_tests.sh --scenario C --server 172.20.0.10
#   bash run_tests.sh                        # roda todos
# ============================================================

# NÃO usa set -e para não abortar em falhas individuais
set -uo pipefail

# ── Valores padrão ────────────────────────────────────────────────────────────
SCENARIO_ARG="all"
FILE="testfile.bin"
SERVER="172.20.0.10"
IFACE="eth0"
EXECUCOES=20

# ── Leitura dos argumentos ────────────────────────────────────────────────────
while [[ $# -gt 0 ]]; do
    case "$1" in
        --scenario) SCENARIO_ARG="${2^^}"; shift 2 ;;
        --file)     FILE="$2";             shift 2 ;;
        --server)   SERVER="$2";           shift 2 ;;
        --iface)    IFACE="$2";            shift 2 ;;
        --runs)     EXECUCOES="$2";        shift 2 ;;
        --help|-h)
            sed -n '3,14p' "$0"
            exit 0 ;;
        *)
            echo "[ERRO] Argumento desconhecido: $1"
            echo "Use --help para ver as opções."
            exit 1 ;;
    esac
done

# ── Valida --scenario ─────────────────────────────────────────────────────────
case "$SCENARIO_ARG" in
    A|B|C|ALL) ;;
    *)
        echo "[ERRO] --scenario deve ser A, B, C ou all (recebido: '$SCENARIO_ARG')"
        exit 1 ;;
esac

# ── Mostra configuração atual ─────────────────────────────────────────────────
echo "============================================"
echo " Configuração dos testes"
echo "  Cenário(s) : $SCENARIO_ARG"
echo "  Servidor   : $SERVER"
echo "  Interface  : $IFACE"
echo "  Arquivo    : $FILE"
echo "  Execuções  : $EXECUCOES"
echo "============================================"

# ── Verifica conectividade com o servidor ─────────────────────────────────────
echo "[*] Verificando conectividade com $SERVER..."
if ! ping -c 1 -W 2 "$SERVER" > /dev/null 2>&1; then
    echo "[ERRO] Servidor $SERVER não está acessível."
    echo "       Verifique se o container servidor está rodando:"
    echo "       docker compose up -d"
    echo ""
    echo "       Se o IP for diferente, use --server <ip_correto>"
    echo "       Para descobrir o IP: docker inspect redes2_servidor | grep IPAddress"
    exit 1
fi
echo "[*] Servidor $SERVER acessível. OK"

# ── Gera arquivo de teste se não existir ─────────────────────────────────────
if [ ! -f "$FILE" ]; then
    echo "[*] Gerando arquivo de teste de 1 MB: $FILE"
    dd if=/dev/urandom of="$FILE" bs=1M count=1 2>/dev/null
fi

# ── Funções auxiliares ────────────────────────────────────────────────────────
apply_tc() {
    local loss=$1 delay=$2
    tc qdisc del dev "$IFACE" root 2>/dev/null || true
    if [ "$loss" = "0" ]; then
        tc qdisc add dev "$IFACE" root netem delay "${delay}ms"
    else
        tc qdisc add dev "$IFACE" root netem delay "${delay}ms" loss "${loss}%"
    fi
    echo "[tc] interface=$IFACE | delay=${delay}ms | perda=${loss}%"
}

reset_tc() {
    tc qdisc del dev "$IFACE" root 2>/dev/null || true
}

run_scenario() {
    local name=$1 loss=$2 delay=$3
    local tcp_ok=0 rudp_ok=0 tcp_fail=0 rudp_fail=0

    echo ""
    echo "===== CENÁRIO $name — perda=${loss}% / delay=${delay}ms ====="
    apply_tc "$loss" "$delay"

    for i in $(seq 1 "$EXECUCOES"); do
        # TCP
        printf "  [TCP  %2d/%d] " "$i" "$EXECUCOES"
        if SCENARIO="$name" python3 tcp_client.py "$FILE" "$SERVER" 2>&1; then
            tcp_ok=$((tcp_ok + 1))
        else
            echo "[FALHA tcp execução $i]"
            tcp_fail=$((tcp_fail + 1))
        fi

        # R-UDP
        printf "  [RUDP %2d/%d] " "$i" "$EXECUCOES"
        if SCENARIO="$name" python3 rudp_client.py "$FILE" "$SERVER" 2>&1; then
            rudp_ok=$((rudp_ok + 1))
        else
            echo "[FALHA rudp execução $i]"
            rudp_fail=$((rudp_fail + 1))
        fi

        sleep 0.3
    done

    reset_tc
    echo ""
    echo "[*] Cenário $name concluído."
    echo "    TCP:  $tcp_ok OK / $tcp_fail falhas"
    echo "    RUDP: $rudp_ok OK / $rudp_fail falhas"
}

# ── Inicia captura tcpdump ────────────────────────────────────────────────────
mkdir -p pcap logs graficos
PCAP_FILE="pcap/capture_${SCENARIO_ARG,,}.pcap"
tcpdump -i "$IFACE" -w "$PCAP_FILE" 2>/dev/null &
TCPDUMP_PID=$!
echo "[*] tcpdump PID=$TCPDUMP_PID → $PCAP_FILE"

trap "kill $TCPDUMP_PID 2>/dev/null; reset_tc; exit" INT TERM

# ── Executa o(s) cenário(s) ───────────────────────────────────────────────────
case "$SCENARIO_ARG" in
    A)   run_scenario "A (0% / 10ms)"   0  10  ;;
    B)   run_scenario "B (5% / 50ms)"   5  50  ;;
    C)   run_scenario "C (10% / 100ms)" 10 100 ;;
    ALL)
        run_scenario "A (0% / 10ms)"   0  10
        run_scenario "B (5% / 50ms)"   5  50
        run_scenario "C (10% / 100ms)" 10 100
        ;;
esac

# ── Finaliza ──────────────────────────────────────────────────────────────────
kill $TCPDUMP_PID 2>/dev/null || true
echo ""
echo "[*] Captura salva: $PCAP_FILE"
echo "[*] Gerando gráficos..."
python3 analise.py
echo "[*] Concluído! Veja logs/ e graficos/"
