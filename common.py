import hashlib
import struct
import zlib

# ── Identificação do aluno ──────────────────────────────────────────────────
MATRICULA = "20219027928"
NOME      = "VINICIUS DA SILVA NUNES"

def gerar_auth_hash() -> str:
    raw = (MATRICULA + NOME).encode()
    return hashlib.sha256(raw).hexdigest()

X_CUSTOM_AUTH = gerar_auth_hash()

# ── Parâmetros de rede ──────────────────────────────────────────────────────
SERVER_HOST      = "172.20.0.10"
SERVER_PORT_TCP  = 5001
SERVER_PORT_RUDP = 5002

BUFFER_SIZE  = 4096
WINDOW_SIZE  = 4
TIMEOUT      = 2.0
MAX_RETRIES  = 10

# ── Formato do cabeçalho R-UDP ──────────────────────────────────────────────
# seq      : Q (8 bytes) — número de sequência (uint64, evita overflow)
# ack      : Q (8 bytes) — número de confirmação (uint64, evita overflow)
# flags    : B (1 byte)  — SYN/ACK/FIN/DATA
# checksum : I (4 bytes) — CRC-32 do payload
# payload_sz: H (2 bytes) — tamanho do payload
# auth_len : H (2 bytes) — tamanho do X-Custom-Auth (fixo = 64)
# Total fixo: 25 bytes + 64 bytes auth = 89 bytes de cabeçalho
HEADER_STRUCT    = struct.Struct("!Q Q B I H H")
HEADER_BASE_SIZE = HEADER_STRUCT.size   # 25 bytes
AUTH_SIZE        = 64                   # SHA-256 hex
HEADER_SIZE      = HEADER_BASE_SIZE + AUTH_SIZE  # 89 bytes

FLAG_SYN  = 0b0001
FLAG_ACK  = 0b0010
FLAG_FIN  = 0b0100
FLAG_DATA = 0b1000


def build_packet(seq: int, ack: int, flags: int, payload: bytes) -> bytes:
    """Monta pacote R-UDP: cabeçalho(25) + auth(64) + payload."""
    checksum   = zlib.crc32(payload) & 0xFFFFFFFF
    auth_bytes = X_CUSTOM_AUTH.encode()          # sempre 64 bytes
    header     = HEADER_STRUCT.pack(
        seq, ack, flags, checksum, len(payload), AUTH_SIZE
    )
    return header + auth_bytes + payload


def parse_packet(data: bytes):
    """
    Desmonta pacote R-UDP.
    Retorna (seq, ack, flags, checksum, payload_sz, auth, payload) ou None.
    """
    if len(data) < HEADER_SIZE:
        return None
    seq, ack, flags, checksum, payload_sz, auth_len = \
        HEADER_STRUCT.unpack(data[:HEADER_BASE_SIZE])
    auth    = data[HEADER_BASE_SIZE: HEADER_BASE_SIZE + auth_len].decode(errors="replace")
    payload = data[HEADER_SIZE: HEADER_SIZE + payload_sz]
    # Valida integridade via CRC-32
    if zlib.crc32(payload) & 0xFFFFFFFF != checksum:
        return None
    return seq, ack, flags, checksum, payload_sz, auth, payload
