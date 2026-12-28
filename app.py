import io
import json
import random
import streamlit as st
import pandas as pd
import plotly.express as px
from google import genai
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseUpload
from supabase import create_client, Client

st.set_page_config(page_title="Simulador de Estrategia de Marketing", page_icon="🚀", layout="wide")
# ==========================================================
# ESTILO VISUAL PARA GRÁFICOS DE PLOTLY
# ==========================================================
PALETA_GRAFICOS = [
    "#4F46E5",  # Índigo principal
    "#0EA5E9",  # Azul cielo
    "#10B981",  # Verde esmeralda
    "#F59E0B",  # Ámbar
    "#EC4899",  # Rosa
    "#8B5CF6",  # Violeta
    "#14B8A6",  # Turquesa
    "#64748B",  # Gris pizarra
]


def estilizar_grafico(fig, titulo: str = None, es_linea: bool = False):
    fig.update_layout(
        title=dict(
            text=titulo,
            font=dict(size=15, color="#0F172A", family="Inter, sans-serif"),
            x=0,
            xanchor="left",
            y=0.96,
            yanchor="top",
        ) if titulo else None,
        font=dict(family="Inter, sans-serif", color="#334155", size=12),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=10, r=10, t=55 if titulo else 20, b=70),
        hovermode="x unified" if es_linea else "closest",
        legend=dict(
            orientation="h",
            yanchor="top",
            y=-0.22,
            xanchor="center",
            x=0.5,
            title=None,
            font=dict(size=11),
        ),
        colorway=PALETA_GRAFICOS,
    )
    fig.update_xaxes(
        showgrid=False,
        linecolor="#E2E8F0",
        tickfont=dict(color="#64748B"),
        title_font=dict(color="#475569"),
    )
    fig.update_yaxes(
        showgrid=True,
        gridcolor="#F1F5F9",
        zerolinecolor="#E2E8F0",
        tickfont=dict(color="#64748B"),
        title_font=dict(color="#475569"),
    )
    return fig
st.markdown("""
<style>
    /* Importar tipografía limpia (Inter) */
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
    html, body, [class*="css"] {
        font-family: 'Inter', sans-serif;
    }

    /* Reducir margen superior vacío */
    .block-container {
        padding-top: 2rem;
        padding-bottom: 3rem;
        max-width: 1200px;
    }

    /* Estilo de tarjeta para st.metric */
    div[data-testid="stMetric"] {
        background-color: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 12px;
        padding: 16px 20px;
        box-shadow: 0 1px 3px rgba(15, 23, 42, 0.05);
        transition: transform 0.15s ease, box-shadow 0.15s ease;
    }
    div[data-testid="stMetric"]:hover {
        transform: translateY(-2px);
        box-shadow: 0 4px 12px rgba(15, 23, 42, 0.08);
    }
    div[data-testid="stMetricLabel"] {
        font-size: 0.85rem;
        font-weight: 500;
        color: #64748B;
    }
    div[data-testid="stMetricValue"] {
        font-size: 1.65rem;
        font-weight: 700;
        color: #0F172A;
    }

    /* Botones más modernos */
    div.stButton > button {
        border-radius: 8px;
        font-weight: 600;
        padding: 0.5rem 1.2rem;
        transition: all 0.15s ease;
    }
    div.stButton > button[kind="primary"] {
        box-shadow: 0 2px 4px rgba(79, 70, 229, 0.25);
    }

    /* Pestañas (st.tabs) más limpias */
    button[data-baseweb="tab"] {
        font-weight: 600;
        color: #64748B;
        padding-bottom: 10px;
    }
    button[data-baseweb="tab"][aria-selected="true"] {
        color: #4F46E5;
    }

    /* Contenedores con borde (st.container(border=True)) */
    div[data-testid="stVerticalBlockBorderWrapper"] {
        background-color: #FFFFFF;
        border-radius: 12px;
        border: 1px solid #E2E8F0;
        box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
    }

    /* Ocultar menú de Streamlit y footer por defecto */
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    /* Nivel 1: Navegación principal más evidente */
    div[data-testid="stButton"] > button {
        min-height: 2.95rem;
        font-size: 0.96rem;
        font-weight: 600;
        letter-spacing: 0.01em;
    }

    /* Separar visualmente las barras de navegación */
    .nav-label {
        font-size: 0.72rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.08em;
        color: #64748B;
        margin-bottom: 0.35rem;
    }
</style>
""", unsafe_allow_html=True)

# ==========================================================
# CONEXIÓN A SUPABASE (1 fila por equipo + fila "meta")
# ==========================================================
META_ID = "meta"


@st.cache_resource
def get_supabase() -> Client:
    return create_client(st.secrets["SUPABASE_URL"], st.secrets["SUPABASE_KEY"])


def cargar_estado_db():
    sb = get_supabase()
    res = sb.table("estado_partida").select("id, data").execute()
    if not res.data:
        return False

    filas = {row["id"]: row["data"] for row in res.data}
    if META_ID not in filas:
        return False

    meta = filas[META_ID]
    st.session_state.config = meta["config"]
    st.session_state.ronda_actual = meta["ronda_actual"]
    st.session_state.historial_global = meta["historial_global"]
    st.session_state.equipos = {
        k: v for k, v in filas.items() if k.startswith("equipo")
    }
    st.session_state.equipos = dict(
        sorted(st.session_state.equipos.items(), key=lambda x: int(x[0].replace("equipo", "")))
    )
    return True


def guardar_equipo_db(eq_id: str):
    """Guarda solo la fila de un equipo (evita pisar a los demás)."""
    sb = get_supabase()
    sb.table("estado_partida").upsert({
        "id": eq_id,
        "data": st.session_state.equipos[eq_id],
    }).execute()


def guardar_estado_db():
    """Guarda la partida completa (usar solo desde el panel del profesor o al iniciar)."""
    sb = get_supabase()
    meta_payload = {
        "config": st.session_state.config,
        "ronda_actual": st.session_state.ronda_actual,
        "historial_global": st.session_state.historial_global,
    }
    filas = [{"id": META_ID, "data": meta_payload}]
    for eq_id, eq_data in st.session_state.equipos.items():
        filas.append({"id": eq_id, "data": eq_data})
    sb.table("estado_partida").upsert(filas).execute()


# ==========================================================
# CONEXIÓN A GOOGLE DRIVE (subida de PDFs, imágenes y vídeos)
# ==========================================================
GDRIVE_SCOPES = ["https://www.googleapis.com/auth/drive.file"]


@st.cache_resource
def get_gdrive_service():
    cfg = st.secrets["gdrive_oauth"]
    creds = Credentials(
        token=None,
        refresh_token=cfg["refresh_token"],
        token_uri="https://oauth2.googleapis.com/token",
        client_id=cfg["client_id"],
        client_secret=cfg["client_secret"],
        scopes=GDRIVE_SCOPES,
    )
    return build("drive", "v3", credentials=creds)

def subir_a_drive(uploaded_file, prefijo: str = ""):
    """Sube un archivo de Streamlit a la carpeta configurada en Google Drive y devuelve su enlace."""
    if uploaded_file is None:
        return None
    try:
        service = get_gdrive_service()
        folder_id = st.secrets["GDRIVE_FOLDER_ID"]
        nombre_archivo = f"{prefijo}_{uploaded_file.name}" if prefijo else uploaded_file.name
        mime_type = uploaded_file.type or "application/octet-stream"
        media = MediaIoBaseUpload(
            io.BytesIO(uploaded_file.getvalue()),
            mimetype=mime_type,
            resumable=False,
        )
        metadata = {"name": nombre_archivo, "parents": [folder_id]}
        archivo = service.files().create(
            body=metadata,
            media_body=media,
            fields="id, name, webViewLink",
            supportsAllDrives=True,
        ).execute()
        return archivo.get("webViewLink") or f"https://drive.google.com/file/d/{archivo.get('id')}/view"
    except Exception as e:
        st.error(f"Error al subir '{uploaded_file.name}' a Google Drive: {e}")
        return None


# ==========================================================
# CONEXIÓN A GEMINI (evaluación de copys)
# ==========================================================
@st.cache_resource
def get_gemini():
    return genai.Client(api_key=st.secrets["GEMINI_API_KEY"])


def evaluar_copy_gemini(producto: str, target: str, copy_texto: str):
    prompt = f"""
    Eres un profesor de marketing evaluando el copy de un anuncio en redes sociales.
    Producto: {producto}
    Público objetivo (poder adquisitivo): {target}
    Copy del alumno: "{copy_texto}"

    Devuelve ÚNICAMENTE un JSON válido con este formato exacto:
    {{"multiplicador": 1.05, "feedback": "Frase breve y constructiva (máx. 25 palabras)"}}
    Donde "multiplicador" está entre 0.80 (muy flojo/irrelevante) y 1.20 (excelente y persuasivo).
    """
    try:
        client = get_gemini()
        resp = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
            config={"response_mime_type": "application/json"},
        )
        data = json.loads(resp.text)
        mult = max(0.80, min(1.20, float(data.get("multiplicador", 1.0))))
        return mult, data.get("feedback", "")
    except Exception:
        palabras = len(copy_texto.strip().split())
        return (1.12 if palabras >= 10 else 0.95), "Evaluación automática de respaldo."


# ==========================================================
# CONFIGURACIÓN DEL MERCADO
# ==========================================================
PROFE_PASS = "Maestr0.."
MERCADO_USUARIOS = 100000
PRESUPUESTO_INICIAL = 7500.0
COSTE_INNOVACION_PRODUCTO = 2800.0
COSTE_FABRICA_PROPIA = 6500.0
COSTE_REBRANDING = 500.0
RONDA_MIN_REBRANDING = 3
MAX_ORGANICOS_POR_RONDA = 3

# Préstamos
IMPORTE_PRESTAMO = 5000.0
CUOTA_PRESTAMO = 2750.0  # Devolver en 2 rondas (10% interés total)

# Costes de mejoras (por nivel)
COSTE_WEB = {1: 900.0, 2: 1400.0, 3: 2000.0}
COSTE_TIENDA_VIA = {2: 800.0, 3: 1300.0}
COSTE_PROD_MEJORA = {2: 1000.0, 3: 1600.0}

# Costes de informes exclusivos
COSTES_INFORMES = {
    "Informe de competencia": 600.0,
    "Informe de comportamiento del consumidor": 500.0,
    "Informe de desglose de reputación": 400.0,
    "Informe de eficiencia de marketing (CAC/ROI)": 450.0,
    "Informe de tendencias y previsión": 550.0,
}

COSTE_STOCK_UNIT_RATIO = 0.08

DISTANCIAS = ["Cerca", "Media distancia", "Lejos"]
PODERES = ["Bajo", "Medio-bajo", "Medio", "Medio-alto", "Alto"]
INTENSIDADES = ["Bajo", "Medio", "Alto"]
MULT_INTENSIDAD = {
    "Bajo": {"coste": 0.65, "impacto": 0.70, "alcance": 0.65},
    "Medio": {"coste": 1.00, "impacto": 1.00, "alcance": 1.00},
    "Alto": {"coste": 1.55, "impacto": 1.45, "alcance": 1.50},
}

PRODUCTOS = {
    "Consola retro física": {
        "coste_base": 45.0, "demanda_base": 140,
        "desc": "Consola que solo funciona con cartuchos en plena era digital.",
        "afin_poder": {"Bajo": 0.55, "Medio-bajo": 0.85, "Medio": 1.10, "Medio-alto": 1.22, "Alto": 1.25},
        "afin_dist": {"Cerca": 0.25, "Media distancia": 0.35, "Lejos": 0.40},
        "persona": {"edad": "28–42 años", "trabajo": "Desarrollador, diseñador o técnico", "gustos": "Nostalgia, coleccionismo, tecnología retro", "aficiones": "Videojuegos clásicos, series sci-fi, podcasts", "rutinas": "Juega por las noches o fines de semana tras el trabajo; compra online tras ver reviews."},
    },
    "Zapatillas de plástico oceánico": {
        "coste_base": 32.0, "demanda_base": 190,
        "desc": "Calzado fabricado 100% con residuos recuperados del mar.",
        "afin_poder": {"Bajo": 0.65, "Medio-bajo": 0.90, "Medio": 1.15, "Medio-alto": 1.22, "Alto": 1.18},
        "afin_dist": {"Cerca": 0.25, "Media distancia": 0.35, "Lejos": 0.40},
        "persona": {"edad": "22–38 años", "trabajo": "Marketing, educación, sectores creativos o remoto", "gustos": "Moda minimalista, sostenibilidad, diseño urbano", "aficiones": "Running, senderismo, escapadas de fin de semana", "rutinas": "Camina o va en bici a diario; revisa el origen de las marcas antes de comprar."},
    },
    "Bebida energética natural": {
        "coste_base": 1.8, "demanda_base": 2200,
        "desc": "Alternativa saludable sin azúcar ni taurina con frutas exóticas.",
        "afin_poder": {"Bajo": 1.15, "Medio-bajo": 1.22, "Medio": 1.18, "Medio-alto": 1.00, "Alto": 0.85},
        "afin_dist": {"Cerca": 0.50, "Media distancia": 0.30, "Lejos": 0.20},
        "persona": {"edad": "18–32 años", "trabajo": "Estudiante universitario, opositor o profesional joven", "gustos": "Vida saludable, sabores exóticos, rendimiento", "aficiones": "Gimnasio, deportes de equipo, festivales", "rutinas": "Consume entre clases o antes de entrenar; compra por impulso en tienda física o packs online."},
    },
    "Huertos para micro-pisos": {
        "coste_base": 24.0, "demanda_base": 210,
        "desc": "Kits de cultivo doméstico para viviendas de menos de 40 m².",
        "afin_poder": {"Bajo": 0.80, "Medio-bajo": 1.05, "Medio": 1.20, "Medio-alto": 1.12, "Alto": 0.98},
        "afin_dist": {"Cerca": 0.45, "Media distancia": 0.35, "Lejos": 0.20},
        "persona": {"edad": "26–40 años", "trabajo": "Profesional urbano en oficina o teletrabajo", "gustos": "Decoración del hogar, comida real, slow living", "aficiones": "Cocina casera, plantas, tutoriales DIY", "rutinas": "Pasa bastante tiempo en casa; busca productos compactos y fáciles de mantener."},
    },
    "Ropa de talla única inteligente": {
        "coste_base": 28.0, "demanda_base": 195,
        "desc": "Prendas tecnológicas que se ajustan automáticamente al cuerpo.",
        "afin_poder": {"Bajo": 0.70, "Medio-bajo": 0.92, "Medio": 1.10, "Medio-alto": 1.22, "Alto": 1.25},
        "afin_dist": {"Cerca": 0.25, "Media distancia": 0.35, "Lejos": 0.40},
        "persona": {"edad": "24–45 años", "trabajo": "Consultoría, ventas, viajeros frecuentes", "gustos": "Comodidad, innovación textil, practicidad", "aficiones": "Viajes, yoga, moda funcional", "rutinas": "Prioriza prendas versátiles para no perder tiempo eligiendo talla o devolviendo pedidos."},
    },
    "Cámaras analógicas para la Gen Z": {
        "coste_base": 35.0, "demanda_base": 165,
        "desc": "Relanzamiento de cámaras de carrete enfocadas al público joven.",
        "afin_poder": {"Bajo": 1.00, "Medio-bajo": 1.15, "Medio": 1.20, "Medio-alto": 1.05, "Alto": 0.90},
        "afin_dist": {"Cerca": 0.25, "Media distancia": 0.35, "Lejos": 0.40},
        "persona": {"edad": "17–26 años", "trabajo": "Estudiante, creador de contenido o primer empleo", "gustos": "Estética vintage, autenticidad, lo físico frente a lo digital", "aficiones": "Fotografía, conciertos, cafés de especialidad, TikTok", "rutinas": "Sale con amigos los fines de semana y comparte fotos reveladas en redes sociales."},
    },
    "Botella de agua con autolimpieza UV": {
        "coste_base": 16.0, "demanda_base": 320,
        "desc": "Botella térmica con luz UV en el tapón que desinfecta en minutos.",
        "afin_poder": {"Bajo": 0.72, "Medio-bajo": 0.95, "Medio": 1.15, "Medio-alto": 1.22, "Alto": 1.18},
        "afin_dist": {"Cerca": 0.30, "Media distancia": 0.35, "Lejos": 0.35},
        "persona": {"edad": "24–42 años", "trabajo": "Oficina, sanidad, deporte o viajes frecuentes", "gustos": "Higiene, gadgets útiles, diseño limpio", "aficiones": "Trekking, pilates, turismo activo", "rutinas": "Lleva la botella consigo todo el día (oficina, transporte y gimnasio)."},
    },
    "Mochila antirrobo con panel solar": {
        "coste_base": 30.0, "demanda_base": 185,
        "desc": "Mochila urbana y de viaje que carga el móvil con energía solar.",
        "afin_poder": {"Bajo": 0.68, "Medio-bajo": 0.90, "Medio": 1.10, "Medio-alto": 1.22, "Alto": 1.25},
        "afin_dist": {"Cerca": 0.20, "Media distancia": 0.35, "Lejos": 0.45},
        "persona": {"edad": "22–44 años", "trabajo": "Nómada digital, ingeniero, estudiante o viajero", "gustos": "Seguridad, autonomía energética, organización", "aficiones": "Viajes low-cost, senderismo, tecnología portátil", "rutinas": "Usa transporte público a diario y trabaja o estudia en movimiento."},
    },
    "Kit de cerveza artesanal en casa": {
        "coste_base": 22.0, "demanda_base": 240,
        "desc": "Todo el equipo e ingredientes para fabricar cerveza sin experiencia.",
        "afin_poder": {"Bajo": 0.80, "Medio-bajo": 1.05, "Medio": 1.20, "Medio-alto": 1.15, "Alto": 1.02},
        "afin_dist": {"Cerca": 0.40, "Media distancia": 0.35, "Lejos": 0.25},
        "persona": {"edad": "25–48 años", "trabajo": "Sectores variados (oficina, industria, comercio)", "gustos": "Gastronomía, experiencias DIY, regalos originales", "aficiones": "Reuniones con amigos, barbacoas, cata de cervezas", "rutinas": "Disfruta de planes caseros en fin de semana y valora las instrucciones claras."},
    },
    "Cuaderno reutilizable": {
        "coste_base": 8.0, "demanda_base": 650,
        "desc": "Libreta borrable con paño húmedo para usar cientos de veces.",
        "afin_poder": {"Bajo": 1.12, "Medio-bajo": 1.20, "Medio": 1.15, "Medio-alto": 1.00, "Alto": 0.85},
        "afin_dist": {"Cerca": 0.40, "Media distancia": 0.35, "Lejos": 0.25},
        "persona": {"edad": "16–38 años", "trabajo": "Estudiante, docente o profesional de oficina", "gustos": "Productividad, orden, ahorro de papel", "aficiones": "Lectura, planificación (journaling), cursos online", "rutinas": "Toma apuntes a diario y digitaliza sus notas con el móvil."},
    },
}

PROVEEDORES = {
    "Proveedor coste bajo (menor calidad)": {"mult_coste": 0.78, "calidad": 0.80, "inversion": 0.0, "rep_delta": -3.0},
    "Proveedor coste medio (inicial)": {"mult_coste": 1.00, "calidad": 1.00, "inversion": 0.0, "rep_delta": 0.0},
    "Proveedor alta calidad (mayor coste)": {"mult_coste": 1.28, "calidad": 1.25, "inversion": 0.0, "rep_delta": 4.0},
    f"Fábrica propia (inversión {COSTE_FABRICA_PROPIA:,.0f} €)": {"mult_coste": 0.65, "calidad": 1.20, "inversion": COSTE_FABRICA_PROPIA, "rep_delta": 5.0},
}

TRANSPORTISTAS = {
    "Coste bajo (tarda 15 días)": {"coste_unit": 1.0, "coste_fijo": 120.0, "bono_dist": {"Cerca": 1.05, "Media distancia": 0.82, "Lejos": 0.62}, "rep_delta": -3.0},
    "Coste medio (tarda 4-7 días)": {"coste_unit": 2.4, "coste_fijo": 280.0, "bono_dist": {"Cerca": 1.05, "Media distancia": 1.05, "Lejos": 0.98}, "rep_delta": 0.0},
    "Coste alto (tarda 24-48 horas)": {"coste_unit": 4.2, "coste_fijo": 480.0, "bono_dist": {"Cerca": 1.10, "Media distancia": 1.20, "Lejos": 1.30}, "rep_delta": 3.0},
}

MEDIOS_DIST = {
    "Sólo presencial": {"coste_fijo": 200.0, "alcance": 0.95, "bono_dist": {"Cerca": 1.30, "Media distancia": 0.60, "Lejos": 0.15}},
    "Sólo online": {"coste_fijo": 280.0, "alcance": 1.15, "bono_dist": {"Cerca": 0.85, "Media distancia": 1.15, "Lejos": 1.35}},
    "Mixto": {"coste_fijo": 520.0, "alcance": 1.35, "bono_dist": {"Cerca": 1.15, "Media distancia": 1.20, "Lejos": 1.25}},
}

CANALES_MKT = {
    "Exterior": {
        "Carteles": {"coste": 350, "impacto": 0.07, "alcance_base": 2500, "dist_opt": "Cerca"},
        "Mupis": {"coste": 650, "impacto": 0.11, "alcance_base": 5500, "dist_opt": "Cerca"},
        "Marquesinas": {"coste": 850, "impacto": 0.13, "alcance_base": 7500, "dist_opt": "Media distancia"},
        "Circuito de autobuses": {"coste": 1200, "impacto": 0.17, "alcance_base": 12000, "dist_opt": "Media distancia"},
    },
    "Tradicional": {
        "Radio": {"coste": 1000, "impacto": 0.15, "alcance_base": 14000, "dist_opt": "Media distancia"},
        "TV": {"coste": 2800, "impacto": 0.34, "alcance_base": 38000, "dist_opt": "Lejos"},
    },
    "Digital de pago": {
        "Meta Ads": {"coste": 600, "impacto": 0.14, "alcance_base": 9000, "dist_opt": "Media distancia"},
        "TikTok Ads": {"coste": 700, "impacto": 0.16, "alcance_base": 12000, "dist_opt": "Lejos"},
        "YouTube Ads": {"coste": 850, "impacto": 0.18, "alcance_base": 13500, "dist_opt": "Lejos"},
        "SEM (Google Ads)": {"coste": 750, "impacto": 0.15, "alcance_base": 8000, "dist_opt": "Lejos"},
        "Influencer de pago": {"coste": 1300, "impacto": 0.22, "alcance_base": 18000, "dist_opt": "Lejos"},
    },
    "Orgánico (sin coste directo)": {
        "Instagram orgánico": {"coste": 0, "impacto": 0.05, "alcance_base": 2200, "dist_opt": "Media distancia"},
        "Facebook orgánico": {"coste": 0, "impacto": 0.04, "alcance_base": 1600, "dist_opt": "Cerca"},
        "TikTok orgánico": {"coste": 0, "impacto": 0.06, "alcance_base": 3200, "dist_opt": "Lejos"},
        "YouTube orgánico": {"coste": 0, "impacto": 0.05, "alcance_base": 2500, "dist_opt": "Lejos"},
        "SEO": {"coste": 0, "impacto": 0.06, "alcance_base": 3000, "dist_opt": "Lejos"},
        "Email marketing": {"coste": 0, "impacto": 0.04, "alcance_base": 1500, "dist_opt": "Cerca"},
        "Influencer sin coste": {"coste": 0, "impacto": 0.06, "alcance_base": 2800, "dist_opt": "Media distancia"},
    },
    "BTL / Experiencial": {
        "Street marketing": {"coste": 700, "impacto": 0.13, "alcance_base": 4500, "dist_opt": "Cerca"},
        "Ambient marketing": {"coste": 950, "impacto": 0.16, "alcance_base": 6200, "dist_opt": "Cerca"},
    },
}

# ==========================================================
# VENTANAS DE CONFIRMACIÓN (MODALES)
# ==========================================================
@st.dialog("Confirmar préstamo bancario")
def modal_confirmar_prestamo(eq):
    st.write(f"Vas a solicitar un préstamo de **{IMPORTE_PRESTAMO:,.0f} €**.")
    st.warning(f"Se devolverá automáticamente en **2 rondas**: **{CUOTA_PRESTAMO:,.0f} €** por ronda (interés total del 10%).")
    st.write(f"Saldo actual: **{eq['fondos']:,.2f} €** → Tras el préstamo: **{eq['fondos'] + IMPORTE_PRESTAMO:,.2f} €**")
    c1, c2 = st.columns(2)
    if c1.button("✅ Confirmar préstamo", type="primary", use_container_width=True):
        eq["fondos"] += IMPORTE_PRESTAMO
        eq["cuotas_prestamo_pendientes"] += 2
        eq["ultima_ronda_prestamo"] = st.session_state.ronda_actual
        guardar_equipo_db(eq["id"])
        st.rerun()
    if c2.button("Cancelar", use_container_width=True):
        st.rerun()


@st.dialog("Confirmar compra de informe")
def modal_confirmar_informe(eq, nombre_informe, precio, ronda_ref):
    st.write(f"¿Quieres comprar **{nombre_informe}** para la Ronda {ronda_ref}?")
    st.info(f"Coste: **{precio:,.0f} €** (se descontará ahora de tus fondos).")
    st.write(f"Saldo actual: **{eq['fondos']:,.2f} €** → Tras la compra: **{eq['fondos'] - precio:,.2f} €**")
    c1, c2 = st.columns(2)
    if c1.button("✅ Confirmar compra", type="primary", use_container_width=True):
        eq["fondos"] -= precio
        eq["informes_comprados"].append(nombre_informe)
        eq["historial_informes"].append({"Ronda": ronda_ref, "Informe": nombre_informe, "Coste": precio})
        guardar_equipo_db(eq["id"])
        st.rerun()
    if c2.button("Cancelar", use_container_width=True):
        st.rerun()


# ==========================================================
# ESTADO INICIAL DE LA PARTIDA
# ==========================================================
def nuevo_estado_producto():
    return {
        "stock": 0,
        "nivel": 1,
        "fabrica_propia": False,
        "prevision_demanda": None,
        "tendencia_mercado": None,
        "ultima_decision": None,
    }


def init_state(num_equipos=10, total_rondas=6):
    st.session_state.config = {"num_equipos": num_equipos, "total_rondas": total_rondas}
    st.session_state.ronda_actual = 0
    st.session_state.equipos = {}
    for i in range(1, num_equipos + 1):
        code = f"equipo{i}"
        st.session_state.equipos[code] = {
            "id": code,
            "nombre_slot": f"Equipo {i}",
            "password": str(i) * 4,
            "setup_ok": False,
            "marca": "",
            "producto_base": None,
            "productos_extra": [],
            "productos_data": {},
            "poder_obj": "Medio",
            "dossier_score": 1.0,
            "archivos": {"dossier": None, "logo": None, "imagen_prod": None},
            "fondos": PRESUPUESTO_INICIAL,
            "reputacion": 50.0,
            "web_nivel": 0,
            "tienda": {"Atención al cliente": 1, "Tamaño": 1, "Diseño": 1},
            "cuotas_prestamo_pendientes": 0,
            "ultima_ronda_prestamo": -99,
            "informes_comprados": [],
            "historial_informes": [],
            "enviado_en_ronda": -1,
            "decision_actual": None,
            "historial": [],
            "analisis_clientes": [],
            "analisis_poder": [],
            "atribucion_canales": [],
            "desglose_reputacion": [],
            "feedback_ia": [],
        }
    st.session_state.historial_global = []


if "equipos" not in st.session_state:
    if not cargar_estado_db():
        init_state(10, 6)
        guardar_estado_db()


def nombre_visible_equipo(eq):
    return eq["marca"] if eq["marca"] else eq["nombre_slot"]


def catalogo_equipo(eq):
    return [eq["producto_base"]] + eq["productos_extra"]


# ==========================================================
# MOTOR MATEMÁTICO DE CÁLCULO DE RONDA (MULTI-PRODUCTO REAL)
# ==========================================================
def calcular_ronda():
    ronda = st.session_state.ronda_actual
    activos = [
        eq for eq in st.session_state.equipos.values()
        if eq["setup_ok"] and eq["enviado_en_ronda"] == ronda and eq["decision_actual"]
    ]
    if not activos:
        return False, "Ningún equipo ha enviado decisiones para esta ronda todavía."

    ofertas_por_producto = {}
    meta_eq = {}
    meta_prod = {}

    for eq in activos:
        dec = eq["decision_actual"]
        g = dec["general"]
        prods_dec = dec["productos"]

        inv_gen = 0.0
        if g.get("mejorar_web") and eq["web_nivel"] < 3:
            sig = eq["web_nivel"] + 1
            inv_gen += COSTE_WEB[sig]
            eq["web_nivel"] = sig

        for via in ["Atención al cliente", "Tamaño", "Diseño"]:
            if g.get("mejorar_tienda", {}).get(via) and eq["tienda"][via] < 3:
                sig = eq["tienda"][via] + 1
                inv_gen += COSTE_TIENDA_VIA[sig]
                eq["tienda"][via] = sig

        if g.get("rebranding_aplicado"):
            inv_gen += COSTE_REBRANDING
            eq["poder_obj"] = g["nuevo_poder_rebranding"]
            eq["archivos"]["dossier"] = g.get("nuevo_dossier")
            eq["dossier_score"] = 1.08

        nuevo_p_msg = None
        if g.get("nuevo_producto") and g["nuevo_producto"] not in eq["productos_extra"] and g["nuevo_producto"] != eq["producto_base"]:
            np = g["nuevo_producto"]
            inv_gen += COSTE_INNOVACION_PRODUCTO
            eq["productos_extra"].append(np)
            eq["productos_data"][np] = nuevo_estado_producto()
            nuevo_p_msg = np

        pago_prestamo = 0.0
        if eq["cuotas_prestamo_pendientes"] > 0:
            pago_prestamo = CUOTA_PRESTAMO
            eq["cuotas_prestamo_pendientes"] -= 1

        peso_bab = 0.28 if eq["reputacion"] >= 80 else (0.14 if eq["reputacion"] >= 60 else (0.05 if eq["reputacion"] >= 45 else 0.0))

        meta_eq[eq["id"]] = {
            "inv_gen": inv_gen,
            "pago_prestamo": pago_prestamo,
            "peso_bab": peso_bab,
            "nuevo_p": nuevo_p_msg,
        }

        feedbacks_ronda = []
        for p_name, d in prods_dec.items():
            p_state = eq["productos_data"][p_name]
            prov = PROVEEDORES[d["proveedor"]]
            transp = TRANSPORTISTAS[d["transportista"]]
            med = MEDIOS_DIST[d["medio_dist"]]

            inv_p = 0.0
            if d["proveedor"].startswith("Fábrica propia") and not p_state["fabrica_propia"]:
                inv_p += prov["inversion"]
                p_state["fabrica_propia"] = True
            if d.get("mejorar_producto") and p_state["nivel"] < 3:
                sig = p_state["nivel"] + 1
                inv_p += COSTE_PROD_MEJORA[sig]
                p_state["nivel"] = sig

            gasto_mkt = sum(ch_info["coste"] for ch_info in d["canales_detalle"].values())
            pesos_canales = {ch_name: ch_info["impacto"] for ch_name, ch_info in d["canales_detalle"].items()}
            if peso_bab > 0:
                pesos_canales["Boca a boca (reputación)"] = peso_bab

            bono_ia, feedback_ia = evaluar_copy_gemini(p_name, eq["poder_obj"], d["copy_rrss"])
            feedbacks_ronda.append({"Producto": p_name, "Multiplicador": round(bono_ia, 2), "Feedback": feedback_ia})

            coste_unit_base = PRODUCTOS[p_name]["coste_base"]
            coste_unit_fab = coste_unit_base * prov["mult_coste"]
            uds_prod = d["unidades_producir"]
            coste_fab_total = uds_prod * coste_unit_fab

            meta_prod[(eq["id"], p_name)] = {
                "inv_p": inv_p,
                "coste_fijo_dist": transp["coste_fijo"] + med["coste_fijo"],
                "gasto_mkt": gasto_mkt,
                "pesos_canales": pesos_canales,
                "coste_fab_total": coste_fab_total,
                "uds_producidas": uds_prod,
                "stock_disponible": p_state["stock"] + uds_prod,
                "bono_ia": bono_ia,
                "rep_delta_prov": prov["rep_delta"],
                "rep_delta_transp": transp["rep_delta"],
                "coste_unit_log": transp["coste_unit"],
                "precio": d["precio"],
                "decision": d,
            }
            p_state["ultima_decision"] = d
            ofertas_por_producto.setdefault(p_name, []).append(eq)

        eq.setdefault("feedback_ia", []).append({"Ronda": ronda, "items": feedbacks_ronda})

    demanda_mp = {k: 0 for k in meta_prod}
    demanda_dist_mp = {k: {dist: 0 for dist in DISTANCIAS} for k in meta_prod}
    demanda_poder_mp = {k: {pod: 0 for pod in PODERES} for k in meta_prod}

    for prod, competidores in ofertas_por_producto.items():
        info_prod = PRODUCTOS[prod]
        coste_base = info_prod["coste_base"]
        precio_ref = coste_base * 2.5
        demanda_pool_total = info_prod["demanda_base"] * len(competidores)

        for dist in DISTANCIAS:
            demanda_anillo = demanda_pool_total * info_prod["afin_dist"][dist]
            scores = []
            for eq in competidores:
                mp = meta_prod[(eq["id"], prod)]
                d = mp["decision"]
                prov = PROVEEDORES[d["proveedor"]]
                transp = TRANSPORTISTAS[d["transportista"]]
                med = MEDIOS_DIST[d["medio_dist"]]
                p_state = eq["productos_data"][prod]

                tolerancia_precio = 1.0 + (eq["tienda"]["Diseño"] - 1) * 0.08
                ratio_precio = max(0.35, mp["precio"] / (precio_ref * tolerancia_precio))
                factor_precio = 1.0 / (ratio_precio ** 1.30)

                afin_poder = info_prod["afin_poder"][eq["poder_obj"]]
                bono_logistica = med["bono_dist"][dist] * transp["bono_dist"][dist]

                if dist == "Cerca":
                    bono_web = 1.0 + eq["web_nivel"] * 0.04
                elif dist == "Media distancia":
                    bono_web = 0.78 + eq["web_nivel"] * 0.14
                else:
                    bono_web = 0.55 + eq["web_nivel"] * 0.24

                bono_tam = 1.0 + (eq["tienda"]["Tamaño"] - 1) * 0.09
                bono_prod = 1.0 + (p_state["nivel"] - 1) * 0.14

                impulso_mkt = 1.0 + meta_eq[eq["id"]]["peso_bab"]
                for ch_name, ch_info in d["canales_detalle"].items():
                    bonus_fit = 1.30 if ch_info["dist_opt"] == dist else 0.85
                    impulso_mkt += ch_info["impacto"] * bonus_fit

                factor_rep = 0.7 + (eq["reputacion"] / 100.0) * 0.6
                score = (
                    factor_precio * afin_poder * bono_logistica * bono_web
                    * bono_tam * bono_prod * prov["calidad"] * impulso_mkt
                    * mp["bono_ia"] * factor_rep * med["alcance"]
                    * eq["dossier_score"]
                )
                scores.append(score)

            suma_scores = sum(scores) or 1.0
            for eq, score in zip(competidores, scores):
                key = (eq["id"], prod)
                cuota = score / suma_scores
                uds_dem = max(0, int(demanda_anillo * cuota * min(1.35, max(0.30, score / 2.2))))
                demanda_mp[key] += uds_dem
                demanda_dist_mp[key][dist] += uds_dem

                pesos_pod = {
                    pod: info_prod["afin_poder"][pod] * (1.35 if pod == eq["poder_obj"] else 0.85)
                    for pod in PODERES
                }
                s_pod = sum(pesos_pod.values()) or 1.0
                for pod in PODERES:
                    demanda_poder_mp[key][pod] += int(round(uds_dem * (pesos_pod[pod] / s_pod)))

    ventas_totales_mercado = 0.0
    for eq in activos:
        eid = eq["id"]
        meq = meta_eq[eid]
        prods_jugados = list(eq["decision_actual"]["productos"].keys())

        tot_dem, tot_disp, tot_vend, tot_stock_fin, tot_rotura = 0, 0, 0, 0, 0
        tot_ing, tot_fab, tot_log, tot_alm, tot_fdist, tot_mkt, tot_inv_p = 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0
        dist_sum = {d: 0 for d in DISTANCIAS}
        pod_sum = {p: 0 for p in PODERES}
        atrib_sum = {}
        prov_deltas, transp_deltas, ia_scores = [], [], []

        for p_name in prods_jugados:
            key = (eid, p_name)
            mp = meta_prod[key]
            p_state = eq["productos_data"][p_name]
            dem = demanda_mp[key]
            disp = mp["stock_disponible"]
            vend = min(dem, disp)
            sob = max(0, disp - vend)
            rot = max(0, dem - disp)

            ing = vend * mp["precio"]
            c_log = vend * mp["coste_unit_log"]
            c_alm = sob * (PRODUCTOS[p_name]["coste_base"] * COSTE_STOCK_UNIT_RATIO)

            p_state["stock"] = sob
            factor_tend = random.uniform(0.90, 1.18)
            p_state["prevision_demanda"] = max(10, int(dem * factor_tend))
            p_state["tendencia_mercado"] = {
                "factor": factor_tend,
                "texto": "📈 Al alza" if factor_tend > 1.05 else ("📉 A la baja" if factor_tend < 0.96 else "➡️ Estable"),
                "prevision_precisa": max(10, int(dem * factor_tend * random.uniform(0.97, 1.03))),
            }

            tot_dem += dem
            tot_disp += disp
            tot_vend += vend
            tot_stock_fin += sob
            tot_rotura += rot
            tot_ing += ing
            tot_fab += mp["coste_fab_total"]
            tot_log += c_log
            tot_alm += c_alm
            tot_fdist += mp["coste_fijo_dist"]
            tot_mkt += mp["gasto_mkt"]
            tot_inv_p += mp["inv_p"]
            prov_deltas.append(mp["rep_delta_prov"])
            transp_deltas.append(mp["rep_delta_transp"])
            ia_scores.append(mp["bono_ia"])

            ratio_v = (vend / dem) if dem > 0 else 0.0
            for d_k in DISTANCIAS:
                dist_sum[d_k] += int(demanda_dist_mp[key][d_k] * ratio_v)
            for p_k in PODERES:
                pod_sum[p_k] += int(demanda_poder_mp[key][p_k] * ratio_v)

            s_pesos = sum(mp["pesos_canales"].values())
            if s_pesos > 0 and vend > 0:
                for ch, peso in mp["pesos_canales"].items():
                    atrib_sum[ch] = atrib_sum.get(ch, 0) + int(round(vend * (peso / s_pesos)))

        ventas_totales_mercado += tot_ing
        tot_inv = meq["inv_gen"] + tot_inv_p
        coste_total = tot_fab + tot_log + tot_alm + tot_fdist + tot_mkt + tot_inv
        beneficio = tot_ing - coste_total

        avg_prov = round(sum(prov_deltas) / len(prov_deltas), 1)
        avg_transp = round(sum(transp_deltas) / len(transp_deltas), 1)
        avg_ia = sum(ia_scores) / len(ia_scores)

        atencion_mult = 1.0 - (eq["tienda"]["Atención al cliente"] - 1) * 0.22
        pen_rotura = round((min(12.0, (tot_rotura / max(1, tot_dem)) * 18.0)) * atencion_mult, 1) if tot_rotura > 0 else 0.0
        bonus_atencion = round((eq["tienda"]["Atención al cliente"] - 1) * 1.5, 1)
        bonus_benef = 2.0 if beneficio > 0 else -2.5
        bonus_creativo = 2.0 if avg_ia > 1.0 else -1.5

        eventos_rep = [
            {"Factor": "Proveedor elegido", "Impacto": f"{avg_prov:+.1f}"},
            {"Factor": "Rapidez transportista", "Impacto": f"{avg_transp:+.1f}"},
            {"Factor": "Atención al cliente (tienda)", "Impacto": f"{bonus_atencion:+.1f}"},
            {"Factor": "Rotura de stock", "Impacto": f"{-pen_rotura:+.1f}"},
            {"Factor": "Resultado económico", "Impacto": f"{bonus_benef:+.1f}"},
            {"Factor": "Calidad del creativo / copy", "Impacto": f"{bonus_creativo:+.1f}"},
        ]
        delta_rep = avg_prov + avg_transp + bonus_atencion - pen_rotura + bonus_benef + bonus_creativo

        eq["fondos"] += (beneficio - meq["pago_prestamo"])
        eq["reputacion"] = float(min(100.0, max(5.0, eq["reputacion"] + delta_rep)))
        eq["informes_comprados"] = []

        tot_v = max(1, tot_vend)
        eq["analisis_clientes"].append({
            "Ronda": ronda,
            "Cerca (uds)": dist_sum["Cerca"], "Cerca (%)": round(dist_sum["Cerca"] / tot_v * 100, 1),
            "Media (uds)": dist_sum["Media distancia"], "Media (%)": round(dist_sum["Media distancia"] / tot_v * 100, 1),
            "Lejos (uds)": dist_sum["Lejos"], "Lejos (%)": round(dist_sum["Lejos"] / tot_v * 100, 1),
        })

        reg_pod = {"Ronda": ronda}
        for pod in PODERES:
            reg_pod[f"{pod} (uds)"] = pod_sum[pod]
            reg_pod[f"{pod} (%)"] = round(pod_sum[pod] / tot_v * 100, 1)
        eq["analisis_poder"].append(reg_pod)
        eq["atribucion_canales"].append({"Ronda": ronda, "datos": atrib_sum})
        eq["desglose_reputacion"].append({"Ronda": ronda, "eventos": eventos_rep, "delta_total": round(delta_rep, 1)})

        reg = {
            "Ronda": ronda,
            "Equipo": nombre_visible_equipo(eq),
            "Productos": len(prods_jugados),
            "Demanda real": tot_dem,
            "Stock disp.": tot_disp,
            "Vendidas": tot_vend,
            "Stock final": tot_stock_fin,
            "Rotura": tot_rotura,
            "Ingresos (€)": round(tot_ing, 2),
            "Fabricación (€)": round(tot_fab, 2),
            "Logística (€)": round(tot_log, 2),
            "Almacenaje (€)": round(tot_alm, 2),
            "Fijos dist. (€)": round(tot_fdist, 2),
            "Marketing (€)": round(tot_mkt, 2),
            "Inversiones (€)": round(tot_inv, 2),
            "Cuota préstamo (€)": round(meq["pago_prestamo"], 2),
            "Beneficio (€)": round(beneficio, 2),
            "Fondos (€)": round(eq["fondos"], 2),
            "Reputación": round(eq["reputacion"], 1),
            "Eval. creativo": f"{avg_ia:.2f}x",
            "Cuota gral. (%)": 0.0,
        }
        eq["historial"].append(reg)
        st.session_state.historial_global.append(reg)

    tot_m = ventas_totales_mercado or 1.0
    for eq in activos:
        reg = eq["historial"][-1]
        reg["Cuota gral. (%)"] = round((reg["Ingresos (€)"] / tot_m) * 100, 1)

    st.session_state.ronda_actual += 1
    return True, f"Ronda {ronda} calculada para {len(activos)} equipos."


def mostrar_podio(df_h):
    ranking = df_h.groupby("Equipo", as_index=False).agg({
        "Beneficio (€)": "sum",
        "Vendidas": "sum",
        "Ingresos (€)": "sum",
        "Reputación": "last",
        "Cuota gral. (%)": "last",
        "Fondos (€)": "last",
    }).sort_values(by="Beneficio (€)", ascending=False).reset_index(drop=True)
    ranking.rename(columns={"Beneficio (€)": "Beneficio acumulado (€)"}, inplace=True)
    medallas = ["🥇", "🥈", "🥉"]
    ranking["Posición"] = [f"{medallas[i]} {i+1}º" if i < 3 else f"{i+1}º" for i in range(len(ranking))]
    ranking["Estado"] = ranking["Fondos (€)"].apply(lambda x: "❌ Negativo (Suspenso)" if x < 0 else "✅ Positivo")
    cols = ["Posición", "Equipo", "Beneficio acumulado (€)", "Fondos (€)", "Reputación", "Cuota gral. (%)", "Vendidas", "Estado"]
    st.dataframe(ranking[cols], use_container_width=True, hide_index=True)
    return ranking


def render_contenido_informe(nom, eq, ultimo_h_global):
    if nom == "Informe de competencia":
        rivales = [
            {
                "Equipo": nombre_visible_equipo(o),
                "Web": f"Niv. {o['web_nivel']}",
                "Reputación": round(o["reputacion"], 1),
                "Productos": len(catalogo_equipo(o)),
            }
            for o in st.session_state.equipos.values()
            if o["setup_ok"] and o["id"] != eq["id"] and any(p in catalogo_equipo(eq) for p in catalogo_equipo(o))
        ]
        if rivales:
            st.dataframe(pd.DataFrame(rivales), use_container_width=True, hide_index=True)
        else:
            st.caption("No hay otros equipos compitiendo en tus productos.")
    elif nom == "Informe de comportamiento del consumidor":
        info_p = PRODUCTOS[eq["producto_base"]]
        coste_b = info_p["coste_base"]
        dist_top = max(info_p["afin_dist"], key=info_p["afin_dist"].get)
        poder_top = max(info_p["afin_poder"], key=info_p["afin_poder"].get)
        p_min, p_max = round(coste_b * 1.9, 2), round(coste_b * 2.8, 2)
        sensib = "Alta (busca ganga)" if poder_top in ["Bajo", "Medio-bajo"] else ("Media (equilibrado)" if poder_top == "Medio" else "Baja (valora marca/calidad)")
        st.write(f"• **Perfil ideal:** `{poder_top}` | **Zona clave:** `{dist_top}`")
        st.write(f"• **Sensibilidad al precio:** {sensib}")
        st.write(f"• **Rango psicológico estimado ({eq['producto_base']}):** `{p_min:.2f} € – {p_max:.2f} €`")
        mejores_cats = sorted(
            [(cat, sum(1 for v in chs.values() if v["dist_opt"] == dist_top)) for cat, chs in CANALES_MKT.items()],
            key=lambda x: x[1], reverse=True,
        )
        st.write(f"• **Categorías que mejor convierten:** {', '.join([c[0] for c in mejores_cats[:2] if c[1] > 0])}")
        ult_d = eq["productos_data"][eq["producto_base"]].get("ultima_decision") or {}
        p_act = ult_d.get("precio", coste_b * 2.2)
        df_perd = pd.DataFrame({
            "Motivo": ["Precio alto", "Falta de web", "Envío lento", "Rotura stock"],
            "Peso": [
                35 if p_act > p_max else (15 if p_act > p_min else 8),
                30 if eq["web_nivel"] == 0 else (15 if eq["web_nivel"] == 1 else 5),
                28 if ult_d.get("transportista", "").startswith("Coste bajo") else (12 if ult_d.get("transportista", "").startswith("Coste medio") else 4),
                25 if ultimo_h_global["Rotura"] > 0 else 0,
            ],
        })
        df_perd["%"] = (df_perd["Peso"] / (df_perd["Peso"].sum() or 1) * 100).round(1)
        st.plotly_chart(px.bar(df_perd[df_perd["Peso"] > 0], x="Motivo", y="%", color="Motivo", title="Motivos de pérdida de clientes (%)"), use_container_width=True)
    elif nom == "Informe de desglose de reputación":
        ult_rep = eq["desglose_reputacion"][-1]
        st.write(f"Variación Ronda {ult_rep['Ronda']}: **{ult_rep['delta_total']:+.1f} pts**")
        st.dataframe(pd.DataFrame(ult_rep["eventos"]), use_container_width=True, hide_index=True)
    elif nom == "Informe de eficiencia de marketing (CAC/ROI)":
        ult_atrib = eq["atribucion_canales"][-1]["datos"]
        costes_ch = {}
        for p_name in catalogo_equipo(eq):
            ud = eq["productos_data"][p_name].get("ultima_decision") or {}
            for ch_n, ch_i in ud.get("canales_detalle", {}).items():
                costes_ch[ch_n] = costes_ch.get(ch_n, 0.0) + ch_i["coste"]
        filas_cac = []
        for ch_nom, uds_cap in ult_atrib.items():
            c_ch = costes_ch.get(ch_nom, 0.0)
            cac = round(c_ch / uds_cap, 2) if uds_cap > 0 else c_ch
            filas_cac.append({"Canal": ch_nom, "Inversión (€)": round(c_ch, 0), "Clientes": uds_cap, "CAC (€/cliente)": f"{cac:.2f} €" if c_ch > 0 else "0 € (Orgánico)"})
        if filas_cac:
            st.dataframe(pd.DataFrame(filas_cac), use_container_width=True, hide_index=True)
    elif nom == "Informe de tendencias y previsión":
        for p_name in catalogo_equipo(eq):
            tend = eq["productos_data"][p_name].get("tendencia_mercado")
            if tend:
                st.write(f"• **{p_name}:** {tend['texto']} — Previsión afinada (±3%): ~**{tend['prevision_precisa']} uds**")


# ==========================================================
# BARRA LATERAL: LOGIN
# ==========================================================
st.sidebar.title("🚀 Acceso")
st.sidebar.caption(f"Mercado total: **{MERCADO_USUARIOS:,} usuarios**".replace(",", "."))
if st.sidebar.button("🔄 Actualizar datos", use_container_width=True):
    cargar_estado_db()
    st.rerun()

# ==========================================================
# GESTIÓN DE SESIÓN (PANTALLA DEDICADA DE LOGIN)
# ==========================================================
if "sesion_rol" not in st.session_state:
    st.session_state.sesion_rol = None  # "Profesor" | "Equipo" | None
if "sesion_equipo_id" not in st.session_state:
    st.session_state.sesion_equipo_id = None

if st.session_state.sesion_rol is None:
    st.write("")
    st.write("")
    _, col_login, _ = st.columns([1, 1.4, 1])
    with col_login:
        with st.container(border=True):
            st.markdown(
                """
                <div style="text-align:center; margin-bottom: 1rem;">
                    <h2 style="margin-bottom:0.2rem; color:#0F172A;">🚀 Simulador de Marketing</h2>
                    <p style="color:#64748B; font-size:0.9rem; margin:0;">
                        Inicia sesión con tus credenciales para acceder
                    </p>
                </div>
                """,
                unsafe_allow_html=True,
            )

            modo_acceso = st.radio(
                "Tipo de acceso",
                ["Alumno / Equipo", "Profesor"],
                horizontal=True,
                label_visibility="collapsed",
            )

            with st.form("form_login", clear_on_submit=False):
                if modo_acceso == "Alumno / Equipo":
                    opciones_eq = list(st.session_state.equipos.keys())
                    eq_sel = st.selectbox(
                        "Selecciona tu equipo",
                        opciones_eq,
                        format_func=lambda k: (st.session_state.equipos[k].get('nombre_marca') or st.session_state.equipos[k].get('marca') or "").strip() or k,
                    )
                    pwd_in = st.text_input("Contraseña del equipo", type="password", placeholder="Introduce tu contraseña")
                else:
                    pwd_in = st.text_input("Contraseña del profesor", type="password", placeholder="Introduce la clave docente")

                btn_entrar = st.form_submit_button("Entrar al simulador", type="primary", use_container_width=True)

            if btn_entrar:
                if modo_acceso == "Profesor":
                    if pwd_in == PROFE_PASS:
                        st.session_state.sesion_rol = "Profesor"
                        st.session_state.sesion_equipo_id = None
                        st.rerun()
                    else:
                        st.error("Contraseña de profesor incorrecta.")
                else:
                    eq_obj = st.session_state.equipos[eq_sel]
                    if pwd_in == eq_obj["password"]:
                        st.session_state.sesion_rol = "Equipo"
                        st.session_state.sesion_equipo_id = eq_sel
                        st.rerun()
                    else:
                        st.error("Contraseña incorrecta para ese equipo.")

    st.stop()

# Sesión activa: botón de cerrar sesión limpio en la barra lateral
rol = st.session_state.sesion_rol
with st.sidebar:
    st.markdown(f"**Sesión:** {rol}" + (f" ({st.session_state.sesion_equipo_id})" if rol == "Equipo" else ""))
    if st.button("🚪 Cerrar sesión", use_container_width=True):
        st.session_state.sesion_rol = None
        st.session_state.sesion_equipo_id = None
        st.rerun()
    st.divider()

if rol == "Profesor":
    st.title("👨‍🏫 Panel del Profesor")
    with st.expander("⚙️ Zona de administración: Configurar / Reiniciar nueva partida"):
    cfg = st.session_state.config
        st.warning("Reiniciar la partida borrará todos los resultados y configuraciones actuales de Supabase.")
        c_cfg1, c_cfg2 = st.columns(2)
        n_eq = c_cfg1.number_input("Número de equipos", 2, 20, cfg["num_equipos"])
        n_ron = c_cfg2.number_input("Número de rondas", 5, 10, cfg["total_rondas"])
        if st.button("🗑️ Reiniciar partida completa"):
            init_state(int(n_eq), int(n_ron))
            guardar_estado_db()
            st.success("Partida reiniciada.")
            st.rerun()
    st.divider()
    cfg = st.session_state.config
    total_rondas = cfg["total_rondas"]
    finalizado = st.session_state.ronda_actual > total_rondas
    equipos_vals = list(st.session_state.equipos.values())
    total_eq = len(equipos_vals)
    listos_setup = sum(1 for e in equipos_vals if e["setup_ok"])
    enviados_ronda = (
        sum(1 for e in equipos_vals if e["enviado_en_ronda"] == st.session_state.ronda_actual)
        if st.session_state.ronda_actual > 0
        else 0
    )

    # Tarjetas KPI rápidas del estado de la clase
    kp1, kp2, kp3, kp4 = st.columns(4)
    kp1.metric("Estado de la partida", "Finalizada" if finalizado else f"Ronda {st.session_state.ronda_actual} / {total_rondas}")
    kp2.metric("Equipos con setup", f"{listos_setup} / {total_eq}")
    kp3.metric("Entregas en esta ronda", f"{enviados_ronda} / {listos_setup}" if st.session_state.ronda_actual > 0 else "Ronda 0")
    kp4.metric("En números rojos", sum(1 for e in equipos_vals if e["fondos"] < 0))

    # Control principal de avance de ronda (bien separado del reinicio)
    with st.container(border=True):
        ca1, ca2 = st.columns([2, 1])
        with ca1:
            if st.session_state.ronda_actual == 0:
                st.markdown("#### ▶️ Ronda 0: Selección ciega en curso")
                st.caption("Cuando los equipos hayan completado su configuración inicial, inicia la Ronda 1.")
            elif not finalizado:
                st.markdown(f"#### ⚡ Gestión de la Ronda {st.session_state.ronda_actual}")
                st.caption(f"Han entregado **{enviados_ronda}** de **{listos_setup}** equipos configurados.")
            else:
                st.markdown("#### 🏁 Partida finalizada")
                st.caption("Revisa la clasificación y el podio final más abajo.")
        with ca2:
            if st.session_state.ronda_actual == 0:
                if st.button("▶️ Iniciar Ronda 1", type="primary", use_container_width=True):
                    cargar_estado_db()
                    st.session_state.ronda_actual = 1
                    guardar_estado_db()
                    st.rerun()
            elif not finalizado:
                if st.button(f"⚡ Calcular Ronda {st.session_state.ronda_actual}", type="primary", use_container_width=True):
                    cargar_estado_db()
                    ok, msg = calcular_ronda()
                    if ok:
                        guardar_estado_db()
                        st.success(msg)
                        st.rerun()
                    else:
                        st.warning(msg)

    filas = []
    for eq in equipos_vals:
        filas.append({
            "Equipo / Marca": nombre_visible_equipo(eq),
            "Contraseña": eq["password"],
            "Productos": len(catalogo_equipo(eq)) if eq["setup_ok"] else 0,
            "Target": eq["poder_obj"],
            "Web": f"Niv. {eq['web_nivel']}",
            "Deuda (€)": eq["cuotas_prestamo_pendientes"] * CUOTA_PRESTAMO,
            "Setup": "✅" if eq["setup_ok"] else "⏳",
            "Enviado": "✅" if (eq["enviado_en_ronda"] == st.session_state.ronda_actual and st.session_state.ronda_actual > 0) else "⏳",
            "Fondos (€)": round(eq["fondos"], 2),
            "Reputación": round(eq["reputacion"], 1),
        })

    with st.container(border=True):
        st.markdown("#### 📋 Estado de los equipos")
        st.dataframe(pd.DataFrame(filas), use_container_width=True, hide_index=True)

    if st.session_state.historial_global:
        st.divider()
        with st.container(border=True):
            st.markdown("#### 🏆 Clasificación y Podio")
            ranking = mostrar_podio(pd.DataFrame(st.session_state.historial_global))

        c1, c2 = st.columns(2)
        with c1:
            with st.container(border=True):
                fig_ben = px.bar(
                    ranking, x="Equipo", y="Beneficio acumulado (€)",
                    color="Equipo", color_discrete_sequence=PALETA_GRAFICOS,
                )
                fig_ben.update_traces(marker_line_width=0)
                st.plotly_chart(estilizar_grafico(fig_ben, "💰 Beneficio acumulado (€)"), use_container_width=True)
        with c2:
            with st.container(border=True):
                fig_cuota_g = px.pie(
                    ranking, names="Equipo", values="Cuota gral. (%)",
                    color_discrete_sequence=PALETA_GRAFICOS, hole=0.45,
                )
                st.plotly_chart(estilizar_grafico(fig_cuota_g, "📊 Cuota de mercado general (%)"), use_container_width=True)
else:
    id_eq = st.session_state.sesion_equipo_id
    eq = st.session_state.equipos[id_eq]

    cfg = st.session_state.config
    finalizado = st.session_state.ronda_actual > cfg["total_rondas"]
    total_stock = sum(p["stock"] for p in eq["productos_data"].values()) if eq["productos_data"] else 0

    st.title(f"🏢 {nombre_visible_equipo(eq)}")
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Fondos disponibles", f"{eq['fondos']:,.2f} €")
    m2.metric("Reputación", f"{eq['reputacion']:.1f} / 100")
    m3.metric("Stock total", f"{total_stock} uds")
    m4.metric("Ronda", "Finalizado" if finalizado else f"{st.session_state.ronda_actual} / {cfg['total_rondas']}")

    # -------- RONDA 0: CONFIGURACIÓN INICIAL --------
    if not eq["setup_ok"]:
        st.subheader("Ronda 0: Identidad de marca y producto (confidencial)")
        prod_sel = st.selectbox("Elige tu primer producto físico", list(PRODUCTOS.keys()), key=f"setup_prod_{id_eq}")
        st.info(
            f"**{prod_sel}:** {PRODUCTOS[prod_sel]['desc']} "
            f"(Coste base proveedor medio: **{PRODUCTOS[prod_sel]['coste_base']} €/ud** | Demanda ref.: ~**{PRODUCTOS[prod_sel]['demanda_base']} uds/ronda**)"
        )
        with st.form("form_setup"):
            marca = st.text_input("Nombre de tu marca / equipo", value=eq["marca"])
            poder = st.selectbox("Perfil socioeconómico objetivo", PODERES, index=2)
            dossier = st.file_uploader("Dossier de branding (PDF) — ajusta tu reputación inicial", type=["pdf"])
            logo = st.file_uploader("Logo de la marca (JPG/PNG)", type=["jpg", "jpeg", "png"])
            img_prod = st.file_uploader("Imagen de muestra del producto", type=["jpg", "jpeg", "png"])
            st.divider()
            st.markdown("#### 🔒 Seguridad: cambia tu contraseña inicial")
            st.caption("Por seguridad, debes asignar una contraseña nueva distinta a la que te dio el profesor.")
            c_pw1, c_pw2 = st.columns(2)
            with c_pw1:
                nueva_pwd = st.text_input("Nueva contraseña (mín. 4 caracteres)", type="password", key=f"npwd1_{id_eq}")
            with c_pw2:
                nueva_pwd_conf = st.text_input("Repite la nueva contraseña", type="password", key=f"npwd2_{id_eq}")
            if st.form_submit_button("💾 Guardar configuración inicial", type="primary"):
                if not marca.strip():
                    st.warning("Introduce el nombre de tu marca / equipo.")
                else:
                    with st.spinner("Subiendo archivos a Google Drive..."):
                        url_dossier = subir_a_drive(dossier, f"{eq['id']}_R0_dossier")
                        url_logo = subir_a_drive(logo, f"{eq['id']}_R0_logo")
                        url_img_prod = subir_a_drive(img_prod, f"{eq['id']}_R0_producto")

                    eq["marca"] = marca.strip()
                    eq["producto_base"] = prod_sel
                    eq["productos_data"][prod_sel] = nuevo_estado_producto()
                    eq["poder_obj"] = poder
                    eq["archivos"]["dossier"] = url_dossier
                    eq["archivos"]["logo"] = url_logo
                    eq["archivos"]["imagen_prod"] = url_img_prod
                    eq["reputacion"] = 55.0 if dossier is not None else 45.0
                    eq["dossier_score"] = 1.05 if dossier is not None else 0.95
                if len(nueva_pwd.strip()) < 4:
                    st.error("La nueva contraseña debe tener al menos 4 caracteres.")
                    st.stop()
                if nueva_pwd == eq["password"]:
                    st.error("La nueva contraseña debe ser diferente a la contraseña inicial.")
                    st.stop()
                if nueva_pwd != nueva_pwd_conf:
                    st.error("Las dos contraseñas no coinciden.")
                    st.stop()

                eq["password"] = nueva_pwd.strip()
                eq["setup_ok"] = True
                guardar_equipo_db(eq["id"])
                st.success("¡Configuración guardada y archivos subidos a Drive! Espera a que el profesor inicie la Ronda 1.")
                st.rerun()
        st.stop()

    if st.session_state.ronda_actual == 0:
        st.success(f"Configuración lista para **{nombre_visible_equipo(eq)}** ({eq['producto_base']}). Esperando a que el profesor inicie la Ronda 1.")
        st.stop()

    # ==========================================================
    # 2 PANTALLAS PRINCIPALES (Navegación en 3 niveles con botones)
    # ==========================================================
    ronda_act = st.session_state.ronda_actual
    clave_vista = f"vista_alumno_{id_eq}"
    clave_paso = f"paso_dec_{id_eq}"
    clave_prod = f"prod_activo_{id_eq}"
    clave_draft = f"draft_{id_eq}_R{ronda_act}"

    if clave_vista not in st.session_state:
        st.session_state[clave_vista] = "decisiones"
    if clave_paso not in st.session_state:
        st.session_state[clave_paso] = "general"

    prods_cat = catalogo_equipo(eq)
    if clave_prod not in st.session_state or st.session_state[clave_prod] not in prods_cat:
        st.session_state[clave_prod] = prods_cat[0]

    # Borrador persistente en sesión para no perder selecciones al cambiar de botón
    if clave_draft not in st.session_state:
        st.session_state[clave_draft] = {
            "nuevo_prod": "Ninguno",
            "rebranding_check": False,
            "nuevo_poder_reb": eq["poder_obj"],
            "nuevo_dossier_reb": None,
            "mejorar_web": False,
            "mejorar_tienda": {via: False for via in ["Atención al cliente", "Tamaño", "Diseño"]},
            "productos": {},
        }
    draft = st.session_state[clave_draft]

    # Asegurar que cada producto del catálogo tiene estructura en el borrador
    for p_name in prods_cat:
        if p_name not in draft["productos"]:
            p_info = PRODUCTOS[p_name]
            p_state = eq["productos_data"][p_name]
            def_uds = int(p_state["prevision_demanda"] or p_info["demanda_base"])
            prov_def = (
                f"Fábrica propia (inversión {COSTE_FABRICA_PROPIA:,.0f} €)"
                if p_state["fabrica_propia"]
                else "Proveedor coste medio (inicial)"
            )
            c_unit_fab_def = p_info["coste_base"] * PROVEEDORES[prov_def]["mult_coste"]
            transp_def = list(TRANSPORTISTAS.keys())[1]
            c_unit_log_def = TRANSPORTISTAS[transp_def]["coste_unit"]
            draft["productos"][p_name] = {
                "uds_producir": def_uds,
                "prov_sel": "Fábrica propia (ya instalada)" if p_state["fabrica_propia"] else prov_def,
                "mejorar_producto": False,
                "transp_sel": transp_def,
                "med_sel": list(MEDIOS_DIST.keys())[0],
                "precio": round((c_unit_fab_def + c_unit_log_def) * 2.2, 2),
                "canales_por_cat": {cat: [] for cat in CANALES_MKT.keys()},
                "intensidades": {},
                "copy_rrss": "",
                "archivo_creativo": None,
            }

    # --- NIVEL 1: PANEL PRINCIPAL (muy evidente respecto a las métricas) ---
    with st.container(border=True):
        st.markdown('<div class="nav-label">Nivel 1 · Navegación principal</div>', unsafe_allow_html=True)
        nav_1, nav_2 = st.columns(2)
        with nav_1:
            es_dec = st.session_state[clave_vista] == "decisiones"
            if st.button(
                "🧭  TOMA DE DECISIONES",
                type="primary" if es_dec else "secondary",
                use_container_width=True,
                key=f"btn_nav_dec_{id_eq}",
            ):
                st.session_state[clave_vista] = "decisiones"
                st.rerun()
        with nav_2:
            es_res = st.session_state[clave_vista] == "resultados"
            if st.button(
                "📊  ANÁLISIS DE RESULTADOS",
                type="primary" if es_res else "secondary",
                use_container_width=True,
                key=f"btn_nav_res_{id_eq}",
            ):
                st.session_state[clave_vista] = "resultados"
                st.rerun()

    st.write("")

    if st.session_state[clave_vista] == "decisiones":
        if finalizado:
            st.success("🏁 **Partida finalizada.** Consulta el podio y tus resultados en **ANÁLISIS DE RESULTADOS**.")
        else:
            if eq["enviado_en_ronda"] == ronda_act:
                st.success("✅ Decisiones enviadas para esta ronda. Puedes modificarlas hasta que el profesor la cierre.")
            if eq["cuotas_prestamo_pendientes"] > 0:
                st.warning(f"🏦 Tienes un préstamo activo: se descontará una cuota de **{CUOTA_PRESTAMO:,.0f} €** al cierre de esta ronda ({eq['cuotas_prestamo_pendientes']} cuota(s) restante(s)).")

            # Placeholder para la barra de presupuesto en vivo (se calcula tras leer el borrador)
            resumen_top_placeholder = st.empty()

            # --- NIVEL 2: PASOS DE LA DECISIÓN ---
            with st.container(border=True):
                st.markdown('<div class="nav-label">Nivel 2 · Pasos de decisión</div>', unsafe_allow_html=True)
                p1, p2, p3 = st.columns(3)
                pasos_def = [
                    ("general", "1️⃣ Estrategia General"),
                    ("mix", "2️⃣ Marketing Mix"),
                    ("envio", "3️⃣ Resumen y Envío"),
                ]
                for col_p, (p_key, p_lbl) in zip([p1, p2, p3], pasos_def):
                    with col_p:
                        activo_p = st.session_state[clave_paso] == p_key
                        if st.button(
                            p_lbl,
                            type="primary" if activo_p else "secondary",
                            use_container_width=True,
                            key=f"btn_paso_{id_eq}_{p_key}",
                        ):
                            st.session_state[clave_paso] = p_key
                            st.rerun()

            paso_actual = st.session_state[clave_paso]

            # ======================================================
            # PASO 1: ESTRATEGIA GENERAL
            # ======================================================
            if paso_actual == "general":
                c_g1, c_g2 = st.columns(2)
                with c_g1:
                    with st.container(border=True):
                        st.markdown("#### 💡 Innovación (Nuevo Producto)")
                        disponibles_innov = [p for p in PRODUCTOS.keys() if p not in prods_cat]
                        if disponibles_innov:
                            opc_innov = ["Ninguno"] + disponibles_innov
                            idx_innov = opc_innov.index(draft["nuevo_prod"]) if draft["nuevo_prod"] in opc_innov else 0
                            draft["nuevo_prod"] = st.selectbox(
                                f"Lanzar nuevo producto (+{COSTE_INNOVACION_PRODUCTO:,.0f} € — gestionable desde la próxima ronda)",
                                opc_innov,
                                index=idx_innov,
                                key=f"innov_{id_eq}",
                            )
                        else:
                            draft["nuevo_prod"] = "Ninguno"
                            st.caption("Ya tienes todos los productos del mercado.")

                    with st.container(border=True):
                        st.markdown("#### 🔄 Rebranding")
                        if ronda_act >= RONDA_MIN_REBRANDING:
                            draft["rebranding_check"] = st.checkbox(
                                f"Realizar Rebranding ({COSTE_REBRANDING:,.0f} € — requiere nuevo dossier)",
                                value=draft["rebranding_check"],
                                key=f"reb_{id_eq}",
                            )
                            if draft["rebranding_check"]:
                                idx_pod = PODERES.index(draft["nuevo_poder_reb"]) if draft["nuevo_poder_reb"] in PODERES else 2
                                draft["nuevo_poder_reb"] = st.selectbox(
                                    "Nuevo perfil socioeconómico objetivo",
                                    PODERES,
                                    index=idx_pod,
                                    key=f"reb_pod_{id_eq}",
                                )
                                up_reb = st.file_uploader(
                                    "Nuevo dossier de branding (PDF obligatorio)",
                                    type=["pdf"],
                                    key=f"reb_pdf_{id_eq}",
                                )
                                if up_reb is not None:
                                    draft["nuevo_dossier_reb"] = up_reb
                                elif draft["nuevo_dossier_reb"] is not None:
                                    st.caption(f"📎 Dossier cargado: **{draft['nuevo_dossier_reb'].name}**")
                        else:
                            draft["rebranding_check"] = False
                            st.caption(f"Disponible a partir de la Ronda {RONDA_MIN_REBRANDING} ({COSTE_REBRANDING:,.0f} €).")

                    with st.container(border=True):
                        st.markdown("#### 🏦 Préstamo bancario")
                        puede_prestamo = (ronda_act - eq["ultima_ronda_prestamo"]) >= 2
                        if puede_prestamo:
                            st.caption(f"Importe: **{IMPORTE_PRESTAMO:,.0f} €** · Devolución en 2 cuotas de **{CUOTA_PRESTAMO:,.0f} €**.")
                            if st.button(f"Pedir préstamo de {IMPORTE_PRESTAMO:,.0f} €", use_container_width=True):
                                modal_confirmar_prestamo(eq)
                        else:
                            st.caption("Ya pediste un préstamo recientemente (máximo 1 cada 2 rondas).")

                with c_g2:
                    with st.container(border=True):
                        st.markdown("#### 🏗️ Mejoras de Activos")
                        if eq["web_nivel"] < 3:
                            sig_w = eq["web_nivel"] + 1
                            label_w = f"🌐 Crear Página Web (Nivel 1) — {COSTE_WEB[sig_w]:,.0f} €" if eq["web_nivel"] == 0 else f"🌐 Mejorar Página Web a Nivel {sig_w} — {COSTE_WEB[sig_w]:,.0f} €"
                            draft["mejorar_web"] = st.checkbox(label_w, value=draft["mejorar_web"], key=f"web_{id_eq}")
                        else:
                            draft["mejorar_web"] = False
                            st.caption("🌐 Página Web al máximo (Nivel 3).")

                        st.divider()
                        st.markdown("**🏪 Tienda propia (3 vías, máx. Nivel 3):**")
                        for via in ["Atención al cliente", "Tamaño", "Diseño"]:
                            niv = eq["tienda"][via]
                            if niv < 3:
                                sig_t = niv + 1
                                draft["mejorar_tienda"][via] = st.checkbox(
                                    f"{via}: Niv. {niv} → Niv. {sig_t} ({COSTE_TIENDA_VIA[sig_t]:,.0f} €)",
                                    value=draft["mejorar_tienda"].get(via, False),
                                    key=f"tienda_{id_eq}_{via}",
                                )
                            else:
                                st.caption(f"{via}: Nivel 3 (máximo).")
                                draft["mejorar_tienda"][via] = False

            # ======================================================
            # PASO 2: MARKETING MIX (CON NIVEL 3 DE BOTONES POR PRODUCTO)
            # ======================================================
            elif paso_actual == "mix":
                with st.container(border=True):
                    st.markdown('<div class="nav-label">Nivel 3 · Selecciona el producto</div>', unsafe_allow_html=True)
                    cols_prod = st.columns(len(prods_cat))
                    for col_pr, p_item in zip(cols_prod, prods_cat):
                        with col_pr:
                            es_activo_pr = st.session_state[clave_prod] == p_item
                            if st.button(
                                f"📦 {p_item}",
                                type="primary" if es_activo_pr else "secondary",
                                use_container_width=True,
                                key=f"btn_prod_{id_eq}_{p_item}",
                            ):
                                st.session_state[clave_prod] = p_item
                                st.rerun()

                p_name = st.session_state[clave_prod]
                p_info = PRODUCTOS[p_name]
                p_state = eq["productos_data"][p_name]
                pd_cur = draft["productos"][p_name]

                if p_state["prevision_demanda"]:
                    st.info(f"🔮 **Estimación de demanda ({p_name}):** ~**{p_state['prevision_demanda']} uds** | Stock actual: **{p_state['stock']} uds** | Nivel: **{p_state['nivel']}/3**")
                else:
                    st.info(f"🔮 **Demanda base ({p_name}):** ~**{p_info['demanda_base']} uds/ronda** | Stock actual: **{p_state['stock']} uds** | Nivel: **{p_state['nivel']}/3**")

                cm1, cm2 = st.columns(2)
                with cm1:
                    with st.container(border=True):
                        st.markdown("#### 🏭 Producción, Logística y Precio")
                        pd_cur["uds_producir"] = st.number_input(
                            "Unidades a producir esta ronda",
                            min_value=0, max_value=10000,
                            value=int(pd_cur["uds_producir"]), step=10,
                            key=f"uds_{id_eq}_{p_name}",
                        )
                        opciones_prov = ["Fábrica propia (ya instalada)"] if p_state["fabrica_propia"] else list(PROVEEDORES.keys())
                        idx_prov = opciones_prov.index(pd_cur["prov_sel"]) if pd_cur["prov_sel"] in opciones_prov else 0
                        pd_cur["prov_sel"] = st.selectbox("Proveedor / Fabricación", opciones_prov, index=idx_prov, key=f"prov_{id_eq}_{p_name}")
                        prov_key = f"Fábrica propia (inversión {COSTE_FABRICA_PROPIA:,.0f} €)" if pd_cur["prov_sel"].startswith("Fábrica propia") else pd_cur["prov_sel"]
                        coste_unit_fab = p_info["coste_base"] * PROVEEDORES[prov_key]["mult_coste"]
                        coste_fab_total = pd_cur["uds_producir"] * coste_unit_fab

                        if p_state["nivel"] < 3:
                            sig_p = p_state["nivel"] + 1
                            pd_cur["mejorar_producto"] = st.checkbox(
                                f"⭐ Mejorar producto: Niv. {p_state['nivel']} → Niv. {sig_p} ({COSTE_PROD_MEJORA[sig_p]:,.0f} €)",
                                value=pd_cur["mejorar_producto"],
                                key=f"mej_{id_eq}_{p_name}",
                            )
                        else:
                            pd_cur["mejorar_producto"] = False
                            st.caption("⭐ Producto al máximo (Nivel 3).")

                        st.divider()
                        opc_tr = list(TRANSPORTISTAS.keys())
                        idx_tr = opc_tr.index(pd_cur["transp_sel"]) if pd_cur["transp_sel"] in opc_tr else 1
                        pd_cur["transp_sel"] = st.selectbox("Transportista", opc_tr, index=idx_tr, key=f"tr_{id_eq}_{p_name}")

                        opc_md = list(MEDIOS_DIST.keys())
                        idx_md = opc_md.index(pd_cur["med_sel"]) if pd_cur["med_sel"] in opc_md else 0
                        pd_cur["med_sel"] = st.selectbox("Medio de distribución", opc_md, index=idx_md, key=f"md_{id_eq}_{p_name}")

                        coste_unit_log = TRANSPORTISTAS[pd_cur["transp_sel"]]["coste_unit"]
                        coste_fijo_dist = TRANSPORTISTAS[pd_cur["transp_sel"]]["coste_fijo"] + MEDIOS_DIST[pd_cur["med_sel"]]["coste_fijo"]

                        pd_cur["precio"] = st.number_input(
                            "Precio de venta unitario (€)",
                            min_value=1.0, max_value=500.0,
                            value=float(pd_cur["precio"]), step=1.0,
                            key=f"pr_{id_eq}_{p_name}",
                        )
                        coste_unit_total = coste_unit_fab + coste_unit_log
                        margen_unit = pd_cur["precio"] - coste_unit_total
                        margen_pct = (margen_unit / pd_cur["precio"] * 100) if pd_cur["precio"] > 0 else 0.0
                        st.caption(
                            f"Coste unit.: **{coste_unit_fab:.2f} € fab.** + **{coste_unit_log:.2f} € transp.** = **{coste_unit_total:.2f} €/ud**  \n"
                            f"Margen bruto: **{margen_unit:+.2f} €/ud ({margen_pct:.1f}%)** · "
                            f"Fab. total: **{coste_fab_total:,.2f} €** · Fijos dist.: **{coste_fijo_dist:,.0f} €**"
                        )

                with cm2:
                    with st.container(border=True):
                        st.markdown("#### 📣 Canales de Marketing")
                        gasto_mkt_p = 0.0
                        alcance_est_p = 0
                        num_org_p = 0
                        for cat, chs in CANALES_MKT.items():
                            prev_sel = pd_cur["canales_por_cat"].get(cat, [])
                            elegidos = st.multiselect(cat, list(chs.keys()), default=prev_sel, key=f"mkt_{id_eq}_{p_name}_{cat}")
                            pd_cur["canales_por_cat"][cat] = elegidos
                            if cat.startswith("Orgánico"):
                                num_org_p += len(elegidos)
                            for ch in elegidos:
                                c_base = chs[ch]
                                if c_base["coste"] > 0:
                                    prev_int = pd_cur["intensidades"].get(ch, "Medio")
                                    intens = st.select_slider(f"Intensidad — {ch}", options=INTENSIDADES, value=prev_int, key=f"int_{id_eq}_{p_name}_{ch}")
                                    pd_cur["intensidades"][ch] = intens
                                    mult = MULT_INTENSIDAD[intens]
                                else:
                                    intens = "Orgánico"
                                    mult = {"coste": 0.0, "impacto": 1.0, "alcance": 1.0}
                                coste_ch = round(c_base["coste"] * mult["coste"], 0)
                                alc_ch = int(c_base["alcance_base"] * mult["alcance"])
                                gasto_mkt_p += coste_ch
                                alcance_est_p += alc_ch
                                st.caption(f"↳ **{ch}** ({intens}): **{coste_ch:,.0f} €** | Alcance est.: ~**{alc_ch:,}**".replace(",", "."))

                        if num_org_p > MAX_ORGANICOS_POR_RONDA:
                            st.error(f"Máximo {MAX_ORGANICOS_POR_RONDA} canales orgánicos por producto.")

                        st.caption(f"**Total marketing ({p_name}):** {gasto_mkt_p:,.0f} € · **Alcance est.:** ~{alcance_est_p:,}".replace(",", "."))

                    with st.container(border=True):
                        st.markdown("#### ✍️ Copy y Creativo RRSS")
                        pd_cur["copy_rrss"] = st.text_area(
                            "Copy / texto RRSS (evaluado por IA)",
                            value=pd_cur["copy_rrss"],
                            key=f"cp_{id_eq}_{p_name}",
                        )
                        up_creativo = st.file_uploader(
                            "Creativo RRSS (imagen o vídeo máx. 20 seg)",
                            type=["jpg", "jpeg", "png", "mp4", "mov", "webm"],
                            key=f"fl_{id_eq}_{p_name}",
                        )
                        if up_creativo is not None:
                            pd_cur["archivo_creativo"] = up_creativo
                        elif pd_cur["archivo_creativo"] is not None:
                            st.caption(f"📎 Archivo guardado en esta ronda: **{pd_cur['archivo_creativo'].name}**")

            # ======================================================
            # CÁLCULO GLOBAL DEL PRESUPUESTO A PARTIR DEL BORRADOR
            # ======================================================
            decisiones_prods = {}
            archivos_creativos_objs = {}
            tot_fab_all, tot_fdist_all, tot_mkt_all, tot_inv_p_all = 0.0, 0.0, 0.0, 0.0
            faltan_creativos = []
            exceso_organicos = []

            for p_name in prods_cat:
                p_info = PRODUCTOS[p_name]
                p_state = eq["productos_data"][p_name]
                pd_cur = draft["productos"][p_name]
                prov_key = f"Fábrica propia (inversión {COSTE_FABRICA_PROPIA:,.0f} €)" if pd_cur["prov_sel"].startswith("Fábrica propia") else pd_cur["prov_sel"]
                coste_unit_fab = p_info["coste_base"] * PROVEEDORES[prov_key]["mult_coste"]
                coste_fab_total = pd_cur["uds_producir"] * coste_unit_fab
                coste_fijo_dist = TRANSPORTISTAS[pd_cur["transp_sel"]]["coste_fijo"] + MEDIOS_DIST[pd_cur["med_sel"]]["coste_fijo"]

                canales_detalle = {}
                gasto_mkt = 0.0
                num_org = 0
                for cat, chs in CANALES_MKT.items():
                    elegidos = pd_cur["canales_por_cat"].get(cat, [])
                    if cat.startswith("Orgánico"):
                        num_org += len(elegidos)
                    for ch in elegidos:
                        c_base = chs[ch]
                        if c_base["coste"] > 0:
                            intens = pd_cur["intensidades"].get(ch, "Medio")
                            mult = MULT_INTENSIDAD[intens]
                        else:
                            intens = "Orgánico"
                            mult = {"coste": 0.0, "impacto": 1.0, "alcance": 1.0}
                        coste_ch = round(c_base["coste"] * mult["coste"], 0)
                        imp_ch = c_base["impacto"] * mult["impacto"]
                        alc_ch = int(c_base["alcance_base"] * mult["alcance"])
                        gasto_mkt += coste_ch
                        canales_detalle[ch] = {"coste": coste_ch, "impacto": imp_ch, "alcance": alc_ch, "dist_opt": c_base["dist_opt"], "intensidad": intens}

                if num_org > MAX_ORGANICOS_POR_RONDA:
                    exceso_organicos.append(p_name)

                if not pd_cur["copy_rrss"].strip() or pd_cur["archivo_creativo"] is None:
                    faltan_creativos.append(p_name)
                else:
                    archivos_creativos_objs[p_name] = pd_cur["archivo_creativo"]

                inv_p = (
                    (COSTE_FABRICA_PROPIA if pd_cur["prov_sel"].startswith("Fábrica propia") and not p_state["fabrica_propia"] else 0.0)
                    + (COSTE_PROD_MEJORA[p_state["nivel"] + 1] if pd_cur["mejorar_producto"] and p_state["nivel"] < 3 else 0.0)
                )
                tot_fab_all += coste_fab_total
                tot_fdist_all += coste_fijo_dist
                tot_mkt_all += gasto_mkt
                tot_inv_p_all += inv_p

                decisiones_prods[p_name] = {
                    "proveedor": prov_key,
                    "unidades_producir": int(pd_cur["uds_producir"]),
                    "mejorar_producto": pd_cur["mejorar_producto"],
                    "transportista": pd_cur["transp_sel"],
                    "medio_dist": pd_cur["med_sel"],
                    "precio": float(pd_cur["precio"]),
                    "canales_detalle": canales_detalle,
                    "copy_rrss": pd_cur["copy_rrss"],
                    "archivo_creativo": None,
                }

            inv_gen_est = (
                (COSTE_WEB[eq["web_nivel"] + 1] if draft["mejorar_web"] and eq["web_nivel"] < 3 else 0.0)
                + sum(COSTE_TIENDA_VIA[eq["tienda"][v] + 1] for v, ok in draft["mejorar_tienda"].items() if ok and eq["tienda"][v] < 3)
                + (COSTE_INNOVACION_PRODUCTO if draft["nuevo_prod"] != "Ninguno" else 0.0)
                + (COSTE_REBRANDING if draft["rebranding_check"] else 0.0)
            )
            total_comprometido = tot_fab_all + tot_fdist_all + tot_mkt_all + tot_inv_p_all + inv_gen_est
            restante = eq["fondos"] - total_comprometido
            uso_pct = min(1.0, max(0.0, total_comprometido / eq["fondos"])) if eq["fondos"] > 0 else 1.0

            # --- PINTAR BARRA SUPERIOR DE PRESUPUESTO EN VIVO ---
            with resumen_top_placeholder.container():
                r1, r2, r3, r4 = st.columns(4)
                r1.metric("Fabricación (total)", f"{tot_fab_all:,.0f} €")
                r2.metric("Marketing (total)", f"{tot_mkt_all:,.0f} €")
                r3.metric("Fijos dist. + Inversiones", f"{tot_fdist_all + tot_inv_p_all + inv_gen_est:,.0f} €")
                r4.metric(
                    "Saldo restante",
                    f"{restante:,.2f} €",
                    delta="Excedido" if restante < 0 else "Dentro de presupuesto",
                    delta_color="inverse" if restante < 0 else "normal",
                )
                st.progress(uso_pct, text=f"Uso del presupuesto: {total_comprometido:,.0f} € de {eq['fondos']:,.0f} € ({uso_pct*100:.0f}%)")
                if restante < 0:
                    st.error("Te has pasado de presupuesto. Reduce unidades, canales o mejoras antes de enviar.")

            # ======================================================
            # PASO 3: RESUMEN Y ENVÍO
            # ======================================================
            if paso_actual == "envio":
                c_res1, c_res2 = st.columns([1.2, 1])
                with c_res1:
                    with st.container(border=True):
                        st.markdown("#### 🧾 Desglose de costes de la ronda")
                        df_res_costes = pd.DataFrame([
                            {"Concepto": "Fabricación (todos los productos)", "Importe (€)": round(tot_fab_all, 2)},
                            {"Concepto": "Marketing y publicidad", "Importe (€)": round(tot_mkt_all, 2)},
                            {"Concepto": "Costes fijos de distribución", "Importe (€)": round(tot_fdist_all, 2)},
                            {"Concepto": "Inversiones de producto (fábrica / mejoras)", "Importe (€)": round(tot_inv_p_all, 2)},
                            {"Concepto": "Inversiones generales (web, tienda, innovación, rebranding)", "Importe (€)": round(inv_gen_est, 2)},
                            {"Concepto": "TOTAL COMPROMETIDO", "Importe (€)": round(total_comprometido, 2)},
                        ])
                        st.dataframe(df_res_costes, use_container_width=True, hide_index=True)

                with c_res2:
                    with st.container(border=True):
                        st.markdown("#### ✅ Checklist antes de enviar")
                        ok_presupuesto = restante >= 0
                        ok_organicos = not bool(exceso_organicos)
                        ok_creativos = not bool(faltan_creativos)
                        ok_rebranding = (not draft["rebranding_check"]) or (draft["nuevo_dossier_reb"] is not None)

                        st.write(f"{'✅' if ok_presupuesto else '❌'} Presupuesto suficiente ({restante:,.2f} € restantes)")
                        st.write(f"{'✅' if ok_organicos else '❌'} Límite de canales orgánicos (máx. {MAX_ORGANICOS_POR_RONDA}/prod.)")
                        st.write(f"{'✅' if ok_creativos else '❌'} Copy y creativo subidos en todos los productos")
                        if draft["rebranding_check"]:
                            st.write(f"{'✅' if ok_rebranding else '❌'} Dossier PDF de rebranding adjunto")

                        if not ok_creativos:
                            st.caption(f"Falta copy o creativo en: {', '.join(faltan_creativos)}")

                        bloqueado = (not ok_presupuesto) or (not ok_organicos)
                        st.divider()
                        if st.button("📤 Enviar decisiones de la ronda", type="primary", use_container_width=True, disabled=bloqueado):
                            if draft["rebranding_check"] and draft["nuevo_dossier_reb"] is None:
                                st.warning("Para aplicar el rebranding debes subir el nuevo dossier en PDF.")
                            elif faltan_creativos:
                                st.warning(f"Falta el copy o el creativo de RRSS en: {', '.join(faltan_creativos)}.")
                            else:
                                with st.spinner("Subiendo archivos a Google Drive y guardando decisiones..."):
                                    url_reb = (
                                        subir_a_drive(draft["nuevo_dossier_reb"], f"{eq['id']}_R{ronda_act}_rebranding")
                                        if (draft["rebranding_check"] and draft["nuevo_dossier_reb"] is not None)
                                        else None
                                    )
                                    for p_name, f_obj in archivos_creativos_objs.items():
                                        slug_p = p_name.replace(" ", "_")
                                        decisiones_prods[p_name]["archivo_creativo"] = subir_a_drive(
                                            f_obj,
                                            f"{eq['id']}_R{ronda_act}_{slug_p}",
                                        )

                                eq["decision_actual"] = {
                                    "general": {
                                        "nuevo_producto": None if draft["nuevo_prod"] == "Ninguno" else draft["nuevo_prod"],
                                        "mejorar_web": draft["mejorar_web"],
                                        "mejorar_tienda": draft["mejorar_tienda"],
                                        "rebranding_aplicado": draft["rebranding_check"],
                                        "nuevo_poder_rebranding": draft["nuevo_poder_reb"],
                                        "nuevo_dossier": url_reb,
                                    },
                                    "productos": decisiones_prods,
                                }
                                eq["enviado_en_ronda"] = ronda_act
                                guardar_equipo_db(eq["id"])
                                st.success("✅ Decisiones enviadas y archivos subidos a Google Drive.")
                                st.rerun()

    # ==========================================================
    # PANTALLA 2: ANÁLISIS DE RESULTADOS
    # ==========================================================
    elif st.session_state[clave_vista] == "resultados":
        if finalizado and st.session_state.historial_global:
            st.subheader("🏆 Podio Final")
            mostrar_podio(pd.DataFrame(st.session_state.historial_global))
            st.divider()

        if not eq["historial"]:
            st.info("Aún no hay resultados calculados. Cuando el profesor cierre la Ronda 1, verás aquí tu análisis completo.")
        else:
            df_h = pd.DataFrame(eq["historial"])
            rondas_disp = [int(r) for r in df_h["Ronda"].tolist()]
            ultimo_h_global = df_h.iloc[-1]

            cv1, cv2 = st.columns([1.2, 1])
            modo_vista = cv1.radio("Modo de visualización", ["Ver una ronda concreta", "Evolución (todas las rondas)"], horizontal=True)
            ronda_sel = None
            if modo_vista == "Ver una ronda concreta":
                ronda_sel = cv2.selectbox("Selecciona la ronda", rondas_disp, index=len(rondas_disp) - 1)

            if modo_vista == "Ver una ronda concreta":
                df_vista = df_h[df_h["Ronda"] == ronda_sel]
                ultimo_h = df_vista.iloc[0]

                # Tarjetas KPI rápidas de la ronda seleccionada
                k1, k2, k3, k4 = st.columns(4)
                k1.metric("Ingresos", f"{ultimo_h['Ingresos (€)']:,.2f} €")
                k2.metric(
                    "Beneficio",
                    f"{ultimo_h['Beneficio (€)']:,.2f} €",
                    delta="Positivo" if ultimo_h["Beneficio (€)"] >= 0 else "Pérdidas",
                    delta_color="normal" if ultimo_h["Beneficio (€)"] >= 0 else "inverse",
                )
                k3.metric("Unidades vendidas", f"{int(ultimo_h['Vendidas']):,} uds".replace(",", "."))
                k4.metric("Cuota de mercado", f"{ultimo_h['Cuota gral. (%)']:.1f} %")

                if ultimo_h["Rotura"] > 0:
                    st.warning(f"⚠️ En la Ronda {ronda_sel} tuviste rotura de stock: perdiste **{int(ultimo_h['Rotura'])} ventas**.")
                if ultimo_h["Stock final"] > 0:
                    st.info(f"📦 Te sobraron **{int(ultimo_h['Stock final'])} unidades** (coste de almacenaje: **{ultimo_h['Almacenaje (€)']} €**).")

                with st.container(border=True):
                    st.markdown("#### 📑 Desglose económico")
                    st.dataframe(df_vista, use_container_width=True, hide_index=True)

                # Feedback de Gemini para la ronda seleccionada
                fb_lista = [f for f in eq.get("feedback_ia", []) if f["Ronda"] == ronda_sel]
                if fb_lista:
                    with st.container(border=True):
                        st.markdown("#### 🤖 Evaluación IA del copy (Gemini)")
                        for item in fb_lista[0]["items"]:
                            st.info(f"**{item['Producto']}** (`{item['Multiplicador']:.2f}x`): {item['Feedback']}")

                idx_r = rondas_disp.index(ronda_sel)
                col_a1, col_a2 = st.columns(2)
                with col_a1:
                    with st.container(border=True):
                        c_row = eq["analisis_clientes"][idx_r]
                        df_dist = pd.DataFrame({
                            "Distancia": DISTANCIAS,
                            "Unidades": [c_row["Cerca (uds)"], c_row["Media (uds)"], c_row["Lejos (uds)"]],
                        })
                        fig_dist = px.bar(df_dist, x="Distancia", y="Unidades", color="Distancia", color_discrete_sequence=PALETA_GRAFICOS)
                        fig_dist.update_traces(marker_line_width=0, corner_radius=6) if hasattr(fig_dist.data[0], "corner_radius") else fig_dist.update_traces(marker_line_width=0)
                        st.plotly_chart(estilizar_grafico(fig_dist, f"🗺️ Origen de clientes — Ronda {ronda_sel}"), use_container_width=True)

                    with st.container(border=True):
                        p_row = eq["analisis_poder"][idx_r]
                        df_pod = pd.DataFrame({
                            "Perfil": PODERES,
                            "Unidades": [p_row[f"{pod} (uds)"] for pod in PODERES],
                        })
                        fig_pod = px.bar(df_pod, x="Perfil", y="Unidades", color="Perfil", color_discrete_sequence=PALETA_GRAFICOS)
                        fig_pod.update_traces(marker_line_width=0)
                        st.plotly_chart(estilizar_grafico(fig_pod, f"💳 Perfil socioeconómico — Ronda {ronda_sel}"), use_container_width=True)

                with col_a2:
                    with st.container(border=True):
                        atrib = eq["atribucion_canales"][idx_r]["datos"]
                        if atrib:
                            df_atrib = pd.DataFrame({"Medio": list(atrib.keys()), "Clientes captados": list(atrib.values())}).sort_values(by="Clientes captados", ascending=True)
                            fig_atrib = px.bar(df_atrib, x="Clientes captados", y="Medio", orientation="h", color_discrete_sequence=["#4F46E5"])
                            fig_atrib.update_traces(marker_line_width=0)
                            st.plotly_chart(estilizar_grafico(fig_atrib, f"📣 Atribución por medio — Ronda {ronda_sel}"), use_container_width=True)
                        else:
                            st.caption("Sin datos de atribución para esta ronda.")

                    with st.container(border=True):
                        st.markdown("#### 👤 Buyer Persona genérico")
                        bp = PRODUCTOS[eq["producto_base"]]["persona"]
                        st.write(f"**Edad:** {bp['edad']}  \n**Trabajo:** {bp['trabajo']}")
                        st.write(f"**Gustos:** {bp['gustos']}")
                        st.write(f"**Aficiones:** {bp['aficiones']}")
                        st.write(f"**Rutinas:** {bp['rutinas']}")
            else:
                with st.container(border=True):
                    st.markdown("#### 📑 Historial económico completo")
                    st.dataframe(df_h, use_container_width=True, hide_index=True)

                ev1, ev2 = st.columns(2)
                with ev1:
                    with st.container(border=True):
                        fig_fin = px.line(
                            df_h, x="Ronda", y=["Ingresos (€)", "Beneficio (€)", "Fondos (€)"],
                            markers=True, color_discrete_sequence=PALETA_GRAFICOS,
                        )
                        fig_fin.update_traces(line=dict(width=3), marker=dict(size=7))
                        st.plotly_chart(estilizar_grafico(fig_fin, "💰 Evolución financiera", es_linea=True), use_container_width=True)

                    with st.container(border=True):
                        fig_rep = px.line(df_h, x="Ronda", y="Reputación", markers=True, color_discrete_sequence=["#4F46E5"])
                        fig_rep.update_traces(line=dict(width=3), marker=dict(size=7))
                        st.plotly_chart(estilizar_grafico(fig_rep, "⭐ Evolución de la reputación", es_linea=True), use_container_width=True)

                    with st.container(border=True):
                        fig_cdist = px.bar(
                            pd.DataFrame(eq["analisis_clientes"]), x="Ronda",
                            y=["Cerca (uds)", "Media (uds)", "Lejos (uds)"],
                            barmode="stack", color_discrete_sequence=PALETA_GRAFICOS,
                        )
                        fig_cdist.update_traces(marker_line_width=0)
                        st.plotly_chart(estilizar_grafico(fig_cdist, "🗺️ Evolución clientes por distancia"), use_container_width=True)

                with ev2:
                    with st.container(border=True):
                        fig_dem = px.line(
                            df_h, x="Ronda", y=["Demanda real", "Vendidas", "Stock final"],
                            markers=True, color_discrete_sequence=PALETA_GRAFICOS,
                        )
                        fig_dem.update_traces(line=dict(width=3), marker=dict(size=7))
                        st.plotly_chart(estilizar_grafico(fig_dem, "📦 Demanda vs. ventas y stock", es_linea=True), use_container_width=True)

                    with st.container(border=True):
                        fig_cuota = px.line(df_h, x="Ronda", y="Cuota gral. (%)", markers=True, color_discrete_sequence=["#0EA5E9"])
                        fig_cuota.update_traces(line=dict(width=3), marker=dict(size=7))
                        st.plotly_chart(estilizar_grafico(fig_cuota, "📊 Evolución cuota de mercado (%)", es_linea=True), use_container_width=True)

                    with st.container(border=True):
                        fig_cpod = px.bar(
                            pd.DataFrame(eq["analisis_poder"]), x="Ronda",
                            y=[f"{pod} (uds)" for pod in PODERES],
                            barmode="stack", color_discrete_sequence=PALETA_GRAFICOS,
                        )
                        fig_cpod.update_traces(marker_line_width=0)
                        st.plotly_chart(estilizar_grafico(fig_cpod, "💳 Evolución por perfil socioeconómico"), use_container_width=True)

            # -------- INFORMES EXCLUSIVOS --------
            st.divider()
            st.subheader("🕵️ Informes exclusivos de mercado")
            sub_inf_actual, sub_inf_antiguos = st.tabs(["🆕 Informes de esta ronda", "📁 Informes comprados anteriormente"])

            with sub_inf_actual:
                ronda_ult = int(ultimo_h_global["Ronda"])
                cols_inf = st.columns(3)
                for i, (nom, precio_i) in enumerate(COSTES_INFORMES.items()):
                    with cols_inf[i % 3]:
                        with st.container(border=True):
                            if nom in eq["informes_comprados"]:
                                st.success(f"✅ {nom}")
                                render_contenido_informe(nom, eq, ultimo_h_global)
                            else:
                                st.markdown(f"**{nom}**")
                                st.caption(f"Coste: **{precio_i:,.0f} €**")
                                if st.button("Comprar informe", key=f"buy_{id_eq}_{nom}", disabled=eq["fondos"] < precio_i, use_container_width=True):
                                    modal_confirmar_informe(eq, nom, precio_i, ronda_ult)

            with sub_inf_antiguos:
                if not eq["historial_informes"]:
                    st.caption("Todavía no has comprado ningún informe.")
                else:
                    df_inf_h = pd.DataFrame(eq["historial_informes"]).sort_values(by="Ronda", ascending=False)
                    st.dataframe(df_inf_h, use_container_width=True, hide_index=True)
                    st.caption("Cada informe se renueva al iniciar una nueva ronda para que puedas volver a comprarlo con datos actualizados.")
