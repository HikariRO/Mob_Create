"""Referencias locales HD: arte sintético original, ACT 2.3 y 2.5."""
import sys,struct,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
from PIL import Image,ImageDraw
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from hikariro_toolkit import write_spr,read_spr,parse_act,scale_act
from graphic_enhancer import enhance_input_pair,enhance_input_batch
from hd_references import HD_DIRECTORY,_image
from size_scaler import load_real_size_calibration
from processing_report import format_batch_summary,item_report
from test_graphic_enhancer import pair


def make_act(version=0x203,typ=0):
    n=40;out=bytearray(b'AC'+struct.pack('<HH',version,n)+bytes(10))
    for i in range(n):
        seq=[0,1] if i%2==0 else [1,0,1]
        out+=struct.pack('<I',len(seq))
        for j,index in enumerate(seq):
            out+=bytes(32)+struct.pack('<I',1)
            if version==0x203:
                out+=struct.pack('<iiiI4Bfii',0,j%2,index,0,255,255,255,255,1.0,0,typ)
            else:
                out+=struct.pack('<iiiI4Bffiiii',0,j%2,index,0,255,255,255,255,1.0,1.0,0,typ,12,12)
            out+=struct.pack('<i',-1)+struct.pack('<Iiiii',1,0,2,-3,9)
    out+=struct.pack('<i',0)+struct.pack('<'+'f'*n,*[2.5+i/16 for i in range(n)])
    return bytes(out)


def original_pair(root,version=0x203,kind="indexed",factor=4):
    # Geometría de un pequeño farol mineral original; dos poses asimétricas.
    palette=bytes((0,0,0,0,28,40,52,255,80,150,155,255,160,205,202,255))+bytes(1008)
    p=Image.new("L",(12,12));d=ImageDraw.Draw(p)
    d.polygon([(2,3),(5,1),(8,2),(10,7),(7,10),(2,9)],fill=1)
    d.polygon([(3,4),(5,2),(7,3),(9,7),(6,9),(3,8)],fill=2)
    d.rectangle((4,4,5,5),fill=3)
    low=[p,p.transpose(Image.Transpose.FLIP_LEFT_RIGHT)]
    raw=[(12,12,im.tobytes()) for im in low]
    if kind=="rgba":raw=[(w,h,_image("indexed",w,h,b,palette).tobytes()) for w,h,b in raw]
    spr=root/'Original_Farol.spr';act=spr.with_suffix('.act')
    write_spr(spr,0x201,raw if kind=="indexed" else [],raw if kind=="rgba" else [],palette)
    act.write_bytes(make_act(version,int(kind=="rgba")))
    images=[]
    for w,h,b in raw:
        image=_image(kind,w,h,b,palette).resize((w*factor,h*factor),Image.Resampling.NEAREST)
        # Añadir vetas y reflejos en el dibujo de mayor resolución (no inferidos del archivo bajo).
        a=np.asarray(image).copy(); yy,xx=np.mgrid[:h*factor,:w*factor]
        visible=(a[:,:,3]>0)&(a[:,:,0]==80)
        a[visible&((xx+yy)%5==0),:3]=(108,178,180)
        a[visible&((xx+yy)%5==1),:3]=(58,118,123)
        images.append(Image.fromarray(a,'RGBA'))
    return spr,act,images


def register(root,spr,images,kind="indexed"):
    folder=root/HD_DIRECTORY/spr.stem;folder.mkdir(parents=True)
    for i,image in enumerate(images):image.save(folder/f"{'frame' if kind=='indexed' else 'rgba'}_{i:03d}.png")
    return folder


class HDReferenceTests(unittest.TestCase):
    def run_pair(self,spr,act,root,**kw):
        return enhance_input_pair(spr,act,root,{"height_cm":30},load_real_size_calibration(root),processing_confirmed=True,**kw)

    def test_native_hd_colors_and_exact_act_counts_both_versions(self):
        for version in (0x203,0x205):
            for kind in ("indexed","rgba"):
                with self.subTest(version=version,kind=kind),tempfile.TemporaryDirectory() as tmp:
                    root=Path(tmp);spr,act,images=original_pair(root,version,kind)
                    initial=(spr.read_bytes(),act.read_bytes());register(root,spr,images,kind)
                    result=self.run_pair(spr,act,root)
                    gfx=result["graphics"];info=result["scaling"]
                    self.assertEqual(gfx["reference_status"],"used")
                    self.assertEqual(info["spr_raster_factor"],4)
                    self.assertEqual((gfx['cells'],gfx['new_cells_created'],gfx['new_poses_created']),(2,0,0))
                    self.assertEqual((result['act_actions'],result['act_frames']),(40,100))
                    self.assertEqual(initial,(spr.read_bytes(),act.read_bytes()))
                    data,original=parse_act(act);final,out=parse_act(result['output_act'])
                    self.assertEqual(out['version'],version)
                    self.assertEqual(final,scale_act(data,original,info['target_visible_height_px']/info['source_visible_height_px'],raster_factor=4,bank_sizes=(2,0) if kind=="indexed" else (0,2)))
                    self.assertAlmostEqual(info['actual_visible_height_px'],22,delta=2)
                    _,idx,rgba,pal=read_spr(result['output_spr']);bank=idx if kind=="indexed" else rgba
                    self.assertEqual(len(bank),2)
                    for (w,h,raw),image in zip(bank,images):
                        self.assertEqual((w,h),(48,48));np.testing.assert_array_equal(np.asarray(_image(kind,w,h,raw,pal)),np.asarray(image))
                    self.assertTrue(any('Referencia HD local' in line for line in item_report(result)))
                    self.assertEqual(gfx['palette_preserved'],kind=="rgba")

    def test_reference_spr_and_mixed_png_bank_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);spr,act=pair(root)
            _,idx,rgba,pal=read_spr(spr);folder=root/HD_DIRECTORY/spr.stem;folder.mkdir(parents=True)
            for kind,bank in (("indexed",idx),("rgba",rgba)):
                for i,(w,h,b) in enumerate(bank):
                    _image(kind,w,h,b,pal).resize((w*2,h*2),Image.Resampling.NEAREST).save(folder/f"{'frame' if kind=='indexed' else kind}_{i:03d}.png")
            result=self.run_pair(spr,act,root);self.assertEqual(result['graphics']['method_counts'],{'hd_reference':2})
            self.assertEqual(result['scaling']['spr_raster_factor'],2)
            # Registrar un SPR HD suministrado en lugar de la carpeta.
            for f in folder.iterdir():f.unlink()
            folder.rmdir();(root/HD_DIRECTORY/spr.name).write_bytes(Path(result['output_spr']).read_bytes())
            out=self.run_pair(spr,act,root,overwrite=True)
            self.assertEqual(out['graphics']['reference_status'],'used')

    def test_gif_exact_cells_only_and_no_new_animation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);spr,act,images=original_pair(root,factor=2)
            folder=root/HD_DIRECTORY;folder.mkdir();gif=folder/(spr.stem+'.gif')
            images[0].save(gif,save_all=True,append_images=images[1:],duration=[50,150],loop=0,disposal=2,transparency=0)
            result=self.run_pair(spr,act,root)
            self.assertEqual(result['graphics']['reference_status'],'used')
            self.assertEqual(result['act_frames'],100)
            # No repetir un solo frame ni copiar el tiempo del GIF al ACT.
            original_output=(Path(result['output_spr']).read_bytes(),Path(result['output_act']).read_bytes())
            images[0].save(gif)
            with self.assertRaisesRegex(ValueError,'imágenes para 2 celdas'):
                self.run_pair(spr,act,root,overwrite=True)
            self.assertEqual(original_output,(Path(result['output_spr']).read_bytes(),Path(result['output_act']).read_bytes()))

    def test_cropped_reference_alignment_and_uniform_factor_three(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);spr,act,images=original_pair(root,factor=3)
            cropped=[im.crop(im.getbbox()) for im in images]
            register(root,spr,cropped)
            result=self.run_pair(spr,act,root)
            self.assertEqual(result['scaling']['spr_raster_factor'],3)
            self.assertAlmostEqual(result['scaling']['actual_visible_height_px'],22,delta=2)
            self.assertTrue(all(x['silhouette_iou']>=0.95 for x in result['graphics']['reference_alignment']))

    def test_explicit_filter_can_bypass_invalid_hd_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);spr,act,images=original_pair(root)
            folder=register(root,spr,images);(folder/'frame_001.png').unlink()
            result=self.run_pair(spr,act,root,method='nearest')
            self.assertEqual(result['graphics']['reference_status'],'not_requested')
            self.assertEqual(result['scaling']['spr_raster_factor'],2)

    def test_bad_reference_preserves_previous_result(self):
        for damage in ('missing','unrelated','ambiguous','low_resolution'):
            with self.subTest(damage=damage),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);spr,act,images=original_pair(root);prev=self.run_pair(spr,act,root)
                output=[Path(prev[f'output_{e}']) for e in ('spr','act')]; before=[p.read_bytes() for p in output]
                folder=register(root,spr,images)
                if damage=='missing':(folder/'frame_001.png').unlink()
                if damage=='unrelated':Image.new('RGBA',(48,48),(250,30,30,255)).save(folder/'frame_001.png')
                if damage=='ambiguous':images[0].save(root/HD_DIRECTORY/(spr.stem+'.png'))
                if damage=='low_resolution':images[0].resize((12,12)).save(folder/'frame_000.png')
                with self.assertRaises(ValueError):self.run_pair(spr,act,root,overwrite=True)
                self.assertEqual(before,[p.read_bytes() for p in output])

    def test_local_fallback_and_batch_counts_no_network(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);spr,act,images=original_pair(root);s2,a2=pair(root)
            register(root,spr,images)
            settings={'sizes':{spr.stem:{'height_cm':30},s2.stem:{'height_cm':30}},'calibration':load_real_size_calibration(root)}
            with patch('urllib.request.urlopen',side_effect=AssertionError('no network')),patch('socket.create_connection',side_effect=AssertionError('no network')):
                result=enhance_input_batch([(spr,act),(s2,a2)],root,settings,processing_confirmed=True)
            self.assertEqual(result['errors'],[]);self.assertEqual((result['hd_reference_used'],result['hd_reference_missing']),(1,1))
            self.assertIn('1 con referencia HD; 1 sin referencia HD',format_batch_summary(result))
            self.assertEqual(result['results'][1]['graphics']['reference_status'],'not_found')
            with self.assertRaisesRegex(ValueError,'permiso'):
                enhance_input_pair(spr,act,root,{'height_cm':30},settings['calibration'])

if __name__=='__main__':unittest.main()
