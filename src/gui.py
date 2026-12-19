# -*- coding: utf-8 -*-
"""HikariRO Automatic Mob Creator 6.15.1"""
from __future__ import annotations
import sys, threading, queue, subprocess, re, tempfile, shutil
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog
from PIL import Image, ImageTk
from hikariro_toolkit import process_pair
from creator import search_web_references, search_all_mob_references
from mob_builder import create_from_pngs
from animation_validator import analyze_pair
from bulk_processor import process_all_mobs, process_new_mob, _extract_act_sequences

ROOT=Path(__file__).resolve().parent.parent
IN_DIR=ROOT/'ENTRADA'; OUT_DIR=ROOT/'RESULTADOS'; PROJECT_DIR=ROOT/'PROYECTOS'
BG='#0c1520'; PANEL='#152536'; PANEL2='#1c3043'; TEAL='#168b91'; TEXT='#edf5fa'; MUTED='#9bb0bf'; GREEN='#27835f'; GOLD='#c49a46'
class App:
 def __init__(self,root):
  self.root=root; root.title('HikariRO | Automatic Mob Creator 6.16.1'); root.geometry('1040x700'); root.minsize(900,600); root.configure(bg=BG)
  self.q=queue.Queue(); self.items=[]; self.frames_dir=None; self.last_reference_folder=None; self.last_report_text=''; self.busy=False; self.style(); self.ui(); self.refresh(); root.after(120,self.poll)
 def style(self):
  s=ttk.Style(); s.theme_use('clam'); s.configure('Treeview',background=PANEL,foreground=TEXT,fieldbackground=PANEL,rowheight=25,borderwidth=0,font=('Segoe UI',10)); s.configure('Treeview.Heading',background=PANEL2,foreground=TEXT,font=('Segoe UI',9,'bold'),relief='flat'); s.map('Treeview',background=[('selected',TEAL)],foreground=[('selected','white')]); s.configure('Horizontal.TProgressbar',troughcolor=PANEL2,background=TEAL,bordercolor=PANEL2)
 def btn(self,p,t,fn,color=TEAL): return tk.Button(p,text=t,command=fn,bg=color,fg='white',activebackground='#249da2',activeforeground='white',relief='flat',bd=0,cursor='hand2',font=('Segoe UI',10,'bold'),padx=14,pady=7)
 def lab(self,p,t,size=10,color=TEXT,bold=False): return tk.Label(p,text=t,bg=p.cget('bg'),fg=color,font=('Segoe UI',size,'bold' if bold else 'normal'))
 def ui(self):
  h=tk.Frame(self.root,bg='#123d52',height=78); h.pack(fill='x'); h.pack_propagate(False); self.lab(h,'HIKARIRO',24,'white',True).pack(anchor='w',padx=26,pady=(8,0)); self.lab(h,'AUTOMATIC MOB CREATOR 6.16.1  •  SPR/ACT CON ANIMACIONES REALES',10,'#b9dce4',True).pack(anchor='w',padx=29)
  body=tk.Frame(self.root,bg=BG); body.pack(fill='both',expand=True,padx=22,pady=(8,4))
  tabs=ttk.Notebook(body); tabs.pack(fill='both',expand=True); self.tab_existing=tk.Frame(tabs,bg=BG); self.tab_new=tk.Frame(tabs,bg=BG); tabs.add(self.tab_existing,text='  MOB EXISTENTE  '); tabs.add(self.tab_new,text='  CREAR DESDE CERO  ')
  self.existing_ui(); self.new_ui()
  # Panel fijo inferior, separado del contenido de las pestañas.
  foot=tk.Frame(self.root,bg=BG); foot.pack(side='bottom',fill='x',padx=22,pady=(0,12))
  self.status=self.lab(foot,'Preparado. Selecciona un mob o crea uno nuevo.',9,'#b9dce4'); self.status.pack(side='left',anchor='w')
  self.copy_report_btn=self.btn(foot,'COPIAR INFORME',self.copy_report,'#34566b'); self.copy_report_btn.pack(side='right'); self.copy_report_btn.configure(state='disabled')
  self.progress=ttk.Progressbar(foot,mode='indeterminate'); self.progress.pack(fill='x',pady=(6,8))
  self.log=tk.Text(foot,height=14,bg='#081019',fg='#b8cbd8',insertbackground='white',relief='flat',font=('Consolas',9),wrap='word'); self.log.pack(fill='x')
  self.log.insert('end','Las búsquedas online requieren conexión a Internet. Los archivos originales nunca se modifican.\\n'); self.log.configure(state='disabled')
 def existing_ui(self):
  p=self.tab_existing
  top=tk.Frame(p,bg=BG); top.pack(fill='x',pady=(6,5))
  self.lab(top,'Sprites SPR + ACT detectados en ENTRADA',16,'white',True).pack(side='left')
  box=tk.Frame(p,bg=PANEL); box.pack(fill='both',expand=True)
  self.tree=ttk.Treeview(box,columns=('name','spr','act','state'),show='headings')
  for col,title,width in [('name','MOB / ARCHIVO',410),('spr','SPR',190),('act','ACT',190),('state','ESTADO',120)]:
   self.tree.heading(col,text=title); self.tree.column(col,width=width,anchor='w')
  self.tree.pack(fill='both',expand=True,padx=8,pady=8)
  row=tk.Frame(p,bg=BG); row.pack(fill='x',pady=(12,8))
  self.btn(row,'PROCESAR MOB SELECCIONADO',self.one).pack(side='left',padx=(0,10))
  self.btn(row,'VER MINIATURA',self.preview_selected,'#456078').pack(side='left',padx=(0,10))
  self.btn(row,'PROCESAR TODOS LOS MOBS',self.all,GREEN).pack(side='left')
  self.lab(p,'Extrae todas las acciones y fotogramas del ACT original, mantiene el punto de apoyo y conserva los originales.',9,MUTED).pack(anchor='w')

 def new_ui(self):
  p=self.tab_new
  self.lab(p,'Crear personaje automáticamente',20,'white',True).pack(anchor='w',padx=28,pady=(14,6))
  self.lab(p,'Escribe el nombre del mob. El programa buscará referencias, preparará los PNG de animación y generará el SPR/ACT.',10,MUTED).pack(anchor='w',padx=28,pady=(0,10))
  panel=tk.Frame(p,bg=PANEL); panel.pack(fill='x',padx=28,pady=4)
  self.lab(panel,'NOMBRE DEL MOB / PERSONAJE',10,'#75cbd0',True).pack(anchor='w',padx=18,pady=(10,5))
  row=tk.Frame(panel,bg=PANEL); row.pack(fill='x',padx=18,pady=(0,10))
  self.name=tk.Entry(row,bg='#0c1520',fg=TEXT,insertbackground='white',relief='flat',font=('Segoe UI',12),width=36)
  self.name.pack(side='left',ipady=10,padx=(0,12)); self.name.insert(0,'Poring')
  self.btn(row,'PROCESAR MOB',self.create_new,GREEN).pack(side='left')
  warn=tk.Frame(p,bg='#302a1c'); warn.pack(fill='x',padx=28,pady=8)
  self.lab(warn,'Sin IA generativa ni servicios externos. Solo se utilizan fotogramas reales de las referencias; las acciones y direcciones que falten se indican como incompletas, sin deformar una imagen estática.',9,'#f1d59a').pack(anchor='w',padx=14,pady=12)

 def create_new(self):
  name=self.name.get().strip()
  if not name:
   messagebox.showinfo('Nombre necesario','Escribe el nombre del mob o personaje.')
   return
  base=re.sub(r'[^A-Za-z0-9_-]+','_',name).strip('_')+'_NEW'
  collision=any((OUT_DIR/f'{base}.{ext}').exists() for ext in ('spr','act'))
  overwrite=False; output_name=None
  if collision:
   choice=messagebox.askyesnocancel('La salida ya existe',f'Ya existe {base}.spr/.act en RESULTADOS.\n\nSí: sobrescribir los archivos existentes.\nNo: elegir otro nombre.\nCancelar: no generar.')
   if choice is None: return
   if choice:
    overwrite=True
   else:
    output_name=simpledialog.askstring('Nuevo nombre','Indica el nombre alternativo para los archivos SPR/ACT:',initialvalue=base+'_2',parent=self.root)
    if not output_name or not output_name.strip(): return
    output_name=output_name.strip()
    if any((OUT_DIR/f'{output_name}.{ext}').exists() for ext in ('spr','act')):
     messagebox.showwarning('Nombre ocupado','Ese nombre también existe en RESULTADOS. Vuelve a intentarlo con otro nombre.')
     return
  self.start(f'Procesando {name}: buscando referencias, preparando PNG y generando SPR + ACT...',
    lambda:process_new_mob(name,ROOT,progress=lambda m:self.q.put(('progress',m)),overwrite=overwrite,output_name=output_name))

 def refresh(self):
  IN_DIR.mkdir(exist_ok=True); OUT_DIR.mkdir(exist_ok=True); PROJECT_DIR.mkdir(exist_ok=True)
  # Limpia informes de validación que versiones anteriores dejaban en RESULTADOS.
  for legacy_report in OUT_DIR.glob('*_VALIDACION.json'):
   try: legacy_report.unlink()
   except OSError: pass
  if not hasattr(self,'tree'): return
  self.tree.delete(*self.tree.get_children()); acts={x.stem.casefold():x for x in IN_DIR.glob('*') if x.suffix.lower()=='.act'}; self.items=[]
  for spr in sorted(IN_DIR.glob('*'),key=lambda x:x.name.lower()):
   if spr.suffix.lower()!='.spr': continue
   act=acts.get(spr.stem.casefold()); iid=self.tree.insert('','end',values=(spr.stem,spr.name,act.name if act else '—','LISTO' if act else 'FALTA ACT')); self.items.append((iid,spr,act))
  self._log(f'Escaneo: {len(self.items)} SPR detectados.')
 def rebuild_existing_from_png(self):
  sel=self.tree.selection()
  if not sel: messagebox.showinfo('Selecciona un mob','Selecciona el mob que quieres rehacer desde secuencias PNG.'); return
  item=next((x for x in self.items if x[0]==sel[0]),None)
  if not item: return
  folder=filedialog.askdirectory(title='Selecciona las secuencias PNG organizadas por acción y dirección')
  if not folder: return
  output_name=re.sub(r'[^A-Za-z0-9_-]+','_',item[1].stem).strip('_')+'_ANIMADO'
  output_collision=any((OUT_DIR/f'{output_name}.{ext}').exists() for ext in ('spr','act'))
  overwrite=False
  if output_collision:
   choice=messagebox.askyesnocancel('La salida ya existe',f'Ya existe {output_name}. ¿Sobrescribirla?\nSí: sobrescribir. No: elegir otro nombre. Cancelar: detener.')
   if choice is None: return
   if choice: overwrite=True
   else:
    alternate=simpledialog.askstring('Nuevo nombre','Nombre alternativo para SPR/ACT:',initialvalue=output_name+'_2',parent=self.root)
    if not alternate or not alternate.strip(): return
    output_name=alternate.strip()
    if any((OUT_DIR/f'{output_name}.{ext}').exists() for ext in ('spr','act')):
     messagebox.showwarning('Nombre ocupado','Ese nombre ya existe en RESULTADOS. Elige otro nombre.')
     return
  self.start(f'Generando {output_name} desde secuencias PNG, sin usar el SPR/ACT como plantilla...',
    lambda:create_from_pngs(folder,ROOT,output_name,progress=lambda m:self.q.put(('progress',m)),overwrite=overwrite))
 def copy_report(self):
  content=self.last_report_text or self.log.get('1.0','end-1c')
  if not content.strip():
   messagebox.showinfo('Sin informe','Todavía no hay ningún resultado para copiar.')
   return
  try:
   self.root.clipboard_clear()
   self.root.clipboard_append(content)
   self.root.update()
   self.status.configure(text='Informe copiado al portapapeles.')
  except tk.TclError as exc:
   messagebox.showerror('No se pudo copiar',str(exc))

 def preview_selected(self):
  sel=self.tree.selection()
  if not sel:
   messagebox.showinfo('Selecciona un mob','Selecciona un mob para ver su miniatura.')
   return
  item=next((x for x in self.items if x[0]==sel[0]),None)
  if not item:
   messagebox.showerror('Selección no válida','Actualiza la lista e inténtalo de nuevo.')
   return
  if not item[2]:
   messagebox.showerror('Falta ACT','No se encontró el ACT correspondiente en ENTRADA.')
   return
  spr,act=item[1],item[2]
  def job():
   temp=Path(tempfile.mkdtemp(prefix='hikariro_preview_'))
   try:
    report=_extract_act_sequences(spr,act,temp)
    first=next(iter(report.get('frame_map',[])),None)
    if not first:
     raise RuntimeError('El ACT no contiene ningún fotograma visible para mostrar.')
    return {'mob_preview':True,'mob':spr.stem,'image':first['file'],'temp_dir':str(temp),
            'action':first['action'],'frame':first['frame'],'actions':report['source_actions'],
            'frames':report['extracted_frames'],'canvas':report['canvas']}
   except Exception:
    shutil.rmtree(temp,ignore_errors=True)
    raise
  self.start(f'Preparando miniatura de {spr.stem}...',job)

 def _show_preview(self,res):
  try:
   with Image.open(res['image']) as source:
    image=source.convert('RGBA')
    original=image.size
    image.thumbnail((260,260),Image.Resampling.LANCZOS)
    board=Image.new('RGBA',(284,284),(30,45,59,255))
    board.alpha_composite(image,((284-image.width)//2,(284-image.height)//2))
   win=tk.Toplevel(self.root)
   win.title('Vista previa · '+res['mob'])
   win.configure(bg=BG)
   win.resizable(False,False)
   photo=ImageTk.PhotoImage(board)
   view=tk.Label(win,image=photo,bg=BG,bd=0)
   view.image=photo
   view.pack(padx=14,pady=(14,8))
   self.lab(win,res['mob'],13,'white',True).pack(pady=(0,4))
   self.lab(win,f"Acción {res['action']} · frame {res['frame']} · {res['actions']} acciones · {res['frames']} frames",9,MUTED).pack(pady=(0,4))
   self.lab(win,f"Lienzo original: {original[0]} × {original[1]} px",9,MUTED).pack(pady=(0,12))
  except Exception as exc:
   messagebox.showerror('Vista previa no disponible',str(exc))
  finally:
   shutil.rmtree(res.get('temp_dir',''),ignore_errors=True)

 def analyze_selected(self):
  sel=self.tree.selection()
  if not sel: messagebox.showinfo('Selecciona un mob','Selecciona un mob para analizar sus animaciones.'); return
  item=next((x for x in self.items if x[0]==sel[0]),None)
  if not item or not item[2]: messagebox.showerror('Falta ACT','No se encontró el ACT correspondiente.'); return
  self.start(f'Analizando animaciones de {item[1].stem}...',lambda:{'animation_analysis':True,'report':analyze_pair(item[1],item[2])})
 def process_with_diagnostics(self,spr,act):
  result=process_pair(spr,act,ROOT,progress=lambda m:self.q.put(('progress',m)))
  result['animation_validation']=analyze_pair(spr,act)
  return result
 def search_selected_refs(self):
  sel=self.tree.selection()
  if not sel:
   messagebox.showinfo('Selecciona un mob','Selecciona un mob para buscar referencias por su nombre.')
   return
  item=next((x for x in self.items if x[0]==sel[0]),None)
  if not item:
   messagebox.showerror('Selección no válida','Actualiza la lista e inténtalo de nuevo.')
   return
  name=item[1].stem
  self.start(f'Buscando referencias online de {name}...',lambda:search_web_references(name,ROOT,progress=lambda m:self.q.put(('progress',m))))
 def search_all_refs(self):
  names=[spr.stem for _,spr,_ in self.items]
  if not names:
   messagebox.showinfo('Sin mobs','No se han detectado archivos SPR en ENTRADA.')
   return
  if not messagebox.askyesno('Buscar todos los mobs',f'¿Buscar referencias online para los {len(names)} mobs detectados? El proceso puede tardar y guardará cada resultado en su propia carpeta.'):
   return
  self.start(f'Buscando referencias online para {len(names)} mobs...',lambda:search_all_mob_references(names,ROOT,progress=lambda m:self.q.put(('progress',m))))
 def one(self):
  sel=self.tree.selection()
  if not sel:
   messagebox.showinfo('Selecciona un mob','Selecciona un mob de la lista.')
   return
  item=next((x for x in self.items if x[0]==sel[0]),None)
  if not item:
   messagebox.showerror('Selección no válida','Actualiza la lista e inténtalo de nuevo.')
   return
  if not item[2]:
   messagebox.showerror('Falta ACT','No se encontró el ACT correspondiente en ENTRADA.')
   return
  output=OUT_DIR/f'{item[1].stem}.spr'
  if (output.exists() or (OUT_DIR/f'{item[1].stem}.act').exists()) and not messagebox.askyesno('Sobrescribir salida',f'Ya existe una salida para {item[1].stem}. ¿Quieres reemplazarla? El original de ENTRADA no se modifica.'):
   return
  self.start(f'Procesando {item[1].stem}: extrayendo todas las acciones del ACT y reconstruyendo SPR + ACT...',
    lambda:process_all_mobs([(item[1],item[2])],ROOT,progress=lambda m:self.q.put(('progress',m))))

 def all(self):
  mobs=[(spr,act) for _,spr,act in self.items]
  if not mobs:
   messagebox.showinfo('Sin mobs','No se han detectado archivos SPR en ENTRADA.')
   return
  missing=[spr.name for spr,act in mobs if not act]
  details=(f'\\n\\n{len(missing)} mob(s) no tienen ACT y se registrarán como error.' if missing else '')
  if not messagebox.askyesno('Procesar todos los mobs',
      f'¿Procesar los {len(mobs)} mobs?\\n\\nSe extraerán todas las acciones y fotogramas de cada ACT y se reconstruirán los pares SPR/ACT. Los originales no se modificarán.'+details):
   return
  valid=[(spr,act) for spr,act in mobs if act]
  existing=[spr.stem for spr,act in valid if (OUT_DIR/f'{spr.stem}.spr').exists() or (OUT_DIR/f'{spr.stem}.act').exists()]
  existing_names=', '.join(existing[:8]) + ('...' if len(existing)>8 else '')
  if existing and not messagebox.askyesno('Sobrescribir salidas existentes',f'Ya existen resultados para {len(existing)} mob(s): {existing_names}. ¿Quieres reemplazarlos? Los originales de ENTRADA no se modifican.'):
   return
  def job():
   missing_errors=[{'mob':spr.stem,'error':'Falta ACT correspondiente en ENTRADA.'} for spr,act in mobs if not act]
   result=process_all_mobs(valid,ROOT,progress=lambda m:self.q.put(('progress',m)))
   result['errors']=missing_errors+result.get('errors',[])
   result['total']=len(mobs)
   return result
  self.start(f'Procesando {len(mobs)} mobs: acciones ACT originales, PNG, SPR y ACT...',job)
 def start(self,msg,fn):
  if self.busy:return
  self.busy=True; self.status.configure(text=msg); self.progress.start(12); self._log(msg)
  def work():
   try:self.q.put(('ok',fn()))
   except Exception as e:self.q.put(('error',str(e)))
  threading.Thread(target=work,daemon=True).start()
 def poll(self):
  try:
   typ,res=self.q.get_nowait()
   if typ=='progress':
    self.status.configure(text=res); self._log(res)
   elif typ=='error':
    self.busy=False; self.progress.stop(); self.status.configure(text='Proceso finalizado con error.'); self._log('ERROR: '+res); messagebox.showerror('Error',res)
   elif typ=='ok':
    self.busy=False; self.progress.stop()
    if isinstance(res,dict) and res.get('mob_preview'):
     self._show_preview(res)
     self.status.configure(text=f"Miniatura preparada: {res['mob']}.")
    elif isinstance(res,dict) and res.get('new_mob'):
     missing=res.get('missing_action_groups',[])
     fallback_count=len(res.get('direction_fallbacks',[]))
     validation=res.get('animation_validation',{})
     static_count=len(validation.get('static_actions',[]))
     repeated_count=len(validation.get('repeated_action_sequences',[]))
     animation_msg=('Animaciones configuradas y con movimiento detectado.' if res.get('animation_complete') else f"ANIMACIÓN INCOMPLETA · faltan acciones: {', '.join(missing) or 'ninguna'} · direcciones con fallback: {fallback_count} · acciones estáticas: {static_count} · secuencias repetidas: {repeated_count}.")
     msg=f"Personaje {res['new_mob']} creado. Frames: {res.get('automatic_frames', res.get('source_pngs', 0))}.\n{animation_msg}\nSPR: {res['output_spr']}\nACT: {res['output_act']}\nReferencias: {res.get('reference_folder', '—')}"
     self.status.configure(text='SPR + ACT generados; revisa el estado de animación indicado.'); self._log(msg)
     messagebox.showinfo('Personaje creado',msg+'\n\nEl SPR contiene frames indexados con imágenes y transparencia. La validación es estructural; comprueba el resultado en el cliente Ragnarok Online antes de distribuirlo.')
    elif isinstance(res,dict) and res.get('animation_analysis'):
     report=res['report']
     msg=f"Estado: {report['animation_status']}\\nAcciones: {report['action_count']} · estáticas: {len(report['static_actions'])} · vacías: {len(report['empty_actions'])} · referencias SPR inválidas: {len(report['invalid_sprite_references'])}."
     self.status.configure(text=f"Análisis terminado: {report['animation_status']}."); self._log(msg)
     for action in report['actions']:
      self._log(f"  Acción {action['action']:02d}: {action['frames']} frames, {action['unique_visual_frames']} visuales distintos" + (" · ESTÁTICA" if action['visually_static'] else "") + (" · VACÍA" if action['empty'] else ""))
     messagebox.showinfo('Diagnóstico de animación',msg+'\\n\\nNo se han modificado los archivos.')
    elif isinstance(res,dict) and res.get('total') is not None and res.get('results') is not None:
     msg=(f"Reconstrucción masiva terminada: {res['processed']}/{res['total']} mobs; "
          f"{res.get('animation_complete',0)} completos; {res.get('incomplete',0)} incompletos; "
          f"{len(res.get('errors',[]))} errores.")
     report_lines=['INFORME DE RECONSTRUCCIÓN MASIVA',msg,'']
     self.status.configure(text=msg); self._log(msg)
     for item in res.get('results',[]):
      ex=item.get('extraction',{})
      self._log(f"  {item['mob']}: {ex.get('extracted_frames',0)} frames reales · "
                f"{item.get('reference_count',0)} referencias · "
                f"{item.get('procedural_action_count',0)} acciones procedurales · "
                f"{item.get('animation_quality','?')} · "
                f"{'COMPLETO' if item.get('animation_complete') else 'INCOMPLETO'} · {item.get('new_spr','')}")
      missing=', '.join(item.get('missing_action_groups',[]))
      extraction=item.get('extraction',{})
      empty=extraction.get('empty_actions',item.get('empty_actions',[]))
      report_lines.append(f"{item['mob']}: {'COMPLETO' if item.get('animation_complete') else 'INCOMPLETO'} · {extraction.get('source_actions',item.get('source_actions_preserved','?'))} acciones · {extraction.get('extracted_frames',0)} frames")
      report_lines.append(f"  SPR: {item.get('output_spr',item.get('new_spr','—'))}")
      report_lines.append(f"  ACT: {item.get('output_act','—')}")
      if empty: report_lines.append('  Acciones vacías: '+', '.join(map(str,empty)))
      if missing: report_lines.append(f"  Acciones ausentes: {missing}")
      if item.get('direction_fallbacks'): report_lines.append(f"  Direcciones con fallback: {len(item['direction_fallbacks'])}")
      integrity=item.get('output_integrity',{})
      if integrity.get('issues'):
       for issue in integrity['issues']:
        report_lines.append('  Verificación: '+issue)
        self._log('    VERIFICACIÓN: '+issue)
      report_lines.append('')
      if missing: self._log(f"    Acciones ausentes: {missing}")
      if empty: self._log('    Acciones vacías: '+', '.join(map(str,empty)))
      if item.get('direction_fallbacks'): self._log(f"    Direcciones con fallback: {len(item['direction_fallbacks'])}")
     for err in res.get('errors',[]):
      label=err.get('mob',err.get('file','?'))
      self._log(f"  ERROR {label}: {err['error']}")
      report_lines.append(f"ERROR {label}: {err['error']}")
     self.last_report_text='\\n'.join(report_lines)
     self.copy_report_btn.configure(state='normal')
     messagebox.showinfo('Reconstrucción masiva',msg+'\\n\\nPulsa COPIAR INFORME para copiar el resumen y el detalle de cada mob.')
     self.refresh()
    elif isinstance(res,dict) and res.get('searched') is not None:
     msg=(f"Lote terminado: {res['searched']} mobs revisados; {res['successful']} con referencias; "
          f"{res['empty']} sin resultados; {res['references']} imágenes descargadas; "
          f"{len(res['errors'])} errores.")
     self.status.configure(text=msg); self._log(msg)
     for error in res.get('errors',[]): self._log(f"  {error['name']}: {error['error']}")
     messagebox.showinfo('Búsqueda de todos los mobs',msg)
    elif isinstance(res,dict) and res.get('reference_count') is not None:
     msg=f"Referencias encontradas para {res['name']}: {res['reference_count']} imagen(es).\\nCarpeta: {res['reference_folder']}\\nÍndice: {res['manifest']}\\n\\nSon referencias visuales; no se han sustituido los sprites ni modificado los archivos originales."
     self.status.configure(text=f"Referencias online descargadas: {res['reference_count']}."); self._log(msg)
     for ref in res.get('references',[]):
      self._log(f"  {ref['file']} · {ref.get('license') or 'licencia no indicada'} · {ref.get('source_url') or ''}")
     messagebox.showinfo('Búsqueda completada',msg)
    else:
     msg=f"Lote: {res['processed']} procesados, {len(res['errors'])} errores." if isinstance(res,dict) and 'processed' in res else 'Mob procesado.'
     self.status.configure(text=msg); self._log(msg)
     if isinstance(res,dict) and res.get('errors'):
      for err in res['errors']: self._log(f"ERROR {err['file']}: {err['error']}")
     for report in res.get('animation_reports',[]) if isinstance(res,dict) else []:
      self._log(f"ANIMACIÓN {report['file']}: {report['status']} · estáticas {report['static_actions']} · vacías {report['empty_actions']} · refs inválidas {report['invalid_references']}")
     if isinstance(res,dict) and res.get('factor'):
      self._log(f"Resultado guardado en RESULTADOS · escalado {res['factor']}x.")
      av=res.get('animation_validation',{})
      if av:
       self._log(f"Animación de origen: {av.get('animation_status')} · {len(av.get('static_actions',[]))} acciones estáticas · {len(av.get('empty_actions',[]))} vacías.")
     self.refresh()
  except queue.Empty: pass
  self.root.after(120,self.poll)
 def _log(self,msg):
  if not hasattr(self,'log'): return
  self.log.configure(state='normal'); self.log.insert('end',msg+'\n'); self.log.see('end'); self.log.configure(state='disabled')
def main():
 root=tk.Tk(); App(root); root.mainloop()
if __name__=='__main__':main()
