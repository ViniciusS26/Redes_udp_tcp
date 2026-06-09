#!/usr/bin/env python3
"""
Servidor R-UDP (Go-Back-N) — Redes de Computadores II (UFPI)
Arquitetura single-thread: um loop principal trata SYN, DATA e FIN
de múltiplos clientes via dicionário de estado por endereço.
"""
import socket, time, os, json, struct
from common import (
    SERVER_HOST, SERVER_PORT_RUDP, BUFFER_SIZE, HEADER_SIZE,
    FLAG_SYN, FLAG_ACK, FLAG_FIN, FLAG_DATA,
    build_packet, parse_packet, X_CUSTOM_AUTH,
)

LOG_FILE  = "logs/rudp_server.jsonl"
RECV_SIZE = HEADER_SIZE + BUFFER_SIZE + 256   # buffer bem folgado


def send_ack(sock, addr, ack_num):
    ack_num = max(0, int(ack_num))
    pkt = build_packet(seq=0, ack=ack_num, flags=FLAG_ACK, payload=b"")
    sock.sendto(pkt, addr)


def save_log(m):
    os.makedirs("logs", exist_ok=True)
    with open(LOG_FILE, "a") as f:
        f.write(json.dumps(m) + "\n")


def main():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((SERVER_HOST, SERVER_PORT_RUDP))
    sock.settimeout(0.5)          # não bloqueia para sempre em recvfrom
    print(f"[R-UDP Server] {SERVER_HOST}:{SERVER_PORT_RUDP}")
    print(f"[R-UDP Server] X-Custom-Auth = {X_CUSTOM_AUTH}")

    # Estado por cliente:
    # addr -> {
    #   "file_size":    int,
    #   "expected_seq": int,
    #   "buf":          dict[int, bytes],
    #   "total_recv":   int,
    #   "out_of_order": int,
    #   "start":        float,
    #   "done":         bool,
    # }
    clients = {}

    try:
        while True:
            # ── Recebe próximo pacote ────────────────────────────────────
            try:
                data, addr = sock.recvfrom(RECV_SIZE)
            except socket.timeout:
                # Sem pacotes: verifica clientes que expiraram (sem atividade > 10s)
                now = time.perf_counter()
                for a in list(clients.keys()):
                    if now - clients[a].get("last_seen", now) > 10:
                        print(f"[R-UDP] {a} — timeout, removendo.")
                        del clients[a]
                continue

            parsed = parse_packet(data)
            if parsed is None:
                # Pacote corrompido
                if addr in clients:
                    st = clients[addr]
                    send_ack(sock, addr, max(0, st["expected_seq"] - 1))
                continue

            seq, _, flags, _, _, _, payload = parsed

            # ── SYN: início de nova transferência ────────────────────────
            if flags & FLAG_SYN:
                file_size = (struct.unpack("!Q", payload[:8])[0]
                             if len(payload) >= 8 else 0)

                # Reseta estado (aceita reconexão do mesmo cliente)
                clients[addr] = {
                    "file_size":    file_size,
                    "expected_seq": 1,
                    "buf":          {},
                    "total_recv":   0,
                    "out_of_order": 0,
                    "start":        time.perf_counter(),
                    "done":         False,
                    "last_seen":    time.perf_counter(),
                }
                print(f"[R-UDP] SYN de {addr} | arquivo={file_size}B")
                send_ack(sock, addr, 0)   # SYN-ACK
                continue

            # Pacote de cliente desconhecido sem SYN prévio — ignora
            if addr not in clients:
                continue

            st = clients[addr]
            st["last_seen"] = time.perf_counter()

            if st["done"]:
                # Transferência já concluída — reenvio de ACK final
                send_ack(sock, addr, st["expected_seq"] - 1)
                continue

            # ── FIN: fim de transferência ────────────────────────────────
            if flags & FLAG_FIN:
                send_ack(sock, addr, seq)
                st["done"] = True

                elapsed    = time.perf_counter() - st["start"]
                file_data  = b"".join(st["buf"][i]
                                      for i in sorted(st["buf"]))
                throughput = len(file_data) / elapsed if elapsed > 0 else 0

                print(f"[R-UDP] {addr} | {len(file_data)}B em {elapsed:.3f}s "
                      f"| {throughput/1024:.1f} KB/s "
                      f"| fora-de-ordem={st['out_of_order']}")

                m = {
                    "protocol":        "R-UDP",
                    "client":          str(addr),
                    "file_size":       st["file_size"],
                    "received":        len(file_data),
                    "elapsed_s":       round(elapsed, 6),
                    "throughput_kbps": round(throughput / 1024, 3),
                    "out_of_order":    st["out_of_order"],
                    "auth":            X_CUSTOM_AUTH,
                    "timestamp":       time.time(),
                }
                save_log(m)

                # Limpa estado para aceitar próxima transferência do mesmo cliente
                del clients[addr]
                continue

            # ── DATA ─────────────────────────────────────────────────────
            if not (flags & FLAG_DATA):
                continue

            expected = st["expected_seq"]

            if seq == expected:
                st["buf"][seq] = payload
                st["total_recv"] += len(payload)
                st["expected_seq"] += 1
                # Avança sequência para pacotes que já chegaram adiantados
                while st["expected_seq"] in st["buf"]:
                    st["total_recv"] += len(st["buf"][st["expected_seq"]])
                    st["expected_seq"] += 1
                send_ack(sock, addr, st["expected_seq"] - 1)

            else:
                # Fora de ordem: descarta, ACK cumulativo do último bom
                st["out_of_order"] += 1
                send_ack(sock, addr, max(0, expected - 1))

    except KeyboardInterrupt:
        print("\n[R-UDP Server] Encerrado.")
    finally:
        sock.close()


if __name__ == "__main__":
    main()
