import unittest, tempfile
from unittest.mock import patch
from pathlib import Path
from threading import Event
import backend as b
class Tests(unittest.TestCase):
    def test_gateway_parse(self):
        self.assertEqual(b.hotspot_gateway(b"   route to: default\n   gateway: 192.168.43.1\n"), '192.168.43.1')
        self.assertEqual(b.hotspot_gateway(b"gateway: 172.20.10.1"), '172.20.10.1')
    def test_gateway_rejects_nonlocal(self):
        for raw in (b'gateway: 8.8.8.8',b'gateway: fe80::1',b'no route'):
            with self.assertRaises(RuntimeError): b.hotspot_gateway(raw)
    def test_detect_hotspot(self):
        with patch.object(b,'run',side_effect=[b'gateway: 192.168.43.1',b'RMX2030\n']),patch.object(b,'connect') as connect:
            self.assertEqual(b.detect_hotspot(),'192.168.43.1:5555')
            connect.assert_called_once_with('192.168.43.1:5555')
    def test_detect_wrong_phone(self):
        with patch.object(b,'run',side_effect=[b'gateway: 192.168.43.1',b'OtherPhone']),patch.object(b,'connect'):
            with self.assertRaisesRegex(RuntimeError,'did not identify'): b.detect_hotspot()
    def test_detect_unreachable(self):
        with patch.object(b,'run',return_value=b'gateway: 192.168.43.1'),patch.object(b,'connect',side_effect=RuntimeError('offline')):
            with self.assertRaisesRegex(RuntimeError,'wireless ADB could not be confirmed'): b.detect_hotspot()
    def test_listing(self):
        data=b'd\x000\x001\x00College notes\x00f\x001024\x002\x00Exam.pdf\x00'
        self.assertEqual(b.parse_listing(data),[b.Entry('College notes',True,0,1),b.Entry('Exam.pdf',False,1024,2)])
    def test_parse_empty(self):self.assertEqual(b.parse_listing(b''),[])
    def test_parse_error(self):
        with self.assertRaises(RuntimeError):b.parse_listing(b'Permission denied')
    def test_names(self):
        self.assertEqual(b.unique_name('notes.pdf',lambda x:x in ['notes.pdf','notes (2).pdf']),'notes (3).pdf')
    def test_path(self):
        self.assertEqual(b.remote_join('/sdcard/Download','a b.pdf'),'/sdcard/Download/a b.pdf')
        for bad in ('..','../x','a/b'):
            with self.assertRaises(ValueError):b.remote_join('/sdcard',bad)
        with self.assertRaises(ValueError):b.safe_remote('/sdcard2')
    def test_pull_duplicate(self):
        def fake(args,stop,progress,message):Path(args[-1]).write_bytes(b'new')
        with tempfile.TemporaryDirectory() as temp,patch.object(b,'transfer',fake):
            old=Path(temp)/'a.pdf';old.write_bytes(b'old')
            p=b.pull_file('host','/sdcard/a.pdf',temp,Event(),print,print)
            self.assertEqual(p.name,'a (2).pdf');self.assertEqual(p.read_bytes(),b'new');self.assertEqual(old.read_bytes(),b'old')
    def test_pull_failure_cleanup(self):
        def fake(args,stop,progress,message):
            Path(args[-1]).write_bytes(b'partial');raise RuntimeError('fail')
        with tempfile.TemporaryDirectory() as temp,patch.object(b,'transfer',fake):
            with self.assertRaises(RuntimeError):b.pull_file('host','/sdcard/a.pdf',temp,Event(),print,print)
            self.assertEqual(list(Path(temp).iterdir()),[])
    def test_push_duplicate(self):
        with patch.object(b,'list_dir',return_value=[b.Entry('a.pdf',False,1,1)]),patch.object(b,'transfer'),patch.object(b,'run',return_value=b'OK') as run:
            self.assertEqual(b.push_file('host','a.pdf','/sdcard/Download',Event(),print,print),'/sdcard/Download/a (2).pdf')
            self.assertIn('mv -n',run.call_args_list[0].args[0][-1])
if __name__=='__main__':unittest.main()
