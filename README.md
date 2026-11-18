<!-- ========================================================================== -->
<!-- File Name:   README.md                                                     -->
<!-- Version:     4.23.0                                                        -->
<!-- Date:        2026-11-18                                                    -->
<!-- Author:      Oleh Riabtsev                                                 -->
<!-- Description: DE: Zweisprachiges Administrations-, Konfigurations- und      -->
<!--                  CI/CD-Handbuch (DE / EN) für den VeRO-Integrationsdienst. -->
<!--              EN: Bilingual (DE / EN) deployment, configuration, and CI/CD  -->
<!--                  operations guide for the VeRO Integration Service.        -->
<!-- ========================================================================== -->

# VeRO Integration Service (DSpace-CRIS ↔ d.3 DMS)

[🇩🇪 Deutsch](#-deutsche-version) | [🇬🇧 English](#-english-version)

---

## Repository-Struktur / Repository Structure

```text
/opt/vero-integration/
├── app/                                        # Produktionsmodule / Production modules
│   ├── config_loader.py                        # Konfigurations-Loader (v1.6.0) / Config loader (v1.6.0)
│   ├── config.cfg                              # Aktive Konfiguration (nicht in Git) / Active config (gitignored)
│   ├── d3_api_client.py                        # d.3 DMS REST-API-Client (v3.0.0) / d.3 REST API client (v3.0.0)
│   ├── d3_dspace_status_checker.py             # Status- & SAP-Prüfung (v2.16.0) / Status & SAP checker (v2.16.0)
│   ├── dspace_pool_pdf_batch_processor_input.py # Hauptdienst-Daemon (v4.23.0) / Main daemon entrypoint (v4.23.0)
│   ├── dspace_scan_pool_details.py             # DSpace-Pool-Scanner (v2.0.0) / DSpace pool scanner (v2.0.0)
│   ├── dspace_to_d3_mapper.py                  # Feld-Mapping DSpace -> d.3 (v3.6.0) / Metadata mapper (v3.6.0)
│   ├── generate_pdf_report.py                  # PDF-Meldebogen-Generator (v1.4.0) / PDF report generator (v1.4.0)
│   ├── i18n.py                                 # Mehrsprachigkeit (DE/EN/RU) / Localization (DE/EN/RU)
│   └── requirements.txt                        # Python-Abhängigkeiten (Python 3.10+) / Python dependencies
├── generated_pdf_meldebogen/                   # Ausgabepuffer für PDFs / Generated PDF buffer
├── logs/                                       # Rotierende Dienstprotokolle / Rotating service logs
├── .venv/                                      # Isolierte Python-Umgebung / Isolated Python venv
├── config.cfg.template                         # Bereinigte Konfigurationsvorlage / Sanitized config template
├── install.sh                                  # Linux-Installationsskript (v1.2.0) / Linux installer (v1.2.0)
├── vero-integration.service                    # systemd-Unit-Datei / systemd service unit
└── README.md                                   # Administrationshandbuch (DE/EN) / Admin guide (DE/EN)
```

---

## 🇩🇪 Deutsche Version

Hintergrunddienst (Daemon) zur automatisierten bidirektionalen Synchronisation zwischen **DSpace-CRIS (VeRO)** und **d.3 DMS**. Der Dienst überwacht Workflow-Warteschlangen (`pooltasks` / `claimedtasks`), erzeugt PDF-Meldebögen gemäß Corporate Design der Universität Vechta, legt Drittmittelakten (`ADRIT`) in d.3 DMS an und gleicht Freigabestatus sowie SAP-Kennungen (*Fonds* und *Finanzstelle* im wiederholbaren CERIF-Feld `oairecerif.internalid`) für **Application**- (Anträge) und **Funding**-Objekte (Bewilligungen) ab.

### 1. Vorbereitung in DSpace-CRIS (VeRO)

#### 1.1. Dienstkonto (EPerson) und Authentifizierung (Test vs. Produktion)
* **Testserver (`http://vero-test.uni-vechta.de`):**
  1. Öffnen Sie **Access Control** → **EPeople** → **Add EPerson**.
  2. Legen Sie das Dienstkonto an (`Can Log In = True`, `Require Certificate = False`) und vergeben Sie über **Set Password** ein Kennwort.
  3. Hinterlegen Sie `bot_email` und `bot_password` in `config.cfg` (lassen Sie `bot_token` leer).
* **Produktionsserver mit OIDC / Shibboleth (`https://vero.uni-vechta.de`):**
  1. Da auf dem Produktivsystem die lokale Passwortanmeldung deaktiviert ist, erzeugen Sie für das Bot-Konto in DSpace 9 unter **Profil → Personal access token** ein langlebiges JWT-Token (`machine: true`).
  2. Tragen Sie dieses Token unter `[DSPACE]` in `bot_token = <JWT_TOKEN>` ein. Sobald `bot_token` gesetzt ist, verwendet der Scanner automatisch `Authorization: Bearer <token>` ohne Aufruf von `/authn/login`.

#### 1.2. XML-Workflow-Konfiguration (`[dspace]/config/spring/api/workflow.xml`)
Der Integrationsschritt `externalApprovalStep` läuft nach den internen Prüfschritten und unmittelbar vor der Archivierung (`checkcorrectionstep`):

1. Verknüpfen Sie die Sammlungs-Handles in `XmlWorkflowFactoryImpl` mit `customExternalWorkflow`:
   ```xml
   <bean class="org.dspace.xmlworkflow.XmlWorkflowFactoryImpl">
       <property name="workflowMapping">
           <util:map>
               <entry key="defaultWorkflow" value-ref="defaultWorkflow"/>
               <!-- TEST-Server Handles (vero-test.uni-vechta.de) -->
               <entry key="123456789/22" value-ref="customExternalWorkflow"/> <!-- Application Faculty 1 -->
               <entry key="123456789/25" value-ref="customExternalWorkflow"/> <!-- Application Faculty 2 -->
               <entry key="123456789/26" value-ref="customExternalWorkflow"/> <!-- Application Other -->
               <entry key="123456789/4"  value-ref="customExternalWorkflow"/> <!-- Funding -->

               <!-- PRODUKTIONS-Server Handles (vero.uni-vechta.de):
               <entry key="123456789/43" value-ref="customExternalWorkflow"/> Applications TEST
               <entry key="123456789/69" value-ref="customExternalWorkflow"/> Fakultät I
               <entry key="123456789/70" value-ref="customExternalWorkflow"/> Fakultät II
               <entry key="123456789/68" value-ref="customExternalWorkflow"/> Andere Einrichtungen
               <entry key="123456789/48" value-ref="customExternalWorkflow"/> Förderungen
               -->
           </util:map>
       </property>
   </bean>
   ```
2. Registrieren Sie die Rolle `externalApprovalRole` und den Schritt `externalApprovalStep`:
   ```xml
   <bean id="externalApprovalRole" class="org.dspace.xmlworkflow.Role">
       <property name="scope" value="#{ T(org.dspace.xmlworkflow.Role.Scope).COLLECTION}"/>
       <property name="name" value="Workflow_Step_VeRO_Bot"/>
       <property name="description" value="Automated VeRO bot for d.3 DMS integration"/>
   </bean>

   <bean name="externalApprovalStep" class="org.dspace.xmlworkflow.state.Step">
       <property name="userSelectionMethod" ref="claimaction"/>
       <property name="role" ref="externalApprovalRole"/>
       <property name="outcomes">
           <util:map>
               <entry key="#{ T(org.dspace.xmlworkflow.state.actions.ActionResult).OUTCOME_COMPLETE}"
                      value-ref="checkcorrectionstep"/>
           </util:map>
       </property>
       <property name="actions">
           <list>
               <ref bean="editaction"/>
           </list>
       </property>
   </bean>
   ```
3. Starten Sie Tomcat neu (`sudo systemctl restart tomcat`) und weisen Sie das Bot-Konto in jeder Ziel-Sammlung unter **Edit Collection → Roles → `externalApprovalRole`** zu.

---

### 2. Zentrale Konfiguration (`app/config.cfg`)

Ab Version **1.5.1** sind alle technischen Parameter, Feld-IDs, Sammlungs-Handles, Statusmarker und Organisationszuordnungen vollständig in `config.cfg` ausgelagert:

| Sektion | Zweck / Beschreibung |
| :--- | :--- |
| `[DSPACE]` | API-URL, Zugangsdaten (`bot_email`, `bot_password` oder OIDC `bot_token`), DSpace-CRIS-Feldnamen (`internal_id_field`, `parent_application_fields`) sowie Sammlungs-Handles (`handles_faculty_1`, `handles_faculty_2`, `handles_funding`, `handles_other`). |
| `[D3DMS]` | Server-URL, `api_key`, `repo_id`, Objektkategorien (`ADRIT`, `DDRIT`), Vorgangsordner (`009`, `002`) und Dokumenttypen (`Meldebogen`, `Funding`). |
| `[D3_FIELDS]` | Alle numerischen Feld-IDs und UUIDs aus d.3 DMS (`1`, `2`, `4`, `7`, `9`, `10`, `12`, `14`, `34`, `109`, `149`, `151`, `153`, `154`, `155`, `156`, `284`, `285`, `505`, `514`, `515`, `517` + Schlüsselwörter für *Fonds*/*Kostenstelle*). |
| `[D3_STATUSES]` | Listen der Genehmigungs- (`approval_statuses`) und Ablehnungsstatus (`rejection_statuses`) in Feld `515`. |
| `[D3_DEFAULTS]` | Standardwerte bei Aktenanlage (`zda`, `aussonderung`, `aufbewahrungsfrist`, `vero_status`, `aktenplan_prefix`). |
| `[MAPPING]` | Zuordnungstabelle für `federfuehrende_oe` und `fakultaet_einrichtung` pro Fakultät / Einrichtung. |
| `[PDF_REPORT]` | Kopf- und Fußzeilenbeschriftungen für generierte PDF-Meldebögen. |
| `[PATHS]`, `[SETTINGS]`, `[LOGGING]` | Ausgabepfad (`/opt/vero-integration/generated_pdf_meldebogen`), Abfrageintervall (`60` Sek.), Sprache (`de`) und Log-Verzeichnis (`/opt/vero-integration/logs`). |

---

### 3. Installation auf dem Linux-Server (Ubuntu 22.04 / 24.04 LTS, Debian 11 / 12)

1. **Repository klonen und Installer starten:**
   ```bash
   sudo apt-get update && sudo apt-get install -y python3 python3-venv python3-pip git curl
   cd /opt
   sudo git clone [https://github.com/MasterUaKi/vero_linux_release.git](https://github.com/MasterUaKi/vero_linux_release.git) vero-integration
   cd /opt/vero-integration
   sudo bash install.sh
   ```
   *(Der Installer `install.sh` v1.2.0 legt den Systembenutzer `vero-bot` an, konfiguriert `git config core.fileMode false`, erstellt `/opt/vero-integration/.venv` mit `--no-cache-dir` und registriert `vero-integration.service`.)*

2. **Konfiguration anpassen und Dienst starten:**
   ```bash
   sudo nano /opt/vero-integration/app/config.cfg
   sudo systemctl start vero-integration.service
   sudo systemctl status vero-integration.service
   ```

3. **Logs überwachen:**
   ```bash
   sudo journalctl -u vero-integration.service -f
   sudo tail -n 50 /opt/vero-integration/logs/vero_integration.log
   ```

---

### 4. Update-Pipeline (CI/CD)

1. **Release auf der Entwickler-Workstation (Windows) bauen und nach GitHub pushen:**
   ```powershell
   python C:\Users\oriabtsev\PycharmProjects\d3dms\d3dmsprobe\sync_to_release.py --push -m "feat: release update"
   ```
2. **Update auf dem Linux-Server einspielen (die aktive `app/config.cfg` bleibt erhalten):**
   ```bash
   sudo -u vero-bot git -C /opt/vero-integration pull origin main && sudo systemctl restart vero-integration.service
   ```

---

## 🇬🇧 English Version

Background system daemon for automated bidirectional synchronization between **DSpace-CRIS (VeRO)** and **d.3 DMS**. The daemon monitors DSpace workflow queues (`pooltasks` / `claimedtasks`), generates University of Vechta Corporate Design PDF reports (*Meldebogen*), creates third-party funding dossiers (`ADRIT`) in d.3 DMS, and synchronizes approval statuses and SAP identifiers (*Fonds* and *Finanzstelle* into repeatable CERIF field `oairecerif.internalid`) for **Application** and **Funding** entities.

### 1. DSpace-CRIS (VeRO) Prerequisites

#### 1.1. Service Account (EPerson) and Authentication (Test vs. Production)
* **Test Server (`http://vero-test.uni-vechta.de`):**
  1. Navigate to **Access Control** → **EPeople** → **Add EPerson**.
  2. Create the service account (`Can Log In = True`, `Require Certificate = False`) and assign a password via **Set Password**.
  3. Set `bot_email` and `bot_password` in `config.cfg` (leave `bot_token` empty).
* **Production Server with OIDC / Shibboleth (`https://vero.uni-vechta.de`):**
  1. Because local password authentication is disabled on the production server, generate a long-lived JWT token (`machine: true`) for the bot account in DSpace 9 under **Profile → Personal access token**.
  2. Configure `bot_token = <JWT_TOKEN>` under `[DSPACE]`. When `bot_token` is populated, the scanner uses `Authorization: Bearer <token>` directly without calling `/authn/login`.

#### 1.2. XML Workflow Configuration (`[dspace]/config/spring/api/workflow.xml`)
The integration step `externalApprovalStep` runs after human review stages and directly before archiving (`checkcorrectionstep`):

1. Map target collection handles inside `XmlWorkflowFactoryImpl` to `customExternalWorkflow`:
   ```xml
   <bean class="org.dspace.xmlworkflow.XmlWorkflowFactoryImpl">
       <property name="workflowMapping">
           <util:map>
               <entry key="defaultWorkflow" value-ref="defaultWorkflow"/>
               <!-- TEST Server Handles (vero-test.uni-vechta.de) -->
               <entry key="123456789/22" value-ref="customExternalWorkflow"/> <!-- Application Faculty 1 -->
               <entry key="123456789/25" value-ref="customExternalWorkflow"/> <!-- Application Faculty 2 -->
               <entry key="123456789/26" value-ref="customExternalWorkflow"/> <!-- Application Other -->
               <entry key="123456789/4"  value-ref="customExternalWorkflow"/> <!-- Funding -->

               <!-- PRODUCTION Server Handles (vero.uni-vechta.de):
               <entry key="123456789/43" value-ref="customExternalWorkflow"/> Applications TEST
               <entry key="123456789/69" value-ref="customExternalWorkflow"/> Fakultät I
               <entry key="123456789/70" value-ref="customExternalWorkflow"/> Fakultät II
               <entry key="123456789/68" value-ref="customExternalWorkflow"/> Andere Einrichtungen
               <entry key="123456789/48" value-ref="customExternalWorkflow"/> Förderungen
               -->
           </util:map>
       </property>
   </bean>
   ```
2. Register `externalApprovalRole` and `externalApprovalStep`:
   ```xml
   <bean id="externalApprovalRole" class="org.dspace.xmlworkflow.Role">
       <property name="scope" value="#{ T(org.dspace.xmlworkflow.Role.Scope).COLLECTION}"/>
       <property name="name" value="Workflow_Step_VeRO_Bot"/>
       <property name="description" value="Automated VeRO bot for d.3 DMS integration"/>
   </bean>

   <bean name="externalApprovalStep" class="org.dspace.xmlworkflow.state.Step">
       <property name="userSelectionMethod" ref="claimaction"/>
       <property name="role" ref="externalApprovalRole"/>
       <property name="outcomes">
           <util:map>
               <entry key="#{ T(org.dspace.xmlworkflow.state.actions.ActionResult).OUTCOME_COMPLETE}"
                      value-ref="checkcorrectionstep"/>
           </util:map>
       </property>
       <property name="actions">
           <list>
               <ref bean="editaction"/>
           </list>
       </property>
   </bean>
   ```
3. Restart Tomcat (`sudo systemctl restart tomcat`) and assign the bot account in each target collection under **Edit Collection → Roles → `externalApprovalRole`**.

---

### 2. Centralized Configuration (`app/config.cfg`)

Starting with version **1.5.1**, all technical parameters, d.3 property IDs, collection handles, status lists, and organizational mappings are externalized into `config.cfg`:

| Section | Purpose / Description |
| :--- | :--- |
| `[DSPACE]` | API base URL, credentials (`bot_email`, `bot_password`, or OIDC `bot_token`), DSpace-CRIS field names (`internal_id_field`, `parent_application_fields`), and collection handles (`handles_faculty_1`, `handles_faculty_2`, `handles_funding`, `handles_other`). |
| `[D3DMS]` | Server URL, `api_key`, `repo_id`, object categories (`ADRIT`, `DDRIT`), folder codes (`009`, `002`), and document types (`Meldebogen`, `Funding`). |
| `[D3_FIELDS]` | All numeric field IDs and UUIDs in d.3 DMS (`1`, `2`, `4`, `7`, `9`, `10`, `12`, `14`, `34`, `109`, `149`, `151`, `153`, `154`, `155`, `156`, `284`, `285`, `505`, `514`, `515`, `517` + *Fonds*/*Kostenstelle* detection keywords). |
| `[D3_STATUSES]` | Lists of approval (`approval_statuses`) and rejection (`rejection_statuses`) status markers in field `515`. |
| `[D3_DEFAULTS]` | Default values on dossier creation (`zda`, `aussonderung`, `aufbewahrungsfrist`, `vero_status`, `aktenplan_prefix`). |
| `[MAPPING]` | Organizational lookup matrix (`federfuehrende_oe` and `fakultaet_einrichtung`) per faculty / unit. |
| `[PDF_REPORT]` | Header and footer labels for generated PDF Meldebogen reports. |
| `[PATHS]`, `[SETTINGS]`, `[LOGGING]` | Output path (`/opt/vero-integration/generated_pdf_meldebogen`), polling interval (`60` sec), language (`de`), and log directory (`/opt/vero-integration/logs`). |

---

### 3. Linux Server Installation (Ubuntu 22.04 / 24.04 LTS, Debian 11 / 12)

1. **Clone the repository and run the installer:**
   ```bash
   sudo apt-get update && sudo apt-get install -y python3 python3-venv python3-pip git curl
   cd /opt
   sudo git clone [https://github.com/MasterUaKi/vero_linux_release.git](https://github.com/MasterUaKi/vero_linux_release.git) vero-integration
   cd /opt/vero-integration
   sudo bash install.sh
   ```
   *(The installer `install.sh` v1.2.0 creates system user `vero-bot`, configures `git config core.fileMode false`, provisions `/opt/vero-integration/.venv` with `--no-cache-dir`, and enables `vero-integration.service`.)*

2. **Edit configuration and start the daemon:**
   ```bash
   sudo nano /opt/vero-integration/app/config.cfg
   sudo systemctl start vero-integration.service
   sudo systemctl status vero-integration.service
   ```

3. **Monitor service logs:**
   ```bash
   sudo journalctl -u vero-integration.service -f
   sudo tail -n 50 /opt/vero-integration/logs/vero_integration.log
   ```

---

### 4. Update Pipeline (CI/CD)

1. **Build and push release from developer workstation (Windows):**
   ```powershell
   python C:\Users\oriabtsev\PycharmProjects\d3dms\d3dmsprobe\sync_to_release.py --push -m "feat: release update"
   ```
2. **Pull updates on the Linux server (active `app/config.cfg` remains untouched):**
   ```bash
   sudo -u vero-bot git -C /opt/vero-integration pull origin main && sudo systemctl restart vero-integration.service
   ```
