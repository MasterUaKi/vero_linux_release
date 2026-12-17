# ==============================================================================
# File Name:   dspace_to_d3_mapper.py
# Version:     3.6.1
# Date:        2026-12-17
# Author:      Oleh Riabtsev / AI Assistant
# Description: DE: Vollständiges Feld-Mapping-Modul von DSpace-CRIS (VeRO) nach
#                  d.3 DMS und für die PDF-Meldebogen-Generierung. Alle Handles,
#                  Kategorien, Feld-IDs und OE-Zuordnungen kommen aus config.cfg.
#                  (v3.6.1: Fix Faculty II shadowing by Faculty I in fallback
#                  detection; word-boundary regexes for Roman/Arabic numerals.)
#              EN: Full field transformation module mapping DSpace-CRIS (VeRO)
#                  metadata to d.3 DMS properties payload and PDF report schema.
#                  All handles, categories, field IDs, and OU mappings are
#                  loaded from config.cfg.
#                  (v3.6.1: Fixed Faculty II shadowing by Faculty I in fallback
#                  detection; added word-boundary regexes for Roman/Arabic
#                  numerals and Fakultaet/Faculty variants.)
# ==============================================================================

import logging
import re

from config_loader import (
    DEFAULT_ZDA,
    DEFAULT_AUSSONDERUNG,
    DEFAULT_AUFBEWAHRUNGSFRIST,
    DEFAULT_VERO_STATUS,
    DEFAULT_AKTENPLAN_PREFIX,
    DSPACE_HANDLES_FACULTY_1,
    DSPACE_HANDLES_FACULTY_2,
    DSPACE_HANDLES_FUNDING,
    DSPACE_HANDLES_OTHER,
    DSPACE_PARENT_APP_FIELDS,
    DSPACE_FUNDING_DETECTION_FIELDS,
    D3_CATEGORY_AKTE,
    D3_FIELD_FEDERFUEHRENDE_OE,
    D3_FIELD_AKTENPLANZEICHEN,
    D3_FIELD_ZDA,
    D3_FIELD_AKTENTITEL,
    D3_FIELD_AUSSONDERUNG,
    D3_FIELD_AUFBEWAHRUNGSFRIST,
    D3_FIELD_PROJEKT_TITEL,
    D3_FIELD_PROJEKTLEITUNG,
    D3_FIELD_FOERDERMITTELGEBER,
    D3_FIELD_FOERDERSUMME,
    D3_FIELD_FRIST_ODER_KENNZEICHEN,
    D3_FIELD_ANSPRECHPERSON_ODER_OE,
    D3_FIELD_PROJEKTSTART,
    D3_FIELD_PROJEKTENDE,
    D3_FIELD_FAKULTAET_EINRICHTUNG,
    D3_FIELD_VERO_ID,
    D3_FIELD_VERO_STATUS,
    MAP_FACULTY_1_DISPLAY,
    MAP_FACULTY_1_OE,
    MAP_FACULTY_1_UNIT,
    MAP_FACULTY_2_DISPLAY,
    MAP_FACULTY_2_OE,
    MAP_FACULTY_2_UNIT,
    MAP_FUNDING_DISPLAY,
    MAP_FUNDING_OE,
    MAP_FUNDING_UNIT,
    MAP_OTHER_DISPLAY,
    MAP_OTHER_OE,
    MAP_OTHER_UNIT,
)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s'
)


class DSpaceToD3Mapper:
    DEFAULT_ZDA = DEFAULT_ZDA
    DEFAULT_AUSSONDERUNG = DEFAULT_AUSSONDERUNG
    DEFAULT_AUFBEWAHRUNGSFRIST = DEFAULT_AUFBEWAHRUNGSFRIST
    DEFAULT_VERO_STATUS = DEFAULT_VERO_STATUS

    TYPE_CONFIG_MATRIX = {
        "FACULTY_1": {
            "display_name": MAP_FACULTY_1_DISPLAY,
            "federfuehrende_oe": MAP_FACULTY_1_OE,
            "fakultaet_einrichtung": MAP_FACULTY_1_UNIT,
        },
        "FACULTY_2": {
            "display_name": MAP_FACULTY_2_DISPLAY,
            "federfuehrende_oe": MAP_FACULTY_2_OE,
            "fakultaet_einrichtung": MAP_FACULTY_2_UNIT,
        },
        "FUNDING": {
            "display_name": MAP_FUNDING_DISPLAY,
            "federfuehrende_oe": MAP_FUNDING_OE,
            "fakultaet_einrichtung": MAP_FUNDING_UNIT,
        },
        "OTHER": {
            "display_name": MAP_OTHER_DISPLAY,
            "federfuehrende_oe": MAP_OTHER_OE,
            "fakultaet_einrichtung": MAP_OTHER_UNIT,
        }
    }

    @classmethod
    def clean_faculty_name(cls, raw_faculty: str) -> str:
        """
        DE: Normalisiert den Fakultätsnamen und entfernt erweiterte Zusätze
            (z. B. 'Fakultät I - Bildungs- und Kulturwissenschaften' -> 'Fakultät I'),
            um die d.3-Workflow-Bedingungen exakt zu erfüllen.
        EN: Normalizes the faculty name by stripping extended suffixes
            (e.g., 'Fakultät I - Bildungs- und Kulturwissenschaften' -> 'Fakultät I')
            to match strict d.3 DMS workflow routing rules.
        """
        if not raw_faculty:
            return ""

        val = str(raw_faculty).strip()

        # Check descending order (III -> II -> I) with word boundaries to avoid substring collisions.
        if re.search(r"(?:Fakultät|Fakultaet|Faculty)\s*(?:III|3)\b", val, re.IGNORECASE):
            return "Fakultät III"
        if re.search(r"(?:Fakultät|Fakultaet|Faculty)\s*(?:II|2)\b", val, re.IGNORECASE):
            return "Fakultät II"
        if re.search(r"(?:Fakultät|Fakultaet|Faculty)\s*(?:I|1)\b", val, re.IGNORECASE):
            return "Fakultät I"

        return val

    @classmethod
    def clean_d3_amount(cls, raw_amount: str) -> str:
        """
        DE: Bereinigt Währungs- und Zahlenwerte für numerische d.3-Felder (z. B. Feld 154):
            '4.500.000' -> '4500000', '1.250.000,50 EUR' -> '1250000.50', 'keine' -> ''.
        EN: Normalizes currency and numeric strings for d.3 Money/Numeric properties (e.g. field 154):
            '4.500.000' -> '4500000', '1.250.000,50 EUR' -> '1250000.50', 'keine' -> ''.
        """
        if not raw_amount:
            return ""

        val = str(raw_amount).strip()
        if not val:
            return ""

        val = re.sub(r"[^\d,\.]", "", val)
        if not val:
            return ""

        if "." in val and "," in val:
            val = val.replace(".", "").replace(",", ".")
        elif "," in val:
            val = val.replace(",", ".")
        elif "." in val:
            parts = val.split(".")
            if len(parts) > 2:
                val = "".join(parts)
            elif len(parts) == 2 and len(parts[1]) == 3:
                val = "".join(parts)

        try:
            float(val)
            return val
        except ValueError:
            return ""

    @classmethod
    def normalize_d3_date(cls, raw_date: str, is_end_date: bool = False) -> str:
        """
        DE: Konvertiert Datumsangaben in das ISO-Format (YYYY-MM-DD) für d.3-Datumsfelder.
        EN: Converts date strings into ISO format (YYYY-MM-DD) required by d.3 Date fields.
        """
        if not raw_date:
            return ""

        val = str(raw_date).strip()
        if not val:
            return ""

        if re.fullmatch(r"\d{4}", val):
            return f"{val}-12-31" if is_end_date else f"{val}-01-01"

        if re.fullmatch(r"\d{4}-\d{2}", val):
            year, month = val.split("-")
            if is_end_date:
                last_day = "31" if month in ["01", "03", "05", "07", "08", "10", "12"] else ("28" if month == "02" else "30")
                return f"{year}-{month}-{last_day}"
            return f"{val}-01"

        iso_match = re.match(r"^(\d{4})-(\d{2})-(\d{2})", val)
        if iso_match:
            return f"{iso_match.group(1)}-{iso_match.group(2)}-{iso_match.group(3)}"

        de_match = re.match(r"^(\d{1,2})\.(\d{1,2})\.(\d{4})", val)
        if de_match:
            day = int(de_match.group(1))
            month = int(de_match.group(2))
            year = de_match.group(3)
            return f"{year}-{month:02d}-{day:02d}"

        logging.warning(
            f"DE: Datumswert '{val}' konnte für d.3 DMS nicht konvertiert werden (Feld wird übersprungen). | "
            f"EN: Could not parse date value '{val}' for d.3 DMS (field will be skipped)."
        )
        return ""

    @staticmethod
    def _truncate_for_d3(val: str, max_len: int = 250) -> str:
        """DE: Begrenzt Textlängen für d.3-Felder | EN: Truncates strings to d.3 field limits."""
        if not val:
            return ""
        s = str(val).strip()
        return s[:max_len] if len(s) > max_len else s

    @staticmethod
    def _extract_first(metadata_dict: dict, key: str, default: str = "") -> str:
        """DE: Extrahiert den ersten Wert eines Metadatenfeldes | EN: Extracts the first metadata value."""
        if key in metadata_dict:
            values = metadata_dict[key]
            if isinstance(values, list) and len(values) > 0:
                first_item = values[0]
                if isinstance(first_item, dict):
                    return str(first_item.get("value", "")).strip()
                return str(first_item).strip()
        key_lower = key.lower()
        for k, values in metadata_dict.items():
            if k.lower() == key_lower and isinstance(values, list) and len(values) > 0:
                first_item = values[0]
                if isinstance(first_item, dict):
                    return str(first_item.get("value", "")).strip()
                return str(first_item).strip()
        return default

    @classmethod
    def _extract_first_any(cls, metadata_dict: dict, keys: list, default: str = "") -> str:
        """
        DE: Prüft mehrere alternative Feldnamen (inkl. Tippfehler-Varianten im Schema) der Reihe nach.
        EN: Checks multiple candidate metadata keys (including schema typo variants) in order.
        """
        for key in keys:
            val = cls._extract_first(metadata_dict, key, "")
            if val:
                return val
        return default

    @classmethod
    def extract_parent_application_uuid(cls, dspace_item_details: dict) -> str:
        """
        DE: Ermittelt die UUID der übergeordneten Application aus den konfigurierten Verknüpfungsfeldern.
        EN: Extracts the parent Application UUID from configured relation fields in DSpace-CRIS.
        """
        metadata_raw = dspace_item_details.get("metadata_raw", {})
        metadata = dspace_item_details.get("metadata", {})
        candidate_keys = DSPACE_PARENT_APP_FIELDS or [
            "veroFU.application",
            "dc.relation.project",
            "cris.relation.project",
            "oairecerif.fundingParent",
            "oairecerif.funding.application",
        ]

        for source in (metadata_raw, metadata):
            for key in candidate_keys:
                values = source.get(key) or []
                if isinstance(values, list) and len(values) > 0:
                    entry = values[0]
                    if isinstance(entry, dict):
                        auth = str(entry.get("authority", "")).strip()
                        if auth and len(auth) > 10:
                            return auth
                        val = str(entry.get("value", "")).strip()
                        if val and len(val) > 10:
                            return val
                    elif isinstance(entry, str):
                        s = entry.strip()
                        if len(s) > 10:
                            return s

        for source in (metadata_raw, metadata):
            for k, values in source.items():
                if "application" in k.lower() or "relation" in k.lower():
                    if isinstance(values, list) and len(values) > 0:
                        entry = values[0]
                        if isinstance(entry, dict):
                            auth = str(entry.get("authority", "")).strip()
                            if auth and len(auth) > 10:
                                return auth
                            val = str(entry.get("value", "")).strip()
                            if val and len(val) > 10:
                                return val
                        elif isinstance(entry, str) and len(entry.strip()) > 10:
                            return entry.strip()

        return ""

    @staticmethod
    def _extract_all(metadata_dict: dict, key: str) -> list:
        """DE: Extrahiert alle Werte eines wiederholbaren Feldes | EN: Extracts all values of a repeatable field."""
        key_lower = key.lower()
        for k, values in metadata_dict.items():
            if k.lower() == key_lower and isinstance(values, list):
                res = []
                for v in values:
                    if isinstance(v, dict):
                        val = str(v.get("value", "")).strip()
                        if val:
                            res.append(val)
                    else:
                        s = str(v).strip()
                        if s:
                            res.append(s)
                return res
        return []

    @classmethod
    def build_aktenplanzeichen(cls, dspace_item_details: dict) -> str:
        """
        DE: Erzeugt das dynamische Aktenplanzeichen (z. B. '11.01.0.2026') aus config.cfg-Präfix,
            Förderart und Startjahr.
        EN: Builds the dynamic file plan reference (e.g., '11.01.0.2026') from config.cfg prefix,
            funding type, and start year.
        """
        metadata = dspace_item_details.get("metadata", {})

        funding_type = (
            cls._extract_first(metadata, "veroAP.funding.type", "") or
            cls._extract_first(metadata, "veroFU.funding.type", "")
        ).lower()

        project_type = (
            cls._extract_first(metadata, "veroAP.project.type", "") or
            cls._extract_first(metadata, "veroFU.project.type", "")
        ).lower()

        title = cls._extract_first(metadata, "dc.title", "").lower()

        if "auftragsforschung" in funding_type or "auftragsforschung" in project_type:
            code = "1"
        elif "weiterbildung" in funding_type or "weiterbildung" in project_type or "weiterbildung" in title:
            code = "2"
        elif "erträge" in funding_type or "ertrag" in funding_type or "erträge" in title:
            code = "3"
        else:
            code = "0"

        funding_start = (
            cls._extract_first(metadata, "veroAP.funding.start", "") or
            cls._extract_first(metadata, "oairecerif.funding.startDate", "") or
            cls._extract_first(metadata, "dc.date.issued", "")
        )
        if len(funding_start) >= 4 and funding_start[:4].isdigit():
            year = funding_start[:4]
        else:
            year = "2026"

        prefix = str(DEFAULT_AKTENPLAN_PREFIX or "11.01").strip().rstrip(".")
        return f"{prefix}.{code}.{year}"

    @classmethod
    def detect_application_type(cls, dspace_item_details: dict) -> str:
        """
        DE: Bestimmt die Kategorie (FACULTY_1, FACULTY_2, FUNDING, OTHER) zuerst über
            die konfigurierten Sammlungs-Handles (config.cfg) und danach über Metadaten-Fallback.
        EN: Determines routing category (FACULTY_1, FACULTY_2, FUNDING, OTHER) primarily via
            configured collection handles (config.cfg) with metadata-based fallback.
        """
        metadata = dspace_item_details.get("metadata", {})
        collection_info = dspace_item_details.get("collection", {})
        collection_handle = str(collection_info.get("handle", "")).strip().lower()
        collection_name = str(collection_info.get("name", "")).strip().lower()
        title = cls._extract_first(metadata, "dc.title", "").lower()
        entity_type = cls._extract_first(metadata, "dspace.entity.type", "").lower()

        # 1. DE: Prüfung über konfigurierte Sammlungs-Handles | EN: Match configured collection handles
        if collection_handle:
            if collection_handle in DSPACE_HANDLES_FUNDING:
                return "FUNDING"
            if collection_handle in DSPACE_HANDLES_FACULTY_1:
                return "FACULTY_1"
            if collection_handle in DSPACE_HANDLES_FACULTY_2:
                return "FACULTY_2"
            if collection_handle in DSPACE_HANDLES_OTHER:
                return "OTHER"

        # 2. DE: Fallback über Entity-Typ und Metadatenfelder | EN: Fallback via entity type and metadata fields
        has_funding_marker = any(field in metadata for field in DSPACE_FUNDING_DETECTION_FIELDS)
        if entity_type == "funding" or has_funding_marker:
            return "FUNDING"

        fak_i = cls._extract_first(metadata, "veroAP.organizationUnit.FakI", "").lower()
        fak_ii = cls._extract_first(metadata, "veroAP.organizationUnit.FakII", "").lower()
        org_unit = cls._extract_first(metadata, "vero.OrgUnit", "").lower()
        project_type = cls._extract_first(metadata, "veroAP.project.type", "").lower()

        # Check Faculty II before Faculty I with word boundaries so "fakultät i"
        # cannot shadow "fakultät ii", and support Roman/Arabic numerals and variants.
        fak_ii_pattern = r"(?:fakultät|fakultaet|faculty)\s*(?:ii|2)\b"
        fak_i_pattern = r"(?:fakultät|fakultaet|faculty)\s*(?:i|1)\b"

        if re.search(fak_ii_pattern, collection_name, re.IGNORECASE):
            return "FACULTY_2"
        if re.search(fak_i_pattern, collection_name, re.IGNORECASE):
            return "FACULTY_1"

        if re.search(fak_ii_pattern, org_unit, re.IGNORECASE):
            return "FACULTY_2"
        if re.search(fak_i_pattern, org_unit, re.IGNORECASE):
            return "FACULTY_1"

        if fak_i:
            return "FACULTY_1"
        if fak_ii:
            return "FACULTY_2"

        if "funding" in collection_name or "förderung" in collection_name or "funding" in project_type or "drittmittel" in title:
            return "FUNDING"

        return "OTHER"

    @classmethod
    def extract_ds_fields(cls, dspace_item_details: dict, custom_status: str = None) -> dict:
        """
        DE: Extrahiert und normalisiert alle relevanten Metadaten aus DSpace-CRIS.
        EN: Extracts and normalizes all relevant metadata fields from DSpace-CRIS.
        """
        metadata = dspace_item_details.get("metadata", {})
        item_info = dspace_item_details.get("item_info", {})
        collection_info = dspace_item_details.get("collection", {})
        submitter_info = dspace_item_details.get("submitter", {})
        wf_item_id = dspace_item_details.get("workflow_item_id")

        provenance_list = cls._extract_all(metadata, "dc.description.provenance")
        submitted_steps_text = " | ".join(provenance_list) if provenance_list else ""

        app_type = cls.detect_application_type(dspace_item_details)
        type_cfg = cls.TYPE_CONFIG_MATRIX.get(app_type, cls.TYPE_CONFIG_MATRIX["OTHER"])
        dynamic_aktenplanzeichen = cls.build_aktenplanzeichen(dspace_item_details)

        is_funding = (app_type == "FUNDING")

        raw_fakultaet = (
            type_cfg["fakultaet_einrichtung"] or
            cls._extract_first(metadata, "cris.entity.faculty", "") or
            cls._extract_first(metadata, "veroAP.organizationUnit.FakI", "") or
            cls._extract_first(metadata, "veroAP.organizationUnit.FakII", "") or
            cls._extract_first(metadata, "vero.OrgUnit", "")
        )
        cleaned_fakultaet = cls.clean_faculty_name(raw_fakultaet)

        fields = {
            "app_type": app_type,
            "app_type_display": type_cfg["display_name"],
            "federfuehrende_oe": type_cfg["federfuehrende_oe"],
            "fakultaet_einrichtung": cleaned_fakultaet,
            "aktenplanzeichen": dynamic_aktenplanzeichen,

            "vero_id": item_info.get("uuid") or str(wf_item_id),
            "workflow_item_id": str(wf_item_id),
            "collection_name": collection_info.get("name", ""),
            "collection_handle": collection_info.get("handle", ""),
            "submitter_email": submitter_info.get("email", ""),
            "vero_status": custom_status or cls.DEFAULT_VERO_STATUS,
            "submitted_steps": submitted_steps_text,
            "entity_type": cls._extract_first(metadata, "dspace.entity.type", "")
        }

        if is_funding:
            raw_start = cls._extract_first(metadata, "oairecerif.funding.startDate", "")
            raw_end = cls._extract_first(metadata, "oairecerif.funding.endDate", "")

            fields.update({
                "title": cls._extract_first(metadata, "dc.title", "Unbenannter Funding-Eintrag"),
                "acronym": cls._extract_first(metadata, "oairecerif.acronym", ""),
                "project_type": cls._extract_first(metadata, "veroFU.project.type", ""),
                "project_purpose": cls._extract_first(metadata, "veroFU.project.purpose", ""),
                "funding_start": cls.normalize_d3_date(raw_start, is_end_date=False),
                "funding_end": cls.normalize_d3_date(raw_end, is_end_date=True),

                "investigator": cls._extract_first(metadata, "veroFU.scientificLeader", ""),
                "org_unit": cls._extract_first(metadata, "vero.OrgUnit", ""),
                "institut": cls._extract_first(metadata, "vero.institut", ""),
                "coordinator": cls._extract_first(metadata, "crisfund.leadorganizations", ""),

                "funding_type": cls._extract_first(metadata, "veroFU.funding.type", ""),
                "funding_type_openaire": cls._extract_first(metadata, "dc.type", ""),
                "funding_funder": cls._extract_first(metadata, "oairecerif.funder", ""),
                "funding_funder_free": cls._extract_first(metadata, "veroFU.funding.funderfree", ""),
                "funding_program": cls._extract_first(metadata, "oairecerif.fundingParent", ""),

                "amount_granted": cls._extract_first(metadata, "oairecerif.amount", ""),
                "amount_currency": cls._extract_first(metadata, "oairecerif.amount.currency", "euro"),
                "amount_received": cls._extract_first(metadata, "veroFU.amount.received", ""),
                "sap_internal_id": cls._extract_first(metadata, "oairecerif.internalid", ""),

                "res_research_data": cls._extract_first_any(
                    metadata, ["veroFU.resources.researchData", "veroFU.resources.reseachData"]
                ),
                "res_pub_costs": cls._extract_first(metadata, "veroFU.resources.publicationcosts", ""),
                "res_openaccess": cls._extract_first(metadata, "veroFU.resources.openaccess", ""),
                "res_overhead": cls._extract_first(metadata, "veroFU.resources.overhead", ""),
                "funding_contrib_vec": cls._extract_first(metadata, "veroFU.funding.contributionVec", ""),
                "typevec_contribution": cls._extract_first(metadata, "veroFU.resources.TypevecContribution", ""),
                "daad_persons": cls._extract_first(metadata, "veroFU.daad", ""),

                "funding_identifier": cls._extract_first(metadata, "oairecerif.funding.identifier", ""),
                "dfg_geschaeftszeichen": cls._extract_first(metadata, "veroFU.identifier.dfgGeschaeftszeichen", ""),
                "dfg_projektnummer": cls._extract_first(metadata, "veroFU.identifier.dfgProjektnummer", ""),

                "oa_mandate": cls._extract_first(metadata, "oairecerif.oamandate", ""),
                "oa_mandate_url": cls._extract_first(metadata, "oairecerif.oamandate.url", ""),
                "embargo_lift": cls._extract_first(metadata, "veroFU.embargo.lift", ""),
            })
        else:
            raw_start = cls._extract_first(metadata, "veroAP.funding.start", "")
            raw_end = cls._extract_first(metadata, "veroAP.funding.end", "")

            fields.update({
                "title": cls._extract_first(metadata, "dc.title", "Unbenannter Antrag"),
                "acronym": cls._extract_first(metadata, "veroAP.acronym", ""),
                "project_type": cls._extract_first(metadata, "veroAP.project.type", ""),
                "project_purpose": cls._extract_first(metadata, "veroAP.project.purpose", ""),
                "funding_start": cls.normalize_d3_date(raw_start, is_end_date=False),
                "funding_end": cls.normalize_d3_date(raw_end, is_end_date=True),

                "fak_i_unit": cls._extract_first(metadata, "veroAP.organizationUnit.FakI", ""),
                "fak_ii_unit": cls._extract_first(metadata, "veroAP.organizationUnit.FakII", ""),
                "ou_unit": cls._extract_first(metadata, "veroAP.organizationUnit.OU", ""),
                "org_unit": cls._extract_first(metadata, "vero.OrgUnit", ""),
                "institut": cls._extract_first(metadata, "vero.institut", ""),
                "investigator": cls._extract_first(metadata, "crispj.investigator", ""),
                "contact_person": cls._extract_first(metadata, "veroAP.person.contact", ""),
                "contact_email": cls._extract_first(metadata, "veroAP.email.contact", ""),
                "cooperation_org_unit": cls._extract_first(metadata, "veroAP.cooperation.organizationUnit", ""),
                "institute_alt": cls._extract_first(metadata, "veroAP.institute", ""),
                "cooperation_person": cls._extract_first_any(
                    metadata, ["veroAP.cooperation.person", "veroAP.cooperatiuon.person"]
                ),
                "cooperation_extern": cls._extract_first(metadata, "veroAP.cooperation.extern", ""),
                "lead": cls._extract_first(metadata, "veroAP.lead", ""),
                "inst_name_lead": cls._extract_first(metadata, "veroAP.instNameLead", ""),
                "consulting_researchdata": cls._extract_first(metadata, "veroAP.consulting.researchdata", ""),

                "research_subject": cls._extract_first(metadata, "veroAP.research.subject", ""),
                "crosssection_subject": cls._extract_first(metadata, "veroAP.crosssection.subject", "") or cls._extract_first(metadata, "veroAP.research.subject", ""),
                "subject_other": cls._extract_first(metadata, "veroAP.subject.other", ""),
                "abstract": cls._extract_first(metadata, "veroAP.abstract", ""),
                "personell_health_data": cls._extract_first_any(
                    metadata, ["veroAP.personellhealthData", "veroAP.personellhelathData"]
                ),

                "funding_type": cls._extract_first(metadata, "veroAP.funding.type", ""),
                "funding_funder": cls._extract_first(metadata, "veroAP.funding.funderlist", ""),
                "funding_funder_free": cls._extract_first(metadata, "veroAP.funding.funderfree", ""),
                "funding_program": cls._extract_first(metadata, "veroAP.funding.programm", ""),
                "stage_deadline": cls._extract_first(metadata, "veroAP.stage.deadline", ""),

                "resources_staff": cls._extract_first(metadata, "veroAP.resources.staff", ""),
                "hr_explained": cls._extract_first(metadata, "veroAP.HRexplained", ""),
                "resources_material": cls._extract_first(metadata, "veroAP.resources.material", ""),
                "resources_subcontracting": cls._extract_first(metadata, "veroAP.resources.subcontracting", ""),
                "resources_research_data": cls._extract_first_any(
                    metadata, ["veroAP.resources.researchData", "veroAP.resources.reseachData"]
                ),
                "resources_pub_costs": cls._extract_first(metadata, "veroAP.resources.publicationcosts", ""),
                "resources_openaccess": cls._extract_first(metadata, "veroAP.resources.openaccess", ""),
                "resources_overhead": cls._extract_first(metadata, "veroAP.resources.overhead", ""),
                "funding_amount": cls._extract_first(metadata, "veroAP.fundingAmount", ""),
                "funding_contrib_vec": cls._extract_first(metadata, "veroAP.funding.contributionVec", ""),
                "hr_resources_vec": cls._extract_first(metadata, "veroAP.hrResourcesVec", ""),
                "resources_contrib_vec": cls._extract_first(metadata, "veroAP.resources.contributionVec", ""),
                "complementary_resources": cls._extract_first(metadata, "veroAP.complementaryressources", ""),
                "daad": cls._extract_first(metadata, "veroAP.daad", ""),
                "research_results": cls._extract_first(metadata, "veroAP.researchResults", ""),
                "project_requirements": cls._extract_first(metadata, "veroAP.projectrequirements", ""),
                "explication_requirements": cls._extract_first(metadata, "veroAP.explication.projectrequirements", ""),
                "capacities": cls._extract_first(metadata, "veroAP.capacities", ""),
                "capacities_explanation": cls._extract_first(metadata, "veroAP.capacitiesExplanation", ""),
                "facilities": cls._extract_first(metadata, "veroAP.facilities", ""),
                "firmation": cls._extract_first(metadata, "veroAP.firmation", ""),
                "consent_data": cls._extract_first(metadata, "veroAP.consent.data", ""),
            })

        return fields

    @classmethod
    def map_dspace_item_to_d3_akte_payload(cls, dspace_item_details: dict, repo_id: str,
                                           custom_status: str = None) -> dict:
        """
        DE: Erstellt die JSON-Payload zur Anlage einer Drittmittelakte (ADRIT) in d.3 DMS
            unter Verwendung der konfigurierten Feld-IDs aus [D3_FIELDS].
        EN: Builds the JSON payload for creating a third-party funding dossier (ADRIT) in d.3 DMS
            using field IDs configured under [D3_FIELDS].
        """
        if not dspace_item_details:
            return None

        ds_fields = cls.extract_ds_fields(dspace_item_details, custom_status)
        is_funding = (ds_fields["app_type"] == "FUNDING")

        properties = [
            {"key": str(D3_FIELD_AKTENTITEL), "values": [cls._truncate_for_d3(ds_fields["vero_id"])]},
            {"key": str(D3_FIELD_AKTENPLANZEICHEN), "values": [ds_fields["aktenplanzeichen"]]},
            {"key": str(D3_FIELD_ZDA), "values": [cls.DEFAULT_ZDA]},
            {"key": str(D3_FIELD_AUSSONDERUNG), "values": [cls.DEFAULT_AUSSONDERUNG]},
            {"key": str(D3_FIELD_AUFBEWAHRUNGSFRIST), "values": [cls.DEFAULT_AUFBEWAHRUNGSFRIST]},
            {"key": str(D3_FIELD_FEDERFUEHRENDE_OE), "values": [ds_fields["federfuehrende_oe"]]},
            {"key": str(D3_FIELD_FAKULTAET_EINRICHTUNG), "values": [cls._truncate_for_d3(ds_fields["fakultaet_einrichtung"])]},
            {"key": str(D3_FIELD_VERO_ID), "values": [cls._truncate_for_d3(ds_fields["vero_id"])]},
            {"key": str(D3_FIELD_VERO_STATUS), "values": [cls._truncate_for_d3(ds_fields["vero_status"])]},
        ]

        if is_funding:
            optional_fields = [
                (str(D3_FIELD_PROJEKT_TITEL), ds_fields["title"]),
                (str(D3_FIELD_PROJEKTLEITUNG), ds_fields["investigator"]),
                (str(D3_FIELD_FOERDERSUMME), cls.clean_d3_amount(ds_fields["amount_granted"])),
                (str(D3_FIELD_FOERDERMITTELGEBER), ds_fields["funding_funder"]),
                (str(D3_FIELD_PROJEKTSTART), ds_fields["funding_start"]),
                (str(D3_FIELD_PROJEKTENDE), ds_fields["funding_end"]),
                (str(D3_FIELD_ANSPRECHPERSON_ODER_OE), ds_fields["org_unit"]),
                (str(D3_FIELD_FRIST_ODER_KENNZEICHEN), ds_fields["funding_identifier"]),
            ]
        else:
            optional_fields = [
                (str(D3_FIELD_PROJEKT_TITEL), ds_fields["title"]),
                (str(D3_FIELD_PROJEKTLEITUNG), ds_fields["investigator"]),
                (str(D3_FIELD_FOERDERSUMME), cls.clean_d3_amount(ds_fields["funding_amount"])),
                (str(D3_FIELD_FOERDERMITTELGEBER), ds_fields["funding_funder"]),
                (str(D3_FIELD_PROJEKTSTART), ds_fields["funding_start"]),
                (str(D3_FIELD_PROJEKTENDE), ds_fields["funding_end"]),
                (str(D3_FIELD_ANSPRECHPERSON_ODER_OE), ds_fields["contact_person"]),
                (str(D3_FIELD_FRIST_ODER_KENNZEICHEN), ds_fields["stage_deadline"]),
            ]

        for d3_key, ds_value in optional_fields:
            clean_val = cls._truncate_for_d3(ds_value)
            if clean_val:
                properties.append({"key": d3_key, "values": [clean_val]})

        return {
            "sourceId": f"/dms/r/{repo_id}/source",
            "sourceCategory": D3_CATEGORY_AKTE,
            "sourceProperties": {
                "properties": properties
            }
        }

    @classmethod
    def get_pdf_report_data(cls, dspace_item_details: dict) -> list:
        """
        DE: Erstellt die gruppierte Datenstruktur für den PDF-Generator (Meldebogen / Antragsanmeldung).
        EN: Builds the grouped data structure for the PDF report generator (Meldebogen / Antragsanmeldung).
        """
        ds = cls.extract_ds_fields(dspace_item_details)
        app_type = ds["app_type"]
        is_funding = (app_type == "FUNDING")

        if is_funding:
            return [
                {
                    "group_name": "0 - Typ der Förderanzeige",
                    "fields": [
                        {"label": "Kategorie / Typ", "value": ds["app_type_display"]},
                        {"label": "Federführende OE", "value": ds["federfuehrende_oe"]},
                        {"label": "Aktenplanzeichen", "value": ds["aktenplanzeichen"]}
                    ]
                },
                {
                    "group_name": "1 - Allgemeine Projektdaten",
                    "fields": [
                        {"label": "Projektbezeichnung/Titel", "value": ds["title"]},
                        {"label": "Akronym", "value": ds["acronym"]},
                        {"label": "Projektform", "value": ds["project_type"]},
                        {"label": "Projektzweck", "value": ds["project_purpose"]},
                        {"label": "Projektstart / Start der Förderung", "value": ds["funding_start"]},
                        {"label": "Projektende / Ende der Förderung", "value": ds["funding_end"]}
                    ]
                },
                {
                    "group_name": "2 - Organisation & Verantwortlichkeiten",
                    "fields": [
                        {"label": "Wissenschaftliche Projektleitung", "value": ds["investigator"]},
                        {"label": "Organisationseinheit", "value": ds["org_unit"]},
                        {"label": "Institut", "value": ds["institut"]},
                        {"label": "Koordinierende Einrichtung", "value": ds["coordinator"]}
                    ]
                },
                {
                    "group_name": "3 - Förderdetails & Geldgeber",
                    "fields": [
                        {"label": "Art der Förderung", "value": ds["funding_type"]},
                        {"label": "Funding Type (OpenAIRE)", "value": ds["funding_type_openaire"]},
                        {"label": "Fördermittelgeber", "value": ds["funding_funder"]},
                        {"label": "Fördermittelgeber Freitext", "value": ds["funding_funder_free"]},
                        {"label": "Programm / Förderlinie", "value": ds["funding_program"]}
                    ]
                },
                {
                    "group_name": "4 - Bewilligte Mittel & Ressourcen",
                    "fields": [
                        {"label": "Bewilligte Fördersumme", "value": f"{ds['amount_granted']} {ds['amount_currency']}"},
                        {"label": "Erhaltene Fördersumme", "value": ds["amount_received"]},
                        {"label": "SAP-Finanzstelle / Innenauftrag", "value": ds["sap_internal_id"]},
                        {"label": "Bewilligte FDM-Mittel", "value": ds["res_research_data"]},
                        {"label": "Bewilligte Publikationskosten", "value": ds["res_pub_costs"]},
                        {"label": "davon Open Access Kosten", "value": ds["res_openaccess"]},
                        {"label": "Bewilligte Projektpauschale", "value": ds["res_overhead"]},
                        {"label": "Eigenanteil Universität Vechta", "value": ds["funding_contrib_vec"]},
                        {"label": "Zeitaufschreibung / SAP-Nr.", "value": ds["typevec_contribution"]},
                        {"label": "DAAD Personen", "value": ds["daad_persons"]}
                    ]
                },
                {
                    "group_name": "5 - Kennzeichen & Identifikatoren",
                    "fields": [
                        {"label": "Förderkennzeichen", "value": ds["funding_identifier"]},
                        {"label": "DFG-Geschäftszeichen", "value": ds["dfg_geschaeftszeichen"]},
                        {"label": "DFG-Projektnummer", "value": ds["dfg_projektnummer"]}
                    ]
                },
                {
                    "group_name": "6 - Open Access & Compliance",
                    "fields": [
                        {"label": "Open Access-Regelung", "value": ds["oa_mandate"]},
                        {"label": "URL der OA-Policy", "value": ds["oa_mandate_url"]},
                        {"label": "Embargo gilt bis", "value": ds["embargo_lift"]}
                    ]
                }
            ]
        else:
            if app_type == "FACULTY_1":
                faculty_label = "Fakultät I"
                faculty_value = ds["fak_i_unit"] or ds["org_unit"]
            elif app_type == "FACULTY_2":
                faculty_label = "Fakultät II"
                faculty_value = ds["fak_ii_unit"] or ds["org_unit"]
            else:
                faculty_label = "Zentrale Einrichtung / Sonstige (OZ)"
                faculty_value = ds["ou_unit"] or ds["org_unit"]

            return [
                {
                    "group_name": "0 - Typ der Antragsanmeldung",
                    "fields": [
                        {"label": "Kategorie / Typ", "value": ds["app_type_display"]},
                        {"label": "Federführende OE", "value": ds["federfuehrende_oe"]},
                        {"label": "Aktenplanzeichen", "value": ds["aktenplanzeichen"]}
                    ]
                },
                {
                    "group_name": "1 - Allgemeine Informationen",
                    "fields": [
                        {"label": "Projektbezeichnung/Titel", "value": ds["title"]},
                        {"label": "Akronym", "value": ds["acronym"]},
                        {"label": "Projektform", "value": ds["project_type"]},
                        {"label": "Projektzweck", "value": ds["project_purpose"]},
                        {"label": "(Geplanter) Projektstart/ Start der Förderung", "value": ds["funding_start"]},
                        {"label": "(Geplantes) Projektende/ Ende der Förderung", "value": ds["funding_end"]}
                    ]
                },
                {
                    "group_name": "2 - Organisatorische Informationen",
                    "fields": [
                        {"label": faculty_label, "value": faculty_value},
                        {"label": "Zuordnung zur Organisationseinheit", "value": ds["org_unit"]},
                        {"label": "Institut", "value": ds["institut"]},
                        {"label": "Wissenschaftliche Projektleitung", "value": ds["investigator"]},
                        {"label": "(Weitere) Ansprechperson", "value": ds["contact_person"]},
                        {"label": "E-Mail Kontaktadresse", "value": ds["contact_email"]},
                        {"label": "Kooperationsinstitutionen im Haus (intern)", "value": ds["cooperation_org_unit"]},
                        {"label": "Kooperierende Institute", "value": ds["institute_alt"]},
                        {"label": "Kooperationspartner*innen im Haus (intern)", "value": ds["cooperation_person"]},
                        {"label": "weitere antragstellende Institutionen oder Kooperationspartner (extern)",
                         "value": ds["cooperation_extern"]},
                        {"label": "Koordination bei Verbundprojekten", "value": ds["lead"]},
                        {"label": "Name koordinierende Einrichtung bei Verbundprojekten",
                         "value": ds["inst_name_lead"]},
                        {"label": "FDM Beratung", "value": ds["consulting_researchdata"]}
                    ]
                },
                {
                    "group_name": "3 - Inhaltliche Beschreibung",
                    "fields": [
                        {"label": "Forschungsschwerpunkt", "value": ds["research_subject"]},
                        {"label": "Querschnittsthema", "value": ds["crosssection_subject"]},
                        {"label": "Anderer Schwerpunkt/ weiteres Thema oder Fachgebiet", "value": ds["subject_other"]},
                        {"label": "Projektbeschreibung", "value": ds["abstract"]},
                        {"label": "Erhebung personen- oder gesundheitsbezogene Daten",
                         "value": ds["personell_health_data"]}
                    ]
                },
                {
                    "group_name": "4 - Informationen zur Beantragung",
                    "fields": [
                        {"label": "Typ/Art der Förderung", "value": ds["funding_type"]},
                        {"label": "Fördermittelgeber", "value": ds["funding_funder"]},
                        {"label": "Fördermittelgeber Freitext", "value": ds["funding_funder_free"]},
                        {"label": "Programm/Förderlinie", "value": ds["funding_program"]},
                        {"label": "Ende der Einreichungsfrist", "value": ds["stage_deadline"]}
                    ]
                },
                {
                    "group_name": "5 - Budgetplan",
                    "fields": [
                        {"label": "Beantragte Personalmittel", "value": ds["resources_staff"]},
                        {"label": "Erläuterungen zum geplanten Personal", "value": ds["hr_explained"]},
                        {"label": "Beantragte Sachmittel", "value": ds["resources_material"]},
                        {"label": "davon beantragte Kosten für Unteraufträge", "value": ds["resources_subcontracting"]},
                        {"label": "davon beantragte FDM-Mittel", "value": ds["resources_research_data"]},
                        {"label": "davon beantragte Publikationskosten", "value": ds["resources_pub_costs"]},
                        {"label": "davon beantragte Open Access Kosten", "value": ds["resources_openaccess"]},
                        {"label": "Beantragte Projektpauschale", "value": ds["resources_overhead"]},
                        {"label": "Antragssumme", "value": ds["funding_amount"]},
                        {"label": "Einzubringender Eigenanteil der Universität Vechta",
                         "value": ds["funding_contrib_vec"]},
                        {"label": "Eigenanteil Haushaltspersonal durch Zeitaufschreibung",
                         "value": ds["hr_resources_vec"]},
                        {"label": "Eigenleistung durch Haushaltsmittel mit entsprechender SAP-Nr.",
                         "value": ds["resources_contrib_vec"]},
                        {"label": "Eigenleistung durch komplementäre Drittmittel mit entsprechender SAP-Nr.",
                         "value": ds["complementary_resources"]},
                        {"label": "DAAD Personen", "value": ds["daad"]},
                        {"label": "Ergebnisse der Forschung / Auflagen für Forschungsergebnisse",
                         "value": ds["research_results"]},
                        {"label": "Projektauflagen", "value": ds["project_requirements"]},
                        {"label": "Erläuterungen der Auflagen", "value": ds["explication_requirements"]},
                        {"label": "Kapazitäre Auswirkungen", "value": ds["capacities"]},
                        {"label": "Erläuterung der Lehrbeeinflussung", "value": ds["capacities_explanation"]},
                        {"label": "Benötigte Arbeitsplätze bei Genehmigung", "value": ds["facilities"]},
                        {"label": "Rechtsverbindliche Unterschrift", "value": ds["firmation"]},
                        {"label": "Einverständnis Datenverarbeitung", "value": ds["consent_data"]}
                    ]
                },
                {
                    "group_name": "6 - Status der Antragsanmeldung",
                    "fields": [
                        {"label": "Antragsstatus", "value": ds["vero_status"]}
                    ]
                }
            ]