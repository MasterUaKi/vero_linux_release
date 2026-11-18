# ==============================================================================
# File Name:   d3_dspace_status_checker.py
# Version:     2.16.0
# Date:        2026-11-18
# Author:      Oleh Riabtsev / AI Assistant
# Description: DE: Hilfsmodul zur Suche und Statusprüfung von Dokumenten in d.3 DMS.
#                  Ordnercodes (/009, /002), Feld-IDs (515, 517, 12, 10) und
#                  Schlüsselwörter für Fonds/Finanzstelle werden aus config.cfg geladen.
#              EN: Helper module to search and inspect document status in d.3 DMS.
#                  Folder codes (/009, /002), property IDs (515, 517, 12, 10),
#                  and Fonds/Finanzstelle keywords are loaded from config.cfg.
# ==============================================================================

import json
import logging
import re
import time
import requests

from d3_api_client import D3DMSClient
from config_loader import (
    D3_FOLDER_APPLICATION,
    D3_FOLDER_FUNDING,
    D3_REQUEST_DELAY,
    D3_FIELD_AKTENZEICHEN,
    D3_FIELD_BETREFF,
    D3_FIELD_VORGANGSZEICHEN,
    D3_FIELD_VERO_ID,
    D3_FIELD_VERO_STATUS,
    D3_FIELD_FINANZSTELLE,
    D3_FIELD_FINANZSTELLE_UUID,
    D3_FONDS_KEYWORDS,
    D3_REJECTION_STATUSES,
)


def get_all_properties(data_dict: dict) -> list:
    """
    DE: Sammelt alle Eigenschaften aus verschiedenen d.3-JSON-Strukturen.
    EN: Aggregates all property entries across different d.3 JSON structures.
    """
    props = []
    if isinstance(data_dict.get("properties"), list):
        props.extend(data_dict["properties"])
    if isinstance(data_dict.get("objectProperties"), list):
        props.extend(data_dict["objectProperties"])
    if isinstance(data_dict.get("objectproperties"), list):
        props.extend(data_dict["objectproperties"])
    if isinstance(data_dict.get("multivalueProperties"), list):
        props.extend(data_dict["multivalueProperties"])

    source_props = data_dict.get("sourceProperties")
    if isinstance(source_props, dict):
        sp = source_props.get("properties")
        if isinstance(sp, list):
            props.extend(sp)

    return props


def extract_status_515_from_props(props: list) -> str:
    """
    DE: Liest den Workflow-Status bevorzugt aus dem konfigurierten Feld vero_status (515).
    EN: Extracts workflow status with priority on configured vero_status field (515).
    """
    if not props:
        return ""

    target_status_id = str(D3_FIELD_VERO_STATUS).strip().lower()

    for p in props:
        if not isinstance(p, dict):
            continue

        p_id = str(p.get("id", "")).strip().lower()
        p_name = str(p.get("name", "")).strip().lower()
        p_key = str(p.get("key", "")).strip().lower()

        if p_id == target_status_id or p_name in ["vero_status", "verostatus", "verostat"] or p_key == target_status_id:
            val = p.get("value")
            if val is not None:
                val_str = str(val).strip()
                if val_str:
                    return val_str

            vals = p.get("values")
            if vals and isinstance(vals, list) and len(vals) > 0 and vals[0] is not None:
                val_str = str(vals[0]).strip()
                if val_str:
                    return val_str

    secondary_keys = {"status", "processing_status"}
    for p in props:
        if not isinstance(p, dict):
            continue

        p_id = str(p.get("id", "")).strip().lower()
        p_name = str(p.get("name", "")).strip().lower()
        p_key = str(p.get("key", "")).strip().lower()

        if p_id in secondary_keys or p_name in secondary_keys or p_key in secondary_keys:
            val = p.get("value")
            if val is not None:
                val_str = str(val).strip()
                if val_str:
                    return val_str

            vals = p.get("values")
            if vals and isinstance(vals, list) and len(vals) > 0 and vals[0] is not None:
                val_str = str(vals[0]).strip()
                if val_str:
                    return val_str

    return ""


def is_valid_kostenstelle(val: str) -> bool:
    """
    DE: Prüft, ob eine gültige Finanzkennung (Fonds / Finanzstelle) vorliegt und keine UUID oder Ablehnung.
    EN: Validates that a string represents a valid financial identifier (Fonds / Finanzstelle), not a UUID or rejection marker.
    """
    if not val:
        return False
    val_clean = str(val).strip().lower()

    invalid_markers = {
        "n", "nein", "no", "abgelehnt", "keine", "none", "null",
        "-", "--", "unbekannt", "false", "0", "0000"
    }
    if val_clean in invalid_markers:
        return False

    if len(val_clean) == 36 and val_clean.count("-") == 4:
        return False

    return len(val_clean) >= 2


def is_explicit_rejection_value(val: str) -> bool:
    """
    DE: Prüft, ob im Finanzfeld ein expliziter Ablehnungswert eingetragen wurde.
    EN: Checks whether a financial field contains an explicit rejection marker.
    """
    if not val:
        return False
    val_clean = str(val).strip().lower()
    base_markers = {"n", "nein", "no", "abgelehnt", "verworfen", "abbruch", "keine"}
    configured_markers = set(D3_REJECTION_STATUSES)
    return val_clean in base_markers.union(configured_markers)


def extract_kostenstelle_from_props(props: list) -> str:
    """
    DE: Extrahiert Fonds / Kostenstelle anhand der in config.cfg definierten Schlüsselwörter.
    EN: Extracts Fonds / Kostenstelle using keywords configured in config.cfg.
    """
    if not props:
        return ""

    primary_keywords = D3_FONDS_KEYWORDS or [
        "fonds", "fond", "kostenstelle", "abrechnungselement",
        "abrechnungselemente", "pspelement", "psp_element",
        "psp-element", "cost_center", "costcenter"
    ]

    fallback_keys = {"aktentitel"}

    for p in props:
        if not isinstance(p, dict):
            continue

        p_id = str(p.get("id", "")).strip().lower()
        p_key = str(p.get("key", "")).strip().lower()
        p_name = str(p.get("name", "")).strip().lower()
        p_label = str(p.get("label", "")).strip().lower()
        p_caption = str(p.get("caption", "")).strip().lower()

        cleaned_identifiers = [
            re.sub(r"[^a-zA-Z0-9_]", "", ident)
            for ident in [p_id, p_key, p_name, p_label, p_caption]
            if ident
        ]

        is_match = any(
            any(kw in ident for kw in primary_keywords)
            for ident in cleaned_identifiers
        )

        if is_match:
            vals = p.get("values")
            if vals and isinstance(vals, list) and len(vals) > 0 and vals[0] is not None:
                val_str = str(vals[0]).strip()
                if val_str and val_str.lower() != "null":
                    return val_str
            val = p.get("value")
            if val is not None:
                val_str = str(val).strip()
                if val_str and val_str.lower() != "null":
                    return val_str

    for p in props:
        if not isinstance(p, dict):
            continue

        p_id = str(p.get("id", "")).strip().lower()
        p_key = str(p.get("key", "")).strip().lower()
        p_name = str(p.get("name", "")).strip().lower()

        if p_id in fallback_keys or p_key in fallback_keys or p_name in fallback_keys:
            vals = p.get("values")
            if vals and isinstance(vals, list) and len(vals) > 0 and vals[0] is not None:
                val_str = str(vals[0]).strip()
                if not (len(val_str) == 36 and val_str.count("-") == 4):
                    return val_str
            val = p.get("value")
            if val is not None:
                val_str = str(val).strip()
                if not (len(val_str) == 36 and val_str.count("-") == 4):
                    return val_str

    return ""


def extract_finanzstelle_from_props(props: list) -> str:
    """
    DE: Extrahiert das Feld 'Finanzstelle' anhand der konfigurierten Feld-ID (517) und UUID.
    EN: Extracts the 'Finanzstelle' property using configured field ID (517) and UUID.
    """
    if not props:
        return ""

    fin_id = str(D3_FIELD_FINANZSTELLE).strip().lower()
    fin_uuid = str(D3_FIELD_FINANZSTELLE_UUID).strip().lower()
    fin_uuid_compact = fin_uuid.replace("-", "")

    target_identifiers = {
        fin_id,
        fin_uuid,
        fin_uuid_compact,
        "finanzstelle",
        "financial_center"
    }

    for p in props:
        if not isinstance(p, dict):
            continue

        p_id = str(p.get("id", "")).strip().lower()
        p_key = str(p.get("key", "")).strip().lower()
        p_name = str(p.get("name", "")).strip().lower()
        p_label = str(p.get("label", "")).strip().lower()

        cleaned_id = re.sub(r"[^a-zA-Z0-9_-]", "", p_id)
        cleaned_key = re.sub(r"[^a-zA-Z0-9_-]", "", p_key)

        if (p_id in target_identifiers or
            p_key in target_identifiers or
            p_name in target_identifiers or
            p_label in target_identifiers or
            cleaned_id in target_identifiers or
            cleaned_key in target_identifiers):

            vals = p.get("values")
            if vals and isinstance(vals, list) and len(vals) > 0 and vals[0] is not None:
                val_str = str(vals[0]).strip()
                if val_str and val_str.lower() != "null":
                    return val_str
            val = p.get("value")
            if val is not None:
                val_str = str(val).strip()
                if val_str and val_str.lower() != "null":
                    return val_str

    return ""


def get_details_from_d3_object(d3_client: D3DMSClient, doc_id: str) -> dict:
    """
    DE: Gezielte Abfrage der Objekteigenschaften eines d.3-Dokuments.
    EN: Targeted fetch of object properties and metadata for a d.3 document.
    """
    base_url = str(d3_client.base_url).rstrip("/")
    url = f"{base_url}/dms/r/{d3_client.repo_id}/o2/{doc_id}"
    result = {
        "status_515": "",
        "vorgangszeichen": "",
        "fonds": "",
        "finanzstelle": "",
        "kostenstelle": "",
        "title": "",
        "filename": "",
        "vero_id": "",
        "raw_text_dump": ""
    }

    headers = getattr(d3_client, "headers", None) or getattr(d3_client, "_headers", {})
    vorgang_id = str(D3_FIELD_VORGANGSZEICHEN).strip().lower()
    az_id = str(D3_FIELD_AKTENZEICHEN).strip().lower()
    betreff_id = str(D3_FIELD_BETREFF).strip().lower()
    vero_field_id = str(D3_FIELD_VERO_ID).strip().lower()

    try:
        time.sleep(D3_REQUEST_DELAY)
        resp = requests.get(url, headers=headers, timeout=10)
        if resp.status_code == 200:
            data = resp.json()
            result["raw_text_dump"] = json.dumps(data).lower()
            result["title"] = str(data.get("caption") or data.get("displayTitle") or data.get("title") or data.get("name") or "").strip()
            result["filename"] = str(data.get("filename") or data.get("fileName") or "").strip()

            props = get_all_properties(data)

            for p in props:
                p_id = str(p.get("id") or "").strip().lower()
                p_key = str(p.get("key") or "").strip().lower()
                p_name = str(p.get("name") or "").strip().lower()
                vals = p.get("values") or [p.get("value")]
                val_first = str(vals[0]).strip() if vals and vals[0] is not None else ""

                if not val_first:
                    continue

                if p_id in [vorgang_id, "vorgangszeichen"] or p_key in [vorgang_id, "vorgangszeichen"] or p_name in ["vorgangszeichen"]:
                    result["vorgangszeichen"] = val_first
                elif p_id in [az_id, betreff_id, "titel", "title", "betreff"] or p_key in [az_id, betreff_id, "titel", "title", "betreff"] or p_name in ["titel", "title", "betreff"]:
                    if not result["title"]:
                        result["title"] = val_first
                elif p_id in ["dateiname", "filename"] or p_key in ["dateiname", "filename"] or p_name in ["dateiname", "filename"]:
                    if not result["filename"]:
                        result["filename"] = val_first
                elif p_id == vero_field_id or p_key == vero_field_id or ("vero" in p_id or "vero" in p_key or "vero" in p_name):
                    if p_id == vero_field_id or p_key == vero_field_id or ("id" in p_id or "id" in p_key or "id" in p_name):
                        result["vero_id"] = val_first

            result["status_515"] = extract_status_515_from_props(props)
            result["fonds"] = extract_kostenstelle_from_props(props)
            result["finanzstelle"] = extract_finanzstelle_from_props(props)
            result["kostenstelle"] = result["fonds"] or result["finanzstelle"]

    except Exception as e:
        logging.debug(
            f"DE: Fehler beim Abrufen der Objektdetails {doc_id}: {e} | "
            f"EN: Error retrieving object details {doc_id}: {e}"
        )

    return result


def search_antrag_files_in_d3(d3_client: D3DMSClient, aktenzeichen: str, akte_id: str = "", item_uuid: str = "") -> list:
    """
    DE: Sucht alle Dokumente innerhalb einer Akte anhand von Aktenzeichen und item_uuid
        in den konfigurierten Vorgangsordnern (/009 und /002).
    EN: Searches all documents inside a dossier by Aktenzeichen and item_uuid
        across configured workflow folders (/009 and /002).
    """
    if (not aktenzeichen or aktenzeichen == "UNBEKANNT") and not item_uuid:
        return []

    base_url = str(d3_client.base_url).rstrip("/")
    url = f"{base_url}/dms/r/{d3_client.repo_id}/sr/"
    headers = getattr(d3_client, "headers", None) or getattr(d3_client, "_headers", {})

    app_folder_suffix = f"/{str(D3_FOLDER_APPLICATION).strip()}"
    fund_folder_suffix = f"/{str(D3_FOLDER_FUNDING).strip()}"

    search_queries = []
    if aktenzeichen and aktenzeichen != "UNBEKANNT":
        search_queries.append(aktenzeichen)
    if item_uuid and len(item_uuid) >= 30 and item_uuid not in search_queries:
        search_queries.append(item_uuid)

    found_documents = []
    seen_ids = set()

    for query in search_queries:
        params = {"fulltext": query}

        try:
            time.sleep(D3_REQUEST_DELAY)
            resp = requests.get(url, headers=headers, params=params, timeout=10)

            if resp.status_code == 200:
                data = resp.json()
                items = data.get("_embedded", {}).get("items", []) or data.get("items", [])

                for item in items:
                    doc_href = item.get("_links", {}).get("self", {}).get("href", "")
                    doc_id = item.get("id") or doc_href.split("/")[-1].split("?")[0]

                    if not doc_id or doc_id in seen_ids:
                        continue
                    if akte_id and doc_id == akte_id:
                        continue

                    doc_info = get_details_from_d3_object(d3_client, doc_id)

                    if doc_info["vorgangszeichen"] and (
                        doc_info["vorgangszeichen"].endswith(app_folder_suffix) or
                        doc_info["vorgangszeichen"].endswith(fund_folder_suffix)
                    ):
                        seen_ids.add(doc_id)
                        found_documents.append({
                            "doc_id": doc_id,
                            "vorgangszeichen": doc_info["vorgangszeichen"],
                            "vero_status_515": doc_info["status_515"] or "UNBEKANNT",
                            "fonds": doc_info["fonds"],
                            "finanzstelle": doc_info["finanzstelle"],
                            "kostenstelle": doc_info["kostenstelle"],
                            "title": doc_info["title"] or "",
                            "filename": doc_info["filename"] or "",
                            "vero_id": doc_info["vero_id"] or "",
                            "raw_text_dump": doc_info["raw_text_dump"] or ""
                        })

        except Exception as e:
            logging.error(
                f"[-] DE: Fehler bei Dateisuche für '{query}' in d.3 DMS: {str(e)} | "
                f"EN: Error searching files for '{query}' in d.3 DMS: {str(e)}"
            )

    return found_documents