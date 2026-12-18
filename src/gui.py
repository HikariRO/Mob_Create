# -*- coding: utf-8 -*-
"""HikariRO Automatic Mob Creator 6.2"""
from __future__ import annotations
import sys, threading, queue, subprocess, re
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from PIL import Image, ImageTk
from hikariro_toolkit import process_pair, read_spr, indexed_image
from creator import fetch_pokemon
from mob_builder import discover_templates, create_from_template

ROOT=Path(__file__).resolve().parent.parent
IN_DIR=ROOT/'ENTRADA'; OUT_DIR=ROOT/'RESULTADOS'; PROJECT_DIR=ROOT/'PROYECTOS'; REF_DIR=ROOT/'REFERENCIAS'
BG='#0c1520'; PANEL='#152536'; PANEL2='#1c3043'; TEAL='#168b91'; TEXT='#edf5fa'; MUTED='#9bb0bf'; GREEN='#27835f'; GOLD='#c49a46'
class App:
 def __init__(self,root):
  self.root=root; root.title('HikariRO | Automatic Mob Creator 6.2'); root.geometry('1040x760'); root.minsize(900,680); root.configure(bg=BG)
  self.q=queue.Queue(); self.items=[]; self.template_items=[]; self.frames_dir=None; self.last_reference_folder=None; self.busy=False; self.style(); self.ui(); self.refresh(); root.after(120,self.poll)
 def style(self):
  s=ttk.Style(); s.theme_use('clam'); s.configure('Treeview',background=PANEL,foreground=TEXT,fieldbackground=PANEL,rowheight=29,borderwidth=0,font=('Segoe UI',10)); s.configure('Treeview.Heading',background=PANEL2,foreground=TEXT,font=('Segoe UI',9,'bold'),relief='flat'); s.map('Treeview',background=[('selected',TEAL)],foreground=[('selected','white')]); s.configure('Horizontal.TProgressbar',troughcolor=PANEL2,background=TEAL,bordercolor=PANEL2)
 def btn(self,p,t,fn,color=TEAL): return tk.Button(p,text=t,command=fn,bg=color,fg='white',activebackground='#249da2',activeforeground='white',relief='flat',bd=0,cursor='hand2',font=('Segoe UI',10,'bold'),padx=14,pady=10)
 def lab(self,p,t,size=10,color=TEXT,bold=False): return tk.Label(p,text=t,bg=p.cget('bg'),fg=color,font=('Segoe UI',size,'bold' if bold else 'normal'))
 def ui(self):
  h=tk.Frame(self.root,bg='#123d52',height=104); h.pack(fill='x'); h.pack_propagate(False); self.lab(h,'HIKARIRO',24,'white',True).pack(anchor='w',padx=26,pady=(15,0)); self.lab(h,'AUTOMATIC MOB CREATOR 6.2  •  PLANTILLAS SPR/ACT',10,'#b9dce4',True).pack(anchor='w',padx=29)
  body=tk.Frame(self.root,bg=BG); body.pack(fill='both',expand=True,padx=22,pady=18)
  tabs=ttk.Notebook(body); tabs.pack(fill='both',expand=True); self.tab_existing=tk.Frame(tabs,bg=BG); self.tab_new=tk.Frame(tabs,bg=BG); tabs.add(self.tab_existing,text='  MOB EXISTENTE  '); tabs.add(self.tab_new,text='  CREAR DESDE CERO  ')
  self.existing_ui(); self.new_ui()
  foot=tk.Frame(body,bg=BG); foot.pack(fill='x',pady=(12,0)); self.status=self.lab(foot,'Preparado. Selecciona un mob o crea uno nuevo.',9,'#b9dce4'); self.status.pack(anchor='w'); self.progress=ttk.Progressbar(foot,mode='indeterminate'); self.progress.pack(fill='x',pady=6); self.log=tk.Text(foot,height=5,bg='#081019',fg='#b8cbd8',insertbackground='white',relief='flat',font=('Consolas',9),wrap='word'); self.log.pack(fill='x'); self.log.insert('end','Las búsquedas online requieren conexión a Internet. Los archivos originales nunca se modifican.\n'); self.log.configure(state='disabled')
 def existing_ui(self):
  p=self.tab_existing; top=tk.Frame(p,bg=BG); top.pack(fill='x',pady=(15,10)); self.lab(top,'Sprites SPR + ACT detectados en ENTRADA',16,'white',True).pack(side='left'); self.btn(top,'↻ ACTUALIZAR',self.refresh,'#30495d').pack(side='right')
  box=tk.Frame(p,bg=PANEL); box.pack(fill='both',expand=True); self.tree=ttk.Treeview(box,columns=('name','spr','act','state'),show='headings');
  for c,t,w in [('name','MOB / ARCHIVO',410),('spr','SPR',190),('act','ACT',190),('state','ESTADO',120)]: self.tree.heading(c,text=t); self.tree.column(c,width=w,anchor='w')
  self.tree.pack(fill='both',expand=True,padx=8,pady=8)
  row=tk.Frame(p,bg=BG); row.pack(fill='x',pady=12); self.btn(row,'PROCESAR MOB SELECCIONADO',self.one).pack(side='left',padx=(0,8)); self.btn(row,'PROCESAR TODOS LOS MOBS',self.all,GREEN).pack(side='left'); self.lab(p,'Escalado automático 2x: conserva la mejora visual de la prueba. Los SPR, ACT y VALIDACION.json se guardan directamente en RESULTADOS.',9,MUTED).pack(anchor='w')
 def new_ui(self):
  host=self.tab_new
  canvas=tk.Canvas(host,bg=BG,highlightthickness=0)
  scrollbar=ttk.Scrollbar(host,orient='vertical',command=canvas.yview)
  canvas.configure(yscrollcommand=scrollbar.set)
  scrollbar.pack(side='right',fill='y')
  canvas.pack(side='left',fill='both',expand=True)
  p=tk.Frame(canvas,bg=BG)
  window=canvas.create_window((0,0),window=p,anchor='nw')
  p.bind('<Configure>',lambda event:canvas.configure(scrollregion=canvas.bbox('all')))
  canvas.bind('<Configure>',lambda event:canvas.itemconfigure(window,width=event.width))
  canvas.bind_all('<MouseWheel>',lambda event:canvas.yview_scroll(int(-event.delta/120),'units'))

  self.lab(p,'Crear un mob nuevo usando una plantilla de animación',18,'white',True).pack(anchor='w',padx=20,pady=(20,6))
  self.lab(p,'La plantilla aporta acciones, tiempos y estructura ACT. Tú aportas los PNG del nuevo personaje.',10,MUTED).pack(anchor='w',padx=20)
  refs=tk.Frame(p,bg=PANEL); refs.pack(fill='x',padx=20,pady=(14,8))
  self.lab(refs,'1. REFERENCIAS DEL PERSONAJE (OPCIONAL)',10,'#75cbd0',True).pack(anchor='w',padx=14,pady=(10,4))
  row=tk.Frame(refs,bg=PANEL); row.pack(fill='x',padx=14,pady=(0,10))
  self.name=tk.Entry(row,bg='#0c1520',fg=TEXT,insertbackground='white',relief='flat',font=('Segoe UI',11),width=25)
  self.name.pack(side='left',ipady=8,padx=(0,8)); self.name.insert(0,'bulbasaur')
  self.btn(row,'DESCARGAR REFERENCIAS',self.create_new,'#30495d').pack(side='left')
  self.lab(refs,'Descarga ilustración, sprite y datos desde PokéAPI. Las referencias no se convierten automáticamente en animaciones.',9,MUTED).pack(anchor='w',padx=14,pady=(0,10))
  tpl=tk.Frame(p,bg=PANEL); tpl.pack(fill='x',padx=20,pady=8)
  self.lab(tpl,'2. SELECCIONAR PLANTILLA SPR + ACT',10,'#75cbd0',True).pack(anchor='w',padx=14,pady=(10,5))
  row2=tk.Frame(tpl,bg=PANEL); row2.pack(fill='x',padx=14,pady=(0,8))
  self.template_var=tk.StringVar()
  self.template_combo=ttk.Combobox(row2,textvariable=self.template_var,state='readonly',width=55)
  self.template_combo.pack(side='left',fill='x',expand=True,padx=(0,8))
  self.template_combo.bind('<<ComboboxSelected>>',lambda event:self.show_template_preview())
  self.btn(row2,'BUSCAR',self.refresh_templates,'#30495d').pack(side='left')
  self.template_info=self.lab(tpl,'Plantillas buscadas en PLANTILLAS/ y ENTRADA/.',9,MUTED)
  self.template_info.pack(anchor='w',padx=14,pady=(0,6))
  self.template_preview=tk.Label(tpl,text='Previsualización de la plantilla',bg='#0c1520',fg=MUTED,width=34,height=7)
  self.template_preview.pack(anchor='w',padx=14,pady=(0,10))
  frames=tk.Frame(p,bg=PANEL); frames.pack(fill='x',padx=20,pady=8)
  self.lab(frames,'3. FRAMES PNG DEL NUEVO PERSONAJE',10,'#75cbd0',True).pack(anchor='w',padx=14,pady=(10,5))
  row3=tk.Frame(frames,bg=PANEL); row3.pack(fill='x',padx=14,pady=(0,8))
  self.frames_label=self.lab(row3,'Ninguna carpeta seleccionada',9,MUTED)
  self.frames_label.pack(side='left',fill='x',expand=True)
  self.btn(row3,'ELEGIR CARPETA PNG',self.choose_frames,'#30495d').pack(side='right')
  row3b=tk.Frame(frames,bg=PANEL); row3b.pack(fill='x',padx=14,pady=(0,8))
  self.btn(row3b,'PREPARAR BASE CON SPRITE DESCARGADO',self.prepare_reference_frames,'#49634d').pack(side='left')
  self.lab(frames,'La base automática repite el sprite descargado en todos los frames: sirve para probar la exportación, pero el mob quedará visualmente estático hasta sustituir los PNG por poses reales.',9,'#f1d59a').pack(anchor='w',padx=14,pady=(0,10))
  out=tk.Frame(p,bg=PANEL); out.pack(fill='x',padx=20,pady=8)
  self.lab(out,'4. NOMBRE DEL MOB Y EXPORTACIÓN',10,'#75cbd0',True).pack(anchor='w',padx=14,pady=(10,5))
  row4=tk.Frame(out,bg=PANEL); row4.pack(fill='x',padx=14,pady=(0,10))
  self.output_name=tk.Entry(row4,bg='#0c1520',fg=TEXT,insertbackground='white',relief='flat',font=('Segoe UI',11),width=28)
  self.output_name.pack(side='left',ipady=8,padx=(0,10)); self.output_name.insert(0,'MOB_NUEVO')
  self.btn(row4,'CREAR SPR + ACT',self.build_new,GREEN).pack(side='left')
  warn=tk.Frame(p,bg='#302a1c'); warn.pack(fill='x',padx=20,pady=10)
  self.lab(warn,'IMPORTANTE: no se generan dibujos ni movimientos ausentes de los PNG aportados. Los originales de la plantilla permanecen intactos.',9,'#f1d59a').pack(anchor='w',padx=14,pady=10)
  self.refresh_templates()
 def refresh_templates(self):
  self.template_items=discover_templates(ROOT)
  labels=[f"{item['name']} — {item['spr'].parent}" for item in self.template_items]
  self.template_combo['values']=labels
  if labels:
   if self.template_var.get() not in labels: self.template_var.set(labels[0])
   self.template_info.configure(text=f"{len(labels)} plantillas disponibles. Los originales se leen sin modificarse.")
   self.show_template_preview()
  else:
   self.template_var.set('')
   self.template_info.configure(text='No se encontraron pares SPR + ACT. Añádelos a PLANTILLAS/ o ENTRADA/.')
 def show_template_preview(self):
  index=self.template_combo.current()
  if index<0 or index>=len(self.template_items): return
  item=self.template_items[index]
  try:
   version,indexed,rgba,palette=read_spr(item['spr'])
   if indexed:
    w,h,pixels=indexed[0]
    image=indexed_image(w,h,pixels,palette)
   elif rgba:
    w,h,raw=rgba[0]
    from PIL import Image
    image=Image.frombytes('RGBA',(w,h),raw)
   else:
    self.template_preview.configure(image='',text='La plantilla no contiene frames')
    return
   image.thumbnail((220,120),Image.Resampling.NEAREST)
   self.template_photo=ImageTk.PhotoImage(image)
   self.template_preview.configure(image=self.template_photo,text='')
   self.template_info.configure(text=f"{item['name']} · {len(indexed)} frames indexados · {len(rgba)} RGBA · SPR 0x{version:04X}")
  except Exception as e:
   self.template_preview.configure(image='',text=f'No se pudo previsualizar: {e}')
 def choose_frames(self):
  folder=filedialog.askdirectory(title='Selecciona la carpeta que contiene los frames PNG')
  if folder:
   self.frames_dir=Path(folder)
   count=len(list(self.frames_dir.glob('*.png')))
   self.frames_label.configure(text=f'{self.frames_dir} ({count} PNG)')
 def prepare_reference_frames(self):
  if not self.last_reference_folder or not Path(self.last_reference_folder).is_dir():
   messagebox.showinfo('Referencias necesarias','Primero descarga las referencias del personaje.'); return
  index=self.template_combo.current()
  if index<0 or index>=len(self.template_items):
   messagebox.showinfo('Plantilla necesaria','Selecciona primero una plantilla SPR + ACT.'); return
  folder=Path(self.last_reference_folder)
  sprite=folder/'sprite_juego.png'
  if not sprite.is_file(): sprite=folder/'referencia_oficial.png'
  if not sprite.is_file():
   messagebox.showerror('Falta imagen','No se encontró sprite_juego.png ni referencia_oficial.png en la carpeta descargada.'); return
  item=self.template_items[index]
  try:
   _,indexed,rgba,_=read_spr(item['spr'])
   count=len(indexed)+len(rgba)
   if count<1: raise ValueError('La plantilla no contiene imágenes SPR.')
   safe=re.sub(r'[^A-Za-z0-9_-]+','_',self.output_name.get().strip()).strip('_') or 'MOB_NUEVO'
   frames=PROJECT_DIR/f'FRAMES_REFERENCIA_{safe}'
   frames.mkdir(parents=True,exist_ok=True)
   with Image.open(sprite) as source:
    base=source.convert('RGBA')
   for old in frames.glob('*.png'): old.unlink()
   for i in range(count):
    base.save(frames/f'frame_{i:04d}.png',format='PNG')
   self.frames_dir=frames
   self.frames_label.configure(text=f'{frames} ({count} PNG de base)')
   self.status.configure(text='Frames base preparados. Puedes probar la exportación.')
   self._log(f'Base estática preparada desde {sprite.name}: {count} PNG. Reemplaza los frames para obtener movimiento real.')
   messagebox.showinfo('Base preparada',f'Se han creado {count} PNG a partir de {sprite.name}.\n\nEs una base estática repetida; no contiene animaciones reales. Ya puedes pulsar CREAR SPR + ACT para comprobar el flujo.')
  except Exception as e:
   messagebox.showerror('No se pudo preparar la base',str(e))
 def build_new(self):
  index=self.template_combo.current()
  if index<0 or index>=len(self.template_items):
   messagebox.showinfo('Plantilla necesaria','Selecciona una plantilla SPR + ACT.'); return
  if not self.frames_dir or not self.frames_dir.is_dir():
   messagebox.showinfo('Frames necesarios','Selecciona la carpeta con los PNG del nuevo personaje.'); return
  name=self.output_name.get().strip()
  if not name:
   messagebox.showinfo('Nombre necesario','Escribe el nombre del mob nuevo.'); return
  item=self.template_items[index]
  self.start(f"Creando {name} desde la plantilla {item['name']}...",lambda:create_from_template(
   item['spr'],item['act'],self.frames_dir,ROOT,name,
   progress=lambda m:self.q.put(('progress',m))))
 def refresh(self):
  IN_DIR.mkdir(exist_ok=True); OUT_DIR.mkdir(exist_ok=True); PROJECT_DIR.mkdir(exist_ok=True); REF_DIR.mkdir(exist_ok=True)
  if not hasattr(self,'tree'): return
  self.tree.delete(*self.tree.get_children()); acts={x.stem.casefold():x for x in IN_DIR.glob('*') if x.suffix.lower()=='.act'}; self.items=[]
  for spr in sorted(IN_DIR.glob('*'),key=lambda x:x.name.lower()):
   if spr.suffix.lower()!='.spr': continue
   act=acts.get(spr.stem.casefold()); iid=self.tree.insert('','end',values=(spr.stem,spr.name,act.name if act else '—','LISTO' if act else 'FALTA ACT')); self.items.append((iid,spr,act))
  self._log(f'Escaneo: {len(self.items)} SPR detectados.')
 def one(self):
  sel=self.tree.selection()
  if not sel: messagebox.showinfo('Selecciona un mob','Selecciona un mob de la lista.'); return
  item=next(x for x in self.items if x[0]==sel[0]);
  if not item[2]: messagebox.showerror('Falta ACT','No se encontró el ACT correspondiente.'); return
  self.start(f'Procesando {item[1].stem} con escalado automático 2x...',lambda:process_pair(item[1],item[2],ROOT,progress=lambda m:self.q.put(('progress',m))))
 def all(self):
  valid=[x for x in self.items if x[2]]
  if not valid: messagebox.showinfo('Sin mobs','No hay pares SPR + ACT completos en ENTRADA.'); return
  if not messagebox.askyesno('Procesar todos',f'¿Procesar {len(valid)} mobs con escalado automático 2x? Los resultados se guardarán directamente en RESULTADOS y se sobrescribirán si ya existen.'): return
  def job():
   done=0; errors=[]
   for _,spr,act in valid:
    try:
     process_pair(spr,act,ROOT,progress=lambda m:self.q.put(('progress',m))); done+=1
     self.q.put(('progress',f'Completado: {spr.stem} ({done}/{len(valid)})'))
    except Exception as e: errors.append({'file':spr.name,'error':str(e)})
   return {'processed':done,'errors':errors}
  self.start(f'Procesando {len(valid)} mobs con escalado automático 2x...',job)
 def create_new(self):
  name=self.name.get().strip()
  if not name: messagebox.showinfo('Nombre necesario','Escribe el nombre del Pokémon.'); return
  self.start(f'Buscando referencias de {name} en PokéAPI...',lambda:fetch_pokemon(name,ROOT))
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
   elif isinstance(res,tuple):
    self.busy=False; self.progress.stop()
    folder,meta=res
    self.last_reference_folder=Path(folder)
    self.output_name.delete(0,'end'); self.output_name.insert(0,meta['name'].upper().replace('-','_'))
    msg=f"Referencias descargadas: {meta['name']} · altura {meta['height_m']} m · {folder}"
    self.status.configure(text='Referencias listas.'); self._log(msg)
    messagebox.showinfo('Referencias preparadas',msg+'\n\nSe ha creado CONCEPTO_PIXEL_ART.png. Aún no es un SPR/ACT animado.')
   else:
    self.busy=False; self.progress.stop()
    if isinstance(res,dict) and res.get('new_mob'):
     msg=f"Mob {res['new_mob']} creado desde {res['template']}. Salida: {res['output_spr']} y {res['output_act']}"
     self.status.configure(text='Mob nuevo exportado y validado.'); self._log(msg)
     messagebox.showinfo('Mob creado',msg+'\n\nLa validación es estructural. Prueba los archivos en el cliente Ragnarok Online antes de distribuirlos.')
    else:
     msg=f"Lote: {res['processed']} procesados, {len(res['errors'])} errores." if isinstance(res,dict) and 'processed' in res else 'Mob procesado.'
     self.status.configure(text=msg); self._log(msg)
     if isinstance(res,dict) and res.get('errors'):
      for err in res['errors']: self._log(f"ERROR {err['file']}: {err['error']}")
     elif isinstance(res,dict) and res.get('factor'):
      self._log(f"Resultado guardado en RESULTADOS · escalado {res['factor']}x.")
     self.refresh()
    self.refresh_templates()
  except queue.Empty: pass
  self.root.after(120,self.poll)
 def _log(self,msg):
  if not hasattr(self,'log'): return
  self.log.configure(state='normal'); self.log.insert('end',msg+'\n'); self.log.see('end'); self.log.configure(state='disabled')
def main():
 root=tk.Tk(); App(root); root.mainloop()
if __name__=='__main__':main()
