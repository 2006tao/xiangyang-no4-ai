import contextlib
import io
import json
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'src'))
import production as prod


class ProductionTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.hw = dict(available_mib=16000, disk_free_mib=40000, vram_mib=16384, vram_used_mib=400)

    def test_reserves(self):
        need = prod.budget('film', {}, 3780)
        prod.preflight(self.hw, need)
        for key,value in [('available_mib',8000), ('vram_used_mib',11900), ('disk_free_mib',12000)]:
            with self.assertRaises(RuntimeError):
                prod.preflight(dict(self.hw, **{key:value}),need)
        self.assertGreater(prod.budget('audit',{'peak_ram_mib':7200})['available_mib'],7200)

    def test_lock_and_last_good(self):
        with patch.object(prod,'REPORTS',self.root), patch.object(prod,'hardware',return_value=self.hw), \
                contextlib.redirect_stdout(io.StringIO()):
            with prod.job('audit') as r:
                r['objects']=100
                with self.assertRaisesRegex(RuntimeError,'active'), prod.job('sample'):
                    self.fail('concurrent job started')
            with prod.job('audit') as r:
                r['objects']=160
            with self.assertRaises(RuntimeError), prod.job('audit') as r:
                r['errors'].append('missing test file')
            self.assertEqual(json.loads((self.root/'audit.json').read_text())['growth_over_20pct']['objects'],[100,160])
            self.assertEqual(json.loads((self.root/'audit-previous.json').read_text())['objects'],100)
            self.assertTrue((self.root/'audit-failed.json').exists())

    def test_revision(self):
        src=self.root/'scene.blend'
        src.write_bytes(b'one')
        key=prod.fingerprint([src],('sun',1))
        self.assertNotEqual(key,prod.fingerprint([src],('sun',2)))
        src.write_bytes(b'two')
        self.assertNotEqual(key,prod.fingerprint([src],('sun',1)))

    def test_resume(self):
        def chunk(tag,data):
            return struct.pack('>I',len(data))+tag+data+struct.pack('>I',zlib.crc32(tag+data))
        header=struct.pack('>IIBBBBB',1,1,8,2,0,0,0)
        img=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',header)+chunk(b'IDAT',zlib.compress(bytes(4)))+chunk(b'IEND',b'')
        p=self.root/'frame.png'
        self.assertFalse(prod.valid_png(p,1,1))
        p.write_bytes(img)
        self.assertTrue(prod.valid_png(p,1,1))
        self.assertFalse(prod.valid_png(p,2,1))
        for bad in [img[:-3], img[:43]+b'bad'+img[46:],b'']:
            p.write_bytes(bad)
            self.assertFalse(prod.valid_png(p,1,1))

    def test_missing_texture_and_bad_glb(self):
        with self.assertRaisesRegex(RuntimeError,'Missing'):
            prod.check_textures(self.root)
        p=self.root/'bad.glb'
        p.write_bytes(bytes(24))
        with self.assertRaises(ValueError):
            prod.check_glb(p)


if __name__=='__main__':
    unittest.main()
