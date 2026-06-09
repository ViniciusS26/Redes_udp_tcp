#!/usr/bin/env python3
"""Cliente TCP — Redes de Computadores II (UFPI)"""
import socket, time, os, json, struct, sys
from common import SERVER_PORT_TCP, X_CUSTOM_AUTH

SCENARIO = os.environ.get("SCENARIO", "A")
LOG_FILE = "logs/tcp_client.jsonl"

def send_file(filepath, host):
    file_size = os.path.getsize(filepath)
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.connect((host, SERVER_PORT_TCP))
        s.sendall(struct.pack("!Q", file_size))
        start = time.perf_counter()
        sent  = 0
        with open(filepath, "rb") as f:
            while True:
                chunk = f.read(65536)
                if not chunk:
                    break
                s.sendall(chunk)
                sent += len(chunk)
        elapsed    = time.perf_counter() - start
        throughput = sent / elapsed if elapsed > 0 else 0
    m = {
        "protocol": "TCP", "scenario": SCENARIO,
        "server": host, "file": filepath,
        "file_size": file_size, "sent": sent,
        "elapsed_s": round(elapsed, 6),
        "throughput_kbps": round(throughput / 1024, 3),
        "auth": X_CUSTOM_AUTH, "timestamp": time.time(),
    }
    print(f"[TCP] {filepath} → {host} | {sent}B em {elapsed:.3f}s | {throughput/1024:.1f} KB/s")
    return m

def save_log(m):
    os.makedirs("logs", exist_ok=True)
    with open(LOG_FILE, "a") as f:
        f.write(json.dumps(m) + "\n")

def main():
    if len(sys.argv) < 3:
        print(f"Uso: python {sys.argv[0]} <arquivo> <host>")
        sys.exit(1)
    m = send_file(sys.argv[1], sys.argv[2])
    save_log(m)

if __name__ == "__main__":
    main()
