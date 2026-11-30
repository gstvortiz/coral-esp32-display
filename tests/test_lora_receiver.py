import csv
import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from lora_e32 import receiver


class ReceiverTests(unittest.TestCase):
    def test_capture_recovers_fragmented_lines_and_logs_sequence_gaps(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(receiver, 'open_port') as port:
            path = Path(directory) / 'captura.csv'
            port.return_value.read.side_effect = [
                b'#57 azul: Bem-', b'te-vi 92%\r\nnota #42\n#59 amarelo: Norte\n',
                b'LABSIS #1 t=2s\nLABSIS #2 t=4s\n', KeyboardInterrupt(),
            ]
            with redirect_stdout(io.StringIO()):
                self.assertEqual(receiver.receive('simulada', 9600, path), 0)
            with path.open(newline='', encoding='utf-8') as log:
                rows = list(csv.DictReader(log))
            self.assertEqual([r['pacote'] for r in rows], [
                '#57 azul: Bem-te-vi 92%', 'nota #42', '#59 amarelo: Norte',
                'LABSIS #1 t=2s', 'LABSIS #2 t=4s',
            ])
            self.assertEqual([r['perdidos_antes'] for r in rows], ['0', '0', '1', '0', '0'])

    def test_factory_reset_needs_both_echo_and_persistent_readback(self):
        factory = receiver.FACTORY
        other_channel = bytes.fromhex('C000001A1844')
        for echo, readback, result in [(factory, factory, 0), (b'', factory, 1),
                                       (factory, other_channel, 1), (factory, b'', 1)]:
            with self.subTest(echo=echo, readback=readback), patch.object(receiver, 'open_port') as port:
                serial = port.return_value.__enter__.return_value
                serial.read.side_effect = [echo, bytes.fromhex('C3320001'), readback]
                with patch.object(receiver.time, 'sleep'), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                    self.assertEqual(receiver.read_module('simulada', True), result)
                self.assertEqual([args[0] for args, _ in serial.write.call_args_list],
                                 [factory, b'\xc3' * 3, b'\xc1' * 3])
