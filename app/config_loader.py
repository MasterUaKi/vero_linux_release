# ==============================================================================
# File Name:   config_loader.py
# Version:     1.6.0
# Date:        2026-11-18
# Author:      Oleh Riabtsev / AI Assistant
# Description: DE: Zentraler Konfigurations-Loader für den VeRO-Integrationsdienst.
#                  Unterstützt OIDC bot_token, Sammlungs-Handles, d.3-Feld-IDs,
#                  Statuslisten und PDF-Berichtsbeschriftungen.
#              EN: Centralized configuration loader for VeRO Integration Service.
#                  Supports OIDC bot_token, collection handle mappings, d.3 field
#                  IDs, approval/rejection status lists, and PDF report labels.
# ==============================================================================

import configparser
import os
from typing import List

CONFIG_FILE_NAME = "config.cfg"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, CONFIG_FILE_NAME)

config = configparser.ConfigParser(interpolation=None)

if os.path.exists(CONFIG_PATH):
    config.read(CONFIG_PATH, encoding="utf-8")


def _get_opt(section: str, option: str, fallback: str = "") -> str:
    """DE: Liest einen Einzelwert aus config.cfg | EN: Reads a single option from config.cfg."""
    if config.has_section(section) and config.has_option(section, option):
        return config.get(section, option).strip()
    return fallback


def _get_list(section: str, option: str, fallback: str = "", lowercase: bool = False) -> List[str]:
    """DE: Liest eine kommagetrennte Liste | EN: Reads a comma-separated option list."""
    raw = _get_opt(section, option, fallback)
    if not raw:
        return []
    items = [item.strip() for item in raw.split(",") if item.strip()]
    return [item.lower() for item in items] if lowercase else items


# --- DE: DSpace-Parameter | EN: DSpace parameters ---
DSPACE_BASE_URL = _get_opt("DSPACE", "base_url", "http://vero-test.uni-vechta.de/server/api")
BOT_EMAIL = _get_opt("DSPACE", "bot_email", "")
BOT_PASSWORD = _get_opt("DSPACE", "bot_password", "")
BOT_TOKEN = _get_opt("DSPACE", "bot_token", "")
DSPACE_REQUEST_DELAY = float(_get_opt("DSPACE", "request_delay", "1.0"))

DSPACE_INTERNALID_FIELD = _get_opt("DSPACE", "internal_id_field", "oairecerif.internalid")
DSPACE_PARENT_APP_FIELDS = _get_list(
    "DSPACE",
    "parent_application_fields",
    "veroFU.application, dc.relation.project, oairecerif.fundingParent, cris.relation.project, oairecerif.funding.application",
)
DSPACE_FUNDING_DETECTION_FIELDS = _get_list(
    "DSPACE",
    "funding_detection_fields",
    "veroFU.application, oairecerif.funding.identifier",
)

DSPACE_HANDLES_FACULTY_1 = _get_list("DSPACE", "handles_faculty_1", "", lowercase=True)
DSPACE_HANDLES_FACULTY_2 = _get_list("DSPACE", "handles_faculty_2", "", lowercase=True)
DSPACE_HANDLES_FUNDING = _get_list("DSPACE", "handles_funding", "", lowercase=True)
DSPACE_HANDLES_OTHER = _get_list("DSPACE", "handles_other", "", lowercase=True)

# --- DE: d.3 DMS-Parameter | EN: d.3 DMS parameters ---
D3_URL = _get_opt("D3DMS", "url", _get_opt("D3DMS", "base_url", "https://ecm-apps-test.uni-vechta.de"))
D3_API_KEY = _get_opt("D3DMS", "api_key", "")
D3_REPO_ID = _get_opt("D3DMS", "repo_id", "")
D3_CATEGORY_AKTE = _get_opt("D3DMS", "category_akte", "ADRIT")
D3_CATEGORY_DOCUMENT = _get_opt("D3DMS", "category_document", "DDRIT")
D3_FOLDER_APPLICATION = _get_opt("D3DMS", "folder_application", "009")
D3_FOLDER_APPLICATION_NAME = _get_opt("D3DMS", "folder_application_name", "Antragsunterlagen / Meldebogen")
D3_FOLDER_FUNDING = _get_opt("D3DMS", "folder_funding", "002")
D3_FOLDER_FUNDING_NAME = _get_opt("D3DMS", "folder_funding_name", "Bewilligung, Änderung, Bescheid")
D3_DOC_TYPE_APPLICATION = _get_opt("D3DMS", "doc_type_application", "Meldebogen")
D3_DOC_TYPE_FUNDING = _get_opt("D3DMS", "doc_type_funding", "Funding")
D3_REQUEST_DELAY = float(_get_opt("D3DMS", "request_delay", "1.5"))

# --- DE: d.3 DMS Feld-IDs | EN: d.3 DMS Field IDs ---
D3_FIELD_AKTENZEICHEN = _get_opt("D3_FIELDS", "aktenzeichen", "1")
D3_FIELD_FEDERFUEHRENDE_OE = _get_opt("D3_FIELDS", "federfuehrende_oe", "2")
D3_FIELD_AKTENPLANZEICHEN = _get_opt("D3_FIELDS", "aktenplanzeichen", "4")
D3_FIELD_ZDA = _get_opt("D3_FIELDS", "zda", "7")
D3_FIELD_AKTENTITEL = _get_opt("D3_FIELDS", "aktentitel", "9")
D3_FIELD_BETREFF = _get_opt("D3_FIELDS", "betreff", "10")
D3_FIELD_VORGANGSZEICHEN = _get_opt("D3_FIELDS", "vorgangszeichen", "12")
D3_FIELD_AUSSONDERUNG = _get_opt("D3_FIELDS", "aussonderung", "14")
D3_FIELD_AUFBEWAHRUNGSFRIST = _get_opt("D3_FIELDS", "aufbewahrungsfrist", "34")
D3_FIELD_PROJEKT_TITEL = _get_opt("D3_FIELDS", "projekt_titel", "109")
D3_FIELD_PROJEKTLEITUNG = _get_opt("D3_FIELDS", "projektleitung", "149")
D3_FIELD_DOKUMENTTYP = _get_opt("D3_FIELDS", "dokumenttyp", "151")
D3_FIELD_FOERDERMITTELGEBER = _get_opt("D3_FIELDS", "foerdermittelgeber", "153")
D3_FIELD_FOERDERSUMME = _get_opt("D3_FIELDS", "foerdersumme", "154")
D3_FIELD_FRIST_ODER_KENNZEICHEN = _get_opt("D3_FIELDS", "frist_oder_kennzeichen", "155")
D3_FIELD_ANSPRECHPERSON_ODER_OE = _get_opt("D3_FIELDS", "ansprechperson_oder_oe", "156")
D3_FIELD_PROJEKTSTART = _get_opt("D3_FIELDS", "projektstart", "284")
D3_FIELD_PROJEKTENDE = _get_opt("D3_FIELDS", "projektende", "285")
D3_FIELD_FAKULTAET_EINRICHTUNG = _get_opt("D3_FIELDS", "fakultaet_einrichtung", "505")
D3_FIELD_VERO_ID = _get_opt("D3_FIELDS", "vero_id", "514")
D3_FIELD_VERO_STATUS = _get_opt("D3_FIELDS", "vero_status", "515")
D3_FIELD_FINANZSTELLE = _get_opt("D3_FIELDS", "finanzstelle", "517")
D3_FIELD_FINANZSTELLE_UUID = _get_opt("D3_FIELDS", "finanzstelle_uuid", "c154bee5-7f4d-4437-bd1f-8420a368639b").lower()
D3_FONDS_KEYWORDS = _get_list(
    "D3_FIELDS",
    "fonds_keywords",
    "fonds, fond, kostenstelle, abrechnungselement, abrechnungselemente, pspelement, psp_element, psp-element, cost_center, costcenter",
    lowercase=True,
)

# --- DE: d.3 Statusmarker | EN: d.3 Status markers ---
D3_APPROVAL_STATUSES = _get_list(
    "D3_STATUSES",
    "approval_statuses",
    "praesidium_ja, kostenstelle_vergeben",
    lowercase=True,
)
D3_REJECTION_STATUSES = _get_list(
    "D3_STATUSES",
    "rejection_statuses",
    "vppf_abgelehnt, praesidium_nein, abgelehnt, verworfen, abbruch, kostenstelle_abgelehnt, nein, rejected",
    lowercase=True,
)

# --- DE: Verzeichnispfade | EN: Paths ---
T_DRIVE_DIR = _get_opt("PATHS", "t_drive_dir", _get_opt("SERVICE", "t_drive_dir", "generated_pdf_meldebogen"))

# --- DE: d.3 Standardwerte | EN: D3 Defaults ---
DEFAULT_ZDA = _get_opt("D3_DEFAULTS", "zda", "Nein")
DEFAULT_AUSSONDERUNG = _get_opt("D3_DEFAULTS", "aussonderung", "B")
DEFAULT_AUFBEWAHRUNGSFRIST = _get_opt("D3_DEFAULTS", "aufbewahrungsfrist", "120")
DEFAULT_VERO_STATUS = _get_opt("D3_DEFAULTS", "vero_status", "Antrag_eingegangen")
DEFAULT_AKTENPLAN_PREFIX = _get_opt("D3_DEFAULTS", "aktenplan_prefix", "11.01")

# --- DE: Organisationsmatrix | EN: Mapping Matrix ---
MAP_FACULTY_1_DISPLAY = _get_opt("MAPPING", "faculty_1_display", "Application Faculty 1")
MAP_FACULTY_1_OE = _get_opt("MAPPING", "faculty_1_oe", "Fakultät I")
MAP_FACULTY_1_UNIT = _get_opt("MAPPING", "faculty_1_unit", "Fakultät I")

MAP_FACULTY_2_DISPLAY = _get_opt("MAPPING", "faculty_2_display", "Application Faculty 2")
MAP_FACULTY_2_OE = _get_opt("MAPPING", "faculty_2_oe", "Fakultät II")
MAP_FACULTY_2_UNIT = _get_opt("MAPPING", "faculty_2_unit", "Fakultät II")

MAP_FUNDING_DISPLAY = _get_opt("MAPPING", "funding_display", "Funding / Drittmittel")
MAP_FUNDING_OE = _get_opt("MAPPING", "funding_oe", "Drittmittelverwaltung")
MAP_FUNDING_UNIT = _get_opt("MAPPING", "funding_unit", "Referat für Forschung und Nachwuchsförderung")

MAP_OTHER_DISPLAY = _get_opt("MAPPING", "other_display", "Application Other")
MAP_OTHER_OE = _get_opt("MAPPING", "other_oe", "Drittmittelverwaltung")
MAP_OTHER_UNIT = _get_opt("MAPPING", "other_unit", "Zentrale Einrichtung / Sonstige")

# --- DE: PDF-Berichtskonfiguration | EN: PDF Report ---
PDF_INSTITUTION_DE = _get_opt("PDF_REPORT", "institution_de", "Universität Vechta")
PDF_INSTITUTION_EN = _get_opt("PDF_REPORT", "institution_en", "University of Vechta")
PDF_FOOTER_APPLICATION = _get_opt(
    "PDF_REPORT",
    "footer_application",
    "VeRO — Referat Forschung, Nachwuchsförderung und Transfer / Antragsanmeldung",
)
PDF_FOOTER_FUNDING = _get_opt(
    "PDF_REPORT",
    "footer_funding",
    "VeRO — Drittmittelverwaltung / Projektanzeige (Meldebogen)",
)

# --- DE: Allgemeine Einstellungen | EN: Settings ---
LANGUAGE = _get_opt("SETTINGS", "language", _get_opt("SERVICE", "language", "de")).strip().lower()
POLL_INTERVAL_SECONDS = int(_get_opt("SETTINGS", "poll_interval_seconds", _get_opt("SERVICE", "poll_interval_seconds", "60")))

# --- DE: Protokollierung | EN: Logging ---
LOG_DIR = _get_opt("LOGGING", "log_dir", _get_opt("SERVICE", "log_dir", "logs"))
LOG_FILENAME = _get_opt("LOGGING", "log_filename", _get_opt("SERVICE", "log_filename", "vero_integration.log"))
LOG_BACKUP_COUNT = int(_get_opt("LOGGING", "backup_count", _get_opt("LOGGING", "log_backup_count", _get_opt("SERVICE", "log_backup_count", "30"))))