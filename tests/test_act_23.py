"""ACT 2.3 estándar y variante legacy; recursos sintéticos originales."""
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from hikariro_toolkit import act_layer_geometry, parse_act, scale_act, write_spr, _to_indices
from size_scaler import measure_visible_height, scale_pair_to_real_height, load_real_size_calibration
from animation_validator import analyze_pair
from bulk_processor import _extract_act_sequences, _prepare_visual_pose
from visual_profile import analyze_visual_pair
from graphic_enhancer import compare_filters

def make_act(anchored=False,raw_type=0,rotation=90):
    # Dos direcciones; una capa por frame, escala uniforme, rotación y tipo.
    data=bytearray(b"AC"+struct.pack("<HH",0x0203,2)+bytes(10))
    for i in range(2):
        data+=struct.pack("<I",1)+bytes(32)+struct.pack("<I",1)
        data+=struct.pack("<iiiI4Bfii",3,-2,0,0,255,255,255,255,1.0,rotation,raw_type)
        data+=struct.pack("<i",0)
        if anchored:
            data+=struct.pack("<Iiiii",1,0,4,-3,9)
    data+=struct.pack("<i",1)+b"sound"+bytes(35)+struct.pack("<ff",3.25,4.5)
    return bytes(data)

def make_pair(root,anchored=False,raw_type=0,rgba=False,rotation=90):
    spr=root/"Original_023.spr";act=spr.with_suffix(".act")
    palette=bytes((0,0,0,0,10,20,30,255))+bytes(1016)
    idx=[] if rgba else [(12,6,bytes([1])*72)]
    rgb=[(12,6,bytes((10,20,30,255))*72)] if rgba else []
    write_spr(spr,0x0200,idx,rgb,palette)
    act.write_bytes(make_act(anchored,raw_type,rotation))
    return spr,act,idx,rgb

class Act23Tests(unittest.TestCase):
    def test_uniform_scale_rotation_and_anchors_preserved(self):
        for anchored,raw_type,rgba in ((False,0,False),(True,0,False),(True,1,True)):
            with self.subTest(anchored=anchored,rgba=rgba),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);spr,act,idx,rgb=make_pair(root,anchored,raw_type,rgba)
                data,info=parse_act(act)
                self.assertEqual(info["anchors_present"],anchored)
                self.assertEqual(info["layer_size"],32)
                off=info["frames"][0]["layers"][0]
                layer=act_layer_geometry(data,info,off,(len(idx),len(rgb)))
                self.assertEqual((layer["scale_x"],layer["scale_y"],layer["rotation"],layer["type"]),(1,1,90,raw_type))
                self.assertEqual(measure_visible_height(idx,rgb,data,info),12)
                scaled=scale_act(data,info,2,raster_factor=1,bank_sizes=(len(idx),len(rgb)))
                self.assertEqual(struct.unpack_from("<iiiI4Bfii",scaled,off),
                    (6,-4,0,0,255,255,255,255,2,90,raw_type))
                if anchored:
                    ao=info["frames"][0]["anchors"][0]
                    self.assertEqual(struct.unpack_from("<iiii",scaled,ao),(0,8,-6,9))
                self.assertEqual(scaled[info["intervals_off"]:],data[info["intervals_off"]:])
                self.assertEqual(len(analyze_pair(spr,act)["invalid_sprite_references"]),0)

    def test_legacy_incorrect_type_normalized_only_if_unambiguous(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);spr,act,idx,rgb=make_pair(root,raw_type=1,rotation=0)
            before=(spr.read_bytes(),act.read_bytes())
            data,info=parse_act(act)
            self.assertEqual(measure_visible_height(idx,rgb,data,info),6)
            self.assertEqual(analyze_pair(spr,act)["act_23_legacy_indexed_references"],2)
            result=scale_pair_to_real_height(spr,act,root,30,allow_raster_2x=False)
            self.assertEqual(result["scaling"]["act_23_legacy_indexed_references_normalized"],2)
            self.assertAlmostEqual(result["scaling"]["actual_visible_height_px"],22,delta=1)
            final,fi=parse_act(result["output_act"])
            for frame in fi["frames"]:
                off=frame["layers"][0]
                self.assertEqual(struct.unpack_from("<ii",final,off+24),(0,0))
            self.assertEqual((spr.read_bytes(),act.read_bytes()),before)
            self.assertTrue(compare_filters(spr,act)["graphic_preview"])
            self.assertTrue(analyze_visual_pair(spr,act)[0])
            _extract_act_sequences(spr,act,root/"extract")
            self.assertTrue(list((root/"extract").rglob("*.png")))

    def test_anchored_invalid_type_not_silently_reinterpreted(self):
        with tempfile.TemporaryDirectory() as tmp:
            spr,act,idx,rgb=make_pair(Path(tmp),anchored=True,raw_type=1)
            self.assertEqual(len(analyze_pair(spr,act)["invalid_sprite_references"]),2)
            data,info=parse_act(act)
            with self.assertRaises(ValueError):
                measure_visible_height(idx,rgb,data,info)

    def test_original_illustration_can_use_act23_template(self):
        from PIL import ImageDraw
        from bulk_processor import process_image_mob
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);spr,act,_,_=make_pair(root,anchored=True,rotation=0)
            original=(spr.read_bytes(),act.read_bytes())
            image=Image.new("RGBA",(110,105));d=ImageDraw.Draw(image)
            d.rounded_rectangle((13,12,95,96),radius=18,fill=(45,110,150,255))
            d.rectangle((35,38,72,48),fill=(240,180,60,255))
            path=root/"original.png";image.save(path)
            result=process_image_mob("Original lantern beast",root,str(path),"pc",True,
                    {"height_cm":30},load_real_size_calibration(ROOT),(spr,act),
                    classification={"archetype":"floating"})
            self.assertTrue(result["output_integrity"]["valid"])
            self.assertEqual((result["act_actions"],result["act_frames"]),(2,2))
            self.assertEqual(result["indexed_sprites"],1)
            self.assertTrue(result["template_structure"]["intervals_preserved"])
            self.assertAlmostEqual(result["scaling"]["actual_visible_height_px"],22,delta=2)
            self.assertEqual((spr.read_bytes(),act.read_bytes()),original)
            _,info=parse_act(result["output_act"])
            self.assertEqual(info["version"],0x0205)

    def test_transparent_palette_slot_never_competes_with_black(self):
        # El primer color opaco es brillante; negro está en la segunda entrada.
        palette=bytes((0,0,0,0,255,255,0,255,0,0,0,255))+bytes((255,0,0,255))*253
        im=Image.new("RGBA",(3,1));im.putdata([(0,0,0,255),(255,255,0,255),(0,0,0,0)])
        self.assertEqual(_to_indices(im,palette),bytes([2,1,0]))

    def test_preparation_selects_complete_original_pose_not_first_frame(self):
        from PIL import ImageDraw
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            frames=[]
            for bbox in ((21,21,30,30),(10,10,44,44),(15,15,37,37)):
                im=Image.new("RGBA",(56,56));d=ImageDraw.Draw(im)
                d.ellipse(bbox,fill=(60,130,200,255));frames.append(im)
            path=root/"original.gif"
            frames[0].save(path,save_all=True,append_images=frames[1:],duration=100,loop=0,disposal=2)
            result=_prepare_visual_pose({"reference_folder":str(root),"references":[{"file":path.name,"title":"Original"}]},root/"poses")
            self.assertEqual(result["graphic_preparation"]["selected_source_frame"],1)
            self.assertEqual(result["graphic_preparation"]["sampled_source_frames"],3)
            self.assertEqual(result["source_image_dimensions"],[35,35])

if __name__=="__main__":unittest.main()
