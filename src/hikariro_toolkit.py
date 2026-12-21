# -*- coding: utf-8 -*-
"""HikariRO Automatic Mob Creator 6.2 - escalado SPR/ACT automatico.

Crea proyectos de sprites a 2x/3x, permite redibujar manualmente los PNG ampliados
con cualquier editor pixel-art y reconstruye SPR + ACT escalando coordenadas ACT.
No genera anatomia nueva automaticamente: la mejora artistica requiere redibujo.
"""
from __future__ import annotations
import argparse, json, os, struct, shutil, hashlib, sys, urllib.request
from pathlib import Path
from PIL import Image, ImageDraw

VERSION='6.2.0'

# ---------- SPR ----------
def decode_rle(raw, expected):
    out=bytearray(); i=0
    while i<len(raw):
        v=raw[i]
        if v==0:
            if i+1>=len(raw) or raw[i+1]==0: raise ValueError('RLE SPR invalido')
            out.extend(b'\0'*raw[i+1]); i+=2
        else: out.append(v); i+=1
        if len(out)>expected: raise ValueError('RLE excede el tamano declarado')
    if len(out)!=expected: raise ValueError(f'RLE incompleto: {len(out)}/{expected}')
    return bytes(out)

def encode_rle(pix):
    out=bytearray(); i=0
    while i<len(pix):
        v=pix[i]
        if v==0:
            n=1
            while i+n<len(pix) and pix[i+n]==0 and n<255: n+=1
            out.extend((0,n)); i+=n
        else: out.append(v); i+=1
    return bytes(out)

def read_spr(path):
    b=Path(path).read_bytes()
    if len(b)<1028 or b[:2]!=b'SP': raise ValueError('SPR invalido o sin paleta')
    ver,ni=struct.unpack_from('<HH',b,2); p=6
    if ver not in (0x0100,0x0200,0x0201): raise ValueError(f'SPR 0x{ver:04X} no soportado')
    nr=struct.unpack_from('<H',b,p)[0] if ver>=0x0200 else 0
    if ver>=0x0200:p+=2
    indexed=[]; rgba=[]
    for _ in range(ni):
        w,h=struct.unpack_from('<HH',b,p);p+=4
        if not w or not h or w*h>20_000_000: raise ValueError('Frame SPR indexado invalido')
        if ver==0x0201:
            n=struct.unpack_from('<H',b,p)[0];p+=2; pix=decode_rle(b[p:p+n],w*h);p+=n
        else: pix=b[p:p+w*h];p+=w*h
        if len(pix)!=w*h: raise ValueError('SPR truncado')
        indexed.append((w,h,pix))
    for _ in range(nr):
        w,h=struct.unpack_from('<HH',b,p);p+=4
        raw=b[p:p+w*h*4];p+=w*h*4
        if not w or not h or len(raw)!=w*h*4: raise ValueError('Frame RGBA SPR invalido')
        rgba.append((w,h,raw))
    if len(b)-p!=1024: raise ValueError('No se pudo localizar la paleta SPR')
    return ver,indexed,rgba,b[p:p+1024]

def write_spr(path,ver,indexed,rgba,palette):
    with open(path,'wb') as f:
        f.write(b'SP'+struct.pack('<HH',ver,len(indexed)))
        if ver>=0x0200:f.write(struct.pack('<H',len(rgba)))
        for w,h,pix in indexed:
            f.write(struct.pack('<HH',w,h))
            if ver==0x0201:
                enc=encode_rle(pix)
                if len(enc)>65535: raise ValueError('Frame RLE demasiado grande para SPR 0x0201')
                f.write(struct.pack('<H',len(enc))+enc)
            else:f.write(pix)
        for w,h,raw in rgba:f.write(struct.pack('<HH',w,h)+raw)
        f.write(palette)

def palette_rgba(palette): return [tuple(palette[i:i+4]) for i in range(0,1024,4)]

def indexed_image(w,h,pix,palette):
    colors=palette_rgba(palette); out=[]
    for n in pix:
        r,g,b,a=colors[n]; out.append((r,g,b,0 if n==0 else (a or 255)))
    im=Image.new('RGBA',(w,h)); im.putdata(out); return im

# ---------- ACT parser: detecta ACT 2.3-2.5 con/sin tabla de anclajes por frame ----------
def parse_act_candidate(data, layer_size, has_anchors):
    if len(data)<16 or data[:2]!=b'AC': raise ValueError('Firma ACT AC ausente')
    ver=struct.unpack_from('<H',data,2)[0]; actions=struct.unpack_from('<H',data,4)[0]
    if ver not in (0x0203,0x0204,0x0205): raise ValueError(f'ACT 0x{ver:04X}: esta version admite 2.3, 2.4 y 2.5')
    p=16; frames=[]
    for ai in range(actions):
        if p+4>len(data): raise ValueError('ACT truncado leyendo acciones')
        nf=struct.unpack_from('<I',data,p)[0]; p+=4
        if nf>10000: raise ValueError('Numero de frames ACT fuera de rango')
        for fi in range(nf):
            if p+36>len(data): raise ValueError('ACT truncado en cabecera de frame')
            range_off=p; p+=32
            nl=struct.unpack_from('<I',data,p)[0]; p+=4
            if nl>10000 or p+nl*layer_size+4>len(data): raise ValueError('Numero de capas ACT fuera de rango')
            layer_offsets=[]
            for _ in range(nl):
                layer_offsets.append(p); p+=layer_size
            event_off=p; p+=4
            anchor_offsets=[]
            if has_anchors:
                if p+4>len(data): raise ValueError('ACT truncado leyendo anclajes')
                na=struct.unpack_from('<I',data,p)[0]; p+=4
                if na>10000 or p+na*16>len(data): raise ValueError('Numero de anclajes ACT fuera de rango')
                anchor_offsets=[p+i*16 for i in range(na)]; p+=na*16
            frames.append({'action':ai,'frame':fi,'range_off':range_off,'layers':layer_offsets,'event_off':event_off,'anchors':anchor_offsets})
    if p+4>len(data): raise ValueError('ACT sin contador de eventos')
    ne=struct.unpack_from('<i',data,p)[0]; p+=4
    if ne<0 or ne>100000 or p+ne*40>len(data): raise ValueError('Tabla de eventos ACT invalida')
    p+=ne*40
    # Version 2.3+ almacena un float de intervalo por accion.
    if p+actions*4!=len(data): raise ValueError(f'Longitud ACT no coincide ({len(data)-p} bytes restantes)')
    return {'version':ver,'actions':actions,'frames':frames,'events':ne,'layer_size':layer_size,'anchors_present':has_anchors,'intervals_off':p}

def parse_act(path):
    data=Path(path).read_bytes(); ver=struct.unpack_from('<H',data,2)[0]
    # ACT 2.4 aparece en dos variantes reales en las referencias oficiales:
    # registros de capa de 40 bytes sin tabla de anclajes y registros de 36
    # bytes con tabla. Se intenta primero la variante legacy sin anclajes.
    layouts={
        0x0203: [(32,True),(32,False)],
        0x0204: [(40,False),(36,True)],
        0x0205: [(44,True)],
    }
    if ver not in layouts: raise ValueError(f'ACT 0x{ver:04X} no soportado en modo geometria segura')
    successes=[]; errors=[]
    for layer_size,anchors in layouts[ver]:
        try:
            parsed=parse_act_candidate(data,layer_size,anchors)
            parsed['layer_size']=layer_size
            parsed['layout_variant']='anchors' if anchors else 'legacy_no_anchors'
            successes.append(parsed)
        except Exception as e: errors.append(str(e))
    if not successes: raise ValueError('No se pudo interpretar ACT con seguridad: '+' | '.join(errors))
    # Si ambas interpretaciones de ACT 2.4 son estructuralmente posibles,
    # se conserva la variante legacy de 40 bytes (coincide con el fixture
    # histórico). La referencia Raydric se resuelve como 36 bytes + anclajes.
    result=successes[0]
    result['sha256']=hashlib.sha256(data).hexdigest(); result['bytes']=len(data)
    return data,result


def act_layer_geometry(data, info, offset, bank_sizes=None):
    """Geometría por versión, con escala uniforme en ACT 2.3.

    Algunos ACT 2.3 sin anclajes creados por herramientas antiguas marcan
    celdas indexadas como tipo 1. Solo se puede resolver cuando NO existe
    banco RGBA y el índice corresponde a una celda indexada real.
    """
    x,y,index,flags=struct.unpack_from("<iiiI",data,offset)
    legacy_23=info["layer_size"]==32
    sx=struct.unpack_from("<f",data,offset+20)[0]
    sy=sx if legacy_23 else struct.unpack_from("<f",data,offset+24)[0]
    rotation,raw_type=struct.unpack_from("<ii",data,offset+(24 if legacy_23 else 28))
    typ=raw_type
    corrected=(legacy_23 and not info.get("anchors_present",False) and
               bank_sizes is not None and bank_sizes[1]==0 and
               raw_type==1 and 0<=index<bank_sizes[0])
    if corrected:typ=0
    return {"x":x,"y":y,"index":index,"flags":flags,
            "scale_x":sx,"scale_y":sy,"rotation":rotation,
            "type":typ,"raw_type":raw_type,"legacy_indexed_type":corrected}

def scale_act(data,info,factor,raster_factor=None,bank_sizes=None):
    """Escala la geometría ACT; permite separar ampliación SPR de escala visual.

    Si raster_factor no se indica, conserva el comportamiento histórico:
    todo el factor se aplica al SPR, sin alterar los multiplicadores de capa.
    """
    if raster_factor is None:
        raster_factor = factor
    layer_factor = factor / raster_factor
    out=bytearray(data); ver=info['version']; ls=info['layer_size']
    for fr in info['frames']:
        # Los dos rectangulos de rango se conservan: son campos legacy/unused
        # en las especificaciones publicas y algunas muestras los usan como packed data.
        for lo in fr['layers']:
            # X/Y del layer siguen el factor visual total.
            for off in (0,4):
                v=struct.unpack_from('<i',out,lo+off)[0]
                struct.pack_into('<i',out,lo+off,int(round(v*factor)))
            # Solo el factor restante se aplica a la escala de cada capa.
            # Se mantienen signos, proporción X/Y, espejo, giro y demás datos.
            if layer_factor != 1.0:
                for off in ((20,) if ls==32 else (20,24)):
                    v=struct.unpack_from('<f',out,lo+off)[0]
                    struct.pack_into('<f',out,lo+off,v*layer_factor)
            if ls==32 and act_layer_geometry(data,info,lo,bank_sizes)["legacy_indexed_type"]:
                struct.pack_into("<i",out,lo+28,0)
            if ver==0x0205:
                for off in (36,40):
                    v=struct.unpack_from('<i',out,lo+off)[0]
                    if v>0: struct.pack_into('<i',out,lo+off,int(round(v*raster_factor)))
        for ao in fr['anchors']:
            for off in (4,8):
                v=struct.unpack_from('<i',out,ao+off)[0]
                struct.pack_into('<i',out,ao+off,int(round(v*factor)))
    return bytes(out)

# ---------- Project workflow ----------
def save_pngs(spr_path,act_path,project,factor):
    project=Path(project); project.mkdir(parents=True,exist_ok=True)
    ver,idx,rgba,pal=read_spr(spr_path); act,ainfo=parse_act(act_path)
    src=project/'ORIGINAL'; native=project/'ORIGINAL_PNG'; edit=project/f'EDITAR_{factor}X'; refs=project/'REFERENCIAS'
    for d in (src,native,edit,refs):d.mkdir(exist_ok=True)
    shutil.copy2(spr_path,src/Path(spr_path).name); shutil.copy2(act_path,src/Path(act_path).name)
    frames=[]
    for i,(w,h,pix) in enumerate(idx):
        im=indexed_image(w,h,pix,pal); frames.append(im)
        im.save(native/f'frame_{i:03d}.png')
        big=im.resize((w*factor,h*factor),Image.Resampling.NEAREST)
        big.save(edit/f'frame_{i:03d}.png')
    for i,(w,h,raw) in enumerate(rgba):
        im=Image.frombytes('RGBA',(w,h),raw); im.save(native/f'rgba_{i:03d}.png')
        im.resize((w*factor,h*factor),Image.Resampling.NEAREST).save(edit/f'rgba_{i:03d}.png')
    meta={'toolkit':VERSION,'factor':factor,'spr_version':f'0x{ver:04X}','indexed_frames':len(idx),'rgba_frames':len(rgba),
          'original_dimensions':[[w,h] for w,h,_ in idx], 'target_dimensions':[[w*factor,h*factor] for w,h,_ in idx],
          'act_version':f"0x{ainfo['version']:04X}",'actions':ainfo['actions'],'total_act_frames':len(ainfo['frames']),
          'act_anchor_table_present':ainfo['anchors_present'],'note':'EDITAR_NX contiene una base nearest-neighbor. Para mejorar el dibujo, redibujar manualmente los PNG manteniendo sus dimensiones.'}
    (project/'PROYECTO.json').write_text(json.dumps(meta,indent=2,ensure_ascii=False),encoding='utf-8')
    return meta

def _build_palette(images):
    # Paleta global comun a todos los frames. Solo muestrea pixeles opacos;
    # indice 0 queda reservado para transparencia.
    opaque=[]
    for im in images:
        rgba=im.convert('RGBA')
        opaque.extend([rgb for rgb,a in zip(rgba.convert('RGB').getdata(),rgba.getchannel('A').getdata()) if a>=128])
    if not opaque:
        opaque=[(0,0,0)]
    sample=Image.new('RGB',(len(opaque),1)); sample.putdata(opaque)
    q=sample.quantize(colors=255,method=Image.Quantize.MEDIANCUT,dither=Image.Dither.NONE)
    pal=q.getpalette()[:765]
    pal += [0]*(765-len(pal))
    entries=[(0,0,0,0)]
    for i in range(255): entries.append((pal[i*3],pal[i*3+1],pal[i*3+2],255))
    return bytes(c for rgba in entries for c in rgba)

def _to_indices(im,palette):
    # La entrada 0 es transparencia, nunca un candidato RGB opaco. Si
    # participa en la cuantización, un negro opaco puede terminar convertido
    # al primer color de la paleta aun cuando exista negro en otra entrada.
    rgb=im.convert('RGB')
    pimg=Image.new('P',(1,1))
    flat=[c for i in range(1,256) for c in palette[i*4:i*4+3]]
    flat+=list(palette[255*4:255*4+3])
    pimg.putpalette(flat)
    q=rgb.quantize(palette=pimg,dither=Image.Dither.NONE)
    indices=bytearray(q.tobytes()); alpha=im.getchannel('A').tobytes()
    for i,a in enumerate(alpha):
        indices[i]=0 if a<128 else min(255,indices[i]+1)
    return bytes(indices)

def rebuild(project,output,factor):
    project=Path(project); output=Path(output)
    meta=json.loads((project/'PROYECTO.json').read_text(encoding='utf-8'))
    if meta['factor']!=factor: raise ValueError(f'El proyecto fue preparado a {meta["factor"]}x, no {factor}x')
    orig=project/'ORIGINAL'; spr=next(orig.glob('*.spr')); actp=next(orig.glob('*.act'))
    ver,idx,rgba,pal0=read_spr(spr); act,ainfo=parse_act(actp)
    edited=project/f'EDITAR_{factor}X'; newims=[]
    for i,(w,h,pix) in enumerate(idx):
        p=edited/f'frame_{i:03d}.png'
        if not p.exists(): raise FileNotFoundError(f'Falta {p.name}')
        im=Image.open(p).convert('RGBA')
        if im.size!=(w*factor,h*factor): raise ValueError(f'{p.name}: mide {im.size}, esperado {(w*factor,h*factor)}')
        newims.append(im)
    newrgba=[]
    for i,(w,h,raw) in enumerate(rgba):
        p=edited/f'rgba_{i:03d}.png'
        if not p.exists(): raise FileNotFoundError(f'Falta {p.name}')
        im=Image.open(p).convert('RGBA')
        if im.size!=(w*factor,h*factor): raise ValueError(f'{p.name}: dimensiones RGBA incorrectas')
        newrgba.append((im.width,im.height,im.tobytes()))
    palette=_build_palette(newims) if newims else pal0
    newidx=[]
    for im in newims: newidx.append((im.width,im.height,_to_indices(im,palette)))
    outspr=output/spr.name; outact=output/actp.name
    output.mkdir(parents=True,exist_ok=True)
    write_spr(outspr,ver,newidx,newrgba,palette)
    scaled=scale_act(act,ainfo,factor,bank_sizes=(len(idx),len(rgba))); outact.write_bytes(scaled)
    # Re-open both outputs and verify counts/dimensions/ACT structural validity.
    v2,idx2,rgba2,p2=read_spr(outspr); _,a2=parse_act(outact)
    if v2!=ver or len(idx2)!=len(idx) or len(rgba2)!=len(rgba): raise RuntimeError('Validacion SPR fallida')
    if [(w,h) for w,h,_ in idx2]!=[(w*factor,h*factor) for w,h,_ in idx]: raise RuntimeError('Dimensiones SPR no ampliadas')
    if len(a2['frames'])!=len(ainfo['frames']) or a2['actions']!=ainfo['actions']: raise RuntimeError('La estructura ACT cambio')
    report={'factor':factor,'spr_dimensions_before':[[w,h] for w,h,_ in idx], 'spr_dimensions_after':[[w,h] for w,h,_ in idx2],
            'act_actions':a2['actions'],'act_frames':len(a2['frames']),'act_anchor_table_present':a2['anchors_present'],
            'act_coordinates_scaled':True,'spr_version':f'0x{v2:04X}','act_version':f"0x{a2['version']:04X}",
            'note':'Validacion estructural; probar visualmente en cliente RO antes de distribuir.'}
    (output/'VALIDACION.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
    return report

AUTO_SCALE_FACTOR = 2  # Escalado automático predeterminado: conserva la calidad 2x validada.

def process_pair(spr_path, act_path, base, factor=None, progress=None):
    """Procesa un par SPR/ACT y deja los archivos directamente en RESULTADOS."""
    base=Path(base); stem=Path(spr_path).stem
    factor=AUTO_SCALE_FACTOR if factor is None else int(factor)
    if factor not in (2,3):
        raise ValueError('El escalado automático admite actualmente 2x o 3x.')
    project=base/'PROYECTOS'/stem
    output=base/'RESULTADOS'
    if progress: progress(f'{stem}: preparando frames a {factor}x...')
    # Preservar el historial de validaciones de los demás mobs.
    validation_file=output/'VALIDACION.json'
    previous={}
    if validation_file.exists():
        try:
            old=json.loads(validation_file.read_text(encoding='utf-8'))
            previous=old.get('mobs',{}) if isinstance(old,dict) else {}
        except Exception:
            previous={}
    meta=save_pngs(spr_path,act_path,project,factor)
    if progress: progress(f'{stem}: reconstruyendo SPR y ACT...')
    report=rebuild(project,output,factor)
    report['project']=str(project); report['output']=str(output)
    report['automatic_scale']=True
    report['note']='Escalado automático 2x de referencia. La validación es estructural; probar visualmente en cliente RO antes de distribuir.'
    previous[stem] = report
    validation_file.write_text(json.dumps({'version':'6.1','mobs':previous},indent=2,ensure_ascii=False),encoding='utf-8')
    report['automatic_base_only']=True
    return report

def process_folder(input_dir, base, factor=None):
    input_dir=Path(input_dir); base=Path(base)
    pairs=[]; errors=[]
    for spr in sorted(input_dir.glob('*.spr')):
        act=spr.with_suffix('.act')
        if not act.exists():
            errors.append({'file':spr.name,'error':'Falta ACT correspondiente'}); continue
        try: pairs.append(process_pair(spr,act,base,factor))
        except Exception as e: errors.append({'file':spr.name,'error':str(e)})
    return {'processed':len(pairs),'errors':errors,'results':pairs}

def download_refs(pokemon_id,name,root):
    root=Path(root)/f'{pokemon_id:03d}_{name}'; root.mkdir(parents=True,exist_ok=True)
    urls={'official_artwork.png':f'https://raw.githubusercontent.com/PokeAPI/sprites/master/sprites/pokemon/other/official-artwork/{pokemon_id}.png',
          'game_sprite.png':f'https://raw.githubusercontent.com/PokeAPI/sprites/master/sprites/pokemon/{pokemon_id}.png'}
    done=[]
    for fn,url in urls.items():
        dest=root/fn
        try:
            req=urllib.request.Request(url,headers={'User-Agent':'HikariRO-Sprite-Toolkit/5.0'})
            with urllib.request.urlopen(req,timeout=20) as r: dest.write_bytes(r.read())
            done.append(fn)
        except Exception as e: print(f'No se pudo descargar {fn}: {e}')
    return done

def main():
    ap=argparse.ArgumentParser(description='HikariRO Toolkit 6.2 sin IA')
    sub=ap.add_subparsers(dest='cmd',required=True)
    p=sub.add_parser('preparar'); p.add_argument('--spr',required=True); p.add_argument('--act',required=True); p.add_argument('--proyecto',required=True); p.add_argument('--factor',type=int,choices=(2,3),default=2)
    p=sub.add_parser('reconstruir'); p.add_argument('--proyecto',required=True); p.add_argument('--salida',required=True); p.add_argument('--factor',type=int,choices=(2,3),default=2)
    p=sub.add_parser('referencias'); p.add_argument('--id',type=int,required=True); p.add_argument('--nombre',required=True); p.add_argument('--destino',default='REFERENCIAS')
    p=sub.add_parser('procesar'); p.add_argument('--spr',required=True); p.add_argument('--act',required=True); p.add_argument('--base',default='.'); p.add_argument('--factor',type=int,choices=(2,3),default=2)
    p=sub.add_parser('lote'); p.add_argument('--entrada',default='ENTRADA'); p.add_argument('--base',default='.'); p.add_argument('--factor',type=int,choices=(2,3),default=2)
    a=ap.parse_args()
    if a.cmd=='preparar': print(json.dumps(save_pngs(a.spr,a.act,a.proyecto,a.factor),indent=2,ensure_ascii=False))
    elif a.cmd=='reconstruir': print(json.dumps(rebuild(a.proyecto,a.salida,a.factor),indent=2,ensure_ascii=False))
    elif a.cmd=='procesar': print(json.dumps(process_pair(a.spr,a.act,a.base,a.factor),indent=2,ensure_ascii=False))
    elif a.cmd=='lote': print(json.dumps(process_folder(a.entrada,a.base,a.factor),indent=2,ensure_ascii=False))
    else: print('Descargadas:',download_refs(a.id,a.nombre,a.destino))
if __name__=='__main__': main()
