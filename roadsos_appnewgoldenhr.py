"""
RoadSoS — Emergency Conversational Assistant
Emergency road response assistant  |  v1.0
Global, offline-first, Haversine-powered emergency services platform.
"""

import math
import re
import sqlite3
import contextlib
import json
import socket
import ssl
import urllib.error
import urllib.request
from difflib import SequenceMatcher
from pathlib import Path

import requests  # NEW: HTTP client used by fetch_live_hospitals

import streamlit as st
try:
    from streamlit_js_eval import get_geolocation
except ImportError:
    def get_geolocation():
        return None

# -----------------------------------------------------------------------------
# PAGE CONFIG  (must be the very first Streamlit call)
# -----------------------------------------------------------------------------
st.set_page_config(
    page_title="RoadSoS",
    page_icon="\U0001f6a8",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Force sidebar to always stay open (hide the collapse/expand toggle button)
st.markdown("""
<style>
/* Hide the sidebar collapse/expand arrow button */
[data-testid="collapsedControl"],
button[kind="header"],
[data-testid="stSidebarCollapseButton"],
.css-1544g2n button,
section[data-testid="stSidebar"] > div > div > div > button,
[data-testid="stSidebar"] button[aria-label="Close sidebar"],
[data-testid="stSidebar"] button[aria-label="Collapse sidebar"],
[data-testid="stSidebarNav"] button {
    display: none !important;
    visibility: hidden !important;
    pointer-events: none !important;
}

/* Lock sidebar width so it cannot be dragged to zero */
[data-testid="stSidebar"] {
    min-width: 280px !important;
    max-width: 340px !important;
    width: 300px !important;
    transform: none !important;
    flex-shrink: 0 !important;
}

/* Ensure sidebar is always rendered on screen */
[data-testid="stSidebar"][aria-expanded="false"] {
    display: block !important;
    visibility: visible !important;
    margin-left: 0 !important;
    transform: translateX(0) !important;
}

/* Prevent the main content area from expanding to full width when sidebar is "collapsed" */
.main .block-container {
    max-width: calc(100vw - 320px) !important;
}
</style>
""", unsafe_allow_html=True)

# JavaScript: continuously re-expand the sidebar if Streamlit ever collapses it
st.markdown("""
<script>
(function keepSidebarOpen() {
    function forceOpen() {
        // Find and hide any collapse button Streamlit renders
        document.querySelectorAll(
            '[data-testid="collapsedControl"], [data-testid="stSidebarCollapseButton"]'
        ).forEach(el => { el.style.display = 'none'; });

        // If sidebar has aria-expanded=false, click the toggle to re-open it
        const sidebar = document.querySelector('[data-testid="stSidebar"]');
        if (sidebar && sidebar.getAttribute('aria-expanded') === 'false') {
            const toggle = document.querySelector('[data-testid="collapsedControl"] button');
            if (toggle) toggle.click();
        }
    }
    // Run on load and watch for DOM changes
    forceOpen();
    const observer = new MutationObserver(forceOpen);
    observer.observe(document.body, { childList: true, subtree: true, attributes: true });
})();
</script>
""", unsafe_allow_html=True)

# -----------------------------------------------------------------------------
# GLOBAL CSS
# -----------------------------------------------------------------------------
st.markdown("""
<style>
html, body { font-family: 'DM Sans', 'Inter', 'Segoe UI', Arial, sans-serif; color: #1A2233; }

.stMarkdown, .stMarkdown p, .stMarkdown li, .stMarkdown h1,
.stMarkdown h2, .stMarkdown h3, .stMarkdown h4,
.stMarkdown span, .stMarkdown td, .stMarkdown th {
    font-family: 'DM Sans', 'Inter', 'Segoe UI', Arial, sans-serif; color: #1A2233 !important;
}

input, textarea,
[data-testid="stChatInput"] textarea,
[data-testid="stChatInput"] input {
    font-family: 'DM Sans', 'Inter', 'Segoe UI', Arial, sans-serif !important;
    color: #1A2233 !important; background: #FFFFFF !important;
}

#MainMenu, header, [data-testid="stHeader"] { visibility: hidden; }

.stApp { background-color: #F8FAFC; }

[data-testid="stSidebar"] {
    background-color: #FFFFFF !important;
    border-right: 1px solid #E2E8F0 !important;
    display: block !important;
    visibility: visible !important;
    transform: translateX(0) !important;
    min-width: 280px !important;
}
[data-testid="stSidebar"][aria-expanded="false"] {
    transform: translateX(0) !important;
    display: block !important;
    visibility: visible !important;
    margin-left: 0 !important;
}
[data-testid="stSidebar"] *,
[data-testid="stSidebar"] .stRadio label {
    color: #1A2233 !important; font-weight: 500;
}

/* Sidebar quick-action buttons — bolder and more tappable */
[data-testid="stSidebar"] div.stButton > button {
    padding: 12px 14px !important;
    font-size: 0.9rem !important;
    border-radius: 10px !important;
    font-weight: 600 !important;
    min-height: 44px !important;
}

.sidebar-section-label {
    font-size: 0.72rem; font-weight: 600; letter-spacing: 0.1em;
    text-transform: uppercase; color: #6B7A90 !important; margin-bottom: 8px;
}

.loc-pill {
    display: inline-flex; align-items: center; gap: 6px;
    font-size: 0.75rem; font-weight: 600; background: #EFF6FF;
    color: #1E40AF !important; border: 1px solid #BFDBFE;
    border-radius: 20px; padding: 4px 10px; margin-top: 6px;
}

.offline-banner {
    background: #FFF7ED; border: 1px solid #FED7AA; border-radius: 8px;
    padding: 10px 14px; font-size: 0.82rem; color: #9A3412 !important;
    font-weight: 600; margin-bottom: 12px;
}

.sos-header {
    display: flex; align-items: center; gap: 14px; padding: 24px 28px;
    background: #FFFFFF; border-bottom: 3px solid #E22929;
    border-radius: 12px 12px 0 0;
    box-shadow: 0 4px 6px -1px rgba(0,0,0,0.05);
}

.sos-badge {
    background: #E22929; color: #FFFFFF !important;
    font-family: 'DM Mono', monospace; font-size: 0.8rem;
    font-weight: 700; letter-spacing: 0.08em;
    padding: 4px 10px; border-radius: 6px;
}

.sos-title { font-size: 1.6rem; font-weight: 700; color: #1A2233 !important; margin: 0; line-height: 1.2; }
.sos-subtitle { font-size: 0.82rem; color: #6B7A90 !important; margin: 0; font-weight: 400; }

.status-pill {
    display: inline-flex; align-items: center; gap: 6px;
    font-size: 0.8rem; font-weight: 700; padding: 6px 14px;
    border-radius: 20px; margin-left: auto; flex-shrink: 0;
}
.status-online  { background:#DCFCE7 !important; color:#166534 !important; border:1px solid #BBF7D0; }
.status-offline { background:#FFEDD5 !important; color:#9A3412 !important; border:1px solid #FED7AA; }
.dot { width:7px; height:7px; border-radius:50%; display:inline-block; }
.dot-online  { background:#22C55E; }
.dot-offline { background:#F5A623; }

[data-testid="stChatMessage"] {
    background: transparent !important; border: none !important;
    box-shadow: none !important; padding: 4px 0 !important; margin: 0 !important;
}

[data-testid="stChatMessage"][data-role="user"] .stMarkdown,
[data-testid="stChatMessage"][data-role="user"] .stMarkdown p,
[data-testid="stChatMessage"][data-role="user"] .stMarkdown li,
[data-testid="stChatMessage"][data-role="user"] .stMarkdown span,
[data-testid="stChatMessage"][data-role="user"] .stMarkdown strong,
[data-testid="stChatMessage"][data-role="user"] .stMarkdown em,
[data-testid="stChatMessage"][data-role="user"] .stMarkdown code { color: #FFFFFF !important; }

[data-testid="stChatMessage"][data-role="user"] .stMarkdown p {
    background: #1A2233 !important; border-radius: 16px 16px 4px 16px;
    padding: 12px 18px; font-size: 0.95rem; line-height: 1.6;
}

[data-testid="stChatMessage"][data-role="assistant"] .stMarkdown,
[data-testid="stChatMessage"][data-role="assistant"] .stMarkdown p,
[data-testid="stChatMessage"][data-role="assistant"] .stMarkdown li,
[data-testid="stChatMessage"][data-role="assistant"] .stMarkdown span,
[data-testid="stChatMessage"][data-role="assistant"] .stMarkdown strong,
[data-testid="stChatMessage"][data-role="assistant"] .stMarkdown em,
[data-testid="stChatMessage"][data-role="assistant"] .stMarkdown td,
[data-testid="stChatMessage"][data-role="assistant"] .stMarkdown th,
[data-testid="stChatMessage"][data-role="assistant"] .stMarkdown code { color: #1A2233 !important; }

[data-testid="stChatMessage"][data-role="assistant"] .stMarkdown p {
    background: #F1F5F9 !important; border-left: 4px solid #1E3A8A;
    border-radius: 4px 16px 16px 16px; padding: 12px 18px;
    font-size: 0.95rem; line-height: 1.6;
}
[data-testid="stChatMessage"][data-role="assistant"] .stMarkdown code {
    background: #DDE3EF !important; border-radius: 4px; padding: 1px 5px;
    font-family: 'DM Mono', monospace !important; font-size: 0.85em;
}

div.stButton > button {
    background-color: #FFFFFF !important; color: #1A2233 !important;
    border: 1px solid #CBD5E1 !important; border-radius: 8px !important;
    padding: 10px 16px !important; font-weight: 500 !important;
    transition: all 0.2s ease-in-out !important;
}
div.stButton > button:hover {
    border-color: #E22929 !important; color: #E22929 !important;
    background-color: #FEF2F2 !important;
    box-shadow: 0 4px 6px -1px rgba(226,41,41,0.1) !important;
}

[data-testid="stBottom"], [data-testid="stBottom"] > div,
section[data-testid="stBottom"],
.stChatInputContainer, .stChatInputContainer > div {
    background: transparent !important; background-color: transparent !important;
    border: none !important; box-shadow: none !important;
}

[data-testid="stChatInput"] {
    border-top: 1px solid #E2E8F0 !important;
    background-color: #F8FAFC !important; padding: 15px 0 !important;
}

[data-testid="stChatInput"] textarea {
    background: #FFFFFF !important; color: #1A2233 !important;
    -webkit-text-fill-color: #1A2233 !important;
    caret-color: #1A2233 !important;
    border: 1.5px solid #CBD5E1 !important; border-radius: 8px !important;
    font-family: 'DM Sans', 'Inter', 'Segoe UI', Arial, sans-serif !important; font-size: 0.92rem !important;
}
[data-testid="stChatInput"] textarea::placeholder { color: #94A3B8 !important; }
[data-testid="stChatInput"] textarea:focus {
    border-color: #E22929 !important;
    box-shadow: 0 0 0 3px rgba(226,41,41,0.1) !important;
    outline: none !important;
}

hr { border: none; border-top: 1px solid #E2E8F0; margin: 16px 0; }
</style>
""", unsafe_allow_html=True)


# -----------------------------------------------------------------------------
# CONSTANTS & LOOKUP TABLES
# -----------------------------------------------------------------------------
DB_PATH  = str(Path(__file__).with_name("roadsos_directory.db"))
IITM_LAT = 12.9915
IITM_LON = 80.2337
DEMO_LAT = 12.9914769
DEMO_LON = 80.2336786
DEMO_MODE_DEFAULT = True
GEMINI_MODEL = "gemini-3.5-flash"
ALLOWED_INTENTS = {
    "accident", "ambulance", "trauma", "hospital", "police", "towing",
    "puncture", "showroom", "numbers", "bleeding", "unconscious", "help",
}

SERVICE_ICONS = {
    "Hospital":      "\U0001f3e5",
    "Trauma Centre": "\U0001f6a8",
    "Ambulance":     "\U0001f691",
    "Towing":        "\U0001f69b",
    "Police":        "\U0001f694",
    "Puncture Shop": "\U0001f527",
    "Showroom":      "\U0001f697",
}

REQUIRED_COLUMNS = {
    "id", "service_type", "facility_name", "contact_number",
    "location_landmark", "latitude", "longitude",
    "country", "city", "emergency_capability",
}

COLUMN_DEFINITIONS = {
    "id": "INTEGER PRIMARY KEY AUTOINCREMENT",
    "service_type": "TEXT NOT NULL DEFAULT ''",
    "facility_name": "TEXT NOT NULL DEFAULT ''",
    "contact_number": "TEXT NOT NULL DEFAULT ''",
    "location_landmark": "TEXT NOT NULL DEFAULT ''",
    "latitude": "REAL NOT NULL DEFAULT 0",
    "longitude": "REAL NOT NULL DEFAULT 0",
    "country": "TEXT NOT NULL DEFAULT 'India'",
    "city": "TEXT NOT NULL DEFAULT ''",
    "emergency_capability": "TEXT NOT NULL DEFAULT ''",
}

COUNTRY_EMERGENCY = {
    "🇮🇳 India": {
        "general": "112", "ambulance": "108", "police": "100",
        "fire": "101", "highway": "1033",
        "rows": [
            ("General", "112"), ("Ambulance", "108"), ("Police", "100"),
            ("Fire", "101"), ("Highway", "1033"),
        ],
    },
    "🇺🇸 United States": {
        "general": "911", "ambulance": "911", "police": "911", "fire": "911",
        "rows": [
            ("General", "911"), ("Ambulance", "911"),
            ("Police", "911"), ("Fire", "911"),
        ],
    },
    "🇬🇧 United Kingdom": {
        "general": "999", "alternative": "112", "ambulance": "999",
        "police": "999", "fire": "999",
        "rows": [
            ("General", "999"), ("Alternative", "112"),
            ("Ambulance", "999"), ("Police", "999"), ("Fire", "999"),
        ],
    },
    "🇦🇪 United Arab Emirates": {
        "general": "999", "ambulance": "998", "police": "999", "fire": "997",
        "rows": [
            ("General", "999"), ("Ambulance", "998"),
            ("Police", "999"), ("Fire", "997"),
        ],
    },
    "🇦🇺 Australia": {
        "general": "000", "alternative": "112", "ambulance": "000",
        "police": "000", "fire": "000",
        "rows": [
            ("General", "000"), ("Alternative (mobile)", "112"),
            ("Ambulance", "000"), ("Police", "000"), ("Fire", "000"),
        ],
    },
    "🇸🇬 Singapore": {
        "general": "999", "ambulance": "995", "police": "999", "fire": "995",
        "rows": [("Police", "999"), ("Ambulance & Fire", "995")],
    },
    "🇪🇺 European Union (112)": {
        "general": "112", "ambulance": "112", "police": "112", "fire": "112",
        "rows": [("General Emergency", "112")],
    },
}
COUNTRIES = list(COUNTRY_EMERGENCY.keys())
NATIONAL_HELPLINE_NOTE = (
    "Local nearby services are currently available for the IIT Madras demonstration area. "
    "National emergency helplines are available for all supported countries."
)

# Seed tuple layout:
# (service_type, facility_name, contact_number, location_landmark,
#  latitude, longitude, country, city, emergency_capability)
SEED_DATA = [
    # IIT Madras / Chennai-only emergency directory
    ('Hospital', 'Apollo Hospitals Greams Road', '044-28293333', 'Greams Road, Chennai', 13.0569, 80.2521, 'India', 'Chennai', '24x7 Emergency, Trauma, ICU'),
    ('Trauma Centre', 'Rajiv Gandhi Govt General Hospital', '044-25305000', 'Park Town, Chennai', 13.0827, 80.2707, 'India', 'Chennai', 'Level-1 Trauma, Neurosurgery, Burns'),
    ('Trauma Centre', 'Government Royapettah Hospital', '044-28193000', 'Royapettah, Chennai', 13.053, 80.261, 'India', 'Chennai', 'Trauma, Burns, Poly-trauma'),
    ('Hospital', 'Sri Ramachandra Medical Centre', '044-24768028', 'Porur, Chennai', 13.0358, 80.1714, 'India', 'Chennai', '24x7 Emergency, ICU, Cardiology'),
    ('Hospital', 'Saveetha Medical College and Hospital', '044-26801300', 'Thandalam, Chennai', 12.9877, 79.997, 'India', 'Chennai', 'Emergency, Surgery, Orthopaedics'),
    ('Ambulance', 'Tamil Nadu 108 Emergency Service', '108', 'Statewide — Chennai Zone', 13.01, 80.21, 'India', 'Chennai', 'BLS, ALS, Trauma Response'),
    ('Ambulance', 'Apollo Reach Ambulance', '1066', 'Greams Road Dispatch, Chennai', 13.0569, 80.2521, 'India', 'Chennai', 'ALS, Doctor on board, NICU'),
    ('Ambulance', 'Ziqitza Healthcare EMRI', '108', 'Guindy Hub, Chennai', 13.0072, 80.2145, 'India', 'Chennai', 'BLS, Trauma response'),
    ('Towing', 'Chennai 24x7 Towing and Recovery', '9840-112233', 'Sardar Patel Road, Adyar', 13.0058, 80.2516, 'India', 'Chennai', 'Flatbed, crane, highway recovery'),
    ('Towing', 'IIT Gate Road Assist', '9444-998877', 'Velachery Main Road', 12.9813, 80.2206, 'India', 'Chennai', 'Flatbed, bike towing'),
    ('Towing', 'SRM Highway Rescue', '9500-667711', 'GST Road, Tambaram', 12.9236, 80.1239, 'India', 'Chennai', 'Highway recovery, crane'),
    ('Police', 'Kotturpuram Police Station', '044-24410585', 'Kotturpuram, Chennai', 13.0109, 80.2499, 'India', 'Chennai', 'Accident FIR, Patrol'),
    ('Police', 'Adyar Police Station', '044-24420585', 'LB Road, Adyar', 13.0063, 80.2574, 'India', 'Chennai', 'Accident FIR, Patrol'),
    ('Police', 'Guindy Police Station', '044-22350100', 'Mount-Poonamallee Road, Guindy', 13.0072, 80.2145, 'India', 'Chennai', 'Accident FIR, Traffic'),
    ('Puncture Shop', 'Velachery Tyre Works', '9841-223344', 'Velachery Main Road, Chennai', 12.9793, 80.2188, 'India', 'Chennai', 'Tyre repair, tubeless, balancing'),
    ('Puncture Shop', 'Adyar Tyre Centre', '9952-334455', 'LB Road, Adyar, Chennai', 13.005, 80.256, 'India', 'Chennai', 'All tyre types, 24x7'),
    ('Showroom', 'Hyundai Motor Plaza Chennai', '044-43003300', 'Anna Salai, Chennai', 13.05, 80.25, 'India', 'Chennai', 'Service, spare parts, roadside assist'),
    ('Showroom', 'Maruti Suzuki Arena Adyar', '044-24420000', 'LB Road, Adyar, Chennai', 13.006, 80.255, 'India', 'Chennai', 'Service, spare parts'),
    ('Hospital', 'MGM Healthcare Malar Adyar', '044-4200-4200', 'Gandhi Nagar, Adyar', 13.0068, 80.2556, 'India', 'Chennai', 'Emergency medicine, trauma stabilisation, cardiac care'),
    ('Hospital', 'Mint Hospitals Adyar', '73387-77222', '1st Avenue, Shastri Nagar, Adyar', 13.0065, 80.2592, 'India', 'Chennai', '24x7 emergency, trauma stabilisation'),
    ('Hospital', 'Voluntary Health Services VHS', '044-22541972', 'Taramani, near IIT Madras', 12.9874, 80.2432, 'India', 'Chennai', 'Emergency care, surgery, ICU'),
    ('Hospital', 'Billroth Hospital R A Puram', '044-42921777', 'R A Puram, near Adyar', 13.0272, 80.2581, 'India', 'Chennai', 'Emergency, ICU, surgery'),
    ('Hospital', 'MIOT International Hospital', '105710', 'Manapakkam, Chennai', 13.022, 80.1747, 'India', 'Chennai', 'Emergency, orthopaedics, trauma care'),
    ('Trauma Centre', 'MGM Malar Emergency and Trauma Unit', '044-4200-4200', 'Gandhi Nagar, Adyar', 13.0068, 80.2556, 'India', 'Chennai', 'Level-1 trauma support, emergency physicians'),
    ('Trauma Centre', 'MIOT Trauma and Orthopaedics Emergency', '105710', 'Manapakkam, Chennai', 13.022, 80.1747, 'India', 'Chennai', 'Trauma, orthopaedics, emergency surgery'),
    ('Trauma Centre', 'VHS Emergency Trauma Care', '044-22541972', 'Taramani, near IIT Madras', 12.9874, 80.2432, 'India', 'Chennai', 'Emergency, trauma stabilisation, ICU'),
    ('Trauma Centre', 'Apollo First Med Emergency', '044-28211111', 'Poonamallee High Road, Chennai', 13.0738, 80.2402, 'India', 'Chennai', 'Emergency, trauma stabilisation'),
    ('Trauma Centre', 'Kauvery Hospital Alwarpet Emergency', '044-40006000', 'Alwarpet, Chennai', 13.0336, 80.255, 'India', 'Chennai', 'Emergency, ICU, trauma support'),
    ('Ambulance', 'MGM Malar Ambulance Desk', '044-4200-4200', 'Adyar dispatch', 13.0068, 80.2556, 'India', 'Chennai', 'ALS ambulance, emergency transfer'),
    ('Ambulance', 'VHS Ambulance Taramani', '044-22541972', 'Taramani dispatch', 12.9874, 80.2432, 'India', 'Chennai', 'Ambulance, emergency transfer'),
    ('Ambulance', 'MIOT Emergency Ambulance', '105710', 'Manapakkam dispatch', 13.022, 80.1747, 'India', 'Chennai', 'Emergency ambulance, trauma transfer'),
    ('Ambulance', 'Kauvery Hospital Ambulance', '044-40006000', 'Alwarpet dispatch', 13.0336, 80.255, 'India', 'Chennai', 'ALS, ICU transfer'),
    ('Ambulance', 'Chennai Corporation Emergency Ambulance Link', '108', 'Chennai emergency dispatch', 13.01, 80.25, 'India', 'Chennai', 'Public emergency ambulance routing'),
    ('Police', 'Taramani Police Station', '044-22541100', 'Taramani, Chennai', 12.9867, 80.2425, 'India', 'Chennai', 'Accident FIR, patrol, campus approach roads'),
    ('Police', 'Thiruvanmiyur Police Station', '044-24410423', 'ECR/Thiruvanmiyur, Chennai', 12.9847, 80.2597, 'India', 'Chennai', 'Accident FIR, traffic response'),
    ('Police', 'Saidapet Police Station', '044-24350333', 'Saidapet, Chennai', 13.0213, 80.2231, 'India', 'Chennai', 'Accident FIR, patrol'),
    ('Police', 'Velachery Police Station', '044-22430588', 'Velachery, Chennai', 12.9756, 80.2207, 'India', 'Chennai', 'Accident FIR, traffic response'),
    ('Towing', 'Adyar Roadside Rescue', '98410-11223', 'Adyar signal coverage', 13.006, 80.256, 'India', 'Chennai', 'Flatbed, bike towing, jump start'),
    ('Towing', 'Guindy Vehicle Recovery', '98840-77889', 'Guindy Industrial Estate', 13.0067, 80.2122, 'India', 'Chennai', 'Car towing, battery jump, fuel support'),
    ('Towing', 'Velachery 24x7 Tow Assist', '99400-55667', 'Vijayanagar, Velachery', 12.9766, 80.2209, 'India', 'Chennai', 'Flatbed, two-wheeler recovery'),
    ('Towing', 'Taramani Road Rescue', '97909-22445', 'Taramani Link Road', 12.9899, 80.2435, 'India', 'Chennai', 'Towing, winch recovery, puncture support'),
    ('Towing', 'Thiruvanmiyur Recovery Service', '99620-77880', 'Thiruvanmiyur, Chennai', 12.9859, 80.2594, 'India', 'Chennai', 'Flatbed, highway towing'),
    ('Puncture Shop', 'MRF Tyredrome Adyar', '044-2441-6060', 'Canal Bank Road, Gandhi Nagar, Adyar', 13.0064, 80.2577, 'India', 'Chennai', 'Tubeless puncture, tyre replacement, alignment'),
    ('Puncture Shop', 'Guindy Tyre and Battery Works', '98402-66771', 'Race Course Road, Guindy', 13.0094, 80.2158, 'India', 'Chennai', 'Tyre repair, battery jump, air filling'),
    ('Puncture Shop', 'Taramani Tyre Care', '98843-22110', 'Taramani Link Road', 12.989, 80.2427, 'India', 'Chennai', 'Bike and car puncture, tubeless repair'),
    ('Puncture Shop', 'Vijayanagar Tyre Point', '99406-33441', 'Velachery Vijayanagar', 12.975, 80.2202, 'India', 'Chennai', '24x7 tyre air and puncture repair'),
    ('Puncture Shop', 'Thiruvanmiyur Tyre Zone', '99629-55512', 'Lattice Bridge Road, Thiruvanmiyur', 12.985, 80.259, 'India', 'Chennai', 'Tubeless tyre repair, balancing'),
    ('Puncture Shop', 'Kotturpuram Wheel Works', '97908-44112', 'Kotturpuram, Chennai', 13.0161, 80.2438, 'India', 'Chennai', 'Two-wheeler puncture, air filling'),
    ('Showroom', 'Honda BigWing Adyar Service', '044-4211-2200', 'Adyar, Chennai', 13.0062, 80.2562, 'India', 'Chennai', 'Two-wheeler authorised service'),
    ('Showroom', 'TVS Authorised Service Velachery', '044-2243-9090', 'Velachery Main Road', 12.9778, 80.2211, 'India', 'Chennai', 'Two-wheeler service, spare parts'),
    ('Showroom', 'Toyota Service Guindy', '044-4220-3300', 'Guindy Industrial Estate', 13.0074, 80.2117, 'India', 'Chennai', 'Car service, roadside assist coordination'),
    ('Showroom', 'Tata Motors Service Taramani', '044-2254-9090', 'Taramani, Chennai', 12.9894, 80.2431, 'India', 'Chennai', 'Car service, diagnostics, spare parts'),
    ('Showroom', 'Royal Enfield Service Adyar', '044-2446-8181', 'Adyar, Chennai', 13.0055, 80.255, 'India', 'Chennai', 'Motorcycle service, breakdown support'),
    ('Showroom', 'Mahindra First Choice Saidapet', '044-2435-8181', 'Saidapet, Chennai', 13.0217, 80.2238, 'India', 'Chennai', 'Multi-brand vehicle service'),
]


# -----------------------------------------------------------------------------
# DATABASE HELPERS
# -----------------------------------------------------------------------------
@contextlib.contextmanager
def get_connection():
    """Yield a hardened SQLite connection; always closes cleanly."""
    con = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=8)
    con.row_factory = sqlite3.Row
    try:
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("PRAGMA synchronous=NORMAL")
        con.execute("PRAGMA foreign_keys=ON")
        con.execute("PRAGMA busy_timeout=8000")
        yield con
    finally:
        con.close()


def _table_exists(cur) -> bool:
    cur.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='emergency_services'"
    )
    return cur.fetchone() is not None


def _existing_columns(cur) -> set:
    cur.execute("PRAGMA table_info(emergency_services)")
    return {row[1] for row in cur.fetchall()}


def _create_table(cur) -> None:
    cur.execute("""
        CREATE TABLE IF NOT EXISTS emergency_services (
            id                   INTEGER PRIMARY KEY AUTOINCREMENT,
            service_type         TEXT    NOT NULL DEFAULT '',
            facility_name        TEXT    NOT NULL DEFAULT '',
            contact_number       TEXT    NOT NULL DEFAULT '',
            location_landmark    TEXT    NOT NULL DEFAULT '',
            latitude             REAL    NOT NULL DEFAULT 0,
            longitude            REAL    NOT NULL DEFAULT 0,
            country              TEXT    NOT NULL DEFAULT 'India',
            city                 TEXT    NOT NULL DEFAULT '',
            emergency_capability TEXT    NOT NULL DEFAULT ''
        )
    """)


def _add_missing_columns(cur, missing: set) -> None:
    for column in sorted(missing - {"id"}):
        cur.execute(
            f"ALTER TABLE emergency_services ADD COLUMN {column} "
            f"{COLUMN_DEFINITIONS[column]}"
        )


def _rebuild_table_with_required_schema(cur) -> None:
    existing = _existing_columns(cur)
    copy_columns = [
        column for column in (
            "service_type", "facility_name", "contact_number", "location_landmark",
            "latitude", "longitude", "country", "city", "emergency_capability"
        )
        if column in existing
    ]
    _create_table(cur)
    cur.execute("ALTER TABLE emergency_services RENAME TO emergency_services_legacy")
    _create_table(cur)
    if copy_columns:
        cols = ", ".join(copy_columns)
        cur.execute(
            f"INSERT OR IGNORE INTO emergency_services ({cols}) "
            f"SELECT {cols} FROM emergency_services_legacy"
        )
    cur.execute("DROP TABLE emergency_services_legacy")


def _dedupe_services(cur) -> None:
    cur.execute("""
        DELETE FROM emergency_services
        WHERE id NOT IN (
            SELECT MIN(id)
            FROM emergency_services
            GROUP BY service_type, facility_name, contact_number, country, city
        )
    """)


def _ensure_unique_index(cur) -> None:
    _dedupe_services(cur)
    cur.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS idx_emergency_services_unique
        ON emergency_services (
            service_type, facility_name, contact_number, country, city
        )
    """)



def _keep_iitm_area_only(cur) -> None:
    cur.execute(
        "DELETE FROM emergency_services WHERE country != 'India' OR city != 'Chennai'"
    )


def _seed_db(cur) -> None:
    cur.executemany(
        "INSERT OR IGNORE INTO emergency_services "
        "(service_type, facility_name, contact_number, location_landmark, "
        " latitude, longitude, country, city, emergency_capability) "
        "VALUES (,,,,,,,,)",
        SEED_DATA,
    )
    _keep_iitm_area_only(cur)


def _integrity_ok(cur) -> bool:
    try:
        cur.execute("PRAGMA integrity_check")
        row = cur.fetchone()
        return bool(row and row[0] == "ok")
    except sqlite3.DatabaseError:
        return False


@st.cache_resource(show_spinner=False)
def init_db() -> str:
    """
    Idempotent, self-healing DB bootstrap. It preserves existing rows, adds
    missing columns, prevents duplicate seed rows, and degrades gracefully on
    SQLite failures instead of crashing the Streamlit app.
    """
    try:
        with get_connection() as con:
            cur = con.cursor()

            if not _integrity_ok(cur):
                return "DB integrity warning; app running in graceful offline mode."

            if not _table_exists(cur):
                _create_table(cur)
                _ensure_unique_index(cur)
                _seed_db(cur)
                con.commit()
                return "DB created and seeded."

            existing = _existing_columns(cur)
            missing = REQUIRED_COLUMNS - existing
            if "id" in missing:
                _rebuild_table_with_required_schema(cur)
                existing = _existing_columns(cur)
                missing = REQUIRED_COLUMNS - existing
            if missing:
                _add_missing_columns(cur, missing)

            _ensure_unique_index(cur)
            _seed_db(cur)
            con.commit()

            cur.execute("SELECT COUNT(*) FROM emergency_services")
            count = cur.fetchone()[0]
            if count == 0:
                _seed_db(cur)
                con.commit()
                return "DB re-seeded (was empty)."

            if missing:
                return f"DB self-healed columns: {', '.join(sorted(missing))}."
            return "DB healthy."
    except sqlite3.Error as exc:
        return f"SQLite degraded mode: {exc.__class__.__name__}."


# HAVERSINE
# -----------------------------------------------------------------------------
def haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in km (mean Earth radius 6 371 km)."""
    R = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lon2 - lon1)
    a = (math.sin(dphi / 2) ** 2
         + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2) ** 2)
    return R * 2 * math.asin(math.sqrt(max(0.0, min(1.0, a))))


@st.cache_data(ttl=20, show_spinner=False)
def check_connectivity(timeout: int = 3) -> bool:
    endpoints = (
        "https://1.1.1.1",
        "https://www.google.com/generate_204",
    )
    for endpoint in endpoints:
        try:
            request = urllib.request.Request(
                endpoint,
                headers={"User-Agent": "RoadSoS connectivity check"},
            )
            with urllib.request.urlopen(request, timeout=timeout) as response:
                if response.status < 500:
                    return True
        except (urllib.error.URLError, TimeoutError, socket.timeout, ssl.SSLError, OSError):
            continue
    return False


# -----------------------------------------------------------------------------
# LIVE HOSPITAL LOOKUP  (OpenStreetMap Overpass API)
# This function is standalone and does not touch SQLite, the chatbot, or the UI.
# -----------------------------------------------------------------------------

# Public Overpass API endpoint — no API key required.
_OVERPASS_URL = "https://overpass-api.de/api/interpreter"


def fetch_live_hospitals(lat: float, lon: float) -> list:
    """
    Query the OpenStreetMap Overpass API for hospitals within 5 000 m of
    (lat, lon).

    Returns a list of dicts: [{"name": str, "lat": float, "lon": float}, ...]
    Returns [] if the network request fails for any reason.
    """

    # Overpass QL query:
    #   [out:json]      – ask for JSON output
    #   [timeout:10]    – tell the server to give up after 10 s
    #   node + way      – match both point-features and polygon buildings
    #   "amenity"="hospital" – OSM tag for hospitals
    #   (around:5000,…) – circular search radius in metres
    #   out center      – for ways, return the bounding-box centre as lat/lon
    query = f"""
[out:json][timeout:10];
(
  node["amenity"="hospital"](around:5000,{lat},{lon});
  way["amenity"="hospital"](around:5000,{lat},{lon});
  relation["amenity"="hospital"](around:5000,{lat},{lon});
  node["healthcare"="hospital"](around:5000,{lat},{lon});
  way["healthcare"="hospital"](around:5000,{lat},{lon});
  relation["healthcare"="hospital"](around:5000,{lat},{lon});
  node["healthcare"="clinic"](around:5000,{lat},{lon});
  way["healthcare"="clinic"](around:5000,{lat},{lon});
  relation["healthcare"="clinic"](around:5000,{lat},{lon});
  node["emergency"="yes"](around:5000,{lat},{lon});
  way["emergency"="yes"](around:5000,{lat},{lon});
  relation["emergency"="yes"](around:5000,{lat},{lon});
);
out center;
"""


    try:
        # POST is recommended by Overpass for queries longer than ~200 chars.
        # timeout=12 caps the Python socket wait (slightly above the server
        # [timeout:10] so the server error arrives before a local socket error).
        response = requests.post(
            _OVERPASS_URL,
            data={"data": query},
            headers={"User-Agent": "RoadSoS Streamlit App"},
            timeout=12,
        )

        # Raise an HTTPError for 4xx / 5xx so the except block handles it.
        response.raise_for_status()

        # The response envelope always has an "elements" list.
        elements = response.json().get("elements", [])

    except Exception:
        # Catches: no internet, DNS failure, timeout, HTTP errors, JSON errors.
        # Return an empty list so callers degrade gracefully without a crash.
        return []

    internal_name_pattern = re.compile(
        r"\b(pay\s*and\s*park|casualty|surgery|ortho|observation|medicine|"
        r"audiology|speech\s*therapy|emergency|preventive|laboratory|laboratary|research|veterinary|vet|"
        r"help\s*desk|vision\s*testing|retinoscopy|dept\.|department|"
        r"dialysis|infertility|nursing|conference|storeroom|store\s*room|"
        r"superintendent|treasurer|rmo|sitting\s*place|office|room|ward|"
        r"block|counter|scan|x[- ]ray|pharmacy|registration|nurse|icu|"
        r"op|opd|procedure|dressing|lab|ecg|reception|billing|cashier|"
        r"canteen|operation\s*theatre|ot)\b",
        re.IGNORECASE,
    )
    accepted_results = {}

    for el in elements:
        # Extract coordinates - nodes expose them at the top level; ways
        # and relations expose them under "center" because we used out center.
        if el.get("type") == "node":
            h_lat = el.get("lat")
            h_lon = el.get("lon")
        elif el.get("type") in ("way", "relation"):
            centre = el.get("center", {})
            h_lat = centre.get("lat")
            h_lon = centre.get("lon")
        else:
            continue

        if h_lat is None or h_lon is None:
            continue

        tags = el.get("tags", {})
        amenity = str(tags.get("amenity", "")).lower()
        healthcare = str(tags.get("healthcare", "")).lower()
        emergency = str(tags.get("emergency", "")).lower()
        if not (
            amenity == "hospital"
            or healthcare in {"hospital", "clinic"}
            or emergency == "yes"
        ):
            continue

        name = tags.get("name") or tags.get("name:en") or ""
        name = str(name).strip()
        if not name or internal_name_pattern.search(name):
            continue

        normalised_name = name.lower()
        normalised_name = re.sub(r"\bgovt\.\b", "government", normalised_name)
        normalised_name = re.sub(r"[^a-z0-9\s]+", " ", normalised_name)
        normalised_name = re.sub(r"\s+", " ", normalised_name).strip()
        if not normalised_name:
            continue

        h_lat = float(h_lat)
        h_lon = float(h_lon)
        distance_km = haversine(lat, lon, h_lat, h_lon)
        candidate = {
            "name": name,
            "lat": h_lat,
            "lon": h_lon,
            "distance_km": round(distance_km, 2),
            "normalised_name": normalised_name,
        }

        dedupe_key = normalised_name
        for existing_key, existing in accepted_results.items():
            close_coords = haversine(h_lat, h_lon, existing["lat"], existing["lon"]) <= 0.2
            similar_name = SequenceMatcher(
                None, normalised_name, existing["normalised_name"]
            ).ratio() >= 0.88
            if close_coords and (normalised_name == existing_key or similar_name):
                dedupe_key = existing_key
                break

        existing = accepted_results.get(dedupe_key)
        if existing is None or candidate["distance_km"] < existing["distance_km"]:
            accepted_results[dedupe_key] = candidate

    hospitals = sorted(accepted_results.values(), key=lambda item: item["distance_km"])
    hospitals = hospitals[:15]
    visible_hospitals = [
        {
            "name": item["name"],
            "lat": item["lat"],
            "lon": item["lon"],
            "distance_km": item["distance_km"],
        }
        for item in hospitals
    ]
    return visible_hospitals


# -----------------------------------------------------------------------------
# DATA ACCESS
# -----------------------------------------------------------------------------
def _clean_country(country: str) -> str:
    return country if country in COUNTRY_EMERGENCY or country == "All" else "🇪🇺 European Union (112)"


def _row_value(row, key: str, fallback=""):
    try:
        return row[key]
    except (KeyError, IndexError, TypeError):
        return fallback


def fetch_services(
    service_type: str,
    user_lat: float,
    user_lon: float,
    country: str = "All",
    limit: int = 10,
) -> list:
    """
    Fetch rows of service_type, compute live Haversine distance in km, and sort
    nearest-first. Returns (facility_name, contact_number, landmark,
    distance_km, city, emergency_capability).
    """
    country = _clean_country(country)
    try:
        user_lat = max(-90.0, min(90.0, float(user_lat)))
        user_lon = max(-180.0, min(180.0, float(user_lon)))
    except (TypeError, ValueError):
        user_lat, user_lon = IITM_LAT, IITM_LON

    try:
        with get_connection() as con:
            cur = con.cursor()
            columns = (
                "facility_name, contact_number, location_landmark, latitude, "
                "longitude, city, emergency_capability"
            )
            if country == "All":
                cur.execute(
                    f"SELECT {columns} FROM emergency_services WHERE service_type = ?",
                    (service_type,),
                )
            else:
                cur.execute(
                    f"SELECT {columns} FROM emergency_services "
                    "WHERE service_type = ? AND country = ?",
                    (service_type, country),
                )
            raw = cur.fetchall()
    except sqlite3.Error:
        return []

    results = []
    for row in raw:
        try:
            lat = float(_row_value(row, "latitude", 0))
            lon = float(_row_value(row, "longitude", 0))
            dist = haversine(user_lat, user_lon, lat, lon)
            results.append((
                _row_value(row, "facility_name"),
                _row_value(row, "contact_number"),
                _row_value(row, "location_landmark"),
                dist,
                _row_value(row, "city"),
                _row_value(row, "emergency_capability"),
            ))
        except (TypeError, ValueError):
            continue

    results.sort(key=lambda r: r[3])
    return results[:limit]


def fetch_multi(
    service_types: list,
    user_lat: float,
    user_lon: float,
    country: str = "All",
    limit_each: int = 10,
) -> list:
    """Fetch multiple service types and merge into a single nearest-first list."""
    combined = []
    for st_type in service_types:
        combined.extend(fetch_services(st_type, user_lat, user_lon, country, limit_each))
    combined.sort(key=lambda r: r[3])
    return combined


# RESPONSE FORMATTERS
# -----------------------------------------------------------------------------
def _offline_tag(offline: bool) -> str:
    return "\n\n> *(offline mode — served from local SQLite database)*" if offline else ""


SERVICE_HEADINGS = {
    "Hospital": "🏥 **Nearest Hospitals — Haversine sorted**",
    "Trauma Centre": "🚨 **Nearest Trauma Centres — Haversine sorted**",
    "Ambulance": "🚑 **Nearest Ambulance Services — Haversine sorted**",
    "Towing": "🚛 **Nearest Towing Services — Haversine sorted**",
    "Police": "🚔 **Nearest Police Stations — Haversine sorted**",
    "Puncture Shop": "🔧 **Nearest Puncture Shops — Haversine sorted**",
    "Showroom": "🚘 **Nearest Showrooms & Service Centres — Haversine sorted**",
}


def _format_facility_blocks(rows: list, limit: int = 5) -> list:
    lines = []
    for i, (name, phone, landmark, dist, city, capability) in enumerate(rows[:limit], 1):
        location = f"{landmark}, {city}" if city else landmark
        lines.append(f"**{i}. {name}**")
        lines.append(f"📞 `{phone}`")
        lines.append(f"📍 {location} · **{dist:.2f} km away**")
        if capability:
            lines.append(f"⚕️ {capability}")
        lines.append("")
    return lines


def _haversine_footer() -> list:
    return [
        "---",
        "*Distances are Haversine-sorted from the active coordinates. Call emergency services for life-threatening situations.*",
    ]


def format_service_rows(
    service_type: str,
    rows: list,
    offline: bool,
    header_override: str = "",
) -> str:
    icon = SERVICE_ICONS.get(service_type, "📍")
    tag = _offline_tag(offline)

    if not rows:
        return (
            f"{icon} **No {service_type} records found near your location.**\n\n"
            f"Try adjusting your coordinates. "
            f"Call national emergency services immediately.{tag}"
        )

    header = header_override or SERVICE_HEADINGS.get(service_type, f"{icon} **{service_type} — Haversine sorted**")
    lines = [header, ""]
    lines.extend(_format_facility_blocks(rows, limit=10))
    lines.extend(_haversine_footer())
    if tag:
        lines.append(tag)
    return "\n".join(lines)


def format_multi_rows(rows: list, title: str, offline: bool) -> str:
    """Format a merged multi-service-type result list."""
    tag = _offline_tag(offline)
    if not rows:
        return (
            f"{title}\n\nNo matching local records were found near the active coordinates. "
            f"Call national emergency services immediately.{tag}"
        )
    lines = [title, ""]
    lines.extend(_format_facility_blocks(rows, limit=10))
    lines.extend(_haversine_footer())
    if tag:
        lines.append(tag)
    return "\n".join(lines)

def _numbers_for(country: str) -> dict:
    if country == "All":
        return COUNTRY_EMERGENCY["🇮🇳 India"]
    return COUNTRY_EMERGENCY.get(country, COUNTRY_EMERGENCY["🇪🇺 European Union (112)"])


def emergency_helpline_rows(country: str) -> list[tuple[str, str]]:
    nums = _numbers_for(country)
    return nums.get("rows", [])


def emergency_numbers_response(country: str, offline: bool) -> str:
    display_country = "🇮🇳 India" if country == "All" else country
    tag = _offline_tag(offline)
    lines = [
        f"📞 **Emergency Numbers — {display_country}**",
        "",
    ]
    for i, (service, number) in enumerate(emergency_helpline_rows(country), 1):
        lines.append(f"**{i}. {service}**")
        lines.append(f"📞 `{number}`")
        lines.append("")
    lines.append("Ask me to find the nearest hospital, ambulance, police station, towing, puncture shop, or service centre.")
    if tag:
        lines.append(tag)
    return "\n".join(lines)


def emergency_contacts_response(country: str, user_lat: float, user_lon: float, offline: bool) -> str:
    display_country = "🇮🇳 India" if country == "All" else country
    hotline_text = " · ".join(
        f"{service} `{number}`" for service, number in emergency_helpline_rows(country)
    )
    groups = [
        ("🚑 Ambulance", "Ambulance", 10),
        ("🏥 Trauma Centres", "Trauma Centre", 10),
        ("🚔 Police", "Police", 10),
        ("🚛 Towing", "Towing", 10),
        ("🔧 Puncture Shops", "Puncture Shop", 10),
        ("🚘 Showrooms / Service", "Showroom", 10),
    ]
    lines = [
        f"📞 **Emergency Contacts — {display_country} / IIT Madras Area**",
        "",
        f"National hotlines: {hotline_text}",
        "",
    ]
    for title, service_type, limit in groups:
        rows = fetch_services(service_type, user_lat, user_lon, "All", limit=limit)
        lines.append(f"**{title}**")
        if not rows:
            lines.append("No local records found for this category.")
            lines.append("")
            continue
        for i, (name, phone, landmark, dist, city, capability) in enumerate(rows[:10], 1):
            lines.append(f"**{i}. {name}**")
            lines.append(f"📞 `{phone}`")
            lines.append(f"📍 {landmark} · **{dist:.2f} km away**")
            if capability:
                lines.append(f"⚕️ {capability}")
            lines.append("")
    lines.extend(_haversine_footer())
    tag = _offline_tag(offline)
    if tag:
        lines.append(tag)
    return "\n".join(lines)


def _golden_hour_protocol() -> str:
    return (
        "🚨 **ROAD ACCIDENT – GOLDEN HOUR PROTOCOL**\n\n"
        "1. Ensure your own safety before approaching the accident.\n"
        "2. Call emergency services immediately (112 / 108).\n"
        "3. Share your GPS location accurately.\n"
        "4. Check if the victim is conscious and breathing.\n"
        "5. Control severe bleeding using firm direct pressure.\n"
        "6. Do NOT move the victim unless there is immediate danger (fire, explosion, etc.).\n"
        "7. Keep the victim calm and warm while waiting for help.\n"
        "8. If unconscious but breathing, place the victim in the recovery position.\n"
        "9. If not breathing, begin CPR if trained.\n"
        "10. Wait for emergency responders and provide all relevant information."
    )


def _accident_emergency_numbers_block() -> str:
    return (
        "📞 **Emergency Numbers**\n\n"
        "112 – National Emergency\n"
        "108 – Ambulance\n"
        "100 – Police\n"
        "101 – Fire"
    )


def accident_response(user_lat: float, user_lon: float,
                      country: str, is_online: bool) -> str:
    """Full golden-hour accident response with nearest critical services."""
    service_country = "All"
    trauma  = fetch_services("Trauma Centre", user_lat, user_lon, service_country, limit=10)
    amb     = fetch_services("Ambulance",     user_lat, user_lon, service_country, limit=10)
    police  = fetch_services("Police",        user_lat, user_lon, service_country, limit=10)
    tag     = _offline_tag(not is_online)
    sections = [
        _golden_hour_protocol(),
        format_service_rows(
            "Ambulance",
            amb,
            False,
            header_override="🚑 **Nearby Ambulance Services**",
        ),
        format_service_rows("Trauma Centre", trauma, False),
        format_service_rows(
            "Police",
            police,
            False,
            header_override="🚔 **Nearby Police Stations**",
        ),
        _accident_emergency_numbers_block(),
    ]
    if tag:
        sections.append(tag)
    return "\n\n---\n\n".join(sections)


def unconscious_response() -> str:
    return (
        "🆘 **Unconscious Victim Protocol**\n\n"
        "1. **Check responsiveness** — tap shoulders firmly, shout their name.\n"
        "2. **Call emergency services immediately** — do not delay.\n"
        "3. **Airway** — tilt head back, lift chin (only if no spinal injury suspected).\n"
        "4. **Breathing check** — look, listen, feel for 10 seconds.\n"
        "5. **If not breathing** — begin CPR: 30 chest compressions, 2 rescue breaths.\n"
        "6. **Continue CPR** until ambulance arrives or victim regains consciousness.\n"
        "7. **Recovery position** — if breathing, roll onto side to prevent choking.\n\n"
        "_Do not give food or water. Keep warm. Do not leave them alone._"
    )


def bleeding_response() -> str:
    return (
        "🩸 **Bleeding Control Protocol**\n\n"
        "1. **Apply direct pressure** — use a clean cloth, shirt, or bandage.\n"
        "2. **Press firmly** — do not remove the cloth even if it soaks through. Add more on top.\n"
        "3. **Elevate the limb** — raise injured arm/leg above heart level if possible.\n"
        "4. **Tourniquet** (severe limb bleeding only) — tie 5 cm above wound, note the time.\n"
        "5. **Do not remove embedded objects** — stabilise in place.\n"
        "6. **Shock prevention** — lay the victim flat, elevate legs slightly, keep warm.\n"
        "7. **Call ambulance** — heavy bleeding is life-threatening within minutes.\n\n"
        "_Inform paramedics of estimated blood loss and tourniquet application time._"
    )


# -----------------------------------------------------------------------------
DEMO_FOOTER = "*Distances are Haversine-sorted from the active coordinates. Call emergency services for life-threatening situations.*"


def _normalise_demo_name(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()


def _extend_demo_rows(rows: list, service_type: str, minimum: int = 10) -> list:
    combined = list(rows)
    seen = {_normalise_demo_name(row[0]) for row in combined}
    if service_type and len(combined) < minimum:
        for name, phone, landmark, dist, city, capability in fetch_services(
            service_type, DEMO_LAT, DEMO_LON, "All", limit=25
        ):
            key = _normalise_demo_name(name)
            if key in seen:
                continue
            location = f"{landmark}, {city}" if city and city not in landmark else landmark
            combined.append((name, phone, location, dist, capability))
            seen.add(key)
            if len(combined) >= minimum:
                break
    return combined


def _demo_service_response(title: str, rows: list, service_type: str = "") -> str:
    rows = _extend_demo_rows(rows, service_type)
    lines = [title, ""]
    for i, (name, phone, location, distance, capability) in enumerate(rows[:10], 1):
        lines.append(f"**{i}. {name}**")
        lines.append(f"📞 `{phone}`")
        lines.append(f"📍 {location} · **{distance:.2f} km away**")
        lines.append(f"⚕️ {capability}")
        lines.append("")
    if len(rows) < 10:
        lines.append(f"*Only {len(rows)} valid records are available for this category.*")
        lines.append("")
    lines.extend(["---", DEMO_FOOTER])
    return "\n".join(lines)


def demo_trauma_response() -> str:
    return _demo_service_response("🚨 **Nearest Trauma Centres — Haversine sorted**", [
        ("IITM Institute Hospital", "044-22578333", "Campus Road, IIT Madras, Chennai", 0.65, "First-aid, primary triage, emergency stabilization"),
        ("VHS Emergency Trauma Care", "044-22541972", "Taramani, adjacent to IIT Madras, Chennai", 1.42, "Emergency, trauma stabilisation, ICU"),
        ("MGM Malar Emergency Unit", "044-4200-4200", "Gandhi Nagar, Adyar, Chennai", 2.95, "Level-1 trauma support, emergency physicians"),
        ("Kauvery Hospital Alwarpet Emergency", "044-40006000", "Alwarpet, Chennai", 4.88, "Emergency, ICU, trauma support"),
        ("Apollo Speciality ER (OMR)", "044-24487777", "Perungudi, OMR, Chennai", 5.23, "Critical care, neuro-trauma, orthopedic emergency"),
        ("Government Royapettah Hospital", "044-28193000", "Royapettah, Chennai", 7.15, "Trauma, Burns, Poly-trauma"),
        ("Apollo Hospital Emergency", "044-28290200", "Greams Lane, Thousand Lights, Chennai", 8.05, "Advanced tertiary trauma, emergency surgery"),
        ("MIOT Trauma and Orthopaedics Emergency", "044-42002288", "Manapakkam, Chennai", 9.62, "Trauma, orthopaedics, emergency surgery"),
        ("Rajiv Gandhi Govt General Hospital", "044-25305000", "Park Town, Chennai", 10.24, "Level-1 Trauma, Neurosurgery, Burns"),
        ("Rela Hospital Emergency", "044-66667777", "Chromepet, Chennai", 12.80, "Multi-system trauma, intensive life support"),
    ], "Trauma Centre")


def demo_accident_response() -> str:
    return "\n\n---\n\n".join([
        _golden_hour_protocol(),
        demo_ambulance_response(),
        demo_trauma_response(),
        demo_police_response(),
        _accident_emergency_numbers_block(),
    ])


def demo_ambulance_response() -> str:
    return _demo_service_response("🚑 **Nearest Ambulance Services — Haversine sorted**", [
        ("IITM Institute Hospital Ambulance", "044-22578888", "Campus Internal Dispatch, IIT Madras", 0.35, "24/7 Internal emergency response & rapid campus transit"),
        ("IITM Campus Security Dispatch", "044-22579999", "Main/Taramani Gate Security Controls", 0.60, "Immediate first responder routing & emergency gate clearing"),
        ("VHS Hospital Ambulance Desk", "044-22541972", "Taramani Gate Periphery, Chennai", 1.25, "Basic/Advanced cardiac life support & swift trauma transfer"),
        ("Tamil Nadu 108 Emergency Service", "108", "Centralized Public Dispatch, Chennai Zone", 2.50, "Free government emergency trauma response network"),
        ("MGM Malar Ambulance Desk", "044-4200-4200", "Adyar Dispatch Hub, Chennai", 2.90, "ALS Ambulance, critical care transport & emergency transfer"),
        ("Apollo Emergency Network", "1066", "Perungudi OMR Dispatch, Chennai", 5.10, "24/7 Advanced life support, trauma stabilization on board"),
        ("Kauvery Hospital Ambulance Line", "044-40006000", "Alwarpet Dispatch Center, Chennai", 5.15, "ALS & mobile ICU transport with dedicated paramedic crews"),
        ("MIOT Emergency Ambulance", "044-42002288", "Manapakkam Dispatch Unit, Chennai", 9.55, "Advanced trauma and specialized orthopedic transit vehicles"),
    ], "Ambulance")


def demo_towing_response() -> str:
    return _demo_service_response("🚛 **Nearest Towing Services — Haversine sorted**", [
        ("Taramani Local Breakdown Assist", "97909-22445", "Taramani Link Road Axis, Chennai", 1.10, "Local flatbed, mechanical breakdown pull, spot recovery"),
        ("Velachery 24x7 Towing Network", "99400-55667", "Vijayanagar Bypass Hub, Velachery", 2.15, "Two-wheeler recovery beds, multi-car flatbeds"),
        ("MyTVS Emergency Roadside Desk", "1800-420-1212", "Guindy Industrial Estate, Chennai", 2.40, "Standardized corporate flatbed routing, mechanical support"),
        ("Adyar Vehicle Recovery & Cranes", "98401-12233", "Sardar Patel Road Periphery, Adyar", 2.55, "Heavy hydraulic crane lifts, flatbed accident towing"),
        ("Chennai Highway & City Rescue", "98410-11223", "Rajiv Gandhi Salai (OMR), Chennai", 3.10, "Flatbed transit, flat-tire winch assistance"),
        ("SRM Crane & Heavy Recovery", "95006-67711", "GST Road Junction, Tambaram", 14.10, "Heavy commercial vehicle extraction, long-distance towing"),
    ], "Towing")


def demo_puncture_response() -> str:
    return _demo_service_response("🔧 **Nearest Puncture Shops — Haversine sorted**", [
        ("Om Namachivaya Puncture Works", "98402-18251", "CSIR Road, Near Ascendas (Right outside Taramani Gate)", 0.95, "Two-wheeler & car puncture, tubeless repair, spot air filling"),
        ("Taramani Local Tyre Clinic", "98843-22110", "Taramani Link Road Corridor, Chennai", 1.10, "Tubeless tyre plug repairs, tube replacements, patch vulcanizing"),
        ("Rekha Tyres & Vulcanizing Shop", "99406-33441", "Indira Nagar Outer Axis, Adyar", 1.20, "Bike and car wheel repair, heavy tube vulcanizing, air checks"),
        ("KGN Tyre Workshop & Mobile Pull", "97908-44112", "Earikkarai Street, Taramani Hub", 1.70, "On-call mobile puncture assistance, commercial vehicle patching"),
        ("MRF Tyredrome Service Hub", "044-24416060", "1st Main Road, Gandhi Nagar, Adyar", 1.85, "Premium tubeless tire patching, laser alignment, digital balancing"),
        ("Velachery Express Tyre Works", "98412-23344", "Velachery Main Road Junction, Chennai", 2.10, "24/7 emergency roadside patch kits, rim straightening, air refill"),
        ("Ride N Repair Doorstep Dispatch", "0120-3615050", "Guindy Industrial Estate Base (Servicing Campus Borders)", 2.40, "On-demand mobile mechanic routing, battery jumps, doorstep puncture fix"),
        ("Kotturpuram Wheel & Alignment Wks", "99523-34455", "West Canal Bank Road, Kotturpuram", 2.80, "Two-wheeler tube replacement, quick-plug tubeless tire care"),
    ], "Puncture Shop")


def demo_police_response() -> str:
    return _demo_service_response("🚔 **Nearest Police Stations — Haversine sorted**", [
        ("J13 Taramani Police Station", "94981-00168", "Near Kanagam, Taramani (Right outside Taramani Gate)", 1.10, "Accident FIR, patrol, campus approach roads"),
        ("J4 Kotturpuram Police Station", "044-23452595", "Gandhi Nagar / Anna Centenary Library Axis, Chennai", 2.20, "Primary campus jurisdiction, incident logging, traffic response"),
        ("E4 Abiramapuram Police Station (Traffic)", "044-23452571", "Pasumpon Muthuramalinga Thevar Road, Chennai", 2.50, "Traffic investigation, accident case management, Adyar-border sector"),
        ("J1 Saidapet Police Station", "044-23452578", "Anna Salai Near Metro, Saidapet", 2.65, "Accident FIR, Guindy-border highway patrol"),
        ("D4 Guindy Police Station", "044-23452590", "Mount-Poonamallee Road, Guindy", 2.70, "Accident FIR, major arterial road traffic monitoring"),
        ("J6 Thiruvanmiyur Police Station", "044-23452588", "ECR Junction, Thiruvanmiyur", 2.90, "Accident FIR, OMR/ECR entry point traffic response"),
    ], "Police")


def demo_showroom_response() -> str:
    return _demo_service_response("🚘 **Nearest Showrooms & Service Centres — Haversine sorted**", [
        ("TVS Authorised Service (Suryanarayana TVS)", "044-22439090", "Velachery Main Road, Chennai", 2.05, "Two-wheeler service, repair, genuine spare parts"),
        ("Khivraj Maruti Suzuki Service Hub", "044-6383892109", "SIDCO Industrial Estate, Guindy", 2.40, "Authorized Maruti car servicing, minor accident care, body shop"),
        ("Royal Enfield Service Adyar (Suryabala)", "044-24468181", "LB Road, Adyar, Chennai", 2.75, "Motorcycle authorised service, technical diagnostics, breakdown support"),
        ("Khivraj Motors Maruti Suzuki Arena", "044-24420000", "Lattice Bridge (LB) Road, Adyar", 2.80, "Authorized showroom, insurance updates, fleet diagnostics"),
        ("Honda BigWing Adyar Service", "044-42112200", "Gandhi Nagar, Adyar, Chennai", 2.90, "Premium two-wheeler sales and specialized mechanical service"),
        ("Hyundai Motor Plaza Showroom & Service", "+91-7971266246", "Thiru-vi-ka Industrial Estate, Guindy", 3.10, "Direct company-owned flagship workshop, body shop, complex repairs"),
        ("Lanson Toyota Service Point", "044-40008000", "Koyambedu / Guindy Axis Coverage", 3.50, "Comprehensive car care, regular checkups, breakdown coordination"),
        ("Mahindra First Choice Multi-brand Workshop", "044-24358181", "Anna Salai Corridor, Saidapet", 3.55, "Multi-brand vehicle diagnosis, structural repair, periodic service"),
    ], "Showroom")


def _demo_contact_section(title: str, rows: list, service_type: str) -> list:
    combined = _extend_demo_rows(rows, service_type)
    lines = [f"**{title}**"]
    for i, (name, phone, location, distance, capability) in enumerate(combined[:10], 1):
        lines.append(f"**{i}. {name}**")
        lines.append(f"📞 `{phone}`")
        lines.append(f"📍 {location} · **{distance:.2f} km away**")
        if capability:
            lines.append(f"⚕️ {capability}")
        lines.append("")
    if len(combined) < 10:
        lines.append(f"*Only {len(combined)} valid records are available for this category.*")
        lines.append("")
    return lines


def demo_contacts_response() -> str:
    sections = [
        ("🚑 Ambulance", [
            ("IITM Institute Hospital Emergency", "044-22578888", "Campus Internal Dispatch", 0.35, ""),
            ("IITM Campus Security Control", "044-22579999", "Main/Taramani Gate Controls", 0.60, ""),
            ("VHS Hospital Ambulance Desk", "044-22541972", "Taramani Gate Periphery", 1.25, ""),
            ("Tamil Nadu 108 Emergency Service", "108", "Centralized Public Dispatch", 2.50, ""),
            ("MGM Malar Ambulance Desk", "044-4200-4200", "Adyar Dispatch Hub", 2.90, ""),
        ], "Ambulance"),
        ("🏥 Trauma Centres", [
            ("IITM Institute Hospital", "044-22578333", "Campus Road, IIT Madras", 0.65, ""),
            ("VHS Emergency Trauma Care", "044-22541972", "Taramani, adjacent to IIT Madras", 1.42, ""),
            ("MGM Malar Emergency Unit", "044-4200-4200", "Gandhi Nagar, Adyar", 2.95, ""),
            ("Kauvery Hospital Alwarpet Emergency", "044-40006000", "Alwarpet, Chennai", 4.88, ""),
            ("Government Royapettah Hospital", "044-28193000", "Royapettah, Chennai", 7.15, ""),
            ("Apollo Hospital Emergency", "044-28290200", "Greams Lane, Thousand Lights, Chennai", 8.05, ""),
            ("MIOT Trauma and Orthopaedics Emergency", "044-42002288", "Manapakkam, Chennai", 9.62, ""),
            ("Rajiv Gandhi Govt General Hospital", "044-25305000", "Park Town, Chennai", 10.24, ""),
            ("Rela Hospital Emergency", "044-66667777", "Chromepet, Chennai", 12.80, ""),
            ("Apollo First Med Emergency", "044-28211111", "Poonamallee High Road, Chennai", 9.18, ""),
        ], "Trauma Centre"),
        ("🚔 Police", [
            ("J13 Taramani Police Station", "94981-00168", "Near Kanagam, Taramani (Right outside Taramani Gate)", 1.10, ""),
            ("J4 Kotturpuram Police Station", "044-23452595", "Primary Campus Jurisdiction", 2.20, ""),
            ("E4 Abiramapuram Police Station (Traffic)", "044-23452571", "Traffic Investigation Sector", 2.50, ""),
            ("J1 Saidapet Police Station", "044-23452578", "Anna Salai Corridor", 2.65, ""),
            ("D4 Guindy Police Station", "044-23452590", "Mount-Poonamallee Road", 2.70, ""),
        ], "Police"),
        ("🚛 Towing", [
            ("OMR Towing Service", "98418-22445", "Taramani Link Road Area", 1.15, ""),
            ("Elite Roadside Assistance", "98840-55667", "Guindy Industrial Estate Hub", 1.85, ""),
            ("MyTVS Emergency Recovery", "1800-420-1212", "Thiru Vi Ka Industrial Estate, Guindy", 2.20, ""),
            ("Adyar Vehicle Recovery & Cranes", "98401-12233", "Sardar Patel Road, Adyar", 2.50, ""),
            ("Thiruvanmiyur Quick Tow", "99620-77880", "East Coast Road Junction", 2.85, ""),
        ], "Towing"),
        ("🔧 Puncture Shops", [
            ("Om Namachivaya Puncture Works", "98402-18251", "CSIR Road, Near Ascendas (Right outside Taramani Gate)", 0.95, ""),
            ("Taramani Local Tyre Clinic", "98843-22110", "Taramani Link Road Corridor", 1.10, ""),
            ("Rekha Tyres & Vulcanizing Shop", "99406-33441", "Indira Nagar Outer Axis, Adyar", 1.20, ""),
            ("KGN Tyre Workshop & Mobile Pull", "97908-44112", "Earikkarai Street, Taramani Hub", 1.70, ""),
            ("MRF Tyredrome Service Hub", "044-24416060", "1st Main Road, Gandhi Nagar, Adyar", 1.85, ""),
        ], "Puncture Shop"),
        ("🚘 Showrooms / Service", [
            ("TVS Authorised Service (Suryanarayana TVS)", "044-22439090", "Velachery Main Road", 2.05, ""),
            ("Khivraj Maruti Suzuki Service Hub", "044-6383892109", "SIDCO Industrial Estate, Guindy", 2.40, ""),
            ("Royal Enfield Service Adyar (Suryabala)", "044-24468181", "LB Road, Adyar", 2.75, ""),
            ("Khivraj Motors Maruti Suzuki Arena", "044-24420000", "Lattice Bridge (LB) Road, Adyar", 2.80, ""),
            ("Honda BigWing Adyar Service", "044-42112200", "Gandhi Nagar, Adyar", 2.90, ""),
        ], "Showroom"),
    ]
    lines = [
        "📞 **Emergency Contacts — India / IIT Madras Area**",
        "National hotlines: General `112` · Ambulance `108` · Police `100` · Fire `101`",
        "",
    ]
    for title, rows, service_type in sections:
        lines.extend(_demo_contact_section(title, rows, service_type))
    lines.extend(["---", DEMO_FOOTER])
    return "\n".join(lines)


# INTENT ROUTER
# -----------------------------------------------------------------------------
INTENT_PATTERNS = {
    "unconscious": (
        "unconscious", "unresponsive", "not breathing", "cpr", "no pulse",
        "fainted", "collapsed", "passed out", "not responding",
        "person unconscious", "victim unconscious",
    ),
    "bleeding": (
        "bleed", "bleeding", "blood", "wound", "deep cut", "first aid",
        "injury", "injured", "hemorrhage", "haemorrhage", "bandage",
        "tourniquet", "blood loss",
    ),
    "accident": (
        "accident", "crash", "collision", "hit", "road accident",
        "car accident", "bike accident", "vehicle collision", "pile up",
        "rollover", "rammed", "rear ended", "hit and run", "skid crash",
    ),
    "ambulance": (
        "ambulance", "paramedic", "ems", "emergency medical", "life support",
        "108", "medical emergency", "send ambulance", "need ambulance",
    ),
    "trauma": (
        "trauma", "trauma centre", "trauma center", "major trauma",
        "level 1", "level one", "trauma hospital", "emergency trauma",
    ),
    "hospital": (
        "hospital", "doctor", "clinic", "medical centre", "medical center",
        "nearest hospital", "er", "emergency room", "casualty", "ward",
        "icu", "urgent care",
    ),
    "puncture": (
        "puncture", "flat tyre", "flat tire", "tyre shop", "tire shop",
        "burst tyre", "burst tire", "tyre repair", "tire repair", "tube repair",
        "wheel puncture", "no air", "air leak",
    ),
    "towing": (
        "tow", "towing", "breakdown", "broke down", "break down",
        "vehicle stuck", "car stuck", "stranded", "recovery", "winch",
        "flatbed", "crane truck", "roadside assist", "roadside assistance",
        "vehicle breakdown", "engine stopped", "battery dead",
    ),
    "showroom": (
        "showroom", "service centre", "service center", "spare parts",
        "car service", "mechanic", "workshop", "authorized service",
        "authorised service", "vehicle service", "repair centre", "repair center",
    ),
    "police": (
        "police", "cop", "station", "fir", "complaint", "law",
        "traffic police", "patrol", "officer", "accident report", "hit run report",
    ),
    "numbers": (
        "emergency number", "emergency numbers", "helpline", "contact number",
        "emergency contact", "emergency call", "what number", "which number",
        "dial", "call who", "call what", "911", "999", "112", "000", "995", "998",
    ),
}


def _normalise_text(text: str) -> str:
    text = text.lower().replace("tyre", "tire").replace("centre", "center")
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _close_match(token: str, phrase: str) -> bool:
    if len(token) < 4 or len(phrase) < 4:
        return False
    return SequenceMatcher(None, token, phrase).ratio() >= 0.82


def _intent_score(text: str, phrases: tuple) -> int:
    normal = _normalise_text(text)
    compact = normal.replace(" ", "")
    tokens = normal.split()
    score = 0
    for phrase in phrases:
        p = _normalise_text(phrase)
        pc = p.replace(" ", "")
        if not p:
            continue
        if p in normal or pc in compact:
            score += 4 if " " in p else 3
            continue
        parts = p.split()
        if len(parts) == 1 and any(_close_match(tok, parts[0]) for tok in tokens):
            score += 2
        elif len(parts) > 1:
            matched = sum(
                1 for part in parts
                if part in tokens or any(_close_match(tok, part) for tok in tokens)
            )
            if matched == len(parts):
                score += 2
    return score


def detect_intent(text: str) -> str:
    scores = {intent: _intent_score(text, phrases) for intent, phrases in INTENT_PATTERNS.items()}
    if not scores or max(scores.values()) <= 0:
        return "help"
    priority = [
        "unconscious", "bleeding", "accident", "ambulance", "trauma",
        "hospital", "police", "towing", "puncture", "showroom", "numbers",
    ]
    return max(priority, key=lambda item: (scores.get(item, 0), -priority.index(item)))


def _set_intent_debug(intent: str, mode: str) -> None:
    try:
        st.session_state["last_detected_intent"] = intent
        st.session_state["last_detection_mode"] = mode
    except Exception:
        pass


def _set_ai_diagnostics(**updates) -> None:
    try:
        current = st.session_state.get("ai_intent_diagnostics", {})
        current.update(updates)
        st.session_state["ai_intent_diagnostics"] = current
    except Exception:
        pass


def detect_intent_ai(text: str) -> str | None:
    if st.session_state.get("is_online") is False:
        _set_ai_diagnostics(
            api_key_present="Not checked",
            request_attempted="No",
            http_status="N/A",
            ai_output="",
            final_validated_intent="",
            failure_reason="Offline mode",
            exception_type="",
            exception_message="",
            exception_stage="Skipped before request",
            gemini_model=GEMINI_MODEL,
            request_url="",
            response_preview="",
            normalized_intent_text="",
            candidate_count="0",
            finish_reason_exists="No",
            json_response_preview="",
        )
        return None
    try:
        api_key = st.secrets.get("GEMINI_API_KEY", "")
    except Exception as exc:
        api_key = ""
        _set_ai_diagnostics(
            api_key_present="No",
            request_attempted="No",
            http_status="N/A",
            ai_output="",
            final_validated_intent="",
            failure_reason="Could not read Streamlit secrets",
            exception_type=type(exc).__name__,
            exception_message=str(exc),
            exception_stage="Before HTTP response",
            gemini_model=GEMINI_MODEL,
            request_url="",
            response_preview="",
            normalized_intent_text="",
            candidate_count="0",
            finish_reason_exists="No",
            json_response_preview="",
        )
        return None
    _set_ai_diagnostics(
        api_key_present="Yes" if api_key else "No",
        request_attempted="No",
        http_status="N/A",
        ai_output="",
        final_validated_intent="",
        failure_reason="",
        exception_type="",
        exception_message="",
        exception_stage="",
        gemini_model=GEMINI_MODEL,
        request_url="",
        response_preview="",
        normalized_intent_text="",
        candidate_count="0",
        finish_reason_exists="No",
        json_response_preview="",
    )
    if not api_key:
        _set_ai_diagnostics(failure_reason="Missing GEMINI_API_KEY")
        return None

    prompt = (
        "Classify this RoadSoS user message into exactly one intent label.\n"
        "Allowed labels: accident, ambulance, trauma, hospital, police, towing, "
        "puncture, showroom, numbers, bleeding, unconscious, help.\n"
        "Return exactly one label and nothing else.\n"
        "Do not generate facility names, phone numbers, coordinates, distances, "
        "medical instructions, emergency-service data, or explanations.\n\n"
        f"User message: {text}"
    )
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"{GEMINI_MODEL}:generateContent"
    )
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0,
            "maxOutputTokens": 8,
        },
    }
    response = None
    try:
        _set_ai_diagnostics(
            request_attempted="Yes",
            gemini_model=GEMINI_MODEL,
            request_url=url,
            exception_stage="Before HTTP response",
        )
        response = requests.post(
            url,
            params={"key": api_key},
            json=payload,
            timeout=12,
        )
        _set_ai_diagnostics(
            http_status=str(response.status_code),
            exception_stage="After HTTP response",
        )
        if response.status_code != 200:
            _set_ai_diagnostics(
                failure_reason="HTTP failure",
                response_preview=response.text[:500],
            )
            return None
        try:
            data = response.json()
        except Exception as exc:
            _set_ai_diagnostics(
                failure_reason="JSON parsing failed",
                exception_type=type(exc).__name__,
                exception_message=str(exc),
                exception_stage="After HTTP response",
                response_preview=response.text[:500],
                json_response_preview=response.text[:500],
            )
            return None
        json_preview = json.dumps(data, ensure_ascii=False)[:500]
        candidates = data.get("candidates") or []
        candidate_count = len(candidates) if isinstance(candidates, list) else 0
        _set_ai_diagnostics(
            candidate_count=str(candidate_count),
            json_response_preview=json_preview,
        )
        if not candidates:
            _set_ai_diagnostics(failure_reason="No candidates in Gemini response")
            return None
        candidate = candidates[0] or {}
        _set_ai_diagnostics(
            finish_reason_exists="Yes" if "finishReason" in candidate else "No"
        )
        content = candidate.get("content") or {}
        parts = content.get("parts") or []
        if not parts or not isinstance(parts[0], dict) or not parts[0].get("text"):
            _set_ai_diagnostics(failure_reason="No text part in Gemini response")
            return None
        raw_text = parts[0]["text"]
        normalized_text = raw_text.strip().lower()
        normalized_text = re.sub(r"^```(?:\w+)?", "", normalized_text).strip()
        normalized_text = re.sub(r"```$", "", normalized_text).strip()
        normalized_text = normalized_text.replace("```", "").replace("`", "").strip()
        normalized_text = re.sub(
            r"^(intent|label|classification)\s*:\s*",
            "",
            normalized_text,
        ).strip()
        lines = [line.strip() for line in normalized_text.splitlines() if line.strip()]
        normalized_text = lines[0] if lines else ""
        normalized_text = re.sub(r"[.!,;:]+$", "", normalized_text).strip()
        _set_ai_diagnostics(
            ai_output=raw_text,
            normalized_intent_text=normalized_text,
        )
        if normalized_text in ALLOWED_INTENTS:
            _set_ai_diagnostics(
                final_validated_intent=normalized_text,
                failure_reason="",
                exception_stage="No exception",
            )
            return normalized_text
    except Exception as exc:
        diagnostics = {
            "failure_reason": "Exception, timeout, or invalid JSON",
            "exception_type": type(exc).__name__,
            "exception_message": str(exc),
            "exception_stage": "After HTTP response" if response is not None else "Before HTTP response",
        }
        if response is not None:
            diagnostics["http_status"] = str(response.status_code)
            diagnostics["response_preview"] = response.text[:500]
            diagnostics["json_response_preview"] = response.text[:500]
        _set_ai_diagnostics(**diagnostics)
        return None
    _set_ai_diagnostics(failure_reason="Invalid AI output")
    return None


def detect_intent_hybrid(text: str) -> str:
    ai_intent = detect_intent_ai(text)
    if ai_intent in ALLOWED_INTENTS:
        _set_intent_debug(ai_intent, "Gemini AI")
        return ai_intent
    fallback_intent = detect_intent(text)
    _set_intent_debug(fallback_intent, "Rule-based fallback")
    return fallback_intent


def query_emergency_db(
    text: str,
    is_online: bool,
    user_lat: float,
    user_lon: float,
    country: str,
    demo_mode: bool = False,
) -> str:
    intent = detect_intent_hybrid(text)

    if intent == "unconscious":
        return unconscious_response()

    if intent == "bleeding":
        return bleeding_response()

    accident_request = _normalise_text(text)
    if (
        "golden hour" in accident_request
        or "road accident" in accident_request
        or "crash" in accident_request
    ):
        if demo_mode:
            return demo_accident_response()
        return accident_response(user_lat, user_lon, country, is_online)

    if demo_mode:
        if intent == "accident":
            return demo_accident_response()
        if intent in ("trauma", "hospital"):
            return demo_trauma_response()
        if intent == "ambulance":
            return demo_ambulance_response()
        if intent == "towing":
            return demo_towing_response()
        if intent == "puncture":
            return demo_puncture_response()
        if intent == "police":
            return demo_police_response()
        if intent == "showroom":
            return demo_showroom_response()
        if intent == "numbers":
            return demo_contacts_response()

    if intent == "accident":
        return accident_response(user_lat, user_lon, country, is_online)

    if intent == "ambulance":
        rows = fetch_services("Ambulance", user_lat, user_lon, "All")
        return format_service_rows("Ambulance", rows, not is_online)

    if intent == "trauma":
        rows = fetch_services("Trauma Centre", user_lat, user_lon, "All")
        return format_service_rows("Trauma Centre", rows, not is_online)

    if intent == "hospital":

        live_attempted = False
        if is_online:
            live_attempted = True
            try:
                live_rows = fetch_live_hospitals(user_lat, user_lon)
            except Exception:
                live_rows = []
            if live_rows:
                lines = ["🏥 **Nearest Hospitals — Haversine sorted**", ""]
                for i, hospital in enumerate(live_rows[:10], 1):
                    lines.append(f"**{i}. {hospital['name']}**")
                    lines.append("📞 `Not listed`")
                    lines.append(
                        f"📍 {hospital['lat']:.4f}, {hospital['lon']:.4f} "
                        f"· **{hospital['distance_km']:.2f} km away**"
                    )
                    lines.append("⚕️ Hospital / clinic")
                    lines.append("")
                lines.extend(_haversine_footer())
                return "\n".join(lines)

        rows = fetch_multi(["Hospital", "Trauma Centre"], user_lat, user_lon, "All")
        nearest_distance = rows[0][3] if rows else None
        if rows and nearest_distance <= 50:
            return format_multi_rows(
                rows,
                "\U0001f3e5 **Nearest Hospitals & Trauma Centres \u2014 Haversine sorted**",
                not is_online,
            )

        if live_attempted:
            return (
                "🏥 **Live hospital search is temporarily unavailable.**\n\n"
                "I could not get nearby hospital results right now, "
                "and the offline SQLite hospital directory does not have a reasonably nearby match "
                "for your current GPS location.\n\n"
                "Please call local emergency services immediately or search maps/emergency services near you."
            )

        return format_multi_rows(
            [],
            "\U0001f3e5 **Nearest Hospitals & Trauma Centres \u2014 Haversine sorted**",
            not is_online,
        )

    if intent == "puncture":
        rows = fetch_services("Puncture Shop", user_lat, user_lon, "All")
        return format_service_rows("Puncture Shop", rows, not is_online)

    if intent == "towing":
        rows = fetch_services("Towing", user_lat, user_lon, "All")
        return format_service_rows("Towing", rows, not is_online)

    if intent == "showroom":
        rows = fetch_services("Showroom", user_lat, user_lon, "All")
        return format_service_rows("Showroom", rows, not is_online)

    if intent == "police":
        rows = fetch_services("Police", user_lat, user_lon, "All")
        return format_service_rows("Police", rows, not is_online)

    if intent == "numbers":
        return emergency_contacts_response(country, user_lat, user_lon, not is_online)

    tag = _offline_tag(not is_online)
    return (
        "I'm RoadSoS - your emergency road assistant. I can help you with:\n\n"
        "- \U0001f6a8 **Accident response** - golden-hour guidance & nearest trauma care\n"
        "- \U0001f3e5 **Hospitals & Trauma Centres** - sorted by Haversine distance\n"
        "- \U0001f691 **Ambulance services** - nearest dispatch\n"
        "- \U0001f694 **Police stations** - nearest FIR & patrol\n"
        "- \U0001f69b **Towing & vehicle recovery** - 24x7 roadside assist\n"
        "- \U0001f527 **Puncture shops** - tyre repair & replacement\n"
        "- \U0001f698 **Showrooms & service centres** - authorised repair\n"
        "- \U0001f4de **Emergency numbers** - country-specific hotlines\n"
        "- \U0001fa78 **First aid guidance** - bleeding, CPR, unconscious victim\n\n"
        "Just describe your situation and I'll take it from there." + tag
    )


# BOOTSTRAP
# -----------------------------------------------------------------------------
db_status = init_db()

# -----------------------------------------------------------------------------
# SESSION STATE
# -----------------------------------------------------------------------------
if "messages" not in st.session_state:
    st.session_state.messages = [
        {
            "role": "assistant",
            "content": (
                "🚨 **RoadSoS is active.** I can help you find nearby emergency and "
                "roadside services, including hospitals, ambulances, police, towing, "
                "puncture repair and service centres. How can I help?"
            ),
        }
    ]

if "pending_query" not in st.session_state:
    st.session_state.pending_query = None
if "last_detected_intent" not in st.session_state:
    st.session_state.last_detected_intent = ""
if "last_detection_mode" not in st.session_state:
    st.session_state.last_detection_mode = ""
if "ai_intent_diagnostics" not in st.session_state:
    st.session_state.ai_intent_diagnostics = {}


# -----------------------------------------------------------------------------
# SIDEBAR
# -----------------------------------------------------------------------------
with st.sidebar:
    st.markdown("### \U0001f6a6 RoadSoS")
    st.markdown(
        "<p style='font-size:0.82rem;color:#6B7A90;margin-top:-8px;line-height:1.45;'>"
        "Crash help, trauma care and roadside rescue near you.</p>",
        unsafe_allow_html=True,
    )
    demo_mode = DEMO_MODE_DEFAULT
    st.markdown("<hr>", unsafe_allow_html=True)

    def _queue(msg: str) -> None:
        st.session_state.messages.append({"role": "user", "content": msg})
        st.session_state.pending_query = msg

    # Emergency-first quick actions stay visible without scrolling.
    st.markdown("<p class='sidebar-section-label'>Emergency Quick Actions</p>",
                unsafe_allow_html=True)
    if st.button("\U0001f198 Accident / Crash", use_container_width=True):
        _queue("I need to report a road accident. Show golden hour steps and nearest trauma centre, ambulance and police.")
        st.rerun()

    col1, col2 = st.columns(2)
    with col1:
        if st.button("\U0001f691 Ambulance", use_container_width=True):
            _queue("I need an ambulance immediately.")
            st.rerun()
        if st.button("\U0001f3e5 Trauma Centre", use_container_width=True):
            _queue("Find the nearest trauma centre to me.")
            st.rerun()
        if st.button("\U0001f694 Police", use_container_width=True):
            _queue("Find the nearest police station.")
            st.rerun()
        if st.button("\U0001f4de Contacts", use_container_width=True):
            _queue("Show emergency contact numbers.")
            st.rerun()
    with col2:
        if st.button("\U0001f69b Towing", use_container_width=True):
            _queue("My vehicle broke down. I need towing.")
            st.rerun()
        if st.button("\U0001f527 Puncture Shop", use_container_width=True):
            _queue("I have a flat tyre. Find nearest puncture shop.")
            st.rerun()
        if st.button("\U0001f698 Showroom", use_container_width=True):
            _queue("Find nearest vehicle showroom or service centre.")
            st.rerun()
        if st.button("Clear", use_container_width=True):
            st.session_state.messages = st.session_state.messages[:1]
            st.session_state.pending_query = None
            st.rerun()

    st.markdown(
        "<div class='offline-banner' style='margin-top:10px;margin-bottom:14px;'>"
        "<b>During an accident:</b> call emergency services first, share GPS, "
        "then use RoadSoS to find nearby trauma care, ambulance, police and rescue."
        "</div>",
        unsafe_allow_html=True,
    )

    # Network mode
    st.markdown("<p class='sidebar-section-label'>Network Status</p>",
                unsafe_allow_html=True)
    detected_online = check_connectivity()
    force_offline = st.checkbox("Force offline mode", value=False)
    is_online = detected_online and not force_offline
    st.session_state["is_online"] = is_online
    st.markdown(
        f"<span class='status-pill {'status-online' if is_online else 'status-offline'}'>"
        f"{'🌐 Online' if is_online else '📵 Offline'}</span>",
        unsafe_allow_html=True,
    )


    st.markdown("<hr>", unsafe_allow_html=True)

    # Country selector
    st.markdown("<p class='sidebar-section-label'>\U0001f30d Country</p>",
                unsafe_allow_html=True)
    selected_country = st.selectbox(
        "Country",
        options=COUNTRIES,
        index=0,
        label_visibility="collapsed",
    )
    helpline_rows = emergency_helpline_rows(selected_country)
    if helpline_rows:
        primary_service, primary_number = helpline_rows[0]
        secondary_service, secondary_number = (
            helpline_rows[1] if len(helpline_rows) > 1 else helpline_rows[0]
        )
        st.markdown(
            f"<small style='color:#6B7A90;'>"
            f"{primary_service}: <b>{primary_number}</b>  |  "
            f"{secondary_service}: <b>{secondary_number}</b></small>",
            unsafe_allow_html=True,
        )

    st.markdown("<hr>", unsafe_allow_html=True)

    # Location override
    # AFTER
    # -- Location panel --------------------------------------------------------
    st.markdown(
        "<p class='sidebar-section-label'>\U0001f4cd Location</p>",
        unsafe_allow_html=True,
    )

    # Source banner — tells the user which tier is active
    browser_location = None
    try:
        browser_location = get_geolocation()
    except Exception:
        browser_location = None
    manual_coordinate_edit = bool(
        st.session_state.get("location_manual_override_requested", False)
    )
    gps_synced_this_run = False
    if (
        browser_location
        and st.session_state.get("loc_source") != "✏️ Manual Override"
        and not manual_coordinate_edit
    ):
        coords = browser_location.get("coords", {})
        if coords.get("latitude") is not None and coords.get("longitude") is not None:
            detected_lat = float(coords["latitude"])
            detected_lon = float(coords["longitude"])
            st.session_state["user_lat"] = detected_lat
            st.session_state["user_lon"] = detected_lon
            st.session_state["num_input_lat"] = detected_lat
            st.session_state["num_input_lon"] = detected_lon
            st.session_state["loc_source"] = "🛰️ Auto-detected (GPS/Browser)"
            gps_synced_this_run = True

    if demo_mode:
        manual_coordinate_edit = False
        gps_synced_this_run = True
        st.session_state["location_manual_override_requested"] = False
        st.session_state["user_lat"] = DEMO_LAT
        st.session_state["user_lon"] = DEMO_LON
        st.session_state["num_input_lat"] = DEMO_LAT
        st.session_state["num_input_lon"] = DEMO_LON
        st.session_state["loc_source"] = ""

    if st.session_state.get("loc_source"):
        st.info(st.session_state.get("loc_source", "Detecting location…"), icon=None)

    # Editable overrides — seeded from session state so the detected
    # coordinates appear as the default values on first render.
    # Writing back to session state on change keeps the pill in sync.
    user_lat = st.number_input(
        "Latitude",
        value=float(st.session_state.get("user_lat", IITM_LAT)),
        format="%.6f",
        step=0.0001,
        help="Override the auto-detected latitude (decimal degrees N).",
        key="num_input_lat",
        on_change=lambda: st.session_state.__setitem__("location_manual_override_requested", True),
    )
    user_lon = st.number_input(
        "Longitude",
        value=float(st.session_state.get("user_lon", IITM_LON)),
        format="%.6f",
        step=0.0001,
        help="Override the auto-detected longitude (decimal degrees E).",
        key="num_input_lon",
        on_change=lambda: st.session_state.__setitem__("location_manual_override_requested", True),
    )

    # Commit manual edits back to session state so downstream code always
    # reads from a single source of truth.
    if gps_synced_this_run:
        user_lat = float(st.session_state.get("user_lat", user_lat))
        user_lon = float(st.session_state.get("user_lon", user_lon))
    elif manual_coordinate_edit:
        if user_lat != st.session_state.get("user_lat"):
            st.session_state["user_lat"] = user_lat
            st.session_state["loc_source"] = "✏️ Manual Override"
        if user_lon != st.session_state.get("user_lon"):
            st.session_state["user_lon"] = user_lon
            st.session_state["loc_source"] = "✏️ Manual Override"


    st.markdown(
        f"<span class='loc-pill'>\U0001f6f0  {user_lat:.4f}&deg; N, "
        f"{user_lon:.4f}&deg; E</span>",
        unsafe_allow_html=True,
    )

    # DB Inspector
    st.markdown("<p class='sidebar-section-label'>DB Inspector</p>",
                unsafe_allow_html=True)
    view_type = st.selectbox(
        "Preview",
        ["-- select --", "National Emergency Helplines"] + list(SERVICE_ICONS.keys()),
        label_visibility="collapsed",
        key="db_inspector_select",
    )
    if view_type == "National Emergency Helplines":
        st.table([
            {"Service": service, "Number": number}
            for service, number in emergency_helpline_rows(selected_country)
        ])
        st.caption(NATIONAL_HELPLINE_NOTE)
    elif view_type != "-- select --":
        preview = fetch_services(view_type, user_lat, user_lon, "All", limit=10)
        st.caption(f"{len(preview)} nearest {view_type} record(s)")
        for p_name, p_phone, p_lm, p_dist, p_city, _ in preview:
            st.markdown(
                f"<small><b>{p_name}</b><br>{p_phone}    "
                f"{p_dist:.2f} km  ({p_city})</small>",
                unsafe_allow_html=True,
            )

    st.markdown(
        f"<p style='font-size:0.72rem;color:#9AA3B2;text-align:center;"
        f"margin-top:20px;'>RoadSoS v1.0    {db_status}</p>",
        unsafe_allow_html=True,
    )


# -------------------------
# MAIN HEADER
# -----------------------------------------------------------------------------
pill_class = "status-online"  if is_online else "status-offline"
dot_class  = "dot-online"     if is_online else "dot-offline"
pill_label = "Online"         if is_online else "Offline"

st.markdown(
    f"""<div class="sos-header">
    <span class="sos-badge">SOS</span>
    <div>
        <p class="sos-title">RoadSoS: Emergency Conversational Assistant</p>
        <p class="sos-subtitle">
            Fast access to nearby trauma care &middot; ambulance &middot; police &middot; towing &middot; puncture help
        </p>
    </div>
    <span class="status-pill {pill_class}" style="margin-left:auto;">
        <span class="dot {dot_class}"></span>{pill_label}
    </span>
</div>""",
    unsafe_allow_html=True,
)

# Network availability banner
if is_online:
    st.markdown(
        "<div class='offline-banner'>"
        "🌐  <b>Online mode:</b> live services and AI classification are available."
        "</div>",
        unsafe_allow_html=True,
    )
else:
    st.markdown(
        "<div class='offline-banner'>"
        "📵  <b>Offline mode:</b> using local emergency directory, emergency numbers and built-in guidance. "
        "Live nearby lookup requires internet."
        "</div>",
        unsafe_allow_html=True,
    )


# -----------------------------------------------------------------------------
# DISPATCH PENDING SIDEBAR QUERY
# -----------------------------------------------------------------------------
if st.session_state.pending_query:
    _q = st.session_state.pending_query
    st.session_state.pending_query = None
    _reply = query_emergency_db(_q, is_online, user_lat, user_lon, selected_country, demo_mode)
    st.session_state.messages.append({"role": "assistant", "content": _reply})


# -----------------------------------------------------------------------------
# CHAT HISTORY
# -----------------------------------------------------------------------------
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])


# -----------------------------------------------------------------------------
# CHAT INPUT
# -----------------------------------------------------------------------------
if prompt := st.chat_input(
    "Describe your emergency, breakdown, or road safety question...",
    key="chat_input",
):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    reply = query_emergency_db(prompt, is_online, user_lat, user_lon, selected_country, demo_mode)
    st.session_state.messages.append({"role": "assistant", "content": reply})
    with st.chat_message("assistant"):
        st.markdown(reply)
