# SEIS-VAULT FYP1 Delivery Status

This file keeps the current application aligned with the FYP1 interim report scope. FYP1 focuses on research, requirements, system design, interface mockups, and an early working prototype foundation. Full hardware integration, final security hardening, full DESFire writing, testing, and final deployment are planned for FYP2.

## FYP1 Promises Fulfilled

| FYP1 report promise | Current project status |
| --- | --- |
| Define the SEIS-VAULT problem, objectives, and project scope | Fulfilled in the FYP1 report. |
| Investigate NFC/RFID card cloning, workstation misuse, and access-control weaknesses | Fulfilled through the literature review and requirement analysis. |
| Design a two-stage door-to-desk authentication workflow | Fulfilled in the report design and reflected in the current app logic. |
| Provide functional, non-functional, user, in-scope, and out-of-scope requirements | Fulfilled in the FYP1 report requirement tables. |
| Design the SOC desktop application interface | Fulfilled through report mockups and the current CustomTkinter prototype. |
| Provide a SOC login and monitoring dashboard prototype | Fulfilled in the current app. |
| Provide basic EID card registration based on scanned card UID | Fulfilled in the current app. |
| Provide an IoT listener for ESP32 events | Fulfilled at `/api/event` on port 5000. |
| Handle door card scan events | Fulfilled in the current app and ESP32 door sketch. |
| Handle desk dock scan events | Fulfilled in the current app and ESP32 desk sketch. |
| Check assigned desk before activating desk access | Fulfilled in the current app logic. |
| Check that door entry happened before desk access | Fulfilled in the current app logic for same-day door entry. |
| Activate desk relay after successful desk authorization | Fulfilled in the ESP32 desk sketch. |
| Auto-lock / power off desk relay after card removal delay | Fulfilled with a 30-second delay in the ESP32 desk sketch. |
| Record door, desk, denied, and card-removal events | Fulfilled in the SQLite event log. |
| Show live activity, alerts, and active desk sessions on the dashboard | Fulfilled in the current app dashboard. |
| Store a SHA-256 hash for each event record as an audit integrity foundation | Fulfilled as an FYP1 prototype foundation. |

## FYP2 Features Not Yet Claimed As Complete

These items are described in the report as part of the final system direction, but should be treated as FYP2 work until fully implemented and tested.

| FYP2 item | Current note |
| --- | --- |
| True MIFARE DESFire EV3 memory writing | Not complete. Current behavior reads the card UID and stores the employee record in SQLite. |
| AES-128 protected card data stored on the card | Not complete. DESFire application/file creation and key handling are still required. |
| Full encrypted database storage | Not complete. Current SQLite records are not database-encrypted. |
| Lost/stolen/suspicious card blocking UI | Planned. The database has a `status` field, but dashboard controls still need to be added. |
| Forensic audit export/report generation | Planned. Logs are displayed, but export/report generation still needs to be added. |
| Full role-based access control enforcement | Planned. Login roles exist, but page/action restrictions must be enforced. |
| Audit hash verification or hash-chain tamper detection | Planned. Current records store SHA-256 hashes, but verification workflow is not complete. |
| Door lock relay control | Planned. Current door sketch verifies card scans, but physical door relay unlock logic is not finalized. |
| Exit-building event handling | Planned. Current listener handles door tap, dock tap, and card removal events. |
| Complete testing: unit, integration, system, and UAT | Planned for FYP2. |
| Final deployment in the simulated lab setup | Planned for FYP2. |

## FYP1 Positioning Statement

For FYP1, SEIS-VAULT should be presented as a completed research-and-design phase with a working prototype foundation. The current application demonstrates the main concept: SOC login, live monitoring, ESP32 event intake, door-to-desk validation, assigned-desk checking, desk relay activation, automatic lockout, event logging, and audit-hash generation.

The project should not claim that final DESFire EV3 writing, full AES card protection, database encryption, audit export, card blocking, complete role enforcement, or final testing are finished yet. These are correctly reserved for FYP2.