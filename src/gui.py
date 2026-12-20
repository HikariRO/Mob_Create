# -*- coding: utf-8 -*-
"""Dead Branch Forge - Generador de mobs y NPCs"""
from __future__ import annotations
import sys, threading, queue, subprocess, re, tempfile, shutil, urllib.request, json
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog
from PIL import Image, ImageTk
from hikariro_toolkit import process_pair
from creator import search_web_references, search_all_mob_references
from mob_builder import create_from_pngs
from animation_validator import analyze_pair
from processing_report import (summarize_results, format_batch_summary, format_batch_report,
                               item_summary, result_status, LABELS as STATUS_LABELS, animation_details)
from bulk_processor import process_all_mobs, process_new_mob, process_image_mob, process_template_at_real_size, process_template_batch, _extract_act_sequences, discover_official_templates, default_official_template
from size_scaler import scale_pair_to_real_height, load_real_size_calibration, CALIBRATION_FILE
from creator import lookup_character_height, cache_character_height
from mob_profiles import load_profiles, select_mob_template, LABELS
from visual_references import import_reference_folder, MissingVisualReference
from graphic_enhancer import (METHODS as GRAPHIC_METHODS, DEFAULT_METHOD as GRAPHIC_DEFAULT, compare_filters,
                              original_graphics_allowed, enhance_original_pair, enhance_original_batch)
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
  self.q=queue.Queue(); self.items=[]; self.frames_dir=None; self.last_reference_folder=None; self.last_report_text=''; self.busy=False; self.style(); self.ui(); self.refresh(); root.after(120,self.poll)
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
  tabs=ttk.Notebook(body); tabs.pack(fill='both',expand=True)
  self.tab_existing=tk.Frame(tabs,bg=BG); self.tab_new=tk.Frame(tabs,bg=BG); self.tab_image=tk.Frame(tabs,bg=BG)
  tabs.add(self.tab_existing,text='  MOB / NPC EXISTENTE  ')
  tabs.add(self.tab_new,text='  CREAR DESDE CERO  ')
  tabs.add(self.tab_image,text='  CREAR DESDE IMAGEN  ')
  self.existing_ui(); self.new_ui(); self.image_ui()
  activity.configure(bg='#0c1520')
  activity_header=tk.Frame(activity,bg='#152536'); activity_header.pack(fill='x')
  self.lab(activity_header,'ACTIVIDAD DEL PROCESO',10,'#75cbd0',True).pack(side='left',padx=12,pady=7)
  self.status=self.lab(activity_header,'Preparado. Selecciona un SPR/ACT o crea un mob/NPC.',9,'#b9dce4')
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
  self.log.insert('end','Listo. Las búsquedas online requieren conexión a Internet. Los archivos originales nunca se modifican.\n')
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

 def existing_ui(self):
  p=self.tab_existing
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
  self.lab(p,'El escalado conserva los originales; Nuevo desde plantilla busca por nombre y genera a tamaño real solo con una referencia válida.',9,MUTED).pack(anchor='w')

 def new_ui(self):
  p=self.tab_new
  self.lab(p,'Crear mob o NPC automáticamente',20,'white',True).pack(anchor='w',padx=28,pady=(14,6))
  self.lab(p,'Busca por nombre y articula ilustraciones originales localmente, sin IA de pago.',10,MUTED).pack(anchor='w',padx=28,pady=(0,10))
  panel=tk.Frame(p,bg=PANEL); panel.pack(fill='x',padx=28,pady=4)
  self.lab(panel,'NOMBRE DEL MOB / NPC',10,'#75cbd0',True).pack(anchor='w',padx=18,pady=(10,5))
  row=tk.Frame(panel,bg=PANEL); row.pack(fill='x',padx=18,pady=(0,10))
  self.name=tk.Entry(row,bg='#0c1520',fg=TEXT,insertbackground='white',relief='flat',font=('Segoe UI',12),width=36)
  self.name.pack(side='left',ipady=10,padx=(0,12)); self.name.insert(0,'Centinela melee')
  self.btn(row,'CREAR MOB / NPC',self.create_new,GREEN).pack(side='left')
  self.new_mode=tk.StringVar(value='illustrated')
  options=tk.Frame(panel,bg=PANEL); options.pack(fill='x',padx=18,pady=(0,8))
  tk.Radiobutton(options,text='Buscar ilustración por nombre',variable=self.new_mode,value='illustrated',
   bg=PANEL,fg=TEXT,selectcolor=PANEL2,activebackground=PANEL,activeforeground=TEXT).pack(side='left',padx=(0,18))
  tk.Radiobutton(options,text='Diseño original procedural',variable=self.new_mode,value='procedural',
   bg=PANEL,fg=TEXT,selectcolor=PANEL2,activebackground=PANEL,activeforeground=TEXT).pack(side='left')
  self.new_refresh=tk.BooleanVar(value=False)
  tk.Checkbutton(panel,text='Actualizar referencias online',variable=self.new_refresh,bg=PANEL,fg=TEXT,selectcolor=PANEL2,activebackground=PANEL).pack(anchor='w',padx=18,pady=(0,8))
  self.lab(p,'Se conservan los tamaños y la estructura ACT. La búsqueda por nombre deja pendientes los mobs sin referencia válida.',9,MUTED).pack(anchor='w',padx=28,pady=8)


 def image_ui(self):
  """Importación visual explícita y generación con el motor compartido."""
  p=self.tab_image
  self.lab(p,'Crear personaje desde una imagen',20,'white',True).pack(anchor='w',padx=28,pady=(14,6))
  self.lab(p,'Importa una ilustración propia aislada (PNG transparente recomendado). Las vistas no observadas se aproximan.',10,MUTED).pack(anchor='w',padx=28,pady=(0,12))
  panel=tk.Frame(p,bg=PANEL); panel.pack(fill='x',padx=28,pady=4)
  self.lab(panel,'NOMBRE DEL MOB / NPC',10,'#75cbd0',True).pack(anchor='w',padx=18,pady=(12,5))
  self.image_name=tk.Entry(panel,bg=BG,fg=TEXT,insertbackground='white',relief='flat',font=('Segoe UI',11))
  self.image_name.pack(fill='x',padx=18,pady=(0,8),ipady=7)
  self.lab(panel,'ORIGEN DE LA IMAGEN',10,'#75cbd0',True).pack(anchor='w',padx=18,pady=(12,8))
  self.image_source=tk.StringVar(value='pc')
  options=tk.Frame(panel,bg=PANEL); options.pack(fill='x',padx=18,pady=(0,10))
  tk.Radiobutton(options,text='Importar desde el PC',variable=self.image_source,value='pc',
   command=self._update_image_source,bg=PANEL,fg=TEXT,selectcolor=PANEL2,activebackground=PANEL,
   activeforeground=TEXT,font=('Segoe UI',10)).pack(side='left',padx=(0,24))
  tk.Radiobutton(options,text='Importar mediante URL',variable=self.image_source,value='url',
   command=self._update_image_source,bg=PANEL,fg=TEXT,selectcolor=PANEL2,activebackground=PANEL,
   activeforeground=TEXT,font=('Segoe UI',10)).pack(side='left')
  self.image_input=tk.Entry(panel,bg='#0c1520',fg=TEXT,insertbackground='white',relief='flat',
   font=('Segoe UI',11))
  self.image_input.pack(fill='x',padx=18,pady=(0,10),ipady=9)
  self.image_browse=self.btn(panel,'SELECCIONAR IMAGEN',self.select_image_file,'#456078')
  self.image_browse.pack(anchor='w',padx=18,pady=(0,14))
  self.image_authorized=tk.BooleanVar(value=False)
  tk.Checkbutton(panel,text='Confirmo que puedo utilizar y adaptar esta imagen',variable=self.image_authorized,
   bg=PANEL,fg=TEXT,selectcolor=PANEL2,activebackground=PANEL).pack(anchor='w',padx=18,pady=(0,10))
  actions=tk.Frame(p,bg=BG); actions.pack(anchor='w',padx=28,pady=(8,0))
  self.image_generate_btn=self.btn(actions,'GENERAR SPR/ACT A TAMAÑO REAL',self.create_image,GREEN)
  self.image_generate_btn.pack(side='left',padx=(0,10))
  self.btn(actions,'IMPORTAR CARPETA DE REFERENCIAS',self.import_image_folder,'#456078').pack(side='left',padx=(0,10))
  self.btn(actions,'GENERAR LOTE DESDE REFERENCIAS',self.generate_reference_batch,TEAL).pack(side='left')
  self.lab(p,'La imagen autorizada se guarda para reutilizarla en el modo referencia gráfica. Una sola vista no produce perspectivas nuevas reales.',9,MUTED).pack(anchor='w',padx=28,pady=(8,0))
  self._update_image_source()

 def import_image_folder(self):
  if self.busy:return
  names=[spr.stem for _,spr,act in self.items if act]
  if not names:
   messagebox.showinfo('Sin parejas SPR/ACT','Añade las parejas a ENTRADA antes de importar sus referencias.');return
  folder=filedialog.askdirectory(title='Selecciona la carpeta de imágenes propias o autorizadas')
  if not folder:return
  if not messagebox.askyesno('Importar referencias',
   f'Se asociarán imágenes por nombre, alias o ID a los {len(names)} mobs de ENTRADA. '
   'Confirma que puedes utilizar y adaptar todas las imágenes de la carpeta. '
   'Las coincidencias reemplazarán la referencia activa anterior; no se modificarán los SPR/ACT. ¿Continuar?'):return
  self.start('Importando referencias desde la carpeta...',lambda:import_reference_folder(
    names,ROOT,folder,True,progress=lambda m:self.q.put(('progress',m))))

 def _update_image_source(self):
  source=self.image_source.get()
  self.image_input.configure(state='normal')
  self.image_input.delete(0,'end')
  if source=='pc':
   self.image_input.configure(state='disabled')
   self.image_browse.configure(state='normal')
  else:
   self.image_input.configure(state='normal')
   self.image_input.insert(0,'https://')
   self.image_browse.configure(state='disabled')

 def select_image_file(self):
  path=filedialog.askopenfilename(title='Selecciona una imagen de referencia',
   filetypes=[('Imágenes','*.png *.jpg *.jpeg *.bmp *.gif *.webp *.tif *.tiff'),('Todos los archivos','*.*')])
  if path:
   self.image_source.set('pc')
   self._update_image_source()
   self.image_input.configure(state='normal')
   self.image_input.insert(0,path)
   self.image_input.configure(state='disabled')

 def create_new(self):
  name=self.name.get().strip()
  if not name:
   messagebox.showinfo('Nombre necesario','Escribe el nombre del mob o personaje.')
   return
  selection=self.choose_template_for_mob(name)
  if not selection:return
  official_template=selection["pair"]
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
  generation_mode=self.new_mode.get()
  variant=0
  if generation_mode=='procedural' and collision:
   previous=self.previous_design_variant(name,'PREPARACION',base)
   if previous is not None:
    variant=self.choose_design_variant(name,previous,replace_output=overwrite)
    if variant is None:return
  force_refresh=self.new_refresh.get() if generation_mode in ('illustrated','references') else False
  settings=self.real_size_settings([name],force_refresh=force_refresh,offline=generation_mode!='references')
  if not settings:return
  self.start(f'Generando {name} a tamaño real ({generation_mode})...',
    lambda:process_new_mob(name,ROOT,progress=lambda m:self.q.put(('progress',m)),overwrite=overwrite,
     output_name=output_name,official_template_pair=official_template,force_refresh=force_refresh,
     size_info=settings['sizes'][name],calibration=settings['calibration'],classification=selection,
     generation_mode=generation_mode,variant=variant,online_guidance=generation_mode in ('procedural','illustrated')))

 def create_image(self):
  name=self.image_name.get().strip()
  source=self.image_input.get().strip()
  source_type=self.image_source.get()
  authorized=self.image_authorized.get()
  if not name or not source or source=='https://':
   messagebox.showwarning('Referencia necesaria','Introduce el nombre y selecciona una imagen.');return
  if not authorized:
   messagebox.showwarning('Permiso necesario','Confirma que puedes utilizar y adaptar la imagen.');return
  selection=self.choose_template_for_mob(name)
  if not selection:return
  settings=self.real_size_settings([name])
  if not settings:return
  base=re.sub(r'[^A-Za-z0-9_-]+','_',name).strip('_')+'_NEW'
  overwrite=any((OUT_DIR/f'{base}.{ext}').exists() for ext in ('spr','act'))
  if overwrite and not messagebox.askyesno('Sobrescribir salida',f'Ya existe {base} en RESULTADOS. ¿Reemplazarla?'):return
  self.start(f'Importando imagen de {name} y generando a tamaño real...',
    lambda:process_image_mob(name,ROOT,source,source_type,authorized,
     settings['sizes'][name],settings['calibration'],selection['pair'],classification=selection,
     overwrite=overwrite,progress=lambda m:self.q.put(('progress',m))))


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

 def _show_graphic_comparison(self,res):
  """Comparar filtros sobre la misma celda, sin persistir imágenes de prueba."""
  spr,act=Path(res['spr']),Path(res['act'])
  win=tk.Toplevel(self.root);win.title('Mejora gráfica · '+res['mob']);win.configure(bg=PANEL);win.resizable(False,False)
  self.lab(win,'Comparación de la misma celda SPR',14,'white',True).pack(anchor='w',padx=16,pady=(14,4))
  self.lab(win,'Misma escala de comparación; paleta y transparencia conservadas.',9,MUTED).pack(anchor='w',padx=16,pady=(0,12))
  row=tk.Frame(win,bg=PANEL);row.pack(padx=12)
  selected=tk.StringVar(value=GRAPHIC_DEFAULT)
  allowed=original_graphics_allowed(spr.stem,ROOT)
  for method,im in res['images'].items():
   col=tk.Frame(row,bg=PANEL);col.pack(side='left',padx=4)
   board=Image.new('RGBA',(184,184),(30,45,59,255))
   bbox=im.getchannel('A').getbbox()
   sprite=im.crop(bbox) if bbox else im
   zoom=min(4,152/max(sprite.size))
   sprite=sprite.resize((max(1,round(sprite.width*zoom)),max(1,round(sprite.height*zoom))),Image.Resampling.NEAREST)
   board.alpha_composite(sprite,((184-sprite.width)//2,(184-sprite.height)//2))
   photo=ImageTk.PhotoImage(board);label=tk.Label(col,image=photo,bg=PANEL,bd=0);label.image=photo;label.pack()
   tk.Radiobutton(col,text=GRAPHIC_METHODS[method],variable=selected,value=method,bg=PANEL,fg=TEXT,selectcolor=PANEL2,
                  activebackground=PANEL,activeforeground=TEXT,state='normal' if allowed else 'disabled').pack(pady=(6,2))
   self.lab(col,f"{res['metrics'][method]['changed_pixels_vs_nearest']} píxeles distintos del 2x",9,MUTED).pack(pady=(0,8))
  self.lab(win,f"Acción {res['action']} · frame {res['frame']} · vista de celda, no reconstrucción de animación",9,MUTED).pack(padx=16,pady=(3,8))
  def export():
   method=selected.get();win.destroy()
   if not messagebox.askyesno('Diseño propio','¿Confirmas que es un diseño original propio? No se exportan personajes de juegos existentes.'):return
   settings=self.real_size_settings([spr.stem],offline=True)
   if not settings:return
   collision=any((OUT_DIR/f'{spr.stem}.{ext}').exists() for ext in ('spr','act'))
   if collision and not messagebox.askyesno('Sobrescribir salida','¿Reemplazar la salida anterior si la mejora se valida? ENTRADA no cambia.'):return
   self.start(f'Mejorando {spr.stem} a tamaño real...',lambda:enhance_original_pair(
    spr,act,ROOT,settings['sizes'][spr.stem],settings['calibration'],method=method,original_confirmed=True,
    overwrite=collision,progress=lambda m:self.q.put(('progress',m))))
  if allowed:self.btn(win,'APLICAR MEJORA A DISEÑO PROPIO',export,GREEN).pack(fill='x',padx=16,pady=(2,6))
  else:self.lab(win,'Personaje de juego reconocido: comparación visual en pantalla, sin exportación.',9,MUTED).pack(padx=12,pady=4)
  tk.Button(win,text='Cerrar',command=win.destroy,bg=PANEL2,fg=TEXT,relief='flat').pack(fill='x',padx=16,pady=(2,12))

 def choose_graphic_method(self):
  win=tk.Toplevel(self.root);win.title('Filtro gráfico del lote');win.configure(bg=PANEL);win.resizable(False,False);win.transient(self.root);win.grab_set()
  choice=tk.StringVar(value='')
  self.lab(win,'Selecciona un filtro para los diseños originales propios',12,'white',True).pack(padx=16,pady=(12,8))
  def finish(value):choice.set(value);win.destroy()
  for method,label in GRAPHIC_METHODS.items():
   self.btn(win,label,lambda value=method:finish(value),TEAL if method==GRAPHIC_DEFAULT else '#456078').pack(fill='x',padx=14,pady=4)
  tk.Button(win,text='Cancelar',command=lambda:finish(''),bg=PANEL2,fg=TEXT,relief='flat').pack(fill='x',padx=14,pady=(4,12))
  win.wait_window()
  return choice.get()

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
 def previous_design_variant(self,name,project_folder,output_name):
  """Variante de la última generación procedural válida de esta salida."""
  folder=re.sub(r'[^A-Za-z0-9_-]+','_',name).strip('_') or 'mob'
  try:
   reports=sorted((ROOT/'PROYECTOS'/folder/project_folder/'EJECUCIONES').glob('*/PROCESAMIENTO_PROCEDURAL.json'),
                  key=lambda p:p.stat().st_mtime_ns,reverse=True)
  except OSError:
   return None
  for path in reports:
   try:
    report=json.loads(path.read_text(encoding='utf-8'))
    if not report.get('output_integrity',{}).get('valid'):continue
    if Path(report.get('output_spr','')).stem!=output_name:continue
    variant=report.get('procedural_design',{}).get('variant')
    if type(variant) is int and 0<=variant<=999999:return variant
   except (OSError,ValueError,TypeError,AttributeError):
    continue
  return None

 def choose_design_variant(self,name,previous,replace_output=True):
  """Decisión explícita al regenerar: no expone la semilla al usuario."""
  win=tk.Toplevel(self.root); win.title('Diseño existente'); win.configure(bg=PANEL); win.resizable(False,False); win.transient(self.root); win.grab_set()
  choice=tk.StringVar(value='')
  self.lab(win,'¿Qué diseño quieres generar?',13,'white',True).pack(anchor='w',padx=18,pady=(16,8))
  self.lab(win,f'{name} ya tiene un diseño original.',10,MUTED).pack(anchor='w',padx=18,pady=(0,4))
  self.lab(win,'Esta elección solo afecta al generador de diseños originales.',9,MUTED).pack(anchor='w',padx=18,pady=(0,4))
  if replace_output:
   self.lab(win,'Se reemplazará la salida en RESULTADOS, no los originales de ENTRADA.',9,MUTED).pack(anchor='w',padx=18,pady=(0,8))
  row=tk.Frame(win,bg=PANEL); row.pack(fill='x',padx=12,pady=(0,8))
  def finish(value):
   choice.set(value); win.destroy()
  self.btn(row,'GENERAR DISEÑO ALTERNATIVO',lambda:finish('alternative'),TEAL).pack(fill='x',padx=6,pady=4)
  self.btn(row,'REPETIR DISEÑO',lambda:finish('repeat'),'#456078').pack(fill='x',padx=6,pady=4)
  tk.Button(win,text='Cancelar',command=lambda:finish(''),bg=PANEL2,fg=TEXT,relief='flat').pack(fill='x',padx=18,pady=(0,14))
  win.wait_window()
  if choice.get()=='alternative':return (previous+1)%1000000
  if choice.get()=='repeat':return previous
  return None

 def choose_operation(self):
  win=tk.Toplevel(self.root); win.title('Tipo de operación'); win.configure(bg=PANEL); win.resizable(False,False); win.transient(self.root); win.grab_set()
  choice=tk.StringVar(value='')
  self.lab(win,'¿Qué operación quieres aplicar?',13,'white',True).pack(anchor='w',padx=18,pady=(16,10))
  self.lab(win,'Tamaño real ajusta la escala. Mejora gráfica compara filtros locales. Nuevo desde plantilla busca por nombre.',9,MUTED).pack(anchor='w',padx=18,pady=(0,12))
  row=tk.Frame(win,bg=PANEL); row.pack(fill='x',padx=12,pady=(0,8))
  def finish(value):
   choice.set(value); win.destroy()
  self.btn(row,'ESCALADO 2X',lambda:finish('2x'),'#456078').pack(fill='x',padx=6,pady=4)
  self.btn(row,'TAMAÑO REAL',lambda:finish('real'),GREEN).pack(fill='x',padx=6,pady=4)
  self.btn(row,'MEJORA GRÁFICA',lambda:finish('graphics'),TEAL).pack(fill='x',padx=6,pady=4)
  self.btn(row,'NUEVO DESDE PLANTILLA',lambda:finish('template'),TEAL).pack(fill='x',padx=6,pady=4)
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

 def choose_template_for_mob(self,name):
  try:
   detected=select_mob_template(name,discover_official_templates(ROOT),load_profiles(ROOT))
  except (ValueError,OSError,KeyError,TypeError) as exc:
   self._log(str(exc))
   pair=self.choose_official_template()
   return {'pair':pair,'source':'manual','confidence':'explicit'} if pair else None
  self._log(f"{name}: {LABELS.get(detected['archetype'],detected['archetype'] or 'Perfil personalizado')} → {detected['template']} ({detected['confidence']}).")
  choice=messagebox.askyesnocancel('Plantilla automática',f"{name}: {LABELS.get(detected['archetype'],detected['archetype'] or 'Perfil personalizado')} → {detected['template']}.\n\nSí: usar la detección automática.\nNo: elegir otra plantilla manualmente.\nCancelar: detener.")
  if choice is None:return None
  if choice:return detected
  pair=self.choose_official_template(default_archetype=detected['archetype'] or 'melee')
  return {'pair':pair,'source':'manual','confidence':'explicit'} if pair else None

 def choose_official_template(self, default_archetype="melee"):
  """Permite elegir plantilla y preselecciona la adecuada al arquetipo."""
  templates=[item for item in discover_official_templates(ROOT) if not item.get('error')]
  if not templates:
   messagebox.showerror('Sin plantillas oficiales','No se han encontrado parejas SPR/ACT válidas en PLANTILLAS_MOB o PLANTILLAS_NPC.')
   return None
  win=tk.Toplevel(self.root); win.title('Plantilla oficial de animación'); win.configure(bg=PANEL)
  win.geometry('590x490'); win.resizable(False,False); win.transient(self.root); win.grab_set()
  selected={'pair':None}
  self.lab(win,'Selecciona el patrón de movimiento del mob',12,'white',True).pack(anchor='w',padx=16,pady=(14,6))
  self.lab(win,'La selección predeterminada cambia según el tipo de locomoción/ataque. Puedes sustituirla manualmente.',9,MUTED).pack(anchor='w',padx=16,pady=(0,10))
  archetypes={
   'Cuerpo a cuerpo — Raydric':'melee',
   'Ataque a distancia — Raydric Archer':'ranged',
   'Saltos / slime — Poporing':'jumping',
   'Terrestre / cuadrúpedo — Cramp':'quadruped',
   'Volador — Creamy':'flying',
   'Flotante — Crystal':'floating',
   'Elegir plantilla manualmente':'manual',
  }
  reverse={value:key for key,value in archetypes.items()}
  archetype_var=tk.StringVar(value=reverse.get(default_archetype,reverse['melee']))
  selector=tk.Frame(win,bg=PANEL); selector.pack(fill='x',padx=16,pady=(0,8))
  self.lab(selector,'Arquetipo:',9,MUTED,True).pack(side='left',padx=(0,8))
  combo=ttk.Combobox(selector,textvariable=archetype_var,values=list(archetypes),state='readonly',width=39)
  combo.pack(side='left',fill='x',expand=True)
  default_label=tk.Label(win,text='',bg=PANEL,fg='#a9d8d8',font=('Segoe UI',9,'bold'),anchor='w')
  default_label.pack(fill='x',padx=16,pady=(0,6))
  rows=sorted(templates,key=lambda value:(value.get('type')!='MOB',value['name'].casefold()))
  listing=tk.Listbox(win,bg='#0c1520',fg=TEXT,selectbackground=TEAL,selectforeground='white',
   relief='flat',bd=0,font=('Segoe UI',10),height=12,exportselection=False)
  for item in rows:
   label=f"[{item.get('type','MOB')}] {item['name']} — {item.get('spr_frames','?')} SPR · {item['actions']} acciones · {item['total_frames']} frames ACT"
   listing.insert('end',label)
  listing.pack(fill='both',expand=True,padx=16,pady=8)
  note=tk.Label(win,text='La plantilla aporta cupos SPR, acciones, fotogramas e intervalos ACT. El motor articula la ilustración o un diseño original local. Las vistas no observadas son aproximadas; no copia las imágenes de la plantilla.',wraplength=550,justify='left',bg=PANEL,fg=MUTED,font=('Segoe UI',9))
  note.pack(fill='x',padx=16,pady=6)
  def apply_default(*_):
   archetype=archetypes[archetype_var.get()]
   if archetype=='manual':
    listing.selection_clear(0,'end')
    default_label.configure(text='Selección manual: elige una plantilla de la lista.')
    return
   item=default_official_template(templates,archetype)
   listing.selection_clear(0,'end')
   if item is None:
    default_label.configure(text='No se encontró la plantilla predeterminada requerida. Elige otra manualmente.',fg='#e0b46a')
    return
   index=next((i for i,row in enumerate(rows) if row['spr']==item['spr'] and row['act']==item['act']),None)
   if index is None:
    default_label.configure(text='No se pudo localizar la plantilla predeterminada. Elige otra manualmente.',fg='#e0b46a')
    return
   listing.selection_set(index); listing.activate(index); listing.see(index)
   default_label.configure(text=f"Predeterminada: {item['name']} ({item['actions']} acciones · {item['total_frames']} frames). Puedes cambiarla en la lista.")
  combo.bind('<<ComboboxSelected>>',apply_default)
  apply_default()
  buttons=tk.Frame(win,bg=PANEL); buttons.pack(fill='x',padx=16,pady=(4,14))
  def accept():
   selection=listing.curselection()
   if not selection:
    messagebox.showwarning('Plantilla necesaria','Selecciona una plantilla válida antes de continuar.',parent=win)
    return
   item=rows[selection[0]]
   selected['pair']=(item['spr'],item['act'])
   win.destroy()
  self.btn(buttons,'Usar esta plantilla',accept,TEAL).pack(side='left')
  tk.Button(buttons,text='Cancelar',command=win.destroy,bg=PANEL2,fg=TEXT,relief='flat').pack(side='right',ipadx=12,ipady=7)
  win.wait_window()
  return selected['pair']
 def one(self):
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
  elif mode=='graphics':
   self.start(f'Comparando filtros de {spr.stem}...',lambda:{**compare_filters(spr,act),'spr':str(spr),'act':str(act)})
  elif mode in ('real','template'):
   is_template=mode=='template'
   selection=self.choose_template_for_mob(spr.stem) if is_template else None
   if is_template and not selection:return
   settings=self.real_size_settings([spr.stem],force_refresh=False,offline=is_template)
   if not settings:return
   name=spr.stem
   overwrite=any((OUT_DIR/f'{name}.{ext}').exists() for ext in ('spr','act'))
   variant=0
   if overwrite and not messagebox.askyesno('Sobrescribir salida',f'Ya existe {name} en RESULTADOS. ¿Reemplazarla si se encuentra una referencia válida? Los archivos previos se conservan si queda pendiente.'):return
   if mode=='real':
    self.start(f'Escalando {spr.stem} según su altura física...',lambda:scale_pair_to_real_height(
     spr,act,ROOT,settings['sizes'][spr.stem]['height_cm'],
     size_info=settings['sizes'][spr.stem],calibration=settings['calibration'],
     progress=lambda m:self.q.put(('progress',m)),output_name=name,overwrite=overwrite))
   else:
    self.start(f'Generando {spr.stem} desde plantilla a tamaño real...',lambda:process_template_at_real_size(
     spr,act,ROOT,settings['sizes'][name],settings['calibration'],
     progress=lambda m:self.q.put(('progress',m)),overwrite=overwrite,
     official_template_pair=selection['pair'],classification=selection,force_refresh=False,
     generation_mode='illustrated',variant=variant,online_guidance=True))

 def all(self):
  if not self.items:
   messagebox.showinfo('Sin mobs','No se han detectado archivos SPR en ENTRADA.');return
  mode=self.choose_operation()
  if mode:self.process_batch(mode)

 def generate_reference_batch(self):
  # El modo de referencias se ofrece solo en las pestañas de creación.
  self.process_batch('template_reference')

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
  if mode=='graphics':
   names=[spr.stem for spr,act in valid if original_graphics_allowed(spr.stem,ROOT)]
   method=GRAPHIC_DEFAULT
   if names:
    method=self.choose_graphic_method()
    if not method:return
    if not messagebox.askyesno('Mejora gráfica de diseños propios',f'¿Confirmas que los {len(names)} diseños elegibles son originales propios? Los personajes de juegos conocidos quedan pendientes.'):return
    settings=self.real_size_settings(names,offline=True)
    if not settings:return
    collisions=[name for name in names if any((OUT_DIR/f'{name}.{ext}').exists() for ext in ('spr','act'))]
    if collisions and not messagebox.askyesno('Salidas existentes',f'¿Reemplazar las {len(collisions)} salidas que se validen correctamente?'):return
   else:
    settings={'sizes':{},'calibration':load_real_size_calibration(ROOT)}
   self.start(f'Mejora gráfica: {len(names)} diseños elegibles de {len(mobs)}...',lambda:enhance_original_batch(
    mobs,ROOT,settings,method=method,original_confirmed=bool(names),overwrite=True,
    progress=lambda m:self.q.put(('progress',m))))
   return
  if mode not in ('real','template','template_reference'):return
  is_template=mode!='real'
  generation_mode='illustrated' if mode=='template' else 'references'
  # Para el lote de plantilla no preguntar por alturas de criaturas que no
  # puedan clasificarse. Se informan como error al procesar cada pareja.
  if is_template:
   try:
    templates=discover_official_templates(ROOT)
    profiles=load_profiles(ROOT)
   except (OSError,ValueError,TypeError,KeyError) as exc:
    messagebox.showerror('Perfiles de mobs',str(exc));return
   names=[]
   for spr,act in valid:
    try:
     select_mob_template(spr.stem,templates,profiles)
     names.append(spr.stem)
    except ValueError as exc:
     self._log(str(exc))
   detail=('Se buscarán ilustraciones originales por nombre y alias. Los mobs sin coincidencia apta quedarán pendientes; no se generarán sustitutos.' if mode=='template' else
           'Se buscarán imágenes reutilizables o importadas; los mobs sin referencia quedarán pendientes.')
   if not messagebox.askyesno('Generación automática desde plantilla',
    f'Se procesarán {len(names)} mobs con su plantilla individual y la escala común de tamaño real. {detail} ¿Continuar?'):return
  else:
   names=[spr.stem for spr,act in valid]
  settings=self.real_size_settings(names,force_refresh=False,offline=mode=='template')
  if not settings:return
  collisions=[spr.stem for spr,act in valid if any((OUT_DIR/f'{spr.stem}.{ext}').exists() for ext in ('spr','act'))]
  if collisions and not messagebox.askyesno('Salidas existentes',f'Hay {len(collisions)} salidas existentes. Solo se reemplazarán las que se generen correctamente. ¿Continuar?'):return
  if is_template:
   self.start(f'Generando {len(names)} mobs desde plantilla a tamaño real...',
    lambda:process_template_batch(mobs,ROOT,progress=lambda m:self.q.put(('progress',m)),overwrite=True,
     size_settings=settings,force_refresh=False,generation_mode=generation_mode,variant=0,online_guidance=mode=='template'))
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
   except MissingVisualReference as e:self.q.put(('reference_pending',{'name':e.name,'message':str(e),'queries':e.queries,'manifest':e.manifest,'reason':e.reason}))
   except Exception as e:self.q.put(('error',str(e)))
  threading.Thread(target=work,daemon=True).start()
 def poll(self):
  try:
   typ,res=self.q.get_nowait()
   if typ=='progress':
    self.status.configure(text=res); self._log(res)
   elif typ=='reference_pending':
    self.busy=False; self.progress.stop(); self.status.configure(text='Pendiente de referencia; sin sustituir el mob.')
    msg=res['message']+'\nLas salidas anteriores permanecen intactas.'
    if res.get('queries'):msg+='\nBúsquedas: '+', '.join(res['queries'])
    if res.get('manifest'):msg+='\nInforme: '+res['manifest']
    if res.get('reason'):msg+='\nMotivo: '+str(res['reason'])
    self._log(msg);self.last_report_text=msg;self.copy_report_btn.configure(state='normal')
    for iid,spr,_ in self.items:
     if spr.stem==res.get('name'):self.tree.set(iid,'state','PENDIENTE REF.')
    messagebox.showwarning('Referencia pendiente',msg)
   elif typ=='error':
    self.busy=False; self.progress.stop(); self.status.configure(text='Proceso finalizado con error.'); self._log('ERROR: '+res)
    self.last_report_text=self.log.get('1.0','end-1c')
    self.copy_report_btn.configure(state='normal')
    messagebox.showerror('Error',res)
   elif typ=='ok':
    self.busy=False; self.progress.stop()
    if isinstance(res,dict) and res.get('graphic_preview'):
     self.status.configure(text=f"Comparación de filtros: {res['mob']}.");self._show_graphic_comparison(res)
    elif isinstance(res,dict) and res.get('mob_preview'):
     self._show_preview(res)
     self.status.configure(text=f"Miniatura preparada: {res['mob']}.")
    elif isinstance(res,dict) and res.get('reference_import'):
     msg=f"Referencias importadas: {len(res['imported'])}/{res['total_mobs']}. Pendientes: {len(res['pending'])}."
     self.status.configure(text=msg); self._log(msg)
     for item in res['pending']:
      self._log(f"  PENDIENTE {item['mob']}: {item['error']}")
     messagebox.showinfo('Importación de referencias',msg+'\n\nEn CREAR DESDE IMAGEN pulsa GENERAR LOTE DESDE REFERENCIAS para generar con las imágenes importadas. Pulsa COPIAR INFORME para revisar los pendientes.')
    elif isinstance(res,dict) and res.get('new_mob'):
     scale=res.get('scaling',{})
     lookup=scale.get('size_lookup',{})
     scale_msg=(f"Altura encontrada: {scale.get('target_height_cm')} cm · factor aplicado: {scale.get('factor')}x · fuente: {lookup.get('source','—')} · figura visible: {scale.get('actual_visible_height_px')} px (objetivo {scale.get('target_visible_height_px')} px)." if scale else '')
     template=res.get('template_structure') or {}
     animation_msg=STATUS_LABELS[result_status(res)]
     details=animation_details(res)
     if details:animation_msg+='\n'+details
     template_msg=(f"Plantilla: {Path(template.get('source_spr','')).stem} · {template.get('output_indexed_sprites','?')} SPR indexadas + {template.get('output_rgba_sprites','?')} RGBA · {template.get('output_act_actions')} acciones · {template.get('output_act_frames','?')} frames ACT. Límite SPR: {template.get('source_indexed_sprites',0)+template.get('source_rgba_sprites',0)}. Tiempos ACT exactos: {'sí' if template.get('exact_act_counts') else 'sin verificar'}. SPR: {template.get('spr_bytes',0)/1024:.1f} KiB. Revisar movimiento en el cliente." if template else '')
     design=res.get('procedural_design') or {}
     graphics=res.get('graphics') or {}
     rig=res.get('illustration_rig') or {}
     design_msg=(f"Diseño original: {design['family']} · {design['palette_name']} · variante {design['variant']}.\nVistas: {res.get('preview_path','—')}" if design else f"Referencias: {res.get('reference_folder','—')}")
     if design:
      profile=design.get('visual_profile') or {}
      web=res.get('web_guidance') or {}
      if profile:design_msg+=f"\nPerfil: {profile.get('tone')} · {profile.get('shape')} · masa {profile.get('mass')}."
      design_msg+="\nInspiración web: "+("aplicada" if web.get('status')=='used' else "no disponible; generación local")
     if rig:
      design_msg=f"Ilustración articulada: {len(rig['parts'])} zonas · 1 vista observada, 7 aproximadas.\nVistas: {res.get('preview_path','—')}\nRig: {res.get('rig_preview_path','—')}"
     search=res.get('illustration_search') or {}
     if search.get('used') and search.get('generic_reference'):design_msg+="\nConcepto independiente: "+str(search.get('query',''))
     if search and not search.get('used'):design_msg+="\nIlustración no aplicada: "+str(search.get('reason') or search.get('status'))
     if graphics:design_msg=f"Mejora gráfica: {graphics['label']} · {graphics['cells']} celdas, {graphics['changed_pixels_vs_nearest']} píxeles distintos del 2x · paleta y alfa conservadas.\nInforme: {res.get('generation_report_path','—')}"
     msg=f"Personaje {res['new_mob']} creado. Frames: {res.get('act_frames', res.get('source_pngs', 0))}.\n{scale_msg}\n{template_msg}\n{animation_msg}\nSPR: {res['output_spr']}\nACT: {res['output_act']}\n{design_msg}"
     self.status.configure(text='SPR + ACT generados; revisa el estado de animación indicado.'); self._log(msg)
     messagebox.showinfo('Mob / NPC creado',msg+'\n\nEl SPR contiene frames indexados con imágenes y transparencia. La validación es estructural; comprueba el resultado en el cliente Ragnarok Online antes de distribuirlo.')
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
      self._log(f"  PENDIENTE {pending['mob']}: {pending['error']}")
     for err in res.get('errors',[]):
      label=err.get('mob',err.get('file','?'))
      self._log(f"  ERROR {label}: {err['error']}")
     self.last_report_text=format_batch_report(res)
     self.copy_report_btn.configure(state='normal')
     messagebox.showinfo('Procesamiento masivo',msg+'\n\nPulsa COPIAR INFORME para copiar el resumen y el detalle de cada mob.')
     self.refresh()
     states={item.get('mob'):('VALIDADO' if item.get('output_integrity',{}).get('valid') else 'GENERADO') for item in res.get('results',[])}
     states.update({item['mob']:'PENDIENTE REF.' for item in res.get('pending_references',[])})
     states.update({item.get('mob'):'ERROR' for item in res.get('errors',[])})
     for iid,spr,_ in self.items:
      if spr.stem in states:self.tree.set(iid,'state',states[spr.stem])
    elif isinstance(res,dict) and res.get('searched') is not None:
     msg=(f"Lote terminado: {res['searched']} mobs revisados; {res['successful']} con referencias; "
          f"{res['empty']} sin resultados; {res['references']} imágenes descargadas; "
          f"{len(res['errors'])} errores.")
     self.status.configure(text=msg); self._log(msg)
     for error in res.get('errors',[]): self._log(f"  {error['name']}: {error['error']}")
     messagebox.showinfo('Búsqueda de todos los mobs',msg)
    elif isinstance(res,dict) and res.get('reference_count') is not None:
     msg=f"Referencias encontradas para {res['name']}: {res['reference_count']} imagen(es).\nCarpeta: {res['reference_folder']}\nÍndice: {res['manifest']}\n\nSon referencias visuales; no se han sustituido los sprites ni modificado los archivos originales."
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
