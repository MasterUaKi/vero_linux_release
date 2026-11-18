# ==============================================================================
# File Name:   dspace_scan_pool_details.py
# Version:     2.0.0
# Date:        2026-11-18
# Author:      Oleh Riabtsev / AI Assistant
# Description: DE: Scanner für nicht zugewiesene (pooltasks) und übernommene
#                  (claimedtasks) Workflow-Aufgaben in der DSpace 7/8/9 REST API.
#                  Unterstützt OIDC / Personal Access Token (BOT_TOKEN) sowie
#                  klassische E-Mail/Passwort-Authentifizierung.
#              EN: Scanner for both unclaimed (pooltasks) and claimed (claimedtasks)
#                  workflow items in DSpace 7/8/9 REST API.
#                  Supports native OIDC / Personal Access Token (BOT_TOKEN)
#                  authentication alongside legacy email/password login.
# ==============================================================================

import logging
import time
from datetime import datetime
import requests

from config_loader import (
    DSPACE_BASE_URL as BASE_URL,
    BOT_EMAIL,
    BOT_PASSWORD,
    BOT_TOKEN,
    DSPACE_REQUEST_DELAY
)
from i18n import t

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s'
)


class DSpacePoolScanner:
    def __init__(self, base_url=None):
        self.base_url = (base_url or BASE_URL).rstrip('/')
        self.session = requests.Session()
        self.token = None
        self.user_uuid = None

    def _sync_xsrf_header(self, response=None):
        """
        DE: Synchronisiert das X-XSRF-TOKEN aus Antwort-Headern oder Session-Cookies.
        EN: Synchronizes the X-XSRF-TOKEN header from response headers or session cookies.
        """
        if response is not None:
            hdr_token = response.headers.get("DSPACE-XSRF-TOKEN")
            if hdr_token:
                self.session.headers.update({"X-XSRF-TOKEN": hdr_token})
                return
        xsrf_cookie = self.session.cookies.get("DSPACE-XSRF-COOKIE")
        if xsrf_cookie:
            self.session.headers.update({"X-XSRF-TOKEN": xsrf_cookie})

    def login(self, email=None, password=None, token=None):
        """
        DE: 1. Authentifizierung, Token-Abruf und Ermittlung der Benutzer-UUID.
               Wenn bot_token in config.cfg gesetzt ist, wird Bearer-Auth verwendet.
        EN: 1. Authentication, token retrieval, and user UUID resolution.
               If bot_token is set in config.cfg, Bearer auth is used without /authn/login.
        """
        email = email or BOT_EMAIL
        password = password or BOT_PASSWORD
        active_token = (token or BOT_TOKEN or "").strip()

        logging.info(t("AUTH_DSPACE_STEP1"))
        status_url = f"{self.base_url}/authn/status?embed=eperson"

        if active_token:
            bearer_val = active_token if active_token.lower().startswith("bearer ") else f"Bearer {active_token}"
            self.token = bearer_val
            self.session.headers.update({"Authorization": self.token})
        else:
            time.sleep(DSPACE_REQUEST_DELAY)
            init_resp = self.session.get(status_url)
            self._sync_xsrf_header(init_resp)

            login_url = f"{self.base_url}/authn/login"
            time.sleep(DSPACE_REQUEST_DELAY)
            response = self.session.post(
                login_url,
                data={"user": email, "password": password}
            )

            if response.status_code != 200:
                logging.error(
                    f"DE: Authentifizierungsfehler! Code: {response.status_code}, Text: {response.text} | "
                    f"EN: Authentication error! Code: {response.status_code}, Text: {response.text}"
                )
                return False

            auth_header = response.headers.get("Authorization")
            if not auth_header:
                logging.error(
                    "DE: Authorization-Header fehlt in der Serverantwort! | "
                    "EN: Authorization header is missing in the server response!"
                )
                return False

            self.token = auth_header
            self.session.headers.update({"Authorization": self.token})
            self._sync_xsrf_header(response)

        time.sleep(DSPACE_REQUEST_DELAY)
        status_resp = self.session.get(status_url)
        self._sync_xsrf_header(status_resp)

        if status_resp.status_code == 200:
            status_data = status_resp.json()
            if status_data.get("authenticated"):
                embedded = status_data.get("_embedded", {})
                eperson = embedded.get("eperson") or embedded.get("ePerson") or {}
                self.user_uuid = eperson.get("id")

                if not self.user_uuid:
                    eperson_href = status_data.get("_links", {}).get("eperson", {}).get("href", "")
                    if eperson_href:
                        self.user_uuid = eperson_href.rstrip('/').split('/')[-1]

                logging.info(t("AUTH_DSPACE_SUCCESS", user_uuid=self.user_uuid))
                return True

        logging.error(
            "DE: Sitzung konnte nicht bestätigt oder Benutzer-UUID nicht ermittelt werden! | "
            "EN: Failed to verify session or extract user UUID!"
        )
        return False

    def _safe_get_link_data(self, links_dict, key):
        """
        DE: Ruft verknüpfte HAL-Ressourcen sicher über _links ab.
        EN: Safely fetches linked HAL resources via _links.
        """
        href = links_dict.get(key, {}).get("href")
        if href:
            time.sleep(DSPACE_REQUEST_DELAY)
            resp = self.session.get(href)
            if resp.status_code == 200:
                return resp.json()
        return {}

    def extract_workflow_item_details(self, wf_item_id):
        """
        DE: 2. Vollständige Erfassung aller Metadaten und Dateien eines WorkflowItems.
        EN: 2. Detailed assembly of metadata and bitstreams for a single WorkflowItem.
        """
        url = f"{self.base_url}/workflow/workflowitems/{wf_item_id}?embed=item,collection,submitter"

        time.sleep(DSPACE_REQUEST_DELAY)
        response = self.session.get(url)

        if response.status_code != 200:
            logging.error(
                f"DE: Fehler beim Abrufen von WorkflowItem ID={wf_item_id}! Code: {response.status_code} | "
                f"EN: Error retrieving WorkflowItem ID={wf_item_id}! Code: {response.status_code}"
            )
            return None

        wf_data = response.json()
        embedded = wf_data.get("_embedded") or {}
        links = wf_data.get("_links") or {}

        item_data = embedded.get("item") or self._safe_get_link_data(links, "item")
        collection_data = embedded.get("collection") or self._safe_get_link_data(links, "collection")
        submitter_data = embedded.get("submitter") or self._safe_get_link_data(links, "submitter")

        item_uuid = item_data.get("id") or item_data.get("uuid")

        raw_metadata = item_data.get("metadata") or {}
        formatted_metadata = {}
        for field_name, entries in raw_metadata.items():
            if isinstance(entries, list):
                values = [entry.get("value") for entry in entries if isinstance(entry, dict) and "value" in entry]
                formatted_metadata[field_name] = values

        files_info = []
        item_links = item_data.get("_links") or {}
        bitstreams_href = item_links.get("bitstreams", {}).get("href")

        if bitstreams_href:
            time.sleep(DSPACE_REQUEST_DELAY)
            bit_resp = self.session.get(bitstreams_href)
            if bit_resp.status_code == 200:
                bit_data = bit_resp.json()
                bitstreams = (bit_data.get("_embedded") or {}).get("bitstreams") or []
                for b in bitstreams:
                    files_info.append({
                        "id": b.get("id"),
                        "name": b.get("name"),
                        "size_bytes": b.get("sizeBytes"),
                        "mime_type": (b.get("format") or {}).get("mimetype"),
                        "download_url": (b.get("_links") or {}).get("content", {}).get("href")
                    })

        return {
            "workflow_item_id": wf_item_id,
            "step": wf_data.get("step"),
            "sections": wf_data.get("sections"),
            "collection": {
                "id": collection_data.get("id"),
                "name": collection_data.get("name"),
                "handle": collection_data.get("handle")
            },
            "submitter": {
                "id": submitter_data.get("id"),
                "email": submitter_data.get("email"),
                "name": submitter_data.get("name")
            },
            "item_info": {
                "uuid": item_uuid,
                "handle": item_data.get("handle"),
                "in_archive": item_data.get("inArchive"),
                "discoverable": item_data.get("discoverable"),
                "last_modified": item_data.get("lastModified")
            },
            "metadata": formatted_metadata,
            "metadata_raw": raw_metadata,
            "files": files_info
        }

    def scan_full_pool(self):
        """
        DE: 3. Scannen neuer nicht zugewiesener Aufgaben (pooltasks).
        EN: 3. Scanning of new unassigned tasks (pooltasks).
        """
        logging.info(t("STEP_2_POOL_SCAN"))

        if not self.user_uuid:
            logging.error(
                "DE: Benutzer-UUID fehlt! Abfrage abgebrochen. | "
                "EN: Missing user UUID! Request aborted."
            )
            return None

        url = f"{self.base_url}/workflow/pooltasks/search/findByUser?uuid={self.user_uuid}&embed=workflowitem"

        time.sleep(DSPACE_REQUEST_DELAY)
        response = self.session.get(url)

        if response.status_code != 200:
            logging.error(
                f"DE: Fehler beim Abrufen der Pool-Aufgaben! Code: {response.status_code} | "
                f"EN: Error retrieving pool tasks! Code: {response.status_code}"
            )
            return None

        data = response.json()
        pool_tasks = (data.get("_embedded") or {}).get("pooltasks") or []

        logging.info(t("POOL_TASKS_FOUND_COUNT", count=len(pool_tasks)))

        detailed_pool_results = []
        for task in pool_tasks:
            pooltask_id = task.get("id")
            step = task.get("step")

            wf_item = (task.get("_embedded") or {}).get("workflowitem") or {}
            wf_item_id = wf_item.get("id")

            if not wf_item_id:
                wf_href = (task.get("_links") or {}).get("workflowitem", {}).get("href", "")
                if wf_href:
                    wf_item_id = wf_href.rstrip('/').split('/')[-1]

            wf_details = self.extract_workflow_item_details(wf_item_id) if wf_item_id else None

            detailed_pool_results.append({
                "pooltask_id": pooltask_id,
                "pool_step": step,
                "workflow_item_details": wf_details
            })

        return {
            "scan_timestamp": datetime.now().isoformat(),
            "bot_user_uuid": self.user_uuid,
            "total_tasks_in_pool": len(detailed_pool_results),
            "pool_tasks": detailed_pool_results
        }

    def scan_claimed_tasks(self):
        """
        DE: 4. Scannen der bereits vom Bot übernommenen Aufgaben (claimedtasks).
        EN: 4. Scanning of tasks already claimed by the bot (claimedtasks).
        """
        logging.info(t("STEP_3_CLAIMED_SCAN"))

        if not self.user_uuid:
            return []

        url = f"{self.base_url}/workflow/claimedtasks/search/findByUser?uuid={self.user_uuid}&embed=workflowitem"

        time.sleep(DSPACE_REQUEST_DELAY)
        response = self.session.get(url)

        if response.status_code != 200:
            logging.error(
                f"DE: Fehler beim Abrufen von claimedtasks! Code: {response.status_code} | "
                f"EN: Error retrieving claimedtasks! Code: {response.status_code}"
            )
            return []

        data = response.json()
        claimed_tasks = (data.get("_embedded") or {}).get("claimedtasks") or []

        logging.info(t("CLAIMED_TASKS_FOUND_COUNT", count=len(claimed_tasks)))

        detailed_claimed_results = []
        for task in claimed_tasks:
            claimedtask_id = task.get("id")
            step = task.get("step")

            wf_item = (task.get("_embedded") or {}).get("workflowitem") or {}
            wf_item_id = wf_item.get("id")

            if not wf_item_id:
                wf_href = (task.get("_links") or {}).get("workflowitem", {}).get("href", "")
                if wf_href:
                    wf_item_id = wf_href.rstrip('/').split('/')[-1]

            wf_details = self.extract_workflow_item_details(wf_item_id) if wf_item_id else None

            detailed_claimed_results.append({
                "claimedtask_id": claimedtask_id,
                "step": step,
                "workflow_item_details": wf_details
            })

        return detailed_claimed_results

    def claim_pool_task(self, pooltask_id: str) -> bool:
        """
        DE: 5. Übernahme (Claim) einer Aufgabe aus dem allgemeinen DSpace-Pool durch den Bot.
        EN: 5. Claiming a task from the general DSpace pool on behalf of the bot.
        """
        url = f"{self.base_url}/workflow/claimedtasks"
        headers = {
            "Content-Type": "text/uri-list"
        }
        body = f"{self.base_url}/workflow/pooltasks/{pooltask_id}"

        try:
            time.sleep(DSPACE_REQUEST_DELAY)
            response = self.session.post(url, headers=headers, data=body)
            if response.status_code in [200, 201, 204]:
                logging.info(f"🤖 [DSpace] PoolTask ID={pooltask_id} CLAIMED SUCCESSFULLY / ERFOLGREICH ÜBERNOMMEN!")
                return True
            elif response.status_code == 422 or "already" in response.text.lower():
                logging.info(f"ℹ️ [DSpace] PoolTask ID={pooltask_id} already claimed / bereits übernommen.")
                return True
            else:
                logging.warning(
                    f"⚠️ [DSpace] Failed to claim / Übernahme fehlgeschlagen PoolTask ID={pooltask_id}: "
                    f"Code {response.status_code} - {response.text}"
                )
                return False
        except Exception as e:
            logging.error(f"[-] Exception claiming / Fehler bei Übernahme PoolTask ID={pooltask_id}: {str(e)}")
            return False

    def claim_task(self, pooltask_id: str) -> bool:
        """DE: Alias für claim_pool_task | EN: Alias for claim_pool_task."""
        return self.claim_pool_task(pooltask_id)

    def approve_claimed_task(self, claimedtask_id: str) -> bool:
        """
        DE: 6. Genehmigung (Approve) einer übernommenen Aufgabe in DSpace.
        EN: 6. Approving a claimed task in DSpace.
        """
        url = f"{self.base_url}/workflow/claimedtasks/{claimedtask_id}"
        data = {"submit_approve": "true"}
        try:
            time.sleep(DSPACE_REQUEST_DELAY)
            response = self.session.post(url, data=data)
            if response.status_code in [200, 201, 204]:
                logging.info(f"🎉 [DSpace] ClaimedTask ID={claimedtask_id} APPROVED SUCCESSFULLY / ERFOLGREICH GENEHMIGT!")
                return True
            else:
                logging.warning(
                    f"⚠️ [DSpace] Failed to approve / Genehmigung fehlgeschlagen ClaimedTask ID={claimedtask_id}: "
                    f"Code {response.status_code} - {response.text}"
                )
                return False
        except Exception as e:
            logging.error(f"[-] Exception approving / Fehler bei Genehmigung ClaimedTask ID={claimedtask_id}: {str(e)}")
            return False

    def reject_claimed_task(self, claimedtask_id: str, reason: str = "Abgelehnt durch Präsidium / Rejected by Presidential Board") -> bool:
        """
        DE: 7. Ablehnung (Reject) einer übernommenen Aufgabe in DSpace.
        EN: 7. Rejecting a claimed task in DSpace.
        """
        url = f"{self.base_url}/workflow/claimedtasks/{claimedtask_id}"
        data = {
            "submit_reject": "true",
            "reason": reason
        }
        try:
            time.sleep(DSPACE_REQUEST_DELAY)
            response = self.session.post(url, data=data)
            if response.status_code in [200, 201, 204]:
                logging.info(f"❌ [DSpace] ClaimedTask ID={claimedtask_id} REJECTED SUCCESSFULLY / ERFOLGREICH ABGELEHNT!")
                return True
            else:
                logging.warning(
                    f"⚠️ [DSpace] Failed to reject / Ablehnung fehlgeschlagen ClaimedTask ID={claimedtask_id}: "
                    f"Code {response.status_code} - {response.text}"
                )
                return False
        except Exception as e:
            logging.error(f"[-] Exception rejecting / Fehler bei Ablehnung ClaimedTask ID={claimedtask_id}: {str(e)}")
            return False

    def update_item_metadata_field(self, item_uuid: str, field_name: str, value) -> bool:
        """
        DE: 8. Aktualisierung eines Metadatenfeldes in DSpace per JSON PATCH (RFC 6902).
               Akzeptiert Einzelwerte (str) oder Wertelisten (list[str]).
        EN: 8. Updating an item metadata field in DSpace via JSON PATCH (RFC 6902).
               Accepts single string values (str) or lists of strings (list[str]).
        """
        if not item_uuid or not field_name or value is None:
            return False

        if isinstance(value, (list, tuple, set)):
            values_list = [str(v).strip() for v in value if str(v).strip()]
        else:
            val_str = str(value).strip()
            values_list = [val_str] if val_str else []

        if not values_list:
            return False

        url = f"{self.base_url}/core/items/{item_uuid}"
        xsrf_cookie = self.session.cookies.get("DSPACE-XSRF-COOKIE")

        headers = {
            "Content-Type": "application/json-patch+json"
        }
        if xsrf_cookie:
            headers["X-XSRF-TOKEN"] = xsrf_cookie

        payload_values = [
            {
                "value": v,
                "language": None,
                "authority": None,
                "confidence": -1
            }
            for v in values_list
        ]

        patch_replace = [
            {
                "op": "replace",
                "path": f"/metadata/{field_name}",
                "value": payload_values
            }
        ]

        try:
            time.sleep(DSPACE_REQUEST_DELAY)
            resp = self.session.patch(url, json=patch_replace, headers=headers)
            if resp.status_code in [200, 204]:
                logging.info(
                    f"✅ DE: DSpace-Metadaten aktualisiert / EN: DSpace metadata updated: "
                    f"[{field_name} = {values_list}] (UUID: {item_uuid})"
                )
                return True
            elif resp.status_code in [404, 422]:
                patch_add = [
                    {
                        "op": "add",
                        "path": f"/metadata/{field_name}",
                        "value": payload_values
                    }
                ]
                resp_add = self.session.patch(url, json=patch_add, headers=headers)
                if resp_add.status_code in [200, 204]:
                    logging.info(
                        f"✅ DE: DSpace-Metadaten hinzugefügt / EN: DSpace metadata added: "
                        f"[{field_name} = {values_list}] (UUID: {item_uuid})"
                    )
                    return True
                else:
                    logging.error(
                        f"[-] DE: DSpace PATCH (add) Fehler / EN: DSpace PATCH (add) error "
                        f"({resp_add.status_code}): {resp_add.text}"
                    )
                    return False
            else:
                logging.error(
                    f"[-] DE: DSpace PATCH (replace) Fehler / EN: DSpace PATCH (replace) error "
                    f"({resp.status_code}): {resp.text}"
                )
                return False
        except Exception as e:
            logging.error(
                f"[-] DE: Ausnahme beim Aktualisieren der DSpace-Metadaten / "
                f"EN: Exception while updating DSpace metadata: {e}"
            )
            return False