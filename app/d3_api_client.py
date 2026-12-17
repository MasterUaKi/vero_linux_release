# ==============================================================================
# File Name:   d3_api_client.py
# Version:     3.1.0
# Date:        2026-12-17
# Author:      Oleh Riabtsev / AI Assistant
# Description: DE: REST-API-Client für d.3 DMS (Universität Vechta).
#                  Dokumentkategorien (DDRIT), Ordnercodes, Dokumenttypen,
#                  Standardstatus und Feld-IDs werden aus config.cfg geladen.
#                  (v3.1.0: Add get_object_property() and optional explicit
#                  fakultaet_einrichtung (field 505) on PDF upload (/o2m).)
#              EN: REST API Client for d.3 DMS (University of Vechta).
#                  Document categories (DDRIT), folder codes, document types,
#                  default status, and d.3 field IDs are loaded from config.cfg.
#                  (v3.1.0: Added get_object_property() and optional explicit
#                  fakultaet_einrichtung (field 505) on PDF upload (/o2m).)
# ==============================================================================

import logging
import os
import time
import requests

from i18n import t
from config_loader import (
    D3_REQUEST_DELAY,
    D3_CATEGORY_DOCUMENT,
    D3_FOLDER_APPLICATION,
    D3_FOLDER_FUNDING,
    D3_DOC_TYPE_APPLICATION,
    D3_DOC_TYPE_FUNDING,
    DEFAULT_VERO_STATUS,
    D3_FIELD_AKTENZEICHEN,
    D3_FIELD_BETREFF,
    D3_FIELD_VORGANGSZEICHEN,
    D3_FIELD_DOKUMENTTYP,
    D3_FIELD_FAKULTAET_EINRICHTUNG,
    D3_FIELD_VERO_STATUS,
)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s'
)


class D3DMSClient:
    """
    DE: REST-API-Client für die Kommunikation mit d.3 DMS (Universität Vechta).
    EN: REST API Client for interacting with d.3 DMS (University of Vechta).
    """

    def __init__(self, base_url: str, api_key: str, repo_id: str):
        self.base_url = base_url.rstrip('/')
        self.api_key = api_key
        self.repo_id = repo_id
        self.token = None
        self.headers = {}

    def login(self) -> bool:
        """
        DE: 0. Authentifizierung bei d.3 DMS und Abruf der AuthSessionId.
        EN: 0. Authenticating against d.3 DMS and retrieving AuthSessionId.
        """
        login_url = f"{self.base_url}/identityprovider/login"
        headers_auth = {
            "Authorization": f"Bearer {self.api_key}",
            "Accept": "application/json"
        }

        try:
            time.sleep(D3_REQUEST_DELAY)
            response = requests.get(login_url, headers=headers_auth)

            if response.status_code == 200:
                self.token = response.json().get("AuthSessionId")
                self.headers = {
                    "Authorization": f"Bearer {self.token}",
                    "Accept": "application/hal+json",
                    "Origin": self.base_url
                }
                logging.info(t("AUTH_D3_SUCCESS"))
                return True
            else:
                logging.error(
                    f"[-] DE: d.3-Anmeldefehler! Code: {response.status_code} | "
                    f"EN: d.3 login error! Code: {response.status_code}"
                )
                return False
        except Exception as e:
            logging.error(
                f"[-] DE: Ausnahme bei d.3-Authentifizierung: {str(e)} | "
                f"EN: Exception during d.3 authentication: {str(e)}"
            )
            return False

    def find_akte_by_vero_id(self, vero_id: str) -> str:
        """
        DE: 1. Suche einer bestehenden Akte (ADRIT) über den d.3-Such-Endpunkt (/sr/).
        EN: 1. Searching for an existing dossier/Akte (ADRIT) via d.3 search endpoint (/sr/).
        """
        url = f"{self.base_url}/dms/r/{self.repo_id}/sr/"
        params = {"fulltext": vero_id}

        try:
            time.sleep(D3_REQUEST_DELAY)
            response = requests.get(url, headers=self.headers, params=params)

            if response.status_code == 200:
                data = response.json()
                items = data.get("_embedded", {}).get("items", []) or data.get("items", [])

                if items:
                    first_item = items[0]
                    href = first_item.get("_links", {}).get("self", {}).get("href") or first_item.get("id")
                    logging.info(t("AKTE_FOUND", vero_id=vero_id))
                    return href
            return None
        except Exception as e:
            logging.error(
                f"[-] DE: Ausnahme bei der Akten-Suche in d.3: {str(e)} | "
                f"EN: Exception searching for Akte in d.3: {str(e)}"
            )
            return None

    def create_akte(self, akte_payload: dict) -> str:
        """
        DE: 2. Anlage einer Drittmittelakte (ADRIT) und Rückgabe der Location-URL.
        EN: 2. Creating a third-party funding dossier (ADRIT) and returning the Location URL.
        """
        url = f"{self.base_url}/dms/r/{self.repo_id}/o2m"
        headers = self.headers.copy()
        headers["Content-Type"] = "application/json"

        try:
            time.sleep(D3_REQUEST_DELAY)
            response = requests.post(url, headers=headers, json=akte_payload)
            if response.status_code in [200, 201]:
                return response.headers.get("Location")
            else:
                logging.error(
                    f"[-] DE: Fehler beim Erstellen der Akte: {response.status_code} - {response.text} | "
                    f"EN: Error creating Akte: {response.status_code} - {response.text}"
                )
                return None
        except Exception as e:
            logging.error(
                f"[-] DE: Ausnahme beim Erstellen der Akte: {str(e)} | "
                f"EN: Exception creating Akte: {str(e)}"
            )
            return None

    def get_aktenzeichen(self, location_url: str) -> str:
        """
        DE: 3. Auslesen des generierten Aktenzeichens über die Objekt-URL.
        EN: 3. Extracting the generated file reference (Aktenzeichen) from the object URL.
        """
        if not location_url:
            return "UNBEKANNT"

        try:
            obj_id = location_url.split("/o2m/")[1].split("?")[0]
        except Exception:
            obj_id = location_url.split("/")[-1]

        url = f"{self.base_url}/dms/r/{self.repo_id}/o2/{obj_id}"

        try:
            time.sleep(D3_REQUEST_DELAY)
            response = requests.get(url, headers=self.headers)
            if response.status_code == 200:
                data = response.json()
                props = data.get("objectProperties", []) or data.get("properties", [])

                for p in props:
                    if str(p.get("id")) == str(D3_FIELD_AKTENZEICHEN):
                        vals = p.get("values")
                        if vals and isinstance(vals, list) and len(vals) > 0:
                            return vals[0]
                        elif p.get("value"):
                            return p.get("value")
            return "UNBEKANNT"
        except Exception:
            return "UNBEKANNT"

    def get_object_property(self, location_url: str, field_id: str,
                            fallback_names: tuple = ()) -> str:
        """
        DE: Liest ein einzelnes Eigenschaftsfeld (z. B. Feld 505 / Fakultaet_Einrichtung)
            aus einem bestehenden d.3-Objekt aus.
        EN: Reads a single property value (e.g., field 505 / Fakultaet_Einrichtung)
            from an existing d.3 object.
        """
        if not location_url or not field_id:
            return ""

        if "/o2m/" in location_url:
            obj_id = location_url.split("/o2m/")[1].split("?")[0].strip("/")
        else:
            obj_id = location_url.split("?")[0].rstrip("/").split("/")[-1]

        if not obj_id:
            return ""

        url = f"{self.base_url}/dms/r/{self.repo_id}/o2/{obj_id}"
        target_id = str(field_id).strip().lower()
        target_names = {str(n).strip().lower() for n in fallback_names if n}

        try:
            time.sleep(D3_REQUEST_DELAY)
            response = requests.get(url, headers=self.headers, timeout=15)
            if response.status_code != 200:
                return ""

            data = response.json()
            props = []
            for key in ("objectProperties", "objectproperties", "properties", "multivalueProperties"):
                entries = data.get(key)
                if isinstance(entries, list):
                    props.extend(entries)

            source_props = data.get("sourceProperties")
            if isinstance(source_props, dict) and isinstance(source_props.get("properties"), list):
                props.extend(source_props["properties"])

            for p in props:
                if not isinstance(p, dict):
                    continue
                p_id = str(p.get("id", "")).strip().lower()
                p_key = str(p.get("key", "")).strip().lower()
                p_name = str(p.get("name", "")).strip().lower()

                if p_id == target_id or p_key == target_id or (target_names and p_name in target_names):
                    val = p.get("value")
                    if val is not None:
                        val_str = str(val).strip()
                        if val_str:
                            return val_str
                    vals = p.get("values")
                    if isinstance(vals, list) and vals and vals[0] is not None:
                        val_str = str(vals[0]).strip()
                        if val_str:
                            return val_str
        except Exception as e:
            logging.debug(
                f"DE: Fehler beim Auslesen von Feld {field_id} ({obj_id}): {e} | "
                f"EN: Error reading field {field_id} ({obj_id}): {e}"
            )

        return ""

    def check_document_exists(self, vorgangszeichen: str, akte_id: str = None) -> bool:
        """
        DE: Duplikatsprüfung für Dokumente (unter Ausschluss der übergeordneten Akte).
        EN: Duplicate check for documents (excluding the parent Akte).
        """
        url = f"{self.base_url}/dms/r/{self.repo_id}/sr/"
        params = {"fulltext": vorgangszeichen}
        try:
            time.sleep(D3_REQUEST_DELAY)
            resp = requests.get(url, headers=self.headers, params=params)
            if resp.status_code == 200:
                data = resp.json()
                items = data.get("_embedded", {}).get("items", []) or data.get("items", [])
                for item in items:
                    doc_id = item.get("id") or \
                             item.get("_links", {}).get("self", {}).get("href", "").split("/")[-1].split("?")[0]

                    if akte_id and doc_id == akte_id:
                        continue

                    categories = item.get("sourceCategories", []) or []
                    obj_def = item.get("objectDefinitionId") or item.get("sourceCategory") or ""

                    props = item.get("properties", []) or item.get("objectProperties", [])
                    matched_vorgang = False
                    for p in props:
                        if str(p.get("id")) == str(D3_FIELD_VORGANGSZEICHEN) or str(p.get("key")) == str(D3_FIELD_VORGANGSZEICHEN):
                            vals = p.get("values") or [p.get("value")]
                            if any(vorgangszeichen in str(v) for v in vals if v):
                                matched_vorgang = True

                    if (D3_CATEGORY_DOCUMENT in categories or D3_CATEGORY_DOCUMENT in str(obj_def)) and matched_vorgang:
                        return True
        except Exception as e:
            logging.error(
                f"[-] DE: Fehler bei der Dokument-Duplikatsprüfung: {str(e)} | "
                f"EN: Error during document duplicate check: {str(e)}"
            )
        return False

    def upload_pdf_document(self, pdf_filepath: str, aktenzeichen: str, project_title: str,
                            folder_code: str = None, fakultaet_einrichtung: str = "") -> str:
        """
        DE: 4. Zweistufiger PDF-Upload (DDRIT): Blob-Upload + JSON-Metadatenregistrierung.
            Übergibt optional das Feld Fakultaet_Einrichtung (Feld-ID 505) direkt bei Ablage.
        EN: 4. Two-step PDF upload (DDRIT): Binary blob upload + JSON metadata registration.
            Optionally sends Fakultaet_Einrichtung (field ID 505) explicitly on upload.
        """
        target_folder = str(folder_code or D3_FOLDER_APPLICATION).strip()
        filename = os.path.basename(pdf_filepath)
        vorgangszeichen = f"{aktenzeichen}/{target_folder}"

        clean_title = project_title[:200] if project_title else "Unbenannter_Antrag"
        clean_title = clean_title.replace("/", "-")
        betreff = f"{clean_title}/{D3_DOC_TYPE_APPLICATION}"

        doc_type = D3_DOC_TYPE_FUNDING if target_folder == str(D3_FOLDER_FUNDING).strip() else D3_DOC_TYPE_APPLICATION

        # =====================================================================
        # DE: SCHRITT 1: Temporärer Upload der Binärdatei (/blob/chunk)
        # EN: STEP 1: Temporary binary file upload (/blob/chunk)
        # =====================================================================
        try:
            with open(pdf_filepath, "rb") as f:
                file_bytes = f.read()
        except Exception as e:
            logging.error(
                f"[-] DE: Fehler beim Lesen der Datei {pdf_filepath}: {str(e)} | "
                f"EN: Error reading file {pdf_filepath}: {str(e)}"
            )
            return ""

        blob_url = f"{self.base_url}/dms/r/{self.repo_id}/blob/chunk"
        blob_headers = self.headers.copy()
        blob_headers["Content-Type"] = "application/octet-stream"

        time.sleep(D3_REQUEST_DELAY)
        blob_res = requests.post(blob_url, headers=blob_headers, data=file_bytes)

        if blob_res.status_code not in [200, 201]:
            logging.error(
                f"[-] DE: Fehler beim Blob-Upload ({blob_res.status_code}): {blob_res.text} | "
                f"EN: Error uploading blob ({blob_res.status_code}): {blob_res.text}"
            )
            return ""

        content_location_uri = blob_res.headers.get("Location")
        if not content_location_uri:
            logging.error(
                "[-] DE: Server hat keine URI für die hochgeladene Datei zurückgegeben (Location-Header fehlt)! | "
                "EN: Server did not return a URI for the uploaded file (Location header missing)!"
            )
            return ""

        # =====================================================================
        # DE: SCHRITT 2: Registrierung der Dokument-Metadaten (/o2m)
        # EN: STEP 2: Document metadata registration (/o2m)
        # =====================================================================
        properties = [
            {"key": str(D3_FIELD_VORGANGSZEICHEN), "values": [vorgangszeichen]},
            {"key": str(D3_FIELD_BETREFF), "values": [betreff]},
            {"key": str(D3_FIELD_DOKUMENTTYP), "values": [doc_type]},
            {"key": str(D3_FIELD_VERO_STATUS), "values": [DEFAULT_VERO_STATUS]},
        ]

        clean_fakultaet = str(fakultaet_einrichtung or "").strip()
        if clean_fakultaet:
            properties.append({
                "key": str(D3_FIELD_FAKULTAET_EINRICHTUNG),
                "values": [clean_fakultaet[:250]],
            })
            logging.info(
                f"DE: Übergebe Feld {D3_FIELD_FAKULTAET_EINRICHTUNG} (Fakultaet_Einrichtung)='{clean_fakultaet[:250]}' | "
                f"EN: Sending field {D3_FIELD_FAKULTAET_EINRICHTUNG} (Fakultaet_Einrichtung)='{clean_fakultaet[:250]}'"
            )
        else:
            logging.info(
                f"DE: Feld {D3_FIELD_FAKULTAET_EINRICHTUNG} (Fakultaet_Einrichtung) leer – wird bei /o2m ausgelassen | "
                f"EN: Field {D3_FIELD_FAKULTAET_EINRICHTUNG} (Fakultaet_Einrichtung) empty – omitted from /o2m payload"
            )

        payload = {
            "filename": filename,
            "sourceCategory": D3_CATEGORY_DOCUMENT,
            "sourceId": f"/dms/r/{self.repo_id}/source",
            "contentLocationUri": content_location_uri,
            "sourceProperties": {
                "properties": properties
            }
        }

        doc_url = f"{self.base_url}/dms/r/{self.repo_id}/o2m"
        doc_headers = self.headers.copy()
        doc_headers["Content-Type"] = "application/json"

        time.sleep(D3_REQUEST_DELAY)
        doc_res = requests.post(doc_url, headers=doc_headers, json=payload)

        if doc_res.status_code in [200, 201]:
            location = doc_res.headers.get("Location", "")
            logging.info(
                f"✅ DE: Dokument [{doc_type}] erfolgreich in Ordner [{vorgangszeichen}] registriert! | "
                f"EN: Document [{doc_type}] successfully registered in folder [{vorgangszeichen}]!"
            )
            return location
        else:
            try:
                err_details = doc_res.content.decode('utf-8', errors='ignore')
            except Exception:
                err_details = str(doc_res.content)
            logging.error(
                f"[-] DE: Fehler bei PDF-Registrierung in d.3: Status {doc_res.status_code} | "
                f"EN: Error registering PDF in d.3: Status {doc_res.status_code}"
            )
            logging.error(
                f"📄 DE: Antwortdetails d.3: {err_details} | "
                f"EN: d.3 response details: {err_details}"
            )
            return ""