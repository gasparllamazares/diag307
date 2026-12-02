#!/usr/bin/env python3
"""Pruebas de proto/lexia3_frames.py con los casos de docs/03-interfaz-lexia3/spec.md.

Ejecutar desde la raíz: python3 -I -m unittest discover -s proto
       o desde proto/:  python3 -I -m unittest
"""
import importlib.util
import os
import unittest

_here = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location('lexia3_frames', os.path.join(_here, 'lexia3_frames.py'))
lx = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(lx)


def h(s):
    return bytes.fromhex(s)


class TestChecksum(unittest.TestCase):
    def test_complemento_a_uno(self):
        # 40 09 01 C0: suma 0x10A -> 0x0A -> ~ = 0xF5 (spec.md §4.3)
        self.assertEqual(lx.checksum(h('40 09 01 C0')), 0xF5)
        self.assertTrue(lx.verify_checksum(h('40 09 01 C0 F5')))
        self.assertFalse(lx.verify_checksum(h('40 09 01 C0 F4')))


class TestFrame(unittest.TestCase):
    def test_cabecera_20(self):
        fr = lx.build_frame(0x00, 0xFE)
        self.assertEqual(fr, h('00 FE 00 00 AA') + bytes(15))

    def test_longitud_le_y_datos(self):
        conf = b'X' * 28
        fr = lx.build_frame(0x00, 0x05, conf)
        self.assertEqual(fr[:5], h('00 05 1C 00 AA'))
        self.assertEqual(fr[20:], conf)
        self.assertEqual(len(fr), 48)

    def test_comando_centralita_sin_lista_blanca(self):
        # Code cal != 0: la capa de tramas no filtra; 7A 06 = <GENERIQUE> de la BSI (spec.md §9)
        fr = lx.build_frame(0x7A, 0x06, h('D0 21 80'))
        self.assertEqual(fr[:5], h('7A 06 03 00 AA'))

    def test_maximo(self):
        lx.build_frame(0x7A, 0x06, bytes(8012))
        with self.assertRaises(ValueError):
            lx.build_frame(0x7A, 0x06, bytes(8013))


class TestWhitelist(unittest.TestCase):
    def test_lectura_eeprom_de_gestcomm_prohibida(self):
        # Ejemplo real de GestComm FUN_1002e1a0 (n.º de serie): 00 09 AA .. 88 13 00 00 02 00 00 00 16 06.
        # La lista blanca lo rechaza (regla 8: EEPROM y n.º de serie).
        with self.assertRaises(lx.ForbiddenCommandError):
            lx.build_ioctl_header(0x00, 0x09, h('16 06'), 5000)
        with self.assertRaises(lx.ForbiddenCommandError):
            lx.build_frame(0x00, 0x09, h('16 06'))

    def test_firmware_y_flasheo_prohibidos(self):
        for code in (0x00, 0x02, 0x08, 0x30, 0x61, 0x62, 0x70, 0x77, 0x80, 0x88, 0x99, 0xAB, 0xBB):
            with self.assertRaises(lx.ForbiddenCommandError, msg='0x%02X' % code):
                lx.build_frame(0x00, code)

    def test_desconocido_prohibido(self):
        with self.assertRaises(lx.ForbiddenCommandError):
            lx.build_frame(0x00, 0x42)

    def test_reinicio_exige_permiso(self):
        with self.assertRaises(lx.ForbiddenCommandError):
            lx.build_frame(0x00, 0x07)
        self.assertEqual(lx.build_frame(0x00, 0x07, allow_reset=True)[:2], h('00 07'))
        self.assertEqual(lx.build_frame(0x00, 0x12, allow_reset=True)[:2], h('00 12'))

    def test_datos_restringidos(self):
        lx.build_frame(0x00, 0x03, h('01'))          # K/L
        lx.build_frame(0x00, 0x03, h('02'))          # CAN
        with self.assertRaises(lx.ForbiddenCommandError):
            lx.build_frame(0x00, 0x03, h('05'))
        lx.build_frame(0x00, 0x0A, h('03 00'))       # +VBAT (GestComm _SetPlusVBatMVCI)
        with self.assertRaises(lx.ForbiddenCommandError):
            lx.build_frame(0x00, 0x0A, h('05 00'))
        lx.build_frame(0x00, 0x0B, h('03'))          # voltímetro, canal 3 (DbgOut MesureTension(3))
        with self.assertRaises(lx.ForbiddenCommandError):
            lx.build_frame(0x00, 0x05, b'corto')     # C_* debe medir 28 B

    def test_ioctl_permitido(self):
        # _ChargeProtocolFileMVCI: 00 05 AA 00 + timeout + longitud + C_*
        hdr = lx.build_ioctl_header(0x00, 0x05, b'Y' * 28, 5000)
        self.assertEqual(hdr[:12], h('00 05 AA 00 88 13 00 00 1C 00 00 00'))


class TestPackets(unittest.TestCase):
    def test_un_paquete(self):
        fr = lx.build_frame(0x00, 0xFE)
        (p,) = lx.encode_packets(lx.OP_SEND, fr)
        self.assertEqual(p[:4], h('40 09 15 C0'))    # 20 B de carga -> byte 2 = 21
        self.assertEqual(len(p), 4 + 20 + 1)
        self.assertTrue(lx.verify_checksum(p))

    def test_sondeo_y_resultado(self):
        self.assertEqual(lx.encode_packets(lx.OP_POLL), [h('41 09 01 C0 F4')])
        self.assertEqual(lx.encode_packets(lx.OP_GET_RESULT), [h('43 09 01 C0 F2')])

    def test_troceo_251(self):
        frame = bytes(range(256)) * 2 + bytes(88)       # 600 B
        ps = lx.encode_packets(lx.OP_SEND, frame)
        self.assertEqual([len(p) for p in ps], [256, 256, 103])
        self.assertEqual([p[2] for p in ps], [0xFC, 0xFC, 0x63])
        self.assertEqual([p[3] for p in ps], [0x80, 0x01, 0x42])
        self.assertEqual(b''.join(p[4:-1] for p in ps), frame)
        self.assertTrue(all(lx.verify_checksum(p) for p in ps))

    def test_multiplo_exacto(self):
        ps = lx.encode_packets(lx.OP_SEND, bytes(502))
        self.assertEqual([p[2] for p in ps], [0xFC, 0xFC])
        self.assertEqual([p[3] for p in ps], [0x80, 0x41])

    def test_ack_nak_del_pc(self):
        self.assertEqual(lx.encode_ack(0x44), h('06 44 09'))
        self.assertEqual(lx.encode_nak(0x44, 0x02), h('15 44 09 02'))

    def test_tipo_por_pid(self):
        self.assertEqual(lx.device_type_for_pid(0xF008), 9)
        self.assertEqual(lx.device_type_for_pid(0xF000), 5)
        with self.assertRaises(ValueError):
            lx.device_type_for_pid(0x1234)


class TestReplies(unittest.TestCase):
    def test_clasificacion(self):
        self.assertEqual(lx.classify_reply(h('06 40 09'), lx.OP_SEND).kind, 'ack')
        self.assertEqual(lx.classify_reply(h('06 40 09'), lx.OP_POLL).kind, 'unexpected')
        r = lx.classify_reply(h('15 40 09 0B'), lx.OP_SEND)
        self.assertEqual((r.kind, r.error), ('nak', 0x0B))
        self.assertEqual(lx.map_link_error(r.error), 0x9D)
        r = lx.classify_reply(h('42 41 09 00'), lx.OP_POLL)
        self.assertEqual((r.kind, r.pending), ('busy', 0))
        self.assertEqual(lx.classify_reply(h('44 09 15'), lx.OP_GET_RESULT).kind, 'data')
        self.assertEqual(lx.classify_reply(h('77'), lx.OP_SEND).kind, 'unknown')

    def test_ida_y_vuelta_respuesta(self):
        # Respuesta al voltímetro: cabecera de 20 B (estado firmware 01 en [0x0E]) + 12 V 50 cV.
        hdr = bytearray(20)
        hdr[0:5] = h('00 0B 02 00 AA')
        hdr[14] = 0x01
        resp = bytes(hdr) + h('0C 32')
        packets = lx.encode_device_data_packets(resp)
        ra = lx.Reassembler()
        out = None
        for p in packets:
            ack, out = ra.feed(p)
            self.assertEqual(ack, h('06 44 09'))
        r = lx.decode_response(out)
        self.assertEqual(r.fw_status, 1)
        self.assertEqual(r.data, h('0C 32'))
        self.assertAlmostEqual(r.data[0] + r.data[1] * 0.01, 12.5)   # _MesureTensionMVCI
        self.assertEqual(lx.ioctl_send_status(0, out), h('00 00 01 00 16 00 00 00'))

    def test_respuesta_larga_y_errores(self):
        resp = bytes(20) + bytes(range(256)) * 3                 # 788 B -> 4 paquetes
        ps = lx.encode_device_data_packets(resp)
        self.assertEqual(len(ps), 4)
        ra = lx.Reassembler()
        bad = bytearray(ps[0])
        bad[-1] ^= 0xFF
        nak, out = ra.feed(bytes(bad))
        self.assertEqual(nak, h('15 44 09 01'))                    # checksum
        self.assertIsNone(out)
        nak, out = ra.feed(ps[1])
        self.assertEqual(nak, h('15 44 09 02'))                    # secuencia
        for p in ps:
            ack, out = ra.feed(p)
        self.assertEqual(out, resp)

    def test_forma_de_la_respuesta_del_numero_de_serie(self):
        # GestComm FUN_1002e1a0 espera 26 B (20 + 6) y hace atoi en 0x14. Solo se decodifica.
        resp = bytes(20) + b'000000'
        self.assertEqual(len(lx.decode_response(resp).data), 6)

    def test_prefijo_ecu(self):
        # DbgOut 2018-03-27 L3420: GetResult = 01 08 02 00 05 57 00 (5 + 2 B de la centralita)
        p = lx.split_ecu_payload(h('01 08 02 00 05 57 00'))
        self.assertEqual(p.prefix, h('01 08 02 00 05'))
        self.assertEqual(p.ecu_len, 2)
        self.assertEqual(p.ecu, h('57 00'))
        self.assertEqual(lx.split_ecu_payload(h('57 00'), header_offset=0).ecu, h('57 00'))


class TestGestCommBlocks(unittest.TestCase):
    def test_descriptor_grande(self):
        # P_BSIGEN.68K mide 10 800 B; con MaxBlockSize=8012 GestComm manda 2 bloques
        blocks = lx.split_blocks(bytes(10800))
        self.assertEqual([(f, len(c)) for f, c in blocks], [(0x55, 8012), (0xAA, 2788)])
        self.assertEqual(lx.split_blocks(b''), [(0xAA, b'')])


if __name__ == '__main__':
    unittest.main()
