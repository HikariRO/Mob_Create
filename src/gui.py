# -*- coding: utf-8 -*-
"""Dead Branch Forge - Generador de mobs y NPCs"""
from __future__ import annotations
import threading, queue, tempfile, shutil
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
from PIL import Image, ImageTk
from hikariro_toolkit import process_pair
from animation_validator import analyze_pair
from processing_report import (summarize_results, format_batch_summary, format_batch_report,
                               item_summary)
from bulk_processor import process_all_mobs, _extract_act_sequences
from size_scaler import scale_pair_to_real_height, load_real_size_calibration, CALIBRATION_FILE
from creator import lookup_character_height, cache_character_height
from graphic_enhancer import enhance_input_pair, enhance_input_batch, AUTO_METHOD
from hd_references import HD_DIRECTORY
ROOT=Path(__file__).resolve().parent.parent
VERSION_FILE=ROOT/'VERSION.txt'
try:
 VERSION=VERSION_FILE.read_text(encoding='utf-8').strip()
except OSError:
 VERSION=''
IN_DIR=ROOT/'ENTRADA'; OUT_DIR=ROOT/'RESULTADOS'; PROJECT_DIR=ROOT/'PROYECTOS'
BG='#0c1520'; PANEL='#152536'; PANEL2='#1c3043'; TEAL='#168b91'; TEXT='#edf5fa'; MUTED='#9bb0bf'; GREEN='#27835f'; GOLD='#c49a46'
class App:
 def __init__(self,root):
  self.root=root; root.title("Dead Branch Forge - Generador de mobs y NPC's | " + VERSION); root.geometry('1180x820'); root.minsize(1000,700); root.configure(bg=BG)
  self.q=queue.Queue(); self.items=[]; self.last_report_text=''; self.busy=False; self.style(); self.ui(); self.refresh(); root.after(120,self.poll)
 def style(self):
  s=ttk.Style(); s.theme_use('clam'); s.configure('Treeview',background=PANEL,foreground=TEXT,fieldbackground=PANEL,rowheight=25,borderwidth=0,font=('Segoe UI',10)); s.configure('Treeview.Heading',background=PANEL2,foreground=TEXT,font=('Segoe UI',9,'bold'),relief='flat'); s.map('Treeview',background=[('selected',TEAL)],foreground=[('selected','white')]); s.configure('Horizontal.TProgressbar',troughcolor=PANEL2,background=TEAL,bordercolor=PANEL2)
 def btn(self,p,t,fn,color=TEAL): return tk.Button(p,text=t,command=fn,bg=color,fg='white',activebackground='#249da2',activeforeground='white',relief='flat',bd=0,cursor='hand2',font=('Segoe UI',10,'bold'),padx=14,pady=7)
 def lab(self,p,t,size=10,color=TEXT,bold=False): return tk.Label(p,text=t,bg=p.cget('bg'),fg=color,font=('Segoe UI',size,'bold' if bold else 'normal'))
 def ui(self):
  # El nuevo logo apaisado ya incluye nombre y descripción: se centra y
  # ocupa la cabecera sin repetir textos ni consumir espacio lateral.
  h=tk.Frame(self.root,bg='#123d52',height=168)
  h.pack(fill='x')
  h.pack_propagate(False)
  self.logo_label=tk.Label(h,bg='#123d52',bd=0)
  self.logo_label.pack(expand=True,pady=5)
  self._load_brand_logo_async()
  # Zona principal y actividad en un divisor ajustable: el registro ya no queda
  # aplastado por una franja fija cuando la ventana está maximizada.
  split=ttk.Panedwindow(self.root,orient='vertical')
  split.pack(fill='both',expand=True,padx=18,pady=(8,12))
  body=tk.Frame(split,bg=BG)
  activity=tk.Frame(split,bg=BG)
  split.add(body,weight=4); split.add(activity,weight=2)
  self.root.after(180,lambda:split.sashpos(0,max(420,int(self.root.winfo_height()*0.66))))
  self.existing_ui(body)
  activity.configure(bg='#0c1520')
  activity_header=tk.Frame(activity,bg='#152536'); activity_header.pack(fill='x')
  self.lab(activity_header,'ACTIVIDAD DEL PROCESO',10,'#75cbd0',True).pack(side='left',padx=12,pady=7)
  self.status=self.lab(activity_header,'Preparado. Selecciona un SPR/ACT para procesarlo.',9,'#b9dce4')
  self.status.pack(side='left',fill='x',expand=True,padx=12)
  self.copy_report_btn=self.btn(activity_header,'COPIAR INFORME',self.copy_report,'#34566b')
  self.copy_report_btn.pack(side='right',padx=8,pady=4); self.copy_report_btn.configure(state='disabled')
  self.progress=ttk.Progressbar(activity,mode='indeterminate')
  self.progress.pack(fill='x',padx=10,pady=(7,5))
  log_frame=tk.Frame(activity,bg='#081019'); log_frame.pack(fill='both',expand=True,padx=10,pady=(0,8))
  self.log=tk.Text(log_frame,height=9,bg='#081019',fg='#b8cbd8',insertbackground='white',relief='flat',
   font=('Consolas',9),wrap='word',padx=8,pady=6)
  log_scroll=ttk.Scrollbar(log_frame,orient='vertical',command=self.log.yview)
  self.log.configure(yscrollcommand=log_scroll.set)
  self.log.pack(side='left',fill='both',expand=True); log_scroll.pack(side='right',fill='y')
  self.log.insert('end','Listo. Los archivos originales de ENTRADA nunca se modifican.\n')
  self.log.configure(state='disabled')

 def _load_brand_logo_async(self):
  """Carga assets/logo.png desde la carpeta assets de la raíz del programa."""
  logo_path = ROOT / 'assets' / 'logo.png'
  if not logo_path.is_file():
   return

  def load():
   try:
    with Image.open(logo_path) as source:
     image = source.convert('RGBA')
     image.thumbnail((500, 156), Image.Resampling.LANCZOS)
    self.root.after(0, self._apply_brand_logo, image)
   except Exception:
    return

  threading.Thread(target=load, daemon=True).start()

 def _apply_brand_logo(self, image):
  try:
   photo = ImageTk.PhotoImage(image)
   self.logo_label.configure(image=photo)
   self.logo_label.image = photo
  except Exception:
   pass

 def existing_ui(self,p):
  top=tk.Frame(p,bg=BG); top.pack(fill='x',pady=(6,5))
  self.lab(top,'Sprites SPR + ACT detectados en ENTRADA',16,'white',True).pack(side='left')
  box=tk.Frame(p,bg=PANEL); box.pack(fill='both',expand=True)
  self.tree=ttk.Treeview(box,columns=('name','spr','act','state'),show='headings')
  for col,title,width in [('name','MOB / NPC / ARCHIVO',410),('spr','SPR',190),('act','ACT',190),('state','ESTADO',120)]:
   self.tree.heading(col,text=title); self.tree.column(col,width=width,anchor='w')
  self.tree.pack(fill='both',expand=True,padx=8,pady=8)
  row=tk.Frame(p,bg=BG); row.pack(fill='x',pady=(12,8))
  self.btn(row,'PROCESAR SPR/ACT SELECCIONADO',self.one).pack(side='left',padx=(0,10))
  self.btn(row,'VER MINIATURA',self.preview_selected,'#456078').pack(side='left',padx=(0,10))
  self.btn(row,'PROCESAR TODOS LOS SPR/ACT',self.all,GREEN).pack(side='left')
  self.lab(p,'Escalado y mejora de SPR/ACT. Referencias HD locales opcionales; se conserva el ACT de entrada.',9,MUTED).pack(anchor='w')

 def refresh(self):
  IN_DIR.mkdir(exist_ok=True); OUT_DIR.mkdir(exist_ok=True); PROJECT_DIR.mkdir(exist_ok=True); (ROOT/HD_DIRECTORY).mkdir(exist_ok=True)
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
  output_spr=OUT_DIR/Path(spr).name
  output_act=OUT_DIR/Path(act).name
  result['animation_validation']=analyze_pair(output_spr,output_act)
  return result
 def choose_operation(self):
  win=tk.Toplevel(self.root); win.title('Tipo de operación'); win.configure(bg=PANEL); win.resizable(False,False); win.transient(self.root); win.grab_set()
  choice=tk.StringVar(value='')
  self.lab(win,'¿Qué operación quieres aplicar?',13,'white',True).pack(anchor='w',padx=18,pady=(16,10))
  self.lab(win,'Mejora automática: HD, IA local o filtros. Sin nuevas animaciones ni API de pago.',9,MUTED).pack(anchor='w',padx=18,pady=(0,12))
  row=tk.Frame(win,bg=PANEL); row.pack(fill='x',padx=12,pady=(0,8))
  def finish(value):
   choice.set(value); win.destroy()
  self.btn(row,'ESCALADO 2X',lambda:finish('2x'),'#456078').pack(fill='x',padx=6,pady=4)
  self.btn(row,'TAMAÑO REAL',lambda:finish('real'),GREEN).pack(fill='x',padx=6,pady=4)
  self.btn(row,'MEJORA GRÁFICA A TAMAÑO REAL',lambda:finish('enhance'),TEAL).pack(fill='x',padx=6,pady=4)
  tk.Button(win,text='Cancelar',command=lambda:finish(''),bg=PANEL2,fg=TEXT,relief='flat').pack(fill='x',padx=18,pady=(0,14))
  win.wait_window()
  return choice.get()

 def real_size_settings(self,names,force_refresh=False,offline=False):
  """Obtiene altura online; si no existe un dato físico, permite introducir cm."""
  try:
   calibration=load_real_size_calibration(ROOT)
  except (OSError,ValueError,TypeError,KeyError) as exc:
   messagebox.showerror('Referencia de tamaño real',f'No se pudo leer {CALIBRATION_FILE}: {exc}',parent=self.root)
   return None
  self._log(f"Referencia global: {calibration['reference_min_height_cm']:g}–{calibration['reference_max_height_cm']:g} cm = {calibration['reference_visible_height_px']:g}–{calibration['reference_max_visible_height_px']:g} px visibles.")
  sizes={}
  for name in names:
   info=None
   try:
    self._log(f'Resolviendo altura física de {name}...')
    info=lookup_character_height(name,progress=self._log,root=ROOT,force_refresh=force_refresh,offline=offline)
   except Exception as exc:
    self._log(f'{name}: consulta online no disponible ({exc}).')
   if info is None:
    height=simpledialog.askfloat(
     'Altura del mob',
     (f'No hay una altura local para «{name}».\nIntroduce la altura de diseño en cm:' if offline else
      f'No se encontró una altura física verificable para «{name}».\nIntroduce su altura corporal en cm:'),
     minvalue=1,maxvalue=3000,parent=self.root)
    if height is None:return None
    info={'height_cm':height,'source':'manual','source_url':'','matched_name':name,'confidence':'user_supplied'}
    cache_character_height(name,ROOT,info)
   sizes[name]=info
   self._log(f"{name}: {info['height_cm']} cm · fuente: {info['source']}.")
  outside=[name for name,info in sizes.items() if not calibration['reference_min_height_cm']<=info['height_cm']<=calibration['reference_max_height_cm']]
  if outside:
   messagebox.showerror('Referencia de tamaño real',f"Hay {len(outside)} mob(s) fuera del rango físico global de {calibration['reference_min_height_cm']:g}–{calibration['reference_max_height_cm']:g} cm (por ejemplo, {outside[0]}). Ajusta {CALIBRATION_FILE} y vuelve a generar todos los mobs para mantener la escala común.",parent=self.root)
   return None
  return {'sizes':sizes,'calibration':calibration}

 def one(self):
  if self.busy:return
  sel=self.tree.selection()
  if not sel:
   messagebox.showinfo('Selecciona un mob','Selecciona un mob de la lista.'); return
  item=next((x for x in self.items if x[0]==sel[0]),None)
  if not item:
   messagebox.showerror('Selección no válida','Actualiza la lista e inténtalo de nuevo.'); return
  if not item[2]:
   messagebox.showerror('Falta ACT','No se encontró el ACT correspondiente en ENTRADA.'); return
  mode=self.choose_operation()
  if not mode:return
  spr,act=item[1],item[2]
  if mode=='2x':
   output=OUT_DIR/f'{spr.stem}.spr'
   if (output.exists() or (OUT_DIR/f'{spr.stem}.act').exists()) and not messagebox.askyesno('Sobrescribir salida',f'Ya existe una salida para {spr.stem}. ¿Quieres reemplazarla? El original no se modifica.'):return
   self.start(f'Procesando {spr.stem}: escalado 2x...',lambda:self.process_with_diagnostics(spr,act))
  elif mode in ('real','enhance'):
   if mode=='enhance':
    if not messagebox.askyesno('Mejora gráfica','Confirma que puedes procesar estos archivos y utilizar/adaptar las referencias propias o autorizadas de REFERENCIAS_HD. Se conservarán las animaciones.'):return
   settings=self.real_size_settings([spr.stem],force_refresh=False,offline=(mode=='enhance'))
   if not settings:return
   name=spr.stem
   overwrite=any((OUT_DIR/f'{name}.{ext}').exists() for ext in ('spr','act'))
   if overwrite and not messagebox.askyesno('Sobrescribir salida',f'Ya existe {name} en RESULTADOS. ¿Reemplazarla si el resultado es válido? El original no se modifica.'):return
   if mode=='real':
    self.start(f'Escalando {spr.stem} según su altura física...',lambda:scale_pair_to_real_height(
     spr,act,ROOT,settings['sizes'][name]['height_cm'],
     size_info=settings['sizes'][name],calibration=settings['calibration'],
     progress=lambda m:self.q.put(('progress',m)),output_name=name,overwrite=overwrite))
   else:
    self.start(f'Mejorando {name} a tamaño real...',lambda:enhance_input_pair(
     spr,act,ROOT,settings['sizes'][name],settings['calibration'],
     method=AUTO_METHOD,processing_confirmed=True,overwrite=overwrite,progress=lambda m:self.q.put(('progress',m))))

 def all(self):
  if self.busy:return
  if not self.items:
   messagebox.showinfo('Sin mobs','No se han detectado archivos SPR en ENTRADA.');return
  mode=self.choose_operation()
  if mode:self.process_batch(mode)

 def process_batch(self,mode):
  mobs=[(spr,act) for _,spr,act in self.items]
  if not mobs:
   messagebox.showinfo('Sin mobs','No se han detectado archivos SPR en ENTRADA.');return
  missing=[spr.name for spr,act in mobs if not act]
  valid=[(spr,act) for spr,act in mobs if act]
  if mode=='2x':
   details=(f'\n\n{len(missing)} mob(s) no tienen ACT y se registrarán como error.' if missing else '')
   if not messagebox.askyesno('Procesar todos los mobs',f'¿Procesar los {len(mobs)} mobs con el escalado 2x original? Los originales no se modifican.'+details):return
   existing=[spr.stem for spr,act in valid if (OUT_DIR/f'{spr.stem}.spr').exists() or (OUT_DIR/f'{spr.stem}.act').exists()]
   if existing and not messagebox.askyesno('Sobrescribir salidas',f'Ya existen salidas para {len(existing)} mobs. ¿Quieres reemplazarlas?'):return
   def job():
    errors=[{'mob':spr.stem,'error':'Falta ACT correspondiente en ENTRADA.'} for spr,act in mobs if not act]
    result=process_all_mobs(valid,ROOT,progress=lambda m:self.q.put(('progress',m)))
    result['errors']=errors+result.get('errors',[]);result['total']=len(mobs);return result
   self.start(f'Procesando {len(mobs)} mobs con escalado 2x...',job);return
  if mode not in ('real','enhance'):return
  if mode=='enhance' and valid:
   if not messagebox.askyesno('Mejora gráfica masiva',
    f'Confirma que puedes procesar y modificar las {len(valid)} parejas SPR/ACT de entrada. '
    f'{len(missing)} sin ACT se registrarán como error. '
    'Confirma también el permiso para utilizar/adaptar las referencias propias o autorizadas de REFERENCIAS_HD. Se conservarán las animaciones y el tamaño real. ¿Continuar?'):return
  names=[spr.stem for spr,act in valid]
  settings=self.real_size_settings(names,force_refresh=False,offline=(mode=='enhance')) if names else {'sizes':{},'calibration':{}}
  if not settings:return
  collisions=[spr.stem for spr,act in valid if any((OUT_DIR/f'{spr.stem}.{ext}').exists() for ext in ('spr','act'))]
  if collisions and not messagebox.askyesno('Salidas existentes',f'Hay {len(collisions)} salidas existentes. Solo se reemplazarán las que se generen correctamente. ¿Continuar?'):return
  if mode=='enhance':
   self.start(f'Mejorando {len(names)} parejas SPR/ACT a tamaño real...',
    lambda:enhance_input_batch(mobs,ROOT,settings,method=AUTO_METHOD,
     processing_confirmed=bool(valid),overwrite=bool(collisions),progress=lambda m:self.q.put(('progress',m))))
   return
  def job():
   results=[];errors=[{'mob':spr.stem,'error':'Falta ACT correspondiente en ENTRADA.'} for spr,act in mobs if not act]
   for index,(spr,act) in enumerate(valid,1):
    try:
     progress=lambda m:self.q.put(('progress',f'[{index}/{len(valid)}] {m}'))
     result=scale_pair_to_real_height(spr,act,ROOT,settings['sizes'][spr.stem]['height_cm'],
      size_info=settings['sizes'][spr.stem],calibration=settings['calibration'],progress=progress,output_name=spr.stem,overwrite=True)
     scaling=result['scaling']
     validation=analyze_pair(result['output_spr'],result['output_act'])
     issues=[]
     if validation.get('invalid_sprite_references'):issues.append('Hay referencias SPR inválidas.')
     if validation.get('empty_actions'):issues.append(f"{len(validation['empty_actions'])} acciones vacías.")
     if validation.get('static_actions'):issues.append(f"{len(validation['static_actions'])} acciones estáticas.")
     valid_output=not validation.get('invalid_sprite_references')
     results.append({**result,'mob':spr.stem,'factor':scaling['factor'],
      'act_actions':scaling['act_actions_after'],'act_frames':scaling['act_frames_after'],
      'spr_dimensions_before':scaling['spr_dimensions_before'],'spr_dimensions_after':scaling['spr_dimensions_after'],
      'animation_validation':validation,'output_integrity':{'valid':valid_output,'issues':issues},
      'animation_complete':valid_output and not validation.get('empty_actions') and not validation.get('static_actions')})
    except Exception as exc:errors.append({'mob':spr.stem,'error':str(exc)})
   return summarize_results(results,errors,len(mobs))
  self.start(f'Escalando {len(valid)} mobs a tamaño real...',job)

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
    self.busy=False; self.progress.stop(); self.status.configure(text='Proceso finalizado con error.'); self._log('ERROR: '+res)
    self.last_report_text=self.log.get('1.0','end-1c')
    self.copy_report_btn.configure(state='normal')
    messagebox.showerror('Error',res)
   elif typ=='ok':
    self.busy=False; self.progress.stop()
    if isinstance(res,dict) and res.get('mob_preview'):
     self._show_preview(res)
     self.status.configure(text=f"Miniatura preparada: {res['mob']}.")
    elif isinstance(res,dict) and res.get('scaling') and res.get('output_spr'):
     scale=res['scaling'];name=res.get('mob') or res.get('new_mob') or Path(res['output_spr']).stem
     graphic=res.get('graphics') or {}
     msg=(f"{name}: {scale['actual_visible_height_px']:g} px visibles (objetivo {scale['target_visible_height_px']:g}).\n"
          f"{scale['act_actions_after']} acciones · {scale['act_frames_after']} fotogramas ACT conservados.\n"
          f"SPR: {res['output_spr']}\nACT: {res['output_act']}")
     if graphic:
      msg+=f"\nMétodo: {graphic['label']}\n{graphic['changed_pixels_vs_nearest']} píxeles distintos del escalado simple.\nRevisión visual pendiente."
      if graphic.get("reference_status")=="used":
       msg+=f"\nReferencia: {graphic['reference_path']}"
      elif graphic.get("reference_status")=="not_found":
       ai=graphic.get("local_ai") or {}
       if ai.get("status")=="used":
        msg+=f"\nIA local: {ai['model']} · {ai['backend']}. Sin servicios externos."
       else:
        msg+=f"\nSolo filtros: {ai.get('reason','IA no disponible')}."
     self.status.configure(text='Procesamiento terminado a tamaño real.');self._log(msg)
     messagebox.showinfo('Mejora gráfica' if graphic else 'Tamaño real',msg)
     self.refresh()
     for iid,spr,_ in self.items:
      if spr.stem==name:self.tree.set(iid,'state','VALIDADO')
    elif isinstance(res,dict) and res.get('animation_analysis'):
     report=res['report']
     msg=f"Estado: {report['animation_status']}\nAcciones: {report['action_count']} · estáticas: {len(report['static_actions'])} · vacías: {len(report['empty_actions'])} · referencias SPR inválidas: {len(report['invalid_sprite_references'])}."
     self.status.configure(text=f"Análisis terminado: {report['animation_status']}."); self._log(msg)
     for action in report['actions']:
      self._log(f"  Acción {action['action']:02d}: {action['frames']} frames, {action['unique_visual_frames']} visuales distintos" + (" · ESTÁTICA" if action['visually_static'] else "") + (" · VACÍA" if action['empty'] else ""))
     messagebox.showinfo('Diagnóstico de animación',msg+'\n\nNo se han modificado los archivos.')
    elif isinstance(res,dict) and res.get('total') is not None and res.get('results') is not None:
     msg=format_batch_summary(res)
     self.status.configure(text=msg); self._log(msg)
     for item in res.get('results',[]):
      self._log("  "+item_summary(item))
     for pending in res.get('pending_references',[]):
      label="NO ELEGIBLE" if pending.get("operation")=="graphic_enhancement" else "PENDIENTE"
      self._log(f"  {label} {pending['mob']}: {pending['error']}")
     for err in res.get('errors',[]):
      label=err.get('mob',err.get('file','?'))
      self._log(f"  ERROR {label}: {err['error']}")
     self.last_report_text=format_batch_report(res)
     self.copy_report_btn.configure(state='normal')
     messagebox.showinfo('Procesamiento masivo',msg+'\n\nPulsa COPIAR INFORME para copiar el resumen y el detalle de cada mob.')
     self.refresh()
     states={item.get('mob'):('VALIDADO' if item.get('output_integrity',{}).get('valid') else 'GENERADO') for item in res.get('results',[])}
     states.update({item['mob']:'NO ELEGIBLE' if item.get('status')=='requires_original_design' else 'PENDIENTE' for item in res.get('pending_references',[])})
     states.update({item.get('mob'):'ERROR' for item in res.get('errors',[])})
     for iid,spr,_ in self.items:
      if spr.stem in states:self.tree.set(iid,'state',states[spr.stem])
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
       self._log(f"Animación de salida: {av.get('animation_status')} · {len(av.get('static_actions',[]))} acciones estáticas · {len(av.get('empty_actions',[]))} vacías.")
     self.refresh()
    # Dejar copiable el registro de cualquier operación individual o auxiliar.
    if not (isinstance(res,dict) and res.get('total') is not None and res.get('results') is not None):
     self.last_report_text=self.log.get('1.0','end-1c')
    self.copy_report_btn.configure(state='normal')
  except queue.Empty: pass
  self.root.after(120,self.poll)
 def _log(self,msg):
  if not hasattr(self,'log'): return
  self.log.configure(state='normal'); self.log.insert('end',msg+'\n'); self.log.see('end'); self.log.configure(state='disabled')
def main():
 root=tk.Tk(); App(root); root.mainloop()
if __name__=='__main__':main()
