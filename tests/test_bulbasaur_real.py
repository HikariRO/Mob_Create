import sys, unittest, tempfile, json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from hikariro_toolkit import read_spr, parse_act, scale_act, process_pair

class RealBulbasaurTest(unittest.TestCase):
    def setUp(self):
        d=ROOT/'tests'/'fixtures'
        self.spr=d/'Poke_001_Bulbizarre.spr'
        self.act=d/'Poke_001_Bulbizarre.act'

    def test_real_spr_frames(self):
        v,idx,rgba,pal=read_spr(self.spr)
        self.assertEqual(v,0x0200)
        self.assertEqual(len(idx),8)
        self.assertEqual(len(rgba),0)
        self.assertTrue(all((w,h)==(50,50) for w,h,_ in idx))

    def test_real_act_geometry_and_scale(self):
        data,info=parse_act(self.act)
        self.assertEqual(info['version'],0x0204)
        self.assertEqual(info['actions'],40)
        self.assertEqual(len(info['frames']),560)
        self.assertFalse(info['anchors_present'])
        scaled=scale_act(data,info,2)
        import struct
        first=info['frames'][0]; off=first['layers'][0]
        self.assertEqual(struct.unpack_from('<ii',data,off),(0,-9))
        self.assertEqual(struct.unpack_from('<ii',scaled,off),(0,-18))
        self.assertEqual(data[first['range_off']:first['range_off']+32],
                         scaled[first['range_off']:first['range_off']+32])

    def test_direct_output_and_overwrite(self):
        with tempfile.TemporaryDirectory() as td:
            base=Path(td)
            result=process_pair(self.spr,self.act,base)
            out=base/'RESULTADOS'
            self.assertTrue((out/'Poke_001_Bulbizarre.spr').exists())
            self.assertTrue((out/'Poke_001_Bulbizarre.act').exists())
            self.assertTrue((out/'VALIDACION.json').exists())
            self.assertFalse((out/'Poke_001_Bulbizarre_2X').exists())
            v,idx,rgba,pal=read_spr(out/'Poke_001_Bulbizarre.spr')
            self.assertTrue(all((w,h)==(100,100) for w,h,_ in idx))
            process_pair(self.spr,self.act,base)
            manifest=json.loads((out/'VALIDACION.json').read_text(encoding='utf-8'))
            self.assertIn('Poke_001_Bulbizarre',manifest['mobs'])

if __name__=='__main__': unittest.main()
