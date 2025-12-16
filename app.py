import os
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
import pandas as pd
import streamlit as st

# =========================
# CONFIGURACIÓN
# =========================
st.set_page_config(page_title="Riego Diario - Santa Sofía", layout="centered")

# En Render usaremos DB_PATH=/var/data/riego.db
from pathlib import Path
import os

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = str(BASE_DIR / "riego.db")


# =========================
# BASE DE DATOS
# =========================
def get_conn():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS registros (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            fecha TEXT NOT NULL,
            pivote TEXT NOT NULL,
            hora_inicio TEXT NOT NULL,
            hora_fin TEXT NOT NULL,
            metros REAL NOT NULL,
            observaciones TEXT,
            creado_en TEXT NOT NULL
        )
    """)
    conn.commit()
    return conn

CONN = get_conn()

def insert_registro(fecha, pivote, h_ini, h_fin, metros, obs):
    CONN.execute(
        """INSERT INTO registros
        (fecha, pivote, hora_inicio, hora_fin, metros, observaciones, creado_en)
        VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (fecha, pivote, h_ini, h_fin, metros, obs, datetime.now().isoformat())
    )
    CONN.commit()

def delete_registro(reg_id):
    CONN.execute("DELETE FROM registros WHERE id = ?", (reg_id,))
    CONN.commit()

def delete_dia(fecha):
    CONN.execute("DELETE FROM registros WHERE fecha = ?", (fecha,))
    CONN.commit()

def fetch_registros(desde=None, hasta=None):
    q = "SELECT * FROM registros WHERE 1=1"
    p = []
    if desde:
        q += " AND fecha >= ?"
        p.append(desde)
    if hasta:
        q += " AND fecha <= ?"
        p.append(hasta)
    q += " ORDER BY fecha DESC, hora_inicio"
    return pd.read_sql_query(q, CONN, params=p)

# =========================
# CÁLCULOS
# =========================
@dataclass
class Calc:
    horas: float | None
    mph: float | None
    alerta: str

def hhmm(t: time):
    return t.strftime("%H:%M")

def parse_hhmm(s):
    try:
        h, m = map(int, s.split(":"))
        if 0 <= h <= 23 and 0 <= m <= 59:
            return h, m
    except:
        pass
    return None

def calcular(h_ini, h_fin, metros):
    alertas = []
    a = parse_hhmm(h_ini)
    b = parse_hhmm(h_fin)

    if not a or not b:
        return Calc(None, None, "Hora inválida")

    sh, sm = a
    eh, em = b

    start = timedelta(hours=sh, minutes=sm)
    end = timedelta(hours=eh, minutes=em)
    if end < start:
        end += timedelta(days=1)

    horas = (end - start).total_seconds() / 3600
    if horas == 0:
        return Calc(0, None, "Duración = 0")

    mph = metros / horas if horas > 0 else None
    return Calc(round(horas, 2), round(mph, 2), "")

# =========================
# INTERFAZ
# =========================
st.title("🚜 Reporte de Riego — Santa Sofía")

with st.form("captura", clear_on_submit=True):
    fecha = st.date_input("Fecha", value=date.today())
    pivote = st.text_input("Pivote / Unidad", value="Pivote 1")

    c1, c2 = st.columns(2)
    with c1:
        inicio = st.time_input("Hora inicio", value=time(7, 0))
    with c2:
        fin = st.time_input("Hora fin", value=time(9, 0))

    metros = st.number_input("Metros recorridos", min_value=0.0, step=1.0)
    obs = st.text_area("Observaciones")

    prev = calcular(hhmm(inicio), hhmm(fin), metros)
    st.caption(f"Duración: {prev.horas} h | m/h: {prev.mph} {prev.alerta}")

    guardar = st.form_submit_button("Guardar")

if guardar:
    insert_registro(fecha.isoformat(), pivote, hhmm(inicio), hhmm(fin), metros, obs)
    st.success("Registro guardado")

st.divider()

st.subheader("📊 Reporte")

desde = st.date_input("Desde", value=date.today())
hasta = st.date_input("Hasta", value=date.today())

df = fetch_registros(desde.isoformat(), hasta.isoformat())

if df.empty:
    st.info("No hay registros")
else:
    rows = []
    for _, r in df.iterrows():
        c = calcular(r["hora_inicio"], r["hora_fin"], r["metros"])
        rows.append({
            "ID": r["id"],
            "Fecha": r["fecha"],
            "Pivote": r["pivote"],
            "Inicio": r["hora_inicio"],
            "Fin": r["hora_fin"],
            "Horas": c.horas,
            "Metros": r["metros"],
            "m/h": c.mph,
            "Obs": r["observaciones"],
            "Alertas": c.alerta
        })

    rep = pd.DataFrame(rows)
    st.dataframe(rep, use_container_width=True)

st.divider()

st.subheader("🗑️ Borrar datos")

tab1, tab2 = st.tabs(["Borrar registro", "Borrar día completo"])

with tab1:
    if not df.empty:
        ids = rep["ID"].tolist()
        sel = st.selectbox("ID a borrar", ids)
        if st.button("Borrar registro"):
            delete_registro(sel)
            st.success("Registro borrado")
            st.rerun()

with tab2:
    f_borrar = st.date_input("Fecha a borrar", value=date.today(), key="fb")
    if st.checkbox("Confirmar borrado"):
        if st.button("Borrar día"):
            delete_dia(f_borrar.isoformat())
            st.success("Día borrado")
            st.rerun()
