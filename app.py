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
        if location and location.get("latitude"):
            if st.button("🌡️ SYNC LIVE AREA & TEMP"):
                with st.spinner("Syncing..."):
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

# --- 9. GEO-TAGGED REPORT PHOTO ---
from PIL import ImageOps, TiffImagePlugin
import math
import hashlib


def gps_dms(value):
    total = round(abs(value) * 3600 * 1000000)
    degrees, remainder = divmod(total, 3600 * 1000000)
    minutes, seconds = divmod(remainder, 60 * 1000000)
    R = TiffImagePlugin.IFDRational
    return (R(degrees, 1), R(minutes, 1), R(seconds, 1000000))


def make_geo_photo(raw, info, captured):
    photo = ImageOps.exif_transpose(Image.open(io.BytesIO(raw))).convert('RGB')
    w, h = photo.size
    pad = max(12, w // 35)
    size = max(12, w // 30)
    font = ImageFont.load_default(size=size)
    heading = ImageFont.load_default(size=max(14, int(size * 1.2)))
    probe = ImageDraw.Draw(photo)
    lines = []
    for text in [f"Structure No.: {info['structure']}",
                 f"Location: {info['address']}",
                 f"Latitude: {info['lat']:.6f} | Longitude: {info['lon']:.6f}",
                 captured.strftime('Date & Time: %d-%b-%Y | %I:%M:%S %p IST')]:
        line = ''
        for char in text:
            if line and probe.textlength(line + char, font=font) > w - 2 * pad:
                lines.append(line.strip())
                line = ''
            line += char
        if line:
            lines.append(line.strip())
    step = int(size * 1.6)
    panel = 3 * pad + int(size * 1.8) + step * (len(lines) + 1)
    out = Image.new('RGB', (w, h + panel), '#101820')
    out.paste(photo, (0, 0))
    d = ImageDraw.Draw(out)
    d.rectangle((0, h, w, h + max(3, pad // 5)), fill='#00d4ff')
    y = h + pad
    d.text((pad, y), 'GEO-TAGGED SITE PHOTO', font=heading, fill='#00d4ff')
    y += int(size * 1.8)
    for line in lines:
        d.text((pad, y), line, font=font, fill='white')
        y += step
    d.text((pad, y + pad // 2), 'OHE ATD SMART TOOL', font=font, fill='#00d4ff')
    lat, lon = info['lat'], info['lon']
    utc = info['gps_time'].astimezone(timezone.utc)
    R = TiffImagePlugin.IFDRational
    exif = Image.Exif()
    exif[306] = captured.strftime('%Y:%m:%d %H:%M:%S')
    exif[34853] = {0: b'\x02\x03\x00\x00', 1: 'N' if lat >= 0 else 'S',
                   2: gps_dms(lat), 3: 'E' if lon >= 0 else 'W', 4: gps_dms(lon),
                   7: (R(utc.hour), R(utc.minute), R(utc.second)),
                   29: utc.strftime('%Y:%m:%d')}
    result = io.BytesIO()
    out.save(result, format='JPEG', quality=95, subsampling=0, exif=exif)
    return result.getvalue()


st.divider()
st.subheader('📸 Geo-Tagged Site Photo')
st.caption('Refresh device GPS at the site before preparing each photo. Allow camera and location permissions.')
# Reuse the existing GPS widget in automatic mode; show one here in manual mode.
photo_location = streamlit_geolocation() if manual_loc else location
photo_structure = str(struct_disp)
report_photo = None
if photo_structure in ('Manual Entry', 'N/A'):
    photo_structure = st.text_input('Structure Number for Photo', key='geo_structure').strip()
else:
    st.write(f'Structure No.: {photo_structure}')

if 'geo_round' not in st.session_state:
    st.session_state.geo_round = 0
if st.button('📍 PREPARE PHOTO WITH GPS', key='geo_prepare'):
    st.session_state.pop('geo_snapshot', None)
    st.session_state.pop('geo_result', None)
    st.session_state.geo_round += 1
    try:
        if not photo_structure:
            raise ValueError('Enter a structure number.')
        lat = float(photo_location['latitude'])
        lon = float(photo_location['longitude'])
        if not (math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError('Invalid GPS coordinates.')
        if lat == 0 and lon == 0:
            raise ValueError('GPS not ready.')
        gps_time = datetime.now(ist_offset)
        address = 'Address unavailable (GPS coordinates recorded)'
        try:
            response = requests.get('https://nominatim.openstreetmap.org/reverse',
                params={'format': 'json', 'lat': lat, 'lon': lon, 'zoom': 18},
                headers={'User-Agent': 'OHE_ATD_Tool/1.0'}, timeout=6)
            response.raise_for_status()
            address = response.json().get('display_name') or address
        except Exception:
            pass
        st.session_state.geo_snapshot = dict(lat=lat, lon=lon, address=address,
            structure=photo_structure, gps_time=gps_time)
    except (TypeError, KeyError, ValueError) as e:
        st.warning(f'GPS/photo preparation failed: {e}. Refresh device GPS and try again.')

snapshot = st.session_state.get('geo_snapshot')
if snapshot:
    st.write(f"GPS selected: {snapshot['lat']:.6f}, {snapshot['lon']:.6f}")
    st.caption(f"{snapshot['address']} | Structure: {snapshot['structure']}")
    camera = st.file_uploader('📷 Add original HD camera photo', type=['jpg', 'jpeg', 'png'], key=f'geo_camera_{st.session_state.geo_round}')
    st.caption('On Android choose Camera if offered, or take a full-resolution photo in the Camera app and select it here.')
    if camera is not None:
        raw = camera.getvalue()
        digest = hashlib.sha256(raw).hexdigest()
        saved = st.session_state.get('geo_result')
        if not saved or saved['digest'] != digest:
            st.session_state.pop('geo_result', None)
            captured = datetime.now(ist_offset)
            if photo_structure != snapshot['structure']:
                st.warning('Structure changed. Prepare a new photo.')
            elif (captured - snapshot['gps_time']).total_seconds() > 300:
                st.warning('GPS preparation expired. Refresh GPS and prepare again.')
            else:
                try:
                    jpg = make_geo_photo(raw, snapshot, captured)
                    st.session_state.geo_result = dict(digest=digest, jpg=jpg,
                        filename=captured.strftime('Geo_Photo_%Y%m%d_%H%M%S.jpg'),
                        size=ImageOps.exif_transpose(Image.open(io.BytesIO(raw))).size)
                except Exception as e:
                    st.error(f'Photo processing failed: {e}')
    # Keep processed photo across Streamlit reruns; clear explicitly below.
    if st.button('Remove photo / retake', key='geo_remove'):
        st.session_state.pop('geo_result', None)
        st.session_state.pop('geo_snapshot', None)
        st.session_state.geo_round += 1
        st.rerun()

    saved = st.session_state.get('geo_result')
    if saved and snapshot['structure'] == photo_structure:
        st.image(saved['jpg'], caption='Geo-tagged photo preview')
        st.caption(f"Original photo: {saved['size'][0]} × {saved['size'][1]} px")
        if min(saved['size']) < 720:
            st.warning('Low-resolution photo. Retake using your phone camera at full resolution.')
        report_photo = saved
st.caption('Use a freshly captured original camera photo, not a screenshot or an old gallery photo. GPS is device-reported; photo time is server receipt time (IST). Address: OpenStreetMap contributors.')

# --- 10. ULTRA HD IMAGE CARD GENERATOR ---
scale = 3
width, height = 900 * scale, 570 * scale
img = Image.new("RGB", (width, height), color="#050a0f")
draw = ImageDraw.Draw(img)

try:
    font_title = ImageFont.load_default(size=25 * scale)
    font_body = ImageFont.load_default(size=17 * scale)
    font_val = ImageFont.load_default(size=19 * scale)
except Exception:
    font_title = font_body = font_val = ImageFont.load_default()

draw.rectangle([20 * scale, 20 * scale, width - 20 * scale, height - 20 * scale], outline="#00d4ff", width=5 * scale)
draw.text((40 * scale, 40 * scale), "OHE ATD SMART TOOL RECORD", fill="#00d4ff", font=font_title)
draw.line([(40 * scale, 100 * scale), (width - 40 * scale, 100 * scale)], fill="#00d4ff", width=3 * scale)

lines = [
    f"Date & Time: {curr_dt}",
    f"Location / Section: {area_disp[:40]}",
    f"Structure No: {photo_structure or struct_disp}",
    f"Tension Length (L): {L} m",
    f"Temperature: {theta_2} °C",
]
y_off = 120 * scale
for line in lines:
    draw.text((40 * scale, y_off), line, fill="#ffffff", font=font_body)
    y_off += 40 * scale

draw.rectangle([40 * scale, 340 * scale, width - 40 * scale, 520 * scale], fill="#1c2128", outline="#00d4ff", width=3 * scale)
draw.text((60 * scale, 360 * scale), f"X (Chart): {x_val:.0f} mm  |  X (Measured): {x_measured:.0f} mm", fill="#ffb703", font=font_val)
draw.text((60 * scale, 430 * scale), f"Y (Chart): {y_val:.0f} mm  |  Y (Measured): {y_measured:.0f} mm", fill="#ffb703", font=font_val)

if report_photo is not None:
    with Image.open(io.BytesIO(report_photo['jpg'])) as tagged:
        tagged.load()
        report_exif = tagged.getexif()
        canvas = Image.new('RGB', (3600, 2400), '#050a0f')
        d = ImageDraw.Draw(canvas)
        title = ImageFont.load_default(size=90)
        body = ImageFont.load_default(size=60)
        small = ImageFont.load_default(size=48)
        d.rectangle((45,45,3555,2355), outline='#00d4ff', width=8)
        d.text((100,85), 'OHE ATD SMART TOOL RECORD', font=title, fill='#00d4ff')
        d.line((100,225,3500,225), fill='#00d4ff', width=5)
        y = 310
        for label, value in [('DATE & TIME', curr_dt), ('LOCATION / SECTION', area_disp[:140]), ('STRUCTURE NO.', str(photo_structure or struct_disp)), ('TENSION LENGTH', f'{L} m'), ('TEMPERATURE', f'{theta_2} °C')]:
            d.text((110,y), label, font=small, fill='#9daab5')
            y += 70
            line = ''
            for word in str(value).split():
                candidate = (line + ' ' + word).strip()
                if line and d.textlength(candidate, font=body) > 1900:
                    d.text((110,y), line, font=body, fill='white'); y += 78; line = word
                else:
                    line = candidate
            d.text((110,y), line, font=body, fill='white'); y += 110
        y = max(y+30, 1570)
        d.rectangle((100,y,2050,2280), fill='#1c2128', outline='#00d4ff', width=5)
        for i, (axis, calc, measured) in enumerate([('X',x_val,x_measured),('Y',y_val,y_measured)]):
            yy = y+45+i*230
            d.text((150,yy), f'{axis} (Chart): {calc:.0f} mm', font=body, fill='#ffb703')
            d.text((150,yy+90), f'Measured: {measured:.0f} mm', font=body, fill='white')
        d.rectangle((2110,275,3500,2300), outline='#00d4ff', width=5)
        fitted = ImageOps.contain(tagged.convert('RGB'), (1330,1965), Image.Resampling.LANCZOS)
        canvas.paste(fitted, (2110+(1390-fitted.width)//2,275+(2025-fitted.height)//2))
        img = canvas
else:
    report_exif = None
buf = io.BytesIO()
if report_exif is not None:
    img.save(buf, format='JPEG', quality=92, subsampling=0, optimize=True, exif=report_exif)
else:
    img.save(buf, format='JPEG', quality=92, subsampling=0, optimize=True)
st.image(buf.getvalue(), caption='Final report preview (same file as Save Image)')
if report_photo is not None:
    st.success('Site photo included in report.')
else:
    st.warning('Report currently has no site photo. Prepare GPS and add a photo before saving if required.')
st.caption(f'Report resolution: {img.width} × {img.height} px | {len(buf.getvalue()) / 1048576:.2f} MB')

# --- 11. SAVE & SHARE BUTTONS ---
b64_img = base64.b64encode(buf.getvalue()).decode("utf-8")
file_name_ts = f"ATD_Record_{datetime.now(ist_offset).strftime('%Y%m%d_%H%M%S')}.jpg"

share_text = f"""⚡ *OHE ATD INSPECTION RECORD* ⚡
📅 Date: {curr_dt}
📍 Section: {area_disp[:35]}
🏗️ Mast: {photo_structure or struct_disp}
📏 Tension Length (L): {L} m
🌡️ Temp: {theta_2} °C
-----------------------------
🔹 *X (Pulley Gap):* Calc {x_val:.0f} mm | Measured {x_measured:.0f} mm
🔹 *Y (Weight Ht):* Calc {y_val:.0f} mm | Measured {y_measured:.0f} mm
-----------------------------
_Report generated via OHE ATD Smart Tool_"""

encoded_text = urllib.parse.quote(share_text)
whatsapp_fallback_url = f"https://api.whatsapp.com/send?text={encoded_text}"

btn_col1, btn_col2 = st.columns(2)
with btn_col1:
    def notify_save():
        st.toast("✅ Image Saved Successfully!", icon="💾")

    st.download_button(
        label="💾 SAVE IMAGE",
        data=buf.getvalue(),
        file_name=file_name_ts,
        mime="image/jpeg",
        on_click="ignore",
        use_container_width=True,
        disabled=bool(snapshot and report_photo is None)
    )

with btn_col2:
    share_button_html = f"""
    <div style="display: flex; justify-content: center;">
        <button id="shareBtn" style="
            background-color: #25D366;
            color: white;
            border: 1.5px solid #20ba5a;
            font-weight: bold;
            font-size: 14px;
            width: 100%;
            height: 42px;
            border-radius: 8px;
            cursor: pointer;
        ">📲 SHARE REPORT</button>
    </div>

    <script>
    document.getElementById('shareBtn').onclick = async function() {{
        const b64Data = '{b64_img}';
        const fileName = '{file_name_ts}';
        const shareMsg = decodeURIComponent('{encoded_text}');

        try {{
            const byteCharacters = atob(b64Data);
            const byteNumbers = new Array(byteCharacters.length);
            for (let i = 0; i < byteCharacters.length; i++) {{
                byteNumbers[i] = byteCharacters.charCodeAt(i);
            }}
            const byteArray = new Uint8Array(byteNumbers);
            const blob = new Blob([byteArray], {{ type: 'image/jpeg' }});
            const file = new File([blob], fileName, {{ type: 'image/jpeg' }});

            if (navigator.canShare && navigator.canShare({{ files: [file] }})) {{
                await navigator.share({{
                    title: 'OHE ATD Record',
                    text: shareMsg,
                    files: [file]
                }});
            }} else if (navigator.share) {{
                alert("Image sharing unavailable. Save the report and attach it manually; only text will be shared now.");
                await navigator.share({{
                    title: 'OHE ATD Record',
                    text: shareMsg
                }});
            }} else {{
                alert('Image sharing unavailable. Use SAVE IMAGE and attach the report manually.');
            }}
        }} catch (err) {{
            alert('Image sharing unavailable. Use SAVE IMAGE and attach the report manually.');
        }}
    }};
    </script>
    """
    if not (snapshot and report_photo is None):
        st.components.v1.html(share_button_html, height=52)
    else:
        st.info("Add the prepared photo before sharing.")

st.markdown("<div style='text-align: center; font-size: 10px; margin-top: 25px; opacity: 0.6;'>DEVELOPED BY: A.K.MULCHANDANI JE/TRD</div>", unsafe_allow_html=True)