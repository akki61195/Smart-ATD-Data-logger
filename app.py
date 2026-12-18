import io
import base64
import urllib.parse
from datetime import datetime, timezone, timedelta
from PIL import Image, ImageDraw, ImageFont
import requests
import pandas as pd
import streamlit as st
from streamlit_geolocation import streamlit_geolocation

# --- 1. PAGE SETUP ---
st.set_page_config(page_title="OHE ATD Smart Tool", page_icon="⚡", layout="centered")

# Header & Dark Mode Toggle
if "dark_mode" not in st.session_state:
    st.session_state.dark_mode = True

top_col1, top_col2 = st.columns([3, 1])
with top_col1:
    st.markdown("### ⚡ OHE ATD Smart Tool")
with top_col2:
    st.session_state.dark_mode = st.toggle("🌙 Dark Mode", value=st.session_state.dark_mode)

if st.session_state.dark_mode:
    bg_color = "#050a0f"
    text_color = "#ffffff"
    card_bg = "#161b22"
    border_accent = "#00d4ff"
    calc_val_color = "#ffb703"
else:
    bg_color = "#f4f6f9"
    text_color = "#1e293b"
    card_bg = "#ffffff"
    border_accent = "#0077b6"
    calc_val_color = "#d97706"

st.markdown(f"""
    <style>
    .stApp {{ background-color: {bg_color}; color: {text_color}; }}
    .area-box {{ 
        padding: 10px 14px; 
        background-color: {card_bg}; 
        border: 1.5px solid {border_accent}; 
        border-radius: 10px; 
        text-align: center;
        margin: 8px 0px;
    }}
    .area-label {{ color: {border_accent}; font-size: 12px; font-weight: bold; }}
    .area-text {{ font-size: 15px; font-weight: 600; color: {text_color}; }}
    .length-display {{
        font-size: 20px !important;
        font-weight: bold;
        color: {calc_val_color};
        padding: 8px 14px;
        background: {card_bg};
        border-radius: 8px;
        border-left: 6px solid {calc_val_color};
        margin: 6px 0px;
        text-align: center;
    }}
    .metric-calc-box {{
        background: {card_bg};
        border: 1.5px solid {border_accent};
        border-radius: 10px;
        padding: 10px;
        text-align: center;
    }}
    .metric-calc-label {{
        font-size: 13px;
        font-weight: bold;
        color: {text_color};
        opacity: 0.85;
    }}
    .metric-calc-val {{
        font-size: 26px;
        font-weight: bold;
        color: {calc_val_color};
        margin-top: 2px;
    }}
    .stButton>button {{
        background-color: {border_accent} !important;
        color: black !important;
        font-weight: bold !important;
        width: 100% !important;
        height: 2.8em !important;
        border-radius: 8px;
    }}
    div[data-testid="stDownloadButton"]>button {{
        background-color: #002b49 !important;
        color: #ccff00 !important;
        border: 1.5px solid #00d4ff !important;
        font-weight: bold !important;
        height: 42px !important;
        border-radius: 8px !important;
    }}
    </style>
    """, unsafe_allow_html=True)

# --- 2. DATA LOADING ---
SHEET_ID = "1vfioGSmpC7a5S8SMUpCk9xn-mtttvcTecLEQ1Sd6XkU"
SHEET_URL = f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/export?format=csv"

@st.cache_data
def load_sheet_data():
    try:
        df = pd.read_csv(SHEET_URL)
        df.columns = df.columns.str.strip()
        return df
    except:
        return None

# --- 3. DUAL-API WEATHER ENGINE (OPEN-METEO + WTTR FALLBACK) ---
def get_weather_by_coords(lat, lon):
    # API 1: Open-Meteo (Primary)
    try:
        w_url = f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}&current=temperature_2m"
        r = requests.get(w_url, headers={"User-Agent": "OHE_ATD_Tool/1.0"}, timeout=6)
        if r.status_code == 200:
            data = r.json()
            if "current" in data and "temperature_2m" in data["current"]:
                return round(float(data["current"]["temperature_2m"]), 1), None
    except Exception:
        pass

    # API 2: wttr.in (Backup)
    try:
        b_url = f"https://wttr.in/{lat},{lon}?format=j1"
        r2 = requests.get(b_url, headers={"User-Agent": "OHE_ATD_Tool/1.0"}, timeout=6)
        if r2.status_code == 200:
            data2 = r2.json()
            temp_c = data2["current_condition"][0]["temp_C"]
            return round(float(temp_c), 1), None
    except Exception as e:
        return None, str(e)

    return None, "Both weather servers unreachable"

def get_manual_city_data(city_name):
    try:
        geo_url = f"https://nominatim.openstreetmap.org/search?q={urllib.parse.quote(city_name)}&format=json&limit=1"
        res = requests.get(geo_url, headers={"User-Agent": "OHE_ATD_Tool/1.0"}, timeout=6).json()
        if res:
            lat, lon = res[0]["lat"], res[0]["lon"]
            temp, err = get_weather_by_coords(lat, lon)
            return temp, res[0]["display_name"], err
        return None, "City Not Found", "City not found"
    except Exception as e:
        return None, "Network Error", str(e)

# --- 4. STATE INITIALIZATION ---
if "temp_val" not in st.session_state:
    st.session_state.temp_val = 35.0
if "area_name" not in st.session_state:
    st.session_state.area_name = "GPS Not Active"
if "sync_id" not in st.session_state:
    st.session_state.sync_id = 0

if "synced_gps" not in st.session_state:
    st.session_state.synced_gps = None

def reset_inspection():
    epoch = st.session_state.get("inspection_epoch", 0) + 1
    theme = st.session_state.get("dark_mode", True)
    for key in list(st.session_state.keys()):
        del st.session_state[key]
    st.session_state.dark_mode = theme
    st.session_state.inspection_epoch = epoch

st.button("↻ NEXT INSPECTION — Clear entries", on_click=reset_inspection, help="Save your report first. Clears current readings, GPS and camera.")

df = load_sheet_data()

# --- 5. STRUCTURE SELECTION ---
if df is not None:
    struct_list = df["Structure_No"].dropna().unique().tolist()
    selected_struct = st.selectbox("📍 Select Structure No", ["Manual Entry"] + struct_list)
    if selected_struct != "Manual Entry":
        L = float(df[df["Structure_No"] == selected_struct]["Tension_Length"].values[0])
        st.markdown(f"<div class='length-display'>Tension Length (L): {L} m</div>", unsafe_allow_html=True)
    else:
        L = st.number_input("Enter Tension Length (L) manually", value=750.0)
else:
    L = st.number_input("Enter Tension Length (L) manually", value=750.0)

st.divider()

# --- 6. LOCATION MODE ---
manual_loc = st.checkbox("✍️ Enter Location Manually", value=False)

if manual_loc:
    st.session_state.synced_gps = None
    c1, c2 = st.columns([2.5, 1.2])
    with c1:
        city_input = st.text_input("Enter City Name", value="Rajkot", label_visibility="collapsed")
    with c2:
        if st.button("🔍 FETCH"):
            with st.spinner("Fetching..."):
                t, a, err = get_manual_city_data(city_input)
                st.session_state.area_name = a
                if t is not None:
                    st.session_state.temp_val = float(t)
                    st.session_state.sync_id += 1
                    st.toast(f"✅ Temp: {t}°C", icon="🌡️")
                else:
                    st.error(f"Temp fetch error: {err}")
else:
    c1, c2 = st.columns([1.5, 2])
    with c1:
        location = streamlit_geolocation()
    with c2:
        if location and location.get("latitude") is not None and location.get("longitude") is not None:
            if st.button("🌡️ SYNC LIVE AREA & TEMP"):
                with st.spinner("Syncing..."):
                    st.session_state.synced_gps = dict(lat=float(location["latitude"]), lon=float(location["longitude"]),
                                                       ts=int(datetime.now(timezone.utc).timestamp() * 1000))
                    fetched_t, err = get_weather_by_coords(location["latitude"], location["longitude"])
                    if fetched_t is not None:
                        st.session_state.temp_val = float(fetched_t)
                        st.session_state.sync_id += 1
                        st.toast(f"✅ Temp: {fetched_t}°C", icon="🌡️")
                    else:
                        st.error(f"Temp fetch error: {err}")

                    try:
                        g_url = f"https://nominatim.openstreetmap.org/reverse?format=json&lat={location['latitude']}&lon={location['longitude']}"
                        g_res = requests.get(g_url, headers={"User-Agent": "OHE_ATD_Tool/1.0"}, timeout=6).json()
                        st.session_state.area_name = g_res.get("display_name", "Local Section")
                    except:
                        st.session_state.area_name = "Local Section"

# Active Section
st.markdown(f"""
    <div class="area-box">
        <div class="area-label">📡 ACTIVE SECTION</div>
        <div class="area-text">{st.session_state.area_name}</div>
    </div>
    """, unsafe_allow_html=True)

# --- 7. TEMPERATURE & THERMOMETER ---
col_therm, col_temp = st.columns([1, 1.6])

with col_temp:
    theta_2 = st.number_input(
        "Current Temp (°C)",
        value=float(st.session_state.temp_val),
        step=0.1,
        key=f"temp_box_{st.session_state.sync_id}"
    )

    if theta_2 >= 40:
        temp_status = "<span style='color: #ff3366; font-weight: bold;'>🔥 High Ambient (Summer)</span>"
    elif theta_2 <= 15:
        temp_status = "<span style='color: #00d4ff; font-weight: bold;'>❄️ Low Ambient (Winter)</span>"
    else:
        temp_status = "<span style='color: #00ff41; font-weight: bold;'>⚡ Standard Range (35° Base)</span>"

    st.markdown(f"<div style='font-size: 13px; margin-top: 4px;'>Status: {temp_status}</div>", unsafe_allow_html=True)

min_scale, max_scale = 0.0, 55.0
clamped_temp = max(min_scale, min(theta_2, max_scale))
mercury_percent = int(((clamped_temp - min_scale) / (max_scale - min_scale)) * 100)

if theta_2 < 20:
    mercury_color = "#00d4ff"
    glow_color = "rgba(0, 212, 255, 0.6)"
elif theta_2 < 38:
    mercury_color = "#00ff41"
    glow_color = "rgba(0, 255, 65, 0.6)"
else:
    mercury_color = "#ff3366"
    glow_color = "rgba(255, 51, 102, 0.6)"

with col_therm:
    thermometer_html = f"""
    <div style="display: flex; align-items: center; justify-content: center; gap: 12px; height: 110px; background: {card_bg}; border-radius: 10px; border: 1.5px solid {border_accent}; padding: 6px;">
        <style>
            @keyframes riseMercury {{
                0% {{ height: 5%; }}
                100% {{ height: {mercury_percent}%; }}
            }}
            .thermo-tube {{
                position: relative;
                width: 14px;
                height: 65px;
                background: #0f141c;
                border: 1.5px solid #3a4759;
                border-bottom: none;
                border-radius: 8px 8px 0 0;
                overflow: hidden;
                display: flex;
                align-items: flex-end;
                margin: 0 auto;
            }}
            .thermo-mercury {{
                width: 100%;
                height: {mercury_percent}%;
                background: linear-gradient(to top, {mercury_color}, #ffdd00);
                border-radius: 6px 6px 0 0;
                box-shadow: 0 0 8px {glow_color};
                animation: riseMercury 1.2s cubic-bezier(0.25, 1, 0.5, 1) forwards;
            }}
            .thermo-bulb {{
                width: 26px;
                height: 26px;
                background: {mercury_color};
                border: 1.5px solid #3a4759;
                border-radius: 50%;
                margin: -4px auto 0 auto;
                box-shadow: 0 0 10px {glow_color};
            }}
            .temp-readout {{
                font-size: 22px;
                font-weight: 800;
                color: {mercury_color};
                text-shadow: 0 0 6px {glow_color};
                line-height: 1.1;
            }}
        </style>
        <div style="text-align: center;">
            <div class="thermo-tube">
                <div class="thermo-mercury"></div>
            </div>
            <div class="thermo-bulb"></div>
        </div>
        <div>
            <div style="font-size: 11px; color: #8c9ba5; font-weight: bold; letter-spacing: 0.5px;">AMBIENT</div>
            <div class="temp-readout">{theta_2:.1f}°C</div>
        </div>
    </div>
    """
    st.components.v1.html(thermometer_html, height=125)

# --- 8. CALCULATION & GRID VALUES ---
delta = L * 0.000017 * (35 - theta_2) * 1000
x_val, y_val = 1300 + delta, 2300 + (3 * delta)

st.divider()

col_x1, col_x2 = st.columns(2)
with col_x1:
    st.markdown(f"""<div class="metric-calc-box">
        <div class="metric-calc-label">Calculated X (Chart)</div>
        <div class="metric-calc-val">{round(x_val, 1)} mm</div>
    </div>""", unsafe_allow_html=True)
with col_x2:
    x_measured = st.number_input("Site Measured X (mm)", value=float(round(x_val, 1)), step=1.0)

col_y1, col_y2 = st.columns(2)
with col_y1:
    st.markdown(f"""<div class="metric-calc-box">
        <div class="metric-calc-label">Calculated Y (Chart)</div>
        <div class="metric-calc-val">{round(y_val, 1)} mm</div>
    </div>""", unsafe_allow_html=True)
with col_y2:
    y_measured = st.number_input("Site Measured Y (mm)", value=float(round(y_val, 1)), step=1.0)

ist_offset = timezone(timedelta(hours=5, minutes=30))
curr_dt = datetime.now(ist_offset).strftime("%d-%b-%Y %I:%M:%S %p")
struct_disp = selected_struct if "selected_struct" in locals() else "N/A"
area_disp = st.session_state.get("area_name", "Manual Mode")

# --- 9. LOCAL CAMERA AND REPORT ---
import json
st.divider()
photo_structure = str(struct_disp)
if photo_structure in ('Manual Entry', 'N/A'):
    photo_structure = st.text_input('Structure Number', key='geo_structure').strip()
st.caption('Complete inspection entries before opening the camera. Changing entries may reset the camera panel.')
report_data = dict(epoch=st.session_state.get("inspection_epoch", 0), structure=photo_structure, area=area_disp, length=L, temp=theta_2,
                   x=x_val, y=y_val, mx=x_measured, my=y_measured, gps=st.session_state.synced_gps)
# Only numerical/text inspection data enters this iframe. No photo is sent back.
payload = json.dumps(report_data, ensure_ascii=True).replace('<', '\\u003c')
html = r"""
<style>
*{box-sizing:border-box}body{margin:0;font:15px system-ui;color:#e8f4fa;background:#101820}button{border:1px solid #258ba0;border-radius:8px;background:#123747;color:white;padding:12px;font-weight:700;cursor:pointer}button:disabled{opacity:.4}.row{display:flex;gap:8px;align-items:center;margin:10px 0}.row button{flex:1}video,canvas.preview{width:100%;max-height:330px;object-fit:contain;background:#050a0f;border-radius:8px}small{color:#a7b9c4}#status{min-height:38px} [hidden]{display:none!important}
</style>
<div class="row"><strong>Site GPS (from Live Area &amp; Temp sync)</strong></div>
<div id="gpsText">GPS not acquired</div><small id="accuracy"></small>
<div class="row"><button id="open">📷 CAPTURE IMAGE</button><button id="snap" hidden>Take Photo</button><button id="cancel" hidden>Cancel</button></div>
<div id="cameraPanel" hidden style="position:relative;background:#050a0f;padding:8px;border-radius:8px">
<video id="video" autoplay playsinline muted></video>
<div class="row"><button id="torch" hidden>⚡ Torch OFF</button><button id="focus" hidden>Focus</button><button id="full">Full screen</button></div>
<label id="zoomLabel" hidden>Zoom <input id="zoom" type="range"><span id="zoomValue"></span></label>
<div class="row"><button id="snap2">Take Photo</button><button id="close2">Close</button></div>
<small id="cameraInfo"></small></div>
<div id="status" role="status">Photo stays on this device. No file picker.</div>
<div class="row"><button id="remove" hidden>Remove Photo</button></div>
<canvas id="preview" class="preview" width="3600" height="2400"></canvas>
<div class="row"><button id="save">SAVE IMAGE</button><button id="share">SHARE REPORT</button></div>
<small>JPEG · 3600 × 2400 · GPS coordinates printed when available. Address above is from the inspection form.</small>
<hr><strong>LOCAL PATROLLING REGISTER</strong>
<div class="row"><button id="store">STORE DATA + PHOTO</button><button id="export">EXCEL WITH PHOTOS</button></div>
<label>Inspection date <input type="date" id="day"></label>
<div id="registerStatus" role="status"></div><div id="records" style="max-height:220px;overflow:auto"></div>
<script src="https://cdn.jsdelivr.net/npm/exceljs@4.4.0/dist/exceljs.min.js"></script>
<script>
const data = __PAYLOAD__;
const $=id=>document.getElementById(id);let stream=null,photo=null,fix=data.gps,photoFix=null,captured=null,blob=null,revision=0;
const canvas=$('preview'), c=canvas.getContext('2d');
function status(t){$('status').textContent=t;}
function time(d){return d.toLocaleString('en-IN',{timeZone:'Asia/Kolkata',hour12:true})+' IST';}
if(fix){$('gpsText').textContent=fix.lat.toFixed(6)+', '+fix.lon.toFixed(6);$('accuracy').textContent='GPS sync: '+time(new Date(fix.ts));}else{$('gpsText').textContent='No synced GPS. Use Live Area & Temp sync above if required.';}
let track=null,caps={},torchOn=false,opening=false;
async function applyCamera(settings){if(!track)return false;try{await track.applyConstraints({advanced:[settings]});return true;}catch(e){status('Camera control unavailable: '+e.message);return false;}}
async function setupControls(){track=stream.getVideoTracks()[0];caps=track.getCapabilities?track.getCapabilities():{};torchOn=false;$('torch').hidden=!caps.torch;$('torch').textContent='⚡ Torch OFF';const modes=caps.focusMode||[];$('focus').hidden=!modes.includes('single-shot')&&!modes.includes('continuous');if(modes.includes('continuous'))await applyCamera({focusMode:'continuous'});$('zoomLabel').hidden=!caps.zoom;if(caps.zoom){const z=$('zoom');z.min=caps.zoom.min;z.max=caps.zoom.max;z.step=caps.zoom.step||0.1;z.value=track.getSettings().zoom||caps.zoom.min;$('zoomValue').textContent=Number(z.value).toFixed(1)+'×';}$('cameraInfo').textContent='Tap preview to focus where supported. '+(caps.torch?'Torch available.':'Torch not exposed by browser.');}
$('torch').onclick=async()=>{const next=!torchOn;if(await applyCamera({torch:next})){torchOn=track?.getSettings().torch??next;$('torch').textContent='⚡ Torch '+(torchOn?'ON':'OFF');}};
$('zoom').onchange=async()=>{await applyCamera({zoom:Number($('zoom').value)});$('zoomValue').textContent=Number(track?.getSettings().zoom??$('zoom').value).toFixed(1)+'×';};
async function focusAt(point){const modes=caps.focusMode||[];const settings={};if(point&&caps.pointsOfInterest)settings.pointsOfInterest=[point];if(modes.includes('single-shot'))settings.focusMode='single-shot';else if(modes.includes('continuous'))settings.focusMode='continuous';if(Object.keys(settings).length){await applyCamera(settings);status(settings.pointsOfInterest?'Focus requested at selected point.':'Autofocus requested; point focus not exposed.');}else status('Manual focus not exposed by this browser.');}
$('focus').onclick=()=>focusAt();$('video').onclick=e=>{const r=$('video').getBoundingClientRect(),v=$('video'),scale=Math.min(r.width/v.videoWidth,r.height/v.videoHeight),w=v.videoWidth*scale,h=v.videoHeight*scale;if(!w||!h)return;focusAt({x:Math.max(0,Math.min(1,(e.clientX-r.left-(r.width-w)/2)/w)),y:Math.max(0,Math.min(1,(e.clientY-r.top-(r.height-h)/2)/h))});};
$('full').onclick=async()=>{try{if(document.fullscreenElement)await document.exitFullscreen();else await $('cameraPanel').requestFullscreen();}catch(e){status('Full screen not supported here. Use normal preview.');}};
$('snap2').onclick=()=>$('snap').click();$('close2').onclick=()=>$('cancel').click();
function stop(){if(document.fullscreenElement)document.exitFullscreen().catch(()=>{});$('cameraPanel').hidden=true;track=null;caps={};torchOn=false;if(stream)stream.getTracks().forEach(t=>t.stop());stream=null;$('video').srcObject=null;$('video').hidden=true;$('snap').hidden=true;$('cancel').hidden=true;$('open').disabled=false;}
$('open').onclick=async()=>{if(!data.structure){status('Enter structure number first.');return;}try{$('open').disabled=true;stream=await navigator.mediaDevices.getUserMedia({audio:false,video:{facingMode:{ideal:'environment'},width:{ideal:3840},height:{ideal:2160}}});$('video').srcObject=stream;$('video').hidden=false;$('cameraPanel').hidden=false;await $('video').play();await setupControls();status('Aim camera and tap Take Photo.');}catch(e){stop();status('Camera unavailable: '+e.message+' — allow camera permission in browser.');}};
$('cancel').onclick=()=>{stop();status('Camera closed.');};
$('snap').onclick=()=>{const v=$('video');if(!v.videoWidth){status('Camera starting; try again.');return;}photo=document.createElement('canvas');photo.width=v.videoWidth;photo.height=v.videoHeight;photo.getContext('2d').drawImage(v,0,0);captured=new Date();photoFix=fix?{...fix}:null;stop();$('remove').hidden=false;$('open').textContent='↻ RETAKE PHOTO';status('Photo captured locally: '+photo.width+' × '+photo.height+(photoFix?'':' · No synced GPS; photo is not geotagged.'));render();};
$('remove').onclick=()=>{stop();photo=null;photoFix=null;captured=null;$('remove').hidden=true;$('open').textContent='📷 CAPTURE IMAGE';status('Photo removed.');render();};
function text(t,x,y,size=60,color='white',max=1900){c.font=size+'px sans-serif';c.fillStyle=color;c.fillText(String(t),x,y,max);}
function wrap(t,x,y,max,size,lines){c.font=size+'px sans-serif';let words=String(t).split(/\s+/),line='',out=[];for(const w of words){if(line&&c.measureText(line+' '+w).width>max){out.push(line);line=w;}else line=(line+' '+w).trim();}if(line)out.push(line);out.slice(0,lines).forEach((l,i)=>text(l+(i===lines-1&&out.length>lines?'…':''),x,y+i*(size+12),size,'white',max));}
function render(){const rev=++revision;blob=null;$('save').disabled=$('share').disabled=true;c.fillStyle='#050a0f';c.fillRect(0,0,3600,2400);c.strokeStyle='#00d4ff';c.lineWidth=8;c.strokeRect(45,45,3510,2310);text('OHE ATD SMART TOOL RECORD',100,170,90,'#00d4ff',3400);c.fillStyle='#00d4ff';c.fillRect(100,225,3400,5);
let fields=[['DATE & TIME',time(captured||new Date())],['LOCATION / SECTION',data.area],['STRUCTURE NO.',data.structure||'Not entered'],['TENSION LENGTH',data.length+' m'],['TEMPERATURE',data.temp+' °C']];let ys=[350,570,930,1150,1370];fields.forEach(([k,v],i)=>{text(k,110,ys[i],48,'#9daab5');wrap(v,110,ys[i]+85,1900,60,i===1?3:1);});c.fillStyle='#1c2128';c.fillRect(100,1570,1950,710);c.strokeRect(100,1570,1950,710);[['X',data.x,data.mx],['Y',data.y,data.my]].forEach(([a,b,m],i)=>{let y=1690+i*290;text(a+' (Chart): '+Number(b).toFixed(0)+' mm',150,y,70,'#ffb703');text('Measured: '+Number(m).toFixed(0)+' mm',150,y+105,65);});c.strokeRect(2110,275,1390,2025);
if(photo){let ratio=Math.min(1330/photo.width,1590/photo.height),w=photo.width*ratio,h=photo.height*ratio;c.drawImage(photo,2140+(1330-w)/2,305+(1590-h)/2,w,h);text('SITE PHOTO · '+data.structure,2150,1990,48,'#00d4ff',1300);text(time(captured),2150,2070,45,'white',1300);text(photoFix?photoFix.lat.toFixed(6)+', '+photoFix.lon.toFixed(6):'GPS not synced',2150,2150,45,'white',1300);if(photoFix)text('GPS sync: '+time(new Date(photoFix.ts)),2150,2230,42,'white',1300);}else{text('NO SITE PHOTO',2310,1250,65,'#9daab5',1100);}
canvas.toBlob(b=>{if(rev!==revision)return;blob=b;$('save').disabled=$('share').disabled=!b;},'image/jpeg',.92);}
function filename(){const d=captured||new Date(),parts=new Intl.DateTimeFormat('en-GB',{timeZone:'Asia/Kolkata',day:'2-digit',month:'2-digit',year:'numeric',hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'}).formatToParts(d),p=Object.fromEntries(parts.map(x=>[x.type,x.value]));return 'ATD_'+(data.structure||'Unknown').replace(/[^a-zA-Z0-9_-]/g,'-')+'_'+p.day+'-'+p.month+'-'+p.year+'_'+p.hour+p.minute+p.second+'.jpg';}
$('save').onclick=()=>{if(!blob)return;const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download=filename();a.click();setTimeout(()=>URL.revokeObjectURL(url),60000);};
$('share').onclick=async()=>{if(!blob)return;const file=new File([blob],filename(),{type:'image/jpeg'});try{if(navigator.canShare&&navigator.canShare({files:[file]}))await navigator.share({files:[file],title:'OHE ATD Record'});else status('File sharing not supported here. Save Image and attach manually.');}catch(e){status('Share not completed. Use Save Image if needed.');}};

const dayOf=d=>new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Kolkata',year:'numeric',month:'2-digit',day:'2-digit'}).format(d);
$('day').value=dayOf(new Date());
const regStatus=t=>$('registerStatus').textContent=t;
const dbPromise=new Promise((resolve,reject)=>{try{const q=indexedDB.open('OHE_ATD_LOCAL_REGISTER',1);q.onupgradeneeded=()=>q.result.createObjectStore('records',{keyPath:'id'});q.onsuccess=()=>resolve(q.result);q.onerror=()=>reject(q.error);}catch(e){reject(e);}});
async function dbOp(mode,fn){const db=await dbPromise;return new Promise((resolve,reject)=>{const tx=db.transaction('records',mode),q=fn(tx.objectStore('records'));tx.oncomplete=()=>resolve(q.result);tx.onerror=()=>reject(tx.error);tx.onabort=()=>reject(tx.error);});}
async function records(){return (await dbOp('readonly',s=>s.getAll())).filter(r=>r.day===$('day').value).sort((a,b)=>a.ts.localeCompare(b.ts));}
async function refreshRegister(){try{const rows=await records();$('records').replaceChildren();for(const r of rows){const line=document.createElement('div');line.className='row';const label=document.createElement('span');label.textContent=r.structure+' · '+r.temp+' °C · '+time(new Date(r.ts));const del=document.createElement('button');del.textContent='Delete';del.onclick=async()=>{if(confirm('Delete saved inspection '+r.structure+'?')){try{await dbOp('readwrite',s=>s.delete(r.id));await refreshRegister();}catch(e){regStatus(e.message);}}};line.append(label,del);$('records').append(line);}regStatus(rows.length+' inspection(s) saved for selected date.');}catch(e){regStatus('Local storage unavailable: '+e.message);}}
$('day').onchange=refreshRegister;
$('store').onclick=async()=>{if(!photo||!captured||!data.structure){regStatus('Enter structure and capture photo first.');return;}if(!photoFix){regStatus('Sync GPS before capturing photo for this register.');return;}const b=$('store');b.disabled=true;try{const ts=captured.toISOString(),id=data.structure+'|'+ts;const p=document.createElement('canvas'),scale=Math.min(1,1200/Math.max(photo.width,photo.height));p.width=Math.round(photo.width*scale);p.height=Math.round(photo.height*scale);p.getContext('2d').drawImage(photo,0,0,p.width,p.height);const image=p.toDataURL('image/jpeg',.82);const r={...data,id,ts,day:dayOf(captured),gps:photoFix,image,pw:p.width,ph:p.height};await dbOp('readwrite',s=>s.put(r));$('day').value=r.day;await refreshRegister();regStatus('Saved locally: '+r.structure+' · '+(await records()).length+' record(s).');}catch(e){regStatus('Not saved: '+e.message);}finally{b.disabled=false;}};
$('export').onclick=async()=>{const b=$('export');b.disabled=true;try{const rows=await records();if(!rows.length)throw Error('No records for selected date.');if(!window.ExcelJS)throw Error('Excel library not loaded. Reconnect to internet and reload.');const wb=new ExcelJS.Workbook(),ws=wb.addWorksheet('ATD Inspection');ws.mergeCells('A1:M1');ws.getCell('A1').value='ATD INSPECTION REGISTER — '+$('day').value;ws.getRow(1).height=30;ws.getRow(1).font={bold:true,size:16};ws.addRow(['Sr.','Date & Time (IST)','Structure No.','Location','Length (m)','Temp (°C)','X Chart (mm)','X Actual (mm)','Y Chart (mm)','Y Actual (mm)','Latitude','Longitude','Site Photo']);ws.columns.forEach((col,i)=>col.width=[7,27,17,40,14,14,16,16,16,16,15,15,36][i]);ws.getRow(2).eachCell(cell=>{cell.font={bold:true,color:{argb:'FFFFFFFF'}};cell.fill={type:'pattern',pattern:'solid',fgColor:{argb:'FF17465A'}};cell.alignment={wrapText:true,vertical:'middle'};});ws.getRow(2).height=32;rows.forEach((r,i)=>{const row=ws.addRow([i+1,time(new Date(r.ts)),r.structure,r.area,r.length,r.temp,Math.round(r.x),r.mx,Math.round(r.y),r.my,r.gps.lat,r.gps.lon,'']);row.height=145;row.alignment={vertical:'middle',wrapText:true};const img=wb.addImage({base64:r.image,extension:'jpeg'}),scale=Math.min(230/r.pw,180/r.ph);ws.addImage(img,{tl:{col:12.1,row:row.number-1+.03},ext:{width:r.pw*scale,height:r.ph*scale},editAs:'oneCell'});});ws.views=[{state:'frozen',ySplit:2}];ws.pageSetup={orientation:'landscape',fitToPage:true,fitToWidth:1,fitToHeight:0};const bytes=await wb.xlsx.writeBuffer(),url=URL.createObjectURL(new Blob([bytes],{type:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'})),a=document.createElement('a');a.href=url;a.download='ATD_Inspection_'+$('day').value+'.xlsx';a.click();setTimeout(()=>URL.revokeObjectURL(url),60000);regStatus('Excel generated. Check downloads.');}catch(e){regStatus('Export failed: '+e.message);}finally{b.disabled=false;}};
refreshRegister();

window.addEventListener('pagehide',stop);render();
</script>
""".replace('__PAYLOAD__', payload)
st.components.v1.html(html, height=1450, scrolling=True)
st.markdown("<div style='text-align:center;font-size:10px;margin-top:25px;opacity:.6;'>DEVELOPED BY: A.K.MULCHANDANI JE/TRD</div>", unsafe_allow_html=True)
