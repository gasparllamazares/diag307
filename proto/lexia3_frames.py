#!/usr/bin/env python3
"""Codificación y decodificación de tramas PC <-> Lexia 3 (Actia XS Evolution). Sin E/S USB.

Código propio escrito a partir de docs/03-interfaz-lexia3/spec.md (no es una traducción del
pseudocódigo). Todo lo que la especificación marca como HIPÓTESIS sigue siéndolo aquí hasta que
una captura USB lo confirme.

Capas (de arriba abajo):
  1. Comando VCI: Code cal + Code Com + datos. Code cal 0x00 = comando de sistema de la interfaz.
  2. Trama USB: cabecera de 20 B + datos (máx. 8012 B de datos).
  3. Paquetes de enlace: [op][tipo][len+1][ctrl][carga <= 251 B][checksum]. El PC envía la trama
     con op 0x40, sondea con 0x41 hasta 'B' con byte 3 = 0 y pide el resultado con 0x43; la interfaz
     responde con paquetes 'D'. ACK 0x06 / NAK 0x15.

Seguridad (CLAUDE.md, regla 8): los comandos de sistema pasan por una lista blanca. Firmware,
cargador de arranque, EEPROM (lectura y escritura), número de serie y flasheo están prohibidos:
intentar construirlos lanza ForbiddenCommandError. El reinicio de la interfaz (0x07 y 0x12) exige
allow_reset=True. Esta capa no juzga los servicios de las centralitas (Code cal != 0): eso lo hace
la capa de política del producto (regla 6).
"""

from dataclasses import dataclass
from typing import Iterable, List, Optional, Sequence, Tuple

# --- constantes del enlace (spec.md §3-§5) -------------------------------------------------

FRAME_HEADER_LEN = 20          # cabecera de la trama USB
IOCTL_HEADER_LEN = 12          # cabecera del IOCTL 0x22200C (solo referencia: el producto no usa IOCTL)
MAX_DATA_LEN = 0x1F4C          # 8012 B de datos por trama (el driver rechaza >= 0x1F4D)
MAX_FRAME_LEN = 0x1F60         # 8032 B = 20 + 8012 (búfer de transmisión y de respuesta)
PAYLOAD_MAX = 251              # carga máxima por paquete de enlace
USB_READ_CHUNK = 64            # el driver lee de 64 en 64 B

OP_SEND = 0x40                 # '@': envía la trama
OP_POLL = 0x41                 # 'A': ¿terminó?
OP_GET_RESULT = 0x43           # 'C': dame el resultado

REPLY_ACK = 0x06
REPLY_NAK = 0x15
REPLY_BUSY = 0x42              # 'B': respuesta a OP_POLL; byte 3 = pendiente (0 = listo)
REPLY_DATA = 0x44              # 'D': paquete de datos de la respuesta

CTRL_FIRST = 0x80
CTRL_LAST = 0x40
SEQ_MASK = 0x3F

BLOCK_LAST = 0xAA              # último (o único) bloque de un comando
BLOCK_MORE = 0x55              # bloque intermedio (GestComm también lo pone en el ping 0xFF)

MAX_RETRIES = 3                # reenvíos tras el primer intento (4 envíos en total)

# tipo de dispositivo = 2.º byte de cada paquete (VCommUsb.dll x86, tabla 0x100011d8)
DEVICE_TYPE_BY_PID = {0xF000: 5, 0xF001: 6, 0xF002: 7, 0xF007: 8, 0xF008: 9, 0xFF08: 9}
LEXIA3_VID = 0x103A
LEXIA3_PID = 0xF008

# estado de enlace que devuelve el driver (spec.md §6)
LINK_STATUS = {
    0x00: 'ok',
    0x33: 'sin memoria',
    0x35: 'error de escritura USB',
    0x37: 'error de lectura USB',
    0x38: 'fallo general',
    0x39: 'longitud de datos >= 0x1F4D',
    0x3A: 'búfer de entrada menor que la longitud declarada',
    0x64: 'sin confirmación (sin código)',
    0x66: 'fallo de lectura (FD)',
    0x96: 'plazo agotado',
    0x97: 'respuesta corta o incompleta (E7)',
    0x98: 'checksum erróneo (01)',
    0x99: 'secuencia errónea (02)',
    0x9A: 'tipo de dispositivo no soportado (E8)',
    0x9B: 'byte de respuesta inesperado (E9)',
    0x9C: 'byte de respuesta desconocido (FA)',
    0x9D: 'NAK de la interfaz con código 0x0B',
}
# traducción de códigos internos/NAK a estado de enlace (VCommUsb FUN_10003360)
_LINK_MAP = {0x01: 0x98, 0x02: 0x99, 0x0B: 0x9D, 0xE7: 0x97, 0xE8: 0x9A,
             0xE9: 0x9B, 0xFA: 0x9C, 0xFD: 0x66}


def map_link_error(code: int) -> int:
    """Código interno o de NAK -> estado de enlace que verá el llamante."""
    return _LINK_MAP.get(code, code)


# --- lista blanca de comandos de sistema (spec.md §8) ----------------------------------------

class ForbiddenCommandError(ValueError):
    """Comando de sistema fuera de la lista blanca (firmware, EEPROM, n.º de serie, flasheo...)."""


# Permitidos: código -> (nombre, validador de datos o None)
def _len_is(n):
    return lambda d: len(d) == n


ALLOWED_SYSTEM_COMMANDS = {
    0x01: ('eco', None),
    0x03: ('cambio de aplicación (01 = K/L, 02 = CAN)', lambda d: d in (b'\x01', b'\x02')),
    0x04: ('descriptor de protocolo P_*.68K (texto)', lambda d: len(d) > 0),
    0x05: ('descriptor de configuración C_* (28 B)', _len_is(28)),
    0x0A: ('salida digital: +VBAT de la toma', lambda d: d in (b'\x03\x00', b'\x03\x01')),
    0x0B: ('voltímetro (1 B: canal)', _len_is(1)),
    0x16: ('descriptor de protocolo binario P_*.PRO', lambda d: len(d) > 0),
    0xFA: ('versión de la aplicación (FLASH2-RAM)', _len_is(0)),
    0xFB: ('versión de la aplicación (FLASH1-FLASH)', _len_is(0)),
    0xFC: ('versión del cargador de arranque', _len_is(0)),
    0xFD: ('causa del último reinicio', _len_is(0)),
    0xFE: ('estado de la comunicación', _len_is(0)),
    0xFF: ('versión de la aplicación en curso', _len_is(0)),
}

# Reinicio: solo con allow_reset=True y en el orden 0x07 -> espera -> 0x12 (como GestComm).
RESET_COMMANDS = {
    0x07: ('vuelta al cargador de arranque (reinicio)', _len_is(0)),
    0x12: ('salto a la aplicación en flash', _len_is(0)),
}

# Prohibidos explícitos (solo para el mensaje de error; la política es de lista blanca).
FORBIDDEN_SYSTEM_COMMANDS = {
    0x00: 'autotest RAM / desbloqueo de EEPROM',
    0x02: 'descarga de firmware',
    0x06: 'descriptor FLASHCODE (no necesario)',
    0x08: 'escritura de EEPROM',
    0x09: 'lectura de EEPROM (contiene el n.º de serie)',
    0x0E: 'descriptor Bosch (no necesario)',
    0x0F: 'descriptor Bosch (no necesario)',
    0x10: 'salto a descarga FLASH1 / descriptor Bosch',
    0x11: 'copia de aplicación a RAM / velocidad (ambiguo)',
    0x22: 'CRC del cargador',
    0x30: 'descarga de firmware *.COM',
    0x58: 'PIC', 0x59: 'PIC', 0x60: 'PIC', 0x61: 'PIC: borrado', 0x62: 'PIC: flasheo',
    0x70: 'descarga del cargador BOOT2',
    0x77: 'reinicio especial',
    0x80: 'escritura de código en EEPROM', 0x81: 'copia de código a RAM', 0x82: 'copia de código a RAM',
    0x88: 'escritura de EEPROM 2', 0x99: 'lectura de EEPROM 2',
    0xAB: 'comando de pasarela (desconocido)', 0xBB: 'comando ATAL (desconocido)',
}


def check_system_command(code_com: int, data: bytes = b'', allow_reset: bool = False) -> str:
    """Valida un comando de sistema (Code cal 0x00). Devuelve su nombre o lanza ForbiddenCommandError."""
    table = dict(ALLOWED_SYSTEM_COMMANDS)
    if allow_reset:
        table.update(RESET_COMMANDS)
    if code_com not in table:
        why = FORBIDDEN_SYSTEM_COMMANDS.get(code_com)
        if why is None and code_com in RESET_COMMANDS:
            why = 'reinicio: exige allow_reset=True'
        raise ForbiddenCommandError('comando de sistema 0x%02X no permitido: %s'
                                    % (code_com, why or 'fuera de la lista blanca'))
    name, valid = table[code_com]
    if valid is not None and not valid(bytes(data)):
        raise ForbiddenCommandError('datos no permitidos para 0x%02X (%s): %s'
                                    % (code_com, name, bytes(data).hex(' ')))
    return name


# --- trama USB (spec.md §3) ------------------------------------------------------------------

def checksum(data: Iterable[int]) -> int:
    """Complemento a uno de la suma de 8 bits."""
    return (~sum(data)) & 0xFF


def verify_checksum(packet: bytes) -> bool:
    """El último byte es el checksum de los anteriores."""
    return len(packet) >= 2 and (sum(packet[:-1]) + packet[-1]) & 0xFF == 0xFF


def build_frame(code_cal: int, code_com: int, data: bytes = b'', block: int = BLOCK_LAST,
                allow_reset: bool = False) -> bytes:
    """Trama USB: cabecera de 20 B + datos.

    [0] Code cal, [1] Code Com, [2..3] longitud u16 LE, [4] bloque (AA/55), [5..19] = 0.
    El timeout del comando no viaja a la interfaz: lo aplica el PC.
    """
    data = bytes(data)
    if not 0 <= code_cal <= 0xFF or not 0 <= code_com <= 0xFF:
        raise ValueError('Code cal y Code Com son de 1 byte')
    if block not in (BLOCK_LAST, BLOCK_MORE):
        raise ValueError('bloque debe ser 0xAA o 0x55')
    if len(data) > MAX_DATA_LEN:
        raise ValueError('máximo %d B de datos por trama' % MAX_DATA_LEN)
    if code_cal == 0x00:
        check_system_command(code_com, data, allow_reset)
    hdr = bytearray(FRAME_HEADER_LEN)
    hdr[0], hdr[1] = code_cal, code_com
    hdr[2:4] = len(data).to_bytes(2, 'little')
    hdr[4] = block
    return bytes(hdr) + data


def split_blocks(data: bytes, max_block: int = MAX_DATA_LEN, last_flag: int = BLOCK_LAST
                 ) -> List[Tuple[int, bytes]]:
    """Troceo de GestComm en bloques de MaxBlockSize: 0x55 en los intermedios, last_flag en el último."""
    data = bytes(data)
    if not data:
        return [(last_flag, b'')]
    out = []
    for i in range(0, len(data), max_block):
        chunk = data[i:i + max_block]
        out.append((BLOCK_MORE if i + max_block < len(data) else last_flag, chunk))
    return out


def build_ioctl_header(code_cal: int, code_com: int, data: bytes, timeout_ms: int,
                       block: int = BLOCK_LAST, allow_reset: bool = False) -> bytes:
    """Entrada del IOCTL 0x22200C de GestComm (referencia y pruebas): 12 B + datos."""
    data = bytes(data)
    if code_cal == 0x00:
        check_system_command(code_com, data, allow_reset)
    return (bytes([code_cal, code_com, block, 0]) + int(timeout_ms).to_bytes(4, 'little')
            + len(data).to_bytes(4, 'little') + data)


# --- paquetes de enlace (spec.md §4) ---------------------------------------------------------

def _ctrl(index: int, count: int, seq: int) -> int:
    c = seq & SEQ_MASK
    if index == 0:
        c |= CTRL_FIRST
    if index == count - 1:
        c |= CTRL_LAST
    return c


def encode_packets(op: int, frame: bytes = b'', device_type: int = 9, start_seq: int = 0
                   ) -> List[bytes]:
    """Paquetes de una operación del PC (0x40 con la trama; 0x41/0x43 sin carga).

    Cada paquete: [op][tipo][len(carga)+1][ctrl][carga][checksum]. La secuencia empieza en 0 en
    cada operación y avanza por cada paquete confirmado.
    """
    if op not in (OP_SEND, OP_POLL, OP_GET_RESULT):
        raise ValueError('operación desconocida 0x%02X' % op)
    if not (device_type < 3 or 5 <= device_type <= 9):
        raise ValueError('tipo de dispositivo %d sin troceo en el driver' % device_type)
    frame = bytes(frame)
    if len(frame) > MAX_FRAME_LEN:
        raise ValueError('trama de más de %d B' % MAX_FRAME_LEN)
    chunks = [frame[i:i + PAYLOAD_MAX] for i in range(0, len(frame), PAYLOAD_MAX)] or [b'']
    out = []
    for i, chunk in enumerate(chunks):
        body = bytes([op, device_type, len(chunk) + 1, _ctrl(i, len(chunks), start_seq + i)]) + chunk
        out.append(body + bytes([checksum(body)]))
    return out


def encode_ack(received_code: int, device_type: int = 9) -> bytes:
    """ACK del PC a un paquete 'D' bueno: [06][byte 0 recibido][tipo]. Sin checksum."""
    return bytes([REPLY_ACK, received_code, device_type])


def encode_nak(received_code: int, error: int, device_type: int = 9) -> bytes:
    """NAK del PC: [15][byte 0 recibido][tipo][código]. Sin checksum. Código 01 checksum, 02 secuencia, E7 corto."""
    return bytes([REPLY_NAK, received_code, device_type, error])


@dataclass
class Reply:
    """Respuesta corta de la interfaz a un paquete del PC."""
    kind: str                 # 'ack', 'nak', 'busy', 'data', 'unexpected', 'unknown'
    code: int                 # byte 0
    error: Optional[int] = None    # NAK: código (byte 3)
    pending: Optional[int] = None  # 'B': byte 3 (0 = resultado listo). HIPÓTESIS sobre el nombre


_KNOWN_BYTES = {0x06, 0x15} | set(range(0x20, 0x25)) | set(range(0x40, 0x45))


def classify_reply(buf: bytes, op: int) -> Reply:
    """Clasifica los primeros bytes leídos tras enviar un paquete con la operación op."""
    if not buf:
        raise ValueError('respuesta vacía')
    b0 = buf[0]
    if b0 == REPLY_ACK and op in (OP_SEND, 0x45) and len(buf) >= 3:
        return Reply('ack', b0)
    if b0 == REPLY_NAK and op in (OP_SEND, OP_POLL, OP_GET_RESULT, 0x45) and len(buf) >= 4:
        return Reply('nak', b0, error=buf[3])
    if b0 == REPLY_BUSY and op == OP_POLL and len(buf) >= 4:
        return Reply('busy', b0, pending=buf[3])
    if b0 == REPLY_DATA and op == OP_GET_RESULT and len(buf) >= 3:
        return Reply('data', b0)
    return Reply('unexpected' if b0 in _KNOWN_BYTES else 'unknown', b0)


@dataclass
class DataPacket:
    first: bool
    last: bool
    seq: int
    payload: bytes


def data_packet_length(head: bytes) -> int:
    """Longitud total de un paquete 'D' a partir de sus 3 primeros bytes: byte 2 + 4."""
    if len(head) < 3 or head[0] != REPLY_DATA:
        raise ValueError('no es un paquete D')
    if head[2] >= 0xFD:
        raise ValueError('longitud de paquete D no válida (0x%02X)' % head[2])
    return head[2] + 4


def decode_data_packet(packet: bytes) -> DataPacket:
    """Paquete 'D': [44][x][len][ctrl][carga len-1][cks]. Lanza ValueError si está mal."""
    n = data_packet_length(packet)
    if len(packet) < n:
        raise ValueError('paquete D incompleto: %d de %d B' % (len(packet), n))
    packet = packet[:n]
    if not verify_checksum(packet):
        raise ValueError('checksum erróneo')
    ctrl = packet[3]
    return DataPacket(bool(ctrl & CTRL_FIRST), bool(ctrl & CTRL_LAST), ctrl & SEQ_MASK, packet[4:-1])


def encode_device_data_packets(response: bytes, device_type: int = 9) -> List[bytes]:
    """Lado de la interfaz (para el simulador y las pruebas): respuesta -> paquetes 'D'.

    HIPÓTESIS: el byte 1 de los paquetes 'D' es el tipo de dispositivo, como en los del PC.
    """
    chunks = [response[i:i + PAYLOAD_MAX] for i in range(0, len(response), PAYLOAD_MAX)] or [b'']
    out = []
    for i, chunk in enumerate(chunks):
        body = bytes([REPLY_DATA, device_type, len(chunk) + 1, _ctrl(i, len(chunks), i)]) + chunk
        out.append(body + bytes([checksum(body)]))
    return out


class Reassembler:
    """Reconstruye la respuesta a partir de paquetes 'D' (secuencia desde 0, fin con CTRL_LAST)."""

    def __init__(self):
        self.expected_seq = 0
        self.buf = bytearray()
        self.done = False

    def feed(self, packet: bytes) -> Tuple[bytes, Optional[bytes]]:
        """Procesa un paquete. Devuelve (respuesta del PC para la interfaz, respuesta completa o None)."""
        try:
            p = decode_data_packet(packet)
        except ValueError:
            return encode_nak(packet[0] if packet else REPLY_DATA, 0x01), None
        if p.seq != self.expected_seq:
            return encode_nak(packet[0], 0x02), None
        if len(self.buf) + len(p.payload) > MAX_FRAME_LEN:
            raise ValueError('respuesta de más de %d B' % MAX_FRAME_LEN)
        self.buf += p.payload
        self.expected_seq = (self.expected_seq + 1) & SEQ_MASK
        ack = encode_ack(packet[0])
        if p.last:
            self.done = True
            return ack, bytes(self.buf)
        return ack, None


# --- respuesta (spec.md §5) ------------------------------------------------------------------

@dataclass
class Response:
    header: bytes
    code_cal: int        # HIPÓTESIS: [0] como en la petición
    code_com: int        # HIPÓTESIS: [1]
    declared_len: int    # HIPÓTESIS: [2..3] u16 LE
    block: int           # HIPÓTESIS: [4] AA último / 55 siguen
    fw_status: int       # [0x0E] estado del firmware (VCommUsb lo devuelve como 2.º u16 del IOCTL)
    data: bytes          # lo que GestComm _GetResult entrega al llamante


def decode_response(resp: bytes) -> Response:
    """Respuesta completa (concatenación de cargas 'D'): cabecera de 20 B + datos."""
    if len(resp) < FRAME_HEADER_LEN:
        raise ValueError('respuesta de menos de 20 B')
    h = bytes(resp[:FRAME_HEADER_LEN])
    return Response(h, h[0], h[1], int.from_bytes(h[2:4], 'little'), h[4], h[14],
                    bytes(resp[FRAME_HEADER_LEN:]))


def ioctl_send_status(link_status: int, resp: Optional[bytes]) -> bytes:
    """Salida de 8 B del IOCTL 0x22200C: u16 enlace, u16 firmware, u32 tamaño total (con cabecera)."""
    fw = resp[14] if resp and link_status == 0 and len(resp) > 14 else 0
    size = len(resp) if resp and link_status == 0 else 0
    return link_status.to_bytes(2, 'little') + fw.to_bytes(2, 'little') + size.to_bytes(4, 'little')


@dataclass
class EcuPayload:
    prefix: bytes        # 5 B en PSA2000 / DIAGONCAN (PROTHEADEROFFSET = 5)
    ecu_len: Optional[int]
    ecu: bytes


def split_ecu_payload(data: bytes, header_offset: int = 5) -> EcuPayload:
    """Datos de un comando de centralita: prefijo de header_offset B + bytes de la centralita.

    Con offset 5 el prefijo visto en trazas es 01 08 LL 00 05 (LL = longitud de los bytes ECU).
    HIPÓTESIS sobre el significado de 01, 08 y 05; [2..3] = longitud coincide en 3 de 3 trazas.
    """
    data = bytes(data)
    if header_offset == 0:
        return EcuPayload(b'', None, data)
    if len(data) < header_offset:
        raise ValueError('datos más cortos que la cabecera')
    prefix = data[:header_offset]
    ecu_len = int.from_bytes(prefix[2:4], 'little') if header_offset >= 4 else None
    return EcuPayload(prefix, ecu_len, data[header_offset:])


def device_type_for_pid(pid: int) -> int:
    try:
        return DEVICE_TYPE_BY_PID[pid]
    except KeyError:
        raise ValueError('PID %04X no soportado por VCommUsb' % pid) from None


def hexs(b: Sequence[int]) -> str:
    return bytes(b).hex(' ').upper()


if __name__ == '__main__':
    # Ejemplo: lectura de estado (0xFE). Solo imprime bytes; no abre ningún dispositivo.
    fr = build_frame(0x00, 0xFE)
    for name, op, payload in (('envío', OP_SEND, fr), ('sondeo', OP_POLL, b''), ('resultado', OP_GET_RESULT, b'')):
        for p in encode_packets(op, payload):
            print('%-9s %s' % (name, hexs(p)))
