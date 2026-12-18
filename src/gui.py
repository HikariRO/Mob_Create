# -*- coding: utf-8 -*-
"""HikariRO Automatic Mob Creator 6.3"""
from __future__ import annotations
import sys, threading, queue, subprocess, re
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from PIL import Image
from hikariro_toolkit import process_pair
from creator import fetch_pokemon
from mob_builder import create_from_pngs

ROOT=Path(__file__).resolve().parent.parent
IN_DIR=ROOT/'ENTRADA'; OUT_DIR=ROOT/'RESULTADOS'; PROJECT_DIR=ROOT/'PROYECTOS'; REF_DIR=ROOT/'REFERENCIAS'
BG='#0c1520'; PANEL='#152536'; PANEL2='#1c3043'; TEAL='#168b91'; TEXT='#edf5fa'; MUTED='#9bb0bf'; GREEN='#27835f'; GOLD='#c49a46'
class App:
 def __init__(self,root):
  self.root=root; root.title('HikariRO | Automatic Mob Creator 6.3'); root.geometry('1040x760'); root.minsize(900,680); root.configure(bg=BG)
  self.q=queue.Queue(); self.items=[]; self.frames_dir=None; self.last_reference_folder=None; self.busy=False; self.style(); self.ui(); self.refresh(); root.after(120,self.poll)
 def style(self):
  s=ttk.Style(); s.theme_use('clam'); s.configure('Treeview',background=PANEL,foreground=TEXT,fieldbackground=PANEL,rowheight=29,borderwidth=0,font=('Segoe UI',10)); s.configure('Treeview.Heading',background=PANEL2,foreground=TEXT,font=('Segoe UI',9,'bold'),relief='flat'); s.map('Treeview',background=[('selected',TEAL)],foreground=[('selected','white')]); s.configure('Horizontal.TProgressbar',troughcolor=PANEL2,background=TEAL,bordercolor=PANEL2)
 def btn(self,p,t,fn,color=TEAL): return tk.Button(p,text=t,command=fn,bg=color,fg='white',activebackground='#249da2',activeforeground='white',relief='flat',bd=0,cursor='hand2',font=('Segoe UI',10,'bold'),padx=14,pady=10)
 def lab(self,p,t,size=10,color=TEXT,bold=False): return tk.Label(p,text=t,bg=p.cget('bg'),fg=color,font=('Segoe UI',size,'bold' if bold else 'normal'))
 def ui(self):
  h=tk.Frame(self.root,bg='#123d52',height=104); h.pack(fill='x'); h.pack_propagate(False); self.lab(h,'HIKARIRO',24,'white',True).pack(anchor='w',padx=26,pady=(15,0)); self.lab(h,'AUTOMATIC MOB CREATOR 6.3  •  CREACIÓN SPR/ACT SIN PLANTILLA',10,'#b9dce4',True).pack(anchor='w',padx=29)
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

  self.lab(p,'Crear un mob nuevo sin plantilla',18,'white',True).pack(anchor='w',padx=20,pady=(20,6))
  self.lab(p,'Genera archivos SPR + ACT desde tus propios gráficos PNG, sin depender de mobs existentes.',10,MUTED).pack(anchor='w',padx=20)
  refs=tk.Frame(p,bg=PANEL); refs.pack(fill='x',padx=20,pady=(14,8))
  self.lab(refs,'1. REFERENCIAS DEL PERSONAJE (OPCIONAL)',10,'#75cbd0',True).pack(anchor='w',padx=14,pady=(10,4))
  row=tk.Frame(refs,bg=PANEL); row.pack(fill='x',padx=14,pady=(0,10))
  self.name=tk.Entry(row,bg='#0c1520',fg=TEXT,insertbackground='white',relief='flat',font=('Segoe UI',11),width=25)
  self.name.pack(side='left',ipady=8,padx=(0,8)); self.name.insert(0,'bulbasaur')
  self.btn(row,'DESCARGAR REFERENCIAS',self.create_new,'#30495d').pack(side='left')
  self.lab(refs,'Descarga ilustración, sprite y datos desde PokéAPI. Las referencias no se convierten automáticamente en animaciones.',9,MUTED).pack(anchor='w',padx=14,pady=(0,10))
  self.lab(p,'2. GRÁFICOS DEL NUEVO PERSONAJE',10,'#75cbd0',True).pack(anchor='w',padx=20,pady=(18,5))
  self.lab(p,'No necesitas ningún SPR ni ACT previo. Puedes usar el sprite descargado como base o seleccionar una secuencia propia de PNG.',9,MUTED).pack(anchor='w',padx=20,pady=(0,8))
  frames=tk.Frame(p,bg=PANEL); frames.pack(fill='x',padx=20,pady=8)
  self.lab(frames,'3. FRAMES PNG DEL NUEVO PERSONAJE',10,'#75cbd0',True).pack(anchor='w',padx=14,pady=(10,5))
  row3=tk.Frame(frames,bg=PANEL); row3.pack(fill='x',padx=14,pady=(0,8))
  self.frames_label=self.lab(row3,'Ninguna carpeta seleccionada',9,MUTED)
  self.frames_label.pack(side='left',fill='x',expand=True)
  self.btn(row3,'ELEGIR CARPETA PNG',self.choose_frames,'#30495d').pack(side='right')
  row3b=tk.Frame(frames,bg=PANEL); row3b.pack(fill='x',padx=14,pady=(0,8))
  self.btn(row3b,'PREPARAR BASE CON SPRITE DESCARGADO',self.prepare_reference_frames,'#49634d').pack(side='left')
  self.lab(frames,'Cada PNG se convierte en un sprite. Se genera un ACT independiente con 40 acciones genéricas que reproducen la secuencia en bucle.',9,'#f1d59a').pack(anchor='w',padx=14,pady=(0,10))
  out=tk.Frame(p,bg=PANEL); out.pack(fill='x',padx=20,pady=8)
  self.lab(out,'4. NOMBRE DEL MOB Y EXPORTACIÓN',10,'#75cbd0',True).pack(anchor='w',padx=14,pady=(10,5))
  row4=tk.Frame(out,bg=PANEL); row4.pack(fill='x',padx=14,pady=(0,10))
  self.output_name=tk.Entry(row4,bg='#0c1520',fg=TEXT,insertbackground='white',relief='flat',font=('Segoe UI',11),width=28)
  self.output_name.pack(side='left',ipady=8,padx=(0,10)); self.output_name.insert(0,'MOB_NUEVO')
  self.btn(row4,'CREAR SPR + ACT',self.build_new,GREEN).pack(side='left')
  warn=tk.Frame(p,bg='#302a1c'); warn.pack(fill='x',padx=20,pady=10)
  self.lab(warn,'IMPORTANTE: no se necesita plantilla. Los PNG aportados determinan el aspecto; el ACT generado es una animación genérica inicial.',9,'#f1d59a').pack(anchor='w',padx=14,pady=10)
 def choose_frames(self):
  folder=filedialog.askdirectory(title='Selecciona la carpeta que contiene los frames PNG')
  if folder:
   self.frames_dir=Path(folder)
   count=len(list(self.frames_dir.glob('*.png')))
   self.frames_label.configure(text=f'{self.frames_dir} ({count} PNG)')
 def prepare_reference_frames(self):
  if not self.last_reference_folder or not Path(self.last_reference_folder).is_dir():
   messagebox.showinfo('Referencias necesarias','Primero descarga las referencias del personaje.'); return
  folder=Path(self.last_reference_folder)
  sprite=folder/'game_sprite.png'
  if not sprite.is_file(): sprite=folder/'official_artwork.png'
  if not sprite.is_file():
   messagebox.showerror('Falta imagen','No se encontró game_sprite.png ni official_artwork.png en la carpeta descargada.'); return
  safe=re.sub(r'[^A-Za-z0-9_-]+','_',self.output_name.get().strip()).strip('_') or 'MOB_NUEVO'
  frames=PROJECT_DIR/f'FRAMES_REFERENCIA_{safe}'
  frames.mkdir(parents=True,exist_ok=True)
  for old in frames.glob('*.png'): old.unlink()
  with Image.open(sprite) as source:
   source.convert('RGBA').save(frames/'frame_000.png',format='PNG')
  self.frames_dir=frames
  self.frames_label.configure(text=f'{frames} (1 PNG)')
  self.status.configure(text='Gráfico base preparado. Ya puedes generar SPR + ACT.')
  self._log(f'Gráfico base preparado desde {sprite.name}. Sin plantilla: se generará SPR/ACT autónomo.')
  messagebox.showinfo('Gráfico preparado','Se ha preparado el PNG base. Ya puedes pulsar CREAR SPR + ACT.')
 def build_new(self):
  if (not self.frames_dir or not self.frames_dir.is_dir()) and self.last_reference_folder:
   automatic=Path(self.last_reference_folder)/'FRAMES_AUTO'
   if automatic.is_dir() and any(automatic.glob('*.png')):
    self.frames_dir=automatic
    self.frames_label.configure(text=f'{automatic} ({len(list(automatic.glob("*.png")))} PNG · carga automática)')
  if not self.frames_dir or not self.frames_dir.is_dir():
   messagebox.showinfo('Gráficos necesarios','Primero descarga las referencias del personaje. Los frames PNG se cargarán automáticamente; también puedes elegir otra carpeta si lo prefieres.'); return
  name=self.output_name.get().strip()
  if not name:
   messagebox.showinfo('Nombre necesario','Escribe el nombre del mob nuevo.'); return
  self.start(f"Creando {name} sin plantilla...",lambda:create_from_pngs(
   self.frames_dir,ROOT,name,progress=lambda m:self.q.put(('progress',m))))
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
    automatic=Path(folder)/'FRAMES_AUTO'
    self.frames_dir=automatic if automatic.is_dir() else None
    count=len(list(automatic.glob('*.png'))) if automatic.is_dir() else 0
    if count:
     self.frames_label.configure(text=f'{automatic} ({count} PNG · carga automática)')
    msg=f"Referencias descargadas: {meta['name']} · altura {meta['height_m']} m · {folder} · {count} frames PNG"
    self.status.configure(text='Referencias listas y frames cargados automáticamente.'); self._log(msg)
    messagebox.showinfo('Referencias preparadas',msg+'\n\nLos frames ya están cargados. Pulsa CREAR SPR + ACT para generar el sprite sin seleccionar ninguna carpeta.')
   else:
    self.busy=False; self.progress.stop()
    if isinstance(res,dict) and res.get('new_mob'):
     msg=f"Mob {res['new_mob']} creado sin plantilla. Salida: {res['output_spr']} y {res['output_act']}"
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
  except queue.Empty: pass
  self.root.after(120,self.poll)
 def _log(self,msg):
  if not hasattr(self,'log'): return
  self.log.configure(state='normal'); self.log.insert('end',msg+'\n'); self.log.see('end'); self.log.configure(state='disabled')
def main():
 root=tk.Tk(); App(root); root.mainloop()
if __name__=='__main__':main()
