#!/usr/bin/env python3
"""
Cliente R-UDP (Go-Back-N) — Redes de Computadores II (UFPI)
Implementação single-thread com select() para envio e recepção de ACKs.
"""
import socket, time, os, json, sys, struct, select
from common import (
    SERVER_PORT_RUDP, BUFFER_SIZE, WINDOW_SIZE, TIMEOUT,
    MAX_RETRIES, HEADER_SIZE,
    FLAG_SYN, FLAG_ACK, FLAG_FIN, FLAG_DATA,
    build_packet, parse_packet, X_CUSTOM_AUTH,
)

SCENARIO  = os.environ.get("SCENARIO", "A")
LOG_FILE  = "logs/rudp_client.jsonl"
RECV_SIZE = HEADER_SIZE + BUFFER_SIZE + 256


def send_file_gbn(sock, addr, chunks):
    """
    Emissor Go-Back-N single-thread usando select().
    Retorna (retransmissions, elapsed).
    """
    total   = len(chunks)
    base    = 1          # menor seq não confirmado
    nxt     = 1          # próximo seq a enviar
    window  = {}         # seq -> (pkt_bytes, send_time)
    retrans = 0

    # Pré-monta todos os pacotes
    pkts = {i+1: build_packet(seq=i+1, ack=0, flags=FLAG_DATA, payload=c)
            for i, c in enumerate(chunks)}

    start = time.perf_counter()

    while base <= total:
        # ── 1. Enche a janela ────────────────────────────────────────────
        while nxt <= total and nxt < base + WINDOW_SIZE:
            sock.sendto(pkts[nxt], addr)
            window[nxt] = time.perf_counter()
            nxt += 1

        # ── 2. Aguarda ACKs com select (não bloqueia para sempre) ────────
        deadline = time.perf_counter() + TIMEOUT
        while time.perf_counter() < deadline:
            remaining = deadline - time.perf_counter()
            if remaining <= 0:
                break
            ready, _, _ = select.select([sock], [], [], remaining)
            if not ready:
                break

            data, _ = sock.recvfrom(RECV_SIZE)
            parsed  = parse_packet(data)
            if parsed is None:
                continue
            _, ack_num, flags, _, _, _, _ = parsed
            if not (flags & FLAG_ACK):
                continue

            # ACK cumulativo — libera janela
            if ack_num >= base:
                for s in list(window.keys()):
                    if s <= ack_num:
                        del window[s]
                base = ack_num + 1
                # Janela avançou: sai para encher novamente
                break

        # ── 3. Retransmite janela se houver timeout ──────────────────────
        now = time.perf_counter()
        timed_out = [s for s, t in window.items() if now - t > TIMEOUT]
        if timed_out:
            retrans += len(window)
            for s in sorted(window.keys()):
                sock.sendto(pkts[s], addr)
                window[s] = time.perf_counter()

    elapsed = time.perf_counter() - start
    return retrans, elapsed


def handshake(sock, addr, file_size):
    """Envia SYN e aguarda SYN-ACK."""
    payload = struct.pack("!Q", file_size)
    syn_pkt = build_packet(seq=0, ack=0, flags=FLAG_SYN, payload=payload)
    sock.settimeout(TIMEOUT)

    for attempt in range(1, MAX_RETRIES + 1):
        sock.sendto(syn_pkt, addr)
        try:
            data, _ = sock.recvfrom(RECV_SIZE)
            parsed  = parse_packet(data)
            if parsed and (parsed[2] & FLAG_ACK):
                print(f"[R-UDP] Handshake OK (tentativa {attempt})")
                return
        except socket.timeout:
            print(f"[R-UDP] Handshake timeout {attempt}/{MAX_RETRIES}...")

    raise RuntimeError("Handshake falhou: servidor não respondeu.")


def send_fin(sock, addr, seq):
    """Envia FIN e aguarda ACK de confirmação."""
    fin = build_packet(seq=seq, ack=0, flags=FLAG_FIN, payload=b"")
    sock.settimeout(TIMEOUT)
    for _ in range(MAX_RETRIES):
        sock.sendto(fin, addr)
        try:
            data, _ = sock.recvfrom(RECV_SIZE)
            parsed  = parse_packet(data)
            if parsed and (parsed[2] & FLAG_ACK):
                return
        except socket.timeout:
            pass


def save_log(m):
    os.makedirs("logs", exist_ok=True)
    with open(LOG_FILE, "a") as f:
        f.write(json.dumps(m) + "\n")


def main():
    if len(sys.argv) < 3:
        print(f"Uso: python {sys.argv[0]} <arquivo> <host>")
        sys.exit(1)

    filepath, host = sys.argv[1], sys.argv[2]
    addr = (host, SERVER_PORT_RUDP)

    # Carrega arquivo em chunks
    chunks = []
    with open(filepath, "rb") as f:
        while chunk := f.read(BUFFER_SIZE):
            chunks.append(chunk)

    file_size = os.path.getsize(filepath)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    # Sem timeout global — select() cuida dos timeouts internamente
    sock.setblocking(False)

    try:
        # Handshake precisa de timeout, então usa blocking temporariamente
        sock.setblocking(True)
        handshake(sock, addr, file_size)
        sock.setblocking(False)

        retrans, elapsed = send_file_gbn(sock, addr, chunks)

        # Envia FIN
        sock.setblocking(True)
        send_fin(sock, addr, len(chunks) + 1)

        throughput = file_size / elapsed if elapsed > 0 else 0
        metrics = {
            "protocol":        "R-UDP",
            "scenario":        SCENARIO,
            "file":            filepath,
            "file_size":       file_size,
            "total_chunks":    len(chunks),
            "retransmissions": retrans,
            "elapsed_s":       round(elapsed, 6),
            "throughput_kbps": round(throughput / 1024, 3),
            "auth":            X_CUSTOM_AUTH,
            "timestamp":       time.time(),
        }
        save_log(metrics)
        print(f"[R-UDP] Concluído | {elapsed:.3f}s "
              f"| {throughput/1024:.1f} KB/s "
              f"| retransmissões={retrans}")
    finally:
        sock.close()


if __name__ == "__main__":
    main()
