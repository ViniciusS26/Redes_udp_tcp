#!/usr/bin/env python3
"""Servidor TCP — Redes de Computadores II (UFPI)"""
import socket, time, os, json, struct
from common import SERVER_HOST, SERVER_PORT_TCP, X_CUSTOM_AUTH

LOG_FILE = "logs/tcp_server.jsonl"

def receive_file(conn, addr):
    raw = b""
    while len(raw) < 8:
        chunk = conn.recv(8 - len(raw))
        if not chunk:
            return {}
        raw += chunk
    file_size = struct.unpack("!Q", raw)[0]
    received, start = 0, time.perf_counter()
    while received < file_size:
        chunk = conn.recv(min(65536, file_size - received))
        if not chunk:
            break
        received += len(chunk)
    elapsed    = time.perf_counter() - start
    throughput = received / elapsed if elapsed > 0 else 0
    m = {
        "protocol": "TCP", "client": str(addr),
        "file_size": file_size, "received": received,
        "elapsed_s": round(elapsed, 6),
        "throughput_kbps": round(throughput / 1024, 3),
        "auth": X_CUSTOM_AUTH, "timestamp": time.time(),
    }
    print(f"[TCP] {addr} | {received}B em {elapsed:.3f}s | {throughput/1024:.1f} KB/s")
    return m

def save_log(m):
    os.makedirs("logs", exist_ok=True)
    with open(LOG_FILE, "a") as f:
        f.write(json.dumps(m) + "\n")

def main():
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((SERVER_HOST, SERVER_PORT_TCP))
    srv.listen(10)
    print(f"[TCP Server] {SERVER_HOST}:{SERVER_PORT_TCP}")
    print(f"[TCP Server] X-Custom-Auth = {X_CUSTOM_AUTH}")
    try:
        while True:
            conn, addr = srv.accept()
            with conn:
                m = receive_file(conn, addr)
                if m:
                    save_log(m)
    except KeyboardInterrupt:
        print("\n[TCP Server] Encerrado.")
    finally:
        srv.close()

if __name__ == "__main__":
    main()
