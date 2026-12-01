import streamlit as st
import numpy as np
import pandas as pd
from PIL import Image
import hashlib
import csv
import io

st.set_page_config(page_title='Plot Digitizer', layout='wide')
st.title('Plot Digitizer')
st.caption('Follow the steps below. All controls are on this page.')
st.header('1. Upload your graph')
file = st.file_uploader('Upload graph', type=['png','jpg','jpeg','gif','tif','tiff'])
if file is None:
    st.stop()
raw = file.getvalue()
key = hashlib.sha256(raw).hexdigest()
if st.session_state.get('image_key') != key:
    st.session_state.update(image_key=key, calibration=[], datasets={}, active=None, serial=0, last_event=None, revision=0)
s = st.session_state
try:
    im = Image.open(io.BytesIO(raw)).convert('RGB')
except Exception:
    st.error('Unable to open this image.')
    st.stop()
w,h = im.size
# Calibration uses an affine basis, allowing rotated or skewed scans.
with st.container():
    st.header('2. Enter the axis reference values')
    st.caption('Enter the numbers printed at the three locations you will click. The reference intersection need not be zero.')
    xlabel = st.text_input('X axis label', 'X')
    ylabel = st.text_input('Y axis label', 'Y')
    xs = st.selectbox('X scale', ['Linear','Logarithmic'])
    ys = st.selectbox('Y scale', ['Linear','Logarithmic'])
    x0 = st.number_input('X at origin/reference', value=0.0 if xs=='Linear' else 1.0, key='x0'+xs)
    x1 = st.number_input('X at second X point', value=10.0, key='x1'+xs)
    y0 = st.number_input('Y at origin/reference', value=0.0 if ys=='Linear' else 1.0, key='y0'+ys)
    y1 = st.number_input('Y at second Y point', value=20.0, key='y1'+ys)
    if st.button('Reset calibration and all data'):
        s.calibration=[]; s.datasets={}; s.active=None; s.serial=0; s.revision+=1; s.last_event=None
        st.rerun()
    zoom = st.slider('Image zoom', 1.0, 4.0, 1.0, .25)

def transform(v, scale):
    if scale=='Logarithmic':
        if v<=0: raise ValueError('Logarithmic reference values must be positive.')
        return np.log10(v)
    return v

def inverse(v, scale):
    return 10.0**v if scale=='Logarithmic' else v

valid=False
try:
    limits=np.array([[transform(x0,xs),transform(y0,ys)],[transform(x1,xs),transform(y1,ys)]])
    span=limits[1]-limits[0]
    if np.any(span==0): raise ValueError('Axis reference values must differ.')
    if len(s.calibration)==3:
        origin,px,py=np.array(s.calibration,dtype=float)
        basis=np.column_stack((px-origin,py-origin))
        if abs(np.linalg.det(basis))<1e-8: raise ValueError('Calibration points must not be collinear.')
        valid=True
except ValueError as e:
    st.warning(str(e))

def to_data(p):
    v=limits[0]+np.linalg.solve(basis,np.array(p)-origin)*span
    return [float(inverse(v[0],xs)),float(inverse(v[1],ys))]

def to_pixel(p):
    v=np.array([transform(p[0],xs),transform(p[1],ys)])
    return (origin+basis@((v-limits[0])/span)).tolist()

colors=['#e6194b','#00a878','#4363d8','#f58231','#911eb4','#008b8b','#f032e6','#a67c00']
st.header('3. Calibrate and select points')
if valid and not s.datasets and s.serial == 0:
    s.datasets['Dataset 1']={'points':[], 'color':colors[0]}
    s.active='Dataset 1'; s.serial=1
if len(s.calibration)<3:
    instructions=['Click the intersection of the X and Y axes (reference origin).','Click the X-axis tick matching your second X value.','Click the Y-axis tick matching your second Y value.']
    st.info(f'Calibration point {len(s.calibration)+1} of 3: '+instructions[len(s.calibration)])
    st.progress(len(s.calibration)/3)
    if st.button('Undo calibration point',disabled=not s.calibration):
        s.calibration.pop(); s.revision+=1; st.rerun()
elif valid:
    st.success('Calibration complete! Click the graph to record data in your selected dataset.')
    c1,c2=st.columns(2)
    with c1:
        name=st.text_input('New dataset name', 'Dataset '+str(s.serial+1),key='new_name_'+str(s.serial))
        if st.button('Add dataset'):
            if not name.strip() or name.strip() in s.datasets:
                st.warning('Choose a unique, nonempty name.')
            else:
                s.datasets[name.strip()]={'points':[], 'color':colors[s.serial%len(colors)]}; s.serial+=1; s.active=name.strip(); s.revision+=1; st.rerun()
    with c2:
        if s.datasets:
            names=list(s.datasets)
            s.active=st.selectbox('Active dataset',names,index=names.index(s.active) if s.active in names else 0,key='active_'+str(s.serial)+'_'+str(len(names)))
            current=s.datasets[s.active]
            renamed=st.text_input('Rename active dataset',value=s.active,key='rename_'+str(s.serial)+'_'+s.active)
            if st.button('Apply name'):
                new=renamed.strip()
                if new and new not in s.datasets:
                    s.datasets[new]=s.datasets.pop(s.active); s.active=new; s.serial+=1; s.revision+=1; st.rerun()
                elif new!=s.active: st.warning('Choose a unique, nonempty name.')
            st.markdown(f"**{s.active}: {len(current['points'])} points recorded**")
            if st.button('Undo last point',disabled=not current['points']):
                current['points'].pop(); s.revision+=1; st.rerun()
            if st.button('Delete active dataset'):
                del s.datasets[s.active]; s.active=next(iter(s.datasets),None); s.revision+=1; st.rerun()
        else:
            st.info('Add a dataset to start recording points.')
else:
    st.error('Calibration is invalid. Check the reference values or reset and select three non-collinear points.')
from streamlit_image_coordinates import streamlit_image_coordinates
from PIL import ImageDraw
canvas=im.copy(); draw=ImageDraw.Draw(canvas)
r=max(3,round(max(w,h)/250))
for j,(x,y) in enumerate(s.calibration):
    draw.ellipse((x-r,y-r,x+r,y+r),fill='#00ffff',outline='black',width=1)
    draw.text((x+r+2,y),['O','X','Y'][j],fill='#00ffff',stroke_width=1,stroke_fill='black')
for ds in s.datasets.values():
    for x,y in ds['points']:
        draw.ellipse((x-r,y-r,x+r,y+r),fill=ds['color'],outline='white',width=1)
base=min(900,w); display_w=max(1,round(base*zoom)); display_h=max(1,round(h*display_w/w))
canvas=canvas.resize((display_w,display_h))
# A new component key after each accepted click allows repeated clicks at the same location.
click=streamlit_image_coordinates(canvas,key=f'click_{key}_{s.revision}_{zoom}')
if click is not None:
    p=[click['x']*w/display_w,click['y']*h/display_h]
    if len(s.calibration)<3:
        s.calibration.append(p); s.revision+=1; st.rerun()
    elif valid and s.active in s.datasets:
        s.datasets[s.active]['points'].append(p); s.revision+=1; st.rerun()

if valid and s.datasets:
    st.header('4. Review and download your data')
    st.caption('Edit coordinates below to move the corresponding markers. Changes apply after editing a cell.')
    for name,ds in s.datasets.items():
        st.markdown('**'+name+'**')
        values=[to_data(p) for p in ds['points']]
        # Internal unique column names also support identical user axis labels.
        frame=pd.DataFrame(values,columns=['x','y'],dtype=float)
        edited=st.data_editor(frame,key=f'table_{name}_{s.revision}',hide_index=True,num_rows='fixed',column_config={'x':st.column_config.NumberColumn(xlabel,required=True),'y':st.column_config.NumberColumn(ylabel,required=True)})
        if not edited.equals(frame):
            try:
                new=edited[['x','y']].to_numpy(dtype=float)
                if not np.isfinite(new).all(): raise ValueError('Coordinates must be finite.')
                ds['points']=[to_pixel(p) for p in new]; s.revision+=1; st.rerun()
            except ValueError as e: st.error(str(e))
    out=io.StringIO(); writer=csv.writer(out)
    writer.writerow([v for name in s.datasets for v in (name,'')])
    writer.writerow([v for _ in s.datasets for v in (xlabel,ylabel)])
    all_values=[[to_data(p) for p in ds['points']] for ds in s.datasets.values()]
    for i in range(max(map(len,all_values),default=0)):
        writer.writerow([v for vals in all_values for v in (vals[i] if i<len(vals) else ('',''))])
    st.download_button('Download CSV',out.getvalue(),'digitized_data.csv','text/csv')
