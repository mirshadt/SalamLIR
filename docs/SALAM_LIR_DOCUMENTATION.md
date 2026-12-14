# Salam LIR Documentation

## 1. Purpose

Salam LIR is an IP resource registry and assignment management application for managing Salam LIR IPv4 resources, customer assignments, RIPE synchronization work, CST/LIR registry synchronization, and BSS/Siebel customer data enrichment.

The application keeps a normalized view of IP resources while preserving operational workflows around assignment, reservation, release, reporting, and external system synchronization.

## 2. Main Capabilities

- Resource Registry for managed IP pools, child pools, free blocks, assignments, and RIPE-discovered resources.
- Assignment Management for business customer, individual, and internal assignments.
- Business customer detail lookup from Siebel/BSS by service ID.
- BSS delta sync for all active business assignments with service IDs.
- CST sync workflow for public resources.
- RIPE discovery, RIPE allocated pool sync, RIPE assignment reporting, and RIPE worklist operations.
- Administration for users, RIPE settings, CST settings, Siebel settings, policies, and registry health.
- Audit trail for operational changes and external synchronization activity.
- Bulk import for pools and assignments.
- Conflict and integrity checks for overlaps, orphan resources, and invalid allocations.

## 3. Technology Stack

| Layer | Technology |
| --- | --- |
| Frontend | Next.js 15, React 19, TypeScript |
| UI | Tailwind CSS, local shadcn-style components, lucide-react icons |
| State and data fetching | TanStack React Query, Axios |
| Charts | Recharts |
| Backend | FastAPI, Python |
| Current local database | SQLite at `backend/ipam.db` |
| Target production database | PostgreSQL |
| BSS/Siebel integration | Python `oracledb` package |
| RIPE integration | RIPE REST API |
| CST integration | Local CST sync job and ledger workflow |

## 4. Runtime Services

| Service | Default URL | Purpose |
| --- | --- | --- |
| Web UI | `http://127.0.0.1:8082` | Main user interface |
| FastAPI API | `http://127.0.0.1:3001` | Backend API |
| API health | `http://127.0.0.1:3001/health` | Service and DB status |
| Swagger UI | `http://127.0.0.1:3001/docs` | Interactive API documentation |
| OpenAPI JSON | `http://127.0.0.1:3001/openapi.json` | API contract |

The frontend uses `NEXT_PUBLIC_API_URL` when configured. If it is not configured, it uses `http://127.0.0.1:3001`.

## 5. Application Structure

```text
SalamLIR/
  app/
    page.tsx              Main Next.js application UI
    layout.tsx            Root layout
    providers.tsx         React Query/provider setup
    [...path]/page.tsx    Catch-all route support
  backend/
    main.py               FastAPI routes, schema setup, sync workflows
    requirements.txt      Python dependencies
    ripe_integration_service.py
    ipam_core_services/   Service-layer direction for inventory, audit, assignment
  components/ui/          Shared UI components
  lib/
    api.ts                Frontend API client and TypeScript types
  scripts/                Local startup/support scripts
  public/                 Static web assets
  docs/                   Project documentation
```

## 6. Core Concepts

### 6.1 Pool

A pool is a managed IP network registered in the local LIR inventory. Public allocated pools are expected to come from RIPE synchronization. Private pools may be registered locally.

Important pool concepts:

- CIDR
- prefix and size
- start and end IP
- lifecycle/status
- source
- owner and administrative metadata

### 6.2 Assignment

An assignment consumes a managed subnet or range and attaches it to an owner context.

Supported assignment types:

- `business_customer`
- `individual`
- `internal`

Business assignments are the main scope for BSS/Siebel lookup and delta sync.

### 6.3 Normalized Resource

The `ip_resources` table is the normalized operational view used for inventory, reporting, CST sync, and registry browsing. Pools and assignments are synchronized into this table.

### 6.4 Assignment Details

The `assignment_details` table stores richer customer, contact, service, and BSS metadata joined to normalized resources by `resource_uuid`.

### 6.5 Audit

Operational changes are written to `audit_events`. BSS field-level changes are written to `bss_sync_audit`.

## 7. High-Level Architecture

```mermaid
flowchart LR
    UI["Next.js Web UI"] --> API["FastAPI API"]
    API --> DB["SQLite now / PostgreSQL target"]
    API --> RIPE["RIPE REST API"]
    API --> CST["CST Sync Workflow"]
    API --> BSS["Siebel/BSS Oracle DB"]
    DB --> RES["Normalized Resource Registry"]
    BSS --> API
    API --> AUDIT["Audit and Sync Logs"]
```

## 8. Main User Workflows

### 8.0 Dashboard: Changes over Time

Under the dashboard metric cards (unchanged), **Changes over time** shows what changed in a period: **Today**, **Yesterday**, **Last 7 days**, **Last 30 days** or a **Custom** date range, in the browser's local time. Tiles: new assignments (and their IPs), released (and IPs), partial reassignments, assignments edited (edits, status changes, BSS refreshes), CST jobs succeeded and CST jobs failed. Each tile compares with the period of the same length just before (e.g. today vs yesterday, last 7 days vs the 7 days before), and the net IP change is shown. Periods longer than a day list each day with a small activity bar. Counts come from the audit log and CST Sync Monitor jobs (API: `GET /dashboard/changes?date_from=&date_to=&tz_offset_minutes=`).

### 8.1 Resource Registry

Resource Registry contains panels for:

- RIPE Discovery
- RIPE Worklist
- CST Sync Monitor
- Subnet Navigator
- Register Subnet, currently disabled and kept for private pools only

Public allocated pools are expected to be synchronized from RIPE. Private local pools can be registered locally when the feature is enabled.

### 8.2 Assignment Management

Assignment Management supports:

- Selecting an available subnet or range
- Choosing assignment target type
- Entering business, individual, or internal details
- Querying Siebel/BSS for business customer details by service ID
- Creating the assignment
- Suspending, resuming, refreshing BSS, or releasing existing assignments

Selecting by **start and end IP** accepts any range inside available subnets. A range that is not one CIDR block is split into the fewest CIDR blocks that cover it exactly, and one assignment is created per block with the same details: for example 80.240.64.0 - 80.240.68.255 (1,280 IPs) becomes 80.240.64.0/22 and 80.240.68.0/24. The Assignment Summary lists the blocks, total and usable IPs. Blocks are created in order; if one fails, the ones already created are listed and the rest are not created. At most 64 blocks per range.

Individual customer details ask for **accessTechnology** and **regionId** (a CST region list), the two attributes CST receives for an Individual record; Create Assignment stays disabled until both are chosen. Switching the target from Business to Individual or Internal clears the pending-BSS placeholders (customer, region, service description and so on) instead of carrying them over.

**A whole pool assigned** (assignment CIDR equal to the pool CIDR): the subnet has one inventory record, the assignment's; the pool stays in the pool list. If CST already holds the pool's record (as Unassigned), Create Migration Job offers the assignment as an UpdateLIR of that record (same Transaction ID). Records the pool had taken back from such an assignment are restored at API start and when Create Migration Job opens.

### 8.2.1 Loading New IP Assignments in Bulk

Template: **Bulk Operations > Bulk Import: Assignments / Reservations > Download Template** (same file as `scripts/templates/new_ip_assignment_iptool_template.csv`). It is the IP Tool export layout plus optional columns that make each row ready for CST without a Siebel export: `CR Number`, `Unified Number`, `Contact Name`, `Mobile Number`, `Email`, `ID Number`, `City`, `Region`, `Assignment Date` (defaults to today).

Upload the filled sheet directly on that card: it is converted to the CST import format in the browser (same mapping as the script below), and rows with a missing or Excel-shortened Order Number, a misaligned IP or a size mismatch are rejected before import. Use the script instead when Siebel data should fill in CR/contact details.

1. Fill one row per subnet. In Excel, format `Order Number`, `CR Number`, `Unified Number`, `Mobile Number` and `ID Number` as **Text** before pasting. Otherwise Excel turns long numbers into values like `1.00001E+12` and the real digits are lost; the script rejects such rows.
2. Convert to the bulk assignment CSV:

   ```bash
   python scripts/generate_assignment_bulk_from_iptool_siebel.py --iptool new_ip.csv --legacy-iptool-only --city-map scripts/cst_city_lookup.csv --output bulk_assignments.csv --missing-output rejected_rows.csv
   ```

   With a Siebel export, use `--siebel siebel.csv` instead of `--legacy-iptool-only`; Siebel supplies CR/unified number and contact details.

   Siebel join rules:
   - `Order Number` is matched to `SERIAL_NUM`, with or without the product prefix (`BDI1000010114916` matches `1000010114916`). A match supplies the serviceId and customer details.
   - Otherwise the row is joined by `CustomerNumber` -> `ACCOUNT_NUMBER` for customer details only. The serviceId is then the row's own `Order Number`; if that is blank or in Excel scientific notation, it is the account's only active `SERIAL_NUM`. When the account has several active services the row is rejected with the candidate serials listed, because one service cannot be told from another.
3. Check `rejected_rows.csv` (`missingReason` column), then upload `bulk_assignments.csv` in Bulk Operations > Bulk Import: Assignments / Reservations.

Mapping: `Order Number` becomes `serviceId`; `Status` "Reserved" is loaded as assignmentStatusId 3 (Business); `CustomerType` GOV maps to customerTypeId 1, otherwise 2. CST requires a valid 10-digit `CR Number` or `Unified Number`; without one the row imports but is not ready for CST sync. Missing contact fields fall back to placeholders (`Business Contact`, `0000000000`, `NA@NA.com`).

**Resubmitting failed rows.** Each bulk batch (assignment import, pool import, Bulk Release) keeps its uploaded file. When rows failed, Bulk Transaction History shows **Resubmit Failed (n)**: after fixing the cause (missing pool, data, CST readiness), it runs only the failed rows again as a new batch, with the original columns and options, linked to the first batch ("Resubmission of ..."). API: `POST /bulk/batches/{id}/resubmit-failed`. Batches loaded before this feature have no stored file and must be reloaded from a file.

### 8.2.1.1 Bulk Update: Assignments

**Bulk Operations > Bulk Update: Assignments** changes the data of many existing assignments from one CSV (API: `POST /assignments/bulk-update` with `csv_text`, `file_name`, `dry_run`). `cidr` identifies the assignment (`assignmentId` when a CIDR has more than one active assignment). Every other column is a field to change, named in camelCase or snake_case (customerName, organizationName, organizationId, customerTypeId, regionId, cityId, fullName, mobileNumber, idNumber, email, serviceId, serviceDescription, accessTechnologyId, assignmentDate, notes, and any other field Edit Assignment offers). A filled cell replaces the value; an empty cell keeps it. Columns for the subnet, assignment type, status or sync state are refused. Each row is saved like Edit Assignment: locally only, records held in CST listed in Create Migration Job as UpdateLIR, RIPE objects whose name changes listed in the RIPE Sync Worklist. **Skip CST when CST data does not change** (on by default for bulk update; a checkbox in Edit Assignment, off by default): the UpdateLIR the record would get is compared before and after the change, ignoring updateDate. When it is the same (e.g. only order number, notes, approvals or requested-by changed), the change is saved locally only and nothing is listed in Create Migration Job. Changes CST receives (organization, contact, region, city, dates, status-related data) are always listed. **Preview (Dry Run)** lists per row which fields would change and whether an UpdateLIR would be listed, without saving. A row whose CIDR is not an active assignment, is listed twice, or has a CST job running is reported as failed; failed rows can be resubmitted from Bulk Transaction History.

### 8.2.1.2 Stopping a Bulk Batch

A running batch in **Bulk Transaction History** has a **Stop** button (API: `POST /bulk/batches/{id}/stop`). The batch is marked **STOPPED** at once; the row being processed finishes (rows are saved one by one, so nothing is half-written) and no further row runs. Rows already processed are kept. The rows not processed are listed as FAILED_NOT_PROCESSED, so **Resubmit Failed** runs them later from the stored file. A batch left RUNNING by an API restart (its worker is gone) is marked STOPPED when the API starts; rows saved before the restart are kept, and the rest must be loaded from a file.

### 8.2.2 Editing an Assignment (Resource Summary)

On the Resource Summary page of an assigned subnet, **Edit Assignment** opens the assignment's data for editing: customer and BSS fields (including those normally synced from Siebel), service and order references, contact and location, internal-use fields, and the assignment record (date, approvals, notes). The subnet, its assignment type (business, individual, internal), its status and all sync state cannot be edited; released or retired assignments cannot be edited. API: `PATCH /assignments/{id}` with `{"changes": {field: value}}`; any other field is refused.

Save changes only the local record; nothing is sent to CST or RIPE from the edit. Both follow their normal processes:

- **CST holds the record**: it is listed in **Create Migration Job** as an UpdateLIR until CST has received the new data. If a CST job for the subnet is already waiting in CST Sync Monitor, it sends the new data when it is pushed or retried (payloads are rebuilt from the saved record at send time).
- **CST has not received it yet**: it stays in Create Migration Job as a SendLIR, which carries the new data.
- An edit is refused while a CST job for the subnet is running.
- **RIPE**: if the RIPE object already exists and what it shows (netname from organization/customer name, descr) changes, the assignment becomes **RIPE UPDATE PENDING** and is listed in the RIPE Sync Worklist; its push replaces the object (`PUT /ripe/inetnum/{range}`). An object not yet created simply gets the new data on its first push.
- The change is recorded in the audit log (Assignment Edited) with old and new values and the CST/RIPE outcome.

### 8.2.2.1 Resource History (Resource Summary)

**Resource History** on Resource Summary shows the lifecycle of the subnet for business users, newest first: assigned, status changed, assignment details edited (with the changed fields), customer details refreshed from BSS, released (with the CST outcome), release reason, partial reassignment started/completed (assigned and unassigned parts), reservation expired, and pool created/updated/deleted/reduced. Each entry shows the customer and service ID as they were at that time, the subnet when it differs (e.g. the original block of a partial reassignment), the status and the user. Technical CST and RIPE sync steps are not shown (they stay in the audit log and CST Sync Monitor). The history is read from the full audit log for that subnet (API: `GET /resources/history?cidr=&entity_id=`), not only the latest events.

### 8.2.3 Deleted Assignments Report

**Reporting > Deleted Assignments Report** lists every assignment that was deleted, from the `deleted_assignments` audit table (API: `GET /reports/deleted-assignments?date_from=&date_to=&search=`). One row per assignment:

- Event: Released, Released (retired), Reservation expired, Removed from RIPE, Replaced by partial reassignment, Duplicate removed.
- Source: Assignment Management, Bulk Release, Reservation expiry, RIPE push, Partial reassignment, Integrity auto-resolve, or "Audit trail (before report existed)".
- Reason (e.g. the Bulk Release `reason` column), CST action (UpdateLIR to Unassigned, record kept / pending in Create Migration Job / not held in CST; older rows may show UpdateLIR + DeleteLIR) and the CST Transaction ID.
- The full assignment as it was before deletion (click a row).

Deletions from before the table existed are rebuilt from the audit trail at startup; each assignment appears once. Filter by date and per column; export CSV or XLSX.

**Local / CST State** (computed for each row, matched to the CST transaction ledger by CIDR):

| State | Meaning |
| --- | --- |
| Restored (unassigned, same Transaction ID) | The subnet exists locally as an unassigned block linked to the kept CST record. The detail says whether an UpdateLIR to Unassigned still waits in Create Migration Job (CST still shows it assigned). |
| Assigned again (same Transaction ID) | A new assignment reuses exactly this CIDR and the CST record (UpdateLIR). |
| CIDR now held by a newer CST record | The CST record of this CIDR was created after the deletion (a later assignment); it is not attributed to this row. |
| Can be restored | CST still holds the record, but locally the subnet was merged back into the free pool without its Transaction ID. |
| Overlaps a current assignment | A current assignment uses part of this space; the partial reassignment rule handles it. |
| CST record deleted (Transaction ID retired) | DeleteLIR ran; the old Transaction ID is never reused. |
| Not held in CST / Outside managed pools | Nothing to restore. |

**Restore CST-held blocks** (API: `POST /reports/deleted-assignments/restore?dry_run=true|false`) first shows a preview, then on confirmation re-creates every "Can be restored" subnet locally as an unassigned free block with the same resource UUID and Transaction ID as the CST record. Bigger free blocks that swallowed it are split around it. It also fills the Transaction ID of older report rows. CST is not called. Restored subnets that CST still shows as assigned get their UpdateLIR to Unassigned from Create Migration Job. Running it again changes nothing.

### 8.2.4 Global Search Pop-out

In **Global Search**, the pop-out icon (tooltip "Pop out results") on the Search Results card opens only the Search Results area in a separate browser window, using the full window height. It shows the results of the main window's search text and filters and follows them as they change there (same browser, same site). Selecting a CIDR in the pop-out opens its Resource Summary in the main window; if the main window was closed, the pop-out continues as the full app. If the browser blocks the window, allow pop-ups for the site.

### 8.2.5 RIPE Reconciliation

**RIPE Reconciliation** (Main Workflows tile; also in Reporting next to the RIPE Assignment Report) compares the RIPE inetnum assignments of maintainer ITC-NOC-MNT with the active public LIR assignments, per subnet. **Run reconciliation** starts a background job that reads all RIPE assignments once; the last 10 runs are kept (API: `POST /ripe/reconciliation/runs`, `GET /ripe/reconciliation/runs`, `GET /ripe/reconciliation/runs/{id}/rows?category=&search=&offset=&limit=`). If RIPE cannot be read the run fails instead of reporting every subnet as LIR only.

Results per subnet:

| Result | Meaning |
| --- | --- |
| Matched | Same range, customer name matches (confidence 85+), all attributes equal |
| Attribute differences | Same range and customer; netname, descr, status, country, admin-c, tech-c or mnt-by differ from what the LIR would publish (each shown RIPE vs LIR) |
| Name review | Same range, name confidence 60–84: probably the same customer, check it |
| Name mismatch | Same range, name confidence below 60 |
| Size mismatch | RIPE and LIR cover the space with different subnet sizes (the overlapping LIR subnets are listed) |
| RIPE only | RIPE inetnum without an active LIR assignment |
| LIR only | Active public LIR assignment without a RIPE inetnum |

**Name confidence (0–100)** compares the RIPE netname, descr and org with the LIR customer and organization names, ignoring case, special characters, underscores (RIPE netnames such as ARAB_INVESTMENT_COMPANY) and filler words (Co., Company, Ltd., LLC, Est., Trading, the, and…). It combines character similarity, shared words, one name contained in the other, and acronyms (CITC, STC); the best pair counts. The matching names are shown next to the score. Tiles filter by result; Export CSV includes every row of the current filter.

### 8.3 Administration

Administration contains:

- Registry Health
- Recent Transactions
- User and role management
- RIPE integration settings
- Siebel integration settings
- BSS delta sync action
- Registry policies

## 9. BSS/Siebel Integration

### 9.1 Purpose

BSS/Siebel is treated as the source of truth for business customer and service details. Salam LIR stores a synchronized snapshot for assignment, reporting, audit, and CST sync.

### 9.2 Lookup Key

The reliable lookup key is:

```text
service_id
```

Customer ID is not used as the matching key because it is not reliable enough for this flow. Customer ID and BSS customer ID are stored only as returned attributes.

### 9.3 Siebel Configuration

Configured under Administration, Siebel Integration:

- username
- password, stored via the application secret handling
- DSN
- connection timeout
- SQL query

The configured SQL must be a `SELECT` statement and must include the bind variable:

```sql
:service_id
```

Example query shape:

```sql
SELECT
  SERVICE_ID,
  CUSTOMER_ID,
  CUSTOMER_NAME,
  ORGANIZATION_NAME,
  ORGANIZATION_ID,
  CONTACT_NAME,
  CONTACT_NUMBER,
  CONTACT_EMAIL,
  CITY,
  REGION,
  SERVICE_DESCRIPTION
FROM SIEBEL_VIEW
WHERE SERVICE_ID = :service_id
```

### 9.4 Manual Lookup

In Assignment Management, for business customer assignment:

1. Enter BSS service ID.
2. Click Query Siebel.
3. The API calls Siebel using `service_id`.
4. If one Siebel row matches, its data is mapped into the assignment form. If several rows match (the query is a LIKE on the service ID), a dropdown lists them (service ID, product name, customer, order number, contact, city), with an exact service ID match first. Customer details from an earlier lookup are cleared and Create Assignment is disabled until the user chooses a row; choosing another row clears every Siebel field first, so nothing from the previous row remains. Up to 50 rows are listed; rows that map to the same customer fields are shown once. The list disappears when the service ID is edited, after an assignment is created, or when the assignment is no longer for a business customer. When no row matches, the customer fields are cleared. The response carries the rows in `matches`.
5. Refresh BSS and BSS Delta Sync pick the row for an existing assignment by its saved Siebel order number, else the single row with exactly its service ID (a lone match is used as before). Otherwise the assignment is skipped as **ambiguous**: nothing changes locally, no CST UpdateLIR is queued, and the BSS sync audit records the reason. The sync summary counts ambiguous assignments separately.
6. The user reviews and creates the assignment.

Endpoint:

```http
POST /siebel/business-customer
```

Payload:

```json
{
  "service_id": "BSS-SERVICE-ID"
}
```

### 9.5 BSS Field Mapping

Returned Siebel columns are matched by aliases and mapped into local assignment fields. Important mapped fields include:

| Local field | Meaning |
| --- | --- |
| `service_id` | Primary BSS lookup key |
| `bss_customer_id` | BSS/Siebel customer identifier, not used as key |
| `customer_id` | Customer/account identifier, stored as attribute |
| `customer_name` | Customer name |
| `organization_name` | Organization name |
| `organization_id` | Organization ID |
| `contact_name` | Primary contact person |
| `contact_number` | Contact number |
| `contact_email` | Contact email |
| `city` | City |
| `region` | Region |
| `service_description` | Service description |
| `product_instance_id` | Product instance reference |
| `service_characteristics` | Service characteristics payload/summary |

The raw BSS response is stored in `siebel_payload_json`, and a hash is stored in `siebel_payload_hash`.

## 10. BSS Delta Sync

### 10.1 Purpose

BSS delta sync keeps Salam LIR business assignment data aligned with Siebel/BSS after assignment creation. It is useful when contact number, contact person, customer attributes, service description, or other BSS-owned fields change after the original assignment.

### 10.2 Scope

Delta sync applies to all active business assignments in the database that have a non-empty `service_id`.

Current selection logic:

```sql
WHERE assignment_target_type = 'business_customer'
  AND status IN ('Active', 'Planned', 'Reserved', 'Blocked')
  AND service_id != ''
```

There is no 200-row cap on this query. The nightly job scans every matching business assignment.

### 10.3 Manual Refresh

Endpoint:

```http
POST /assignments/{assignment_id}/siebel-refresh
```

This refreshes one assignment from BSS by its `service_id`.

### 10.4 Batch Delta Sync

Endpoint:

```http
POST /siebel/delta-sync
```

This scans all matching business assignments and performs BSS comparison.

### 10.5 Delta Sync Flow

```mermaid
flowchart LR
    A["Manual or nightly BSS delta sync"] --> B["Find business assignments with service_id"]
    B --> C["Query Siebel/BSS by service_id"]
    C --> D["Map returned BSS fields"]
    D --> E{"Any BSS-owned field changed?"}
    E -- "No" --> F["Update last checked/hash metadata"]
    E -- "Yes" --> G["Update local assignment fields"]
    G --> H["Write field-level BSS audit rows"]
    H --> I["Refresh normalized resource"]
    I --> J{"Public CST-relevant resource?"}
    J -- "Yes" --> K["Queue CST UPDATE job"]
    J -- "No" --> L["No CST job required"]
```

### 10.6 No-Change Behavior

If BSS returns the same values:

- `siebel_last_checked_at` is updated.
- `siebel_payload_hash` is updated.
- A `NO_CHANGE` row is recorded in `bss_sync_audit`.
- No CST update job is created.

### 10.7 Changed Behavior

If BSS returns changed values:

- Local assignment fields are updated.
- `siebel_last_sync_at` is updated.
- `siebel_last_checked_at` is updated.
- Raw BSS payload is stored.
- Payload hash is updated.
- One audit row is written per changed field.
- The normalized resource is refreshed.
- CST `UPDATE` is queued if the resource is public and CST-relevant.

## 11. CST Synchronization

### 11.1 Purpose

CST sync publishes public LIR resource and assignment changes to the CST/LIR registry process.

### 11.2 CST-Relevant Resources

A resource requires CST sync when:

```text
ip_type == PUBLIC
status != RETIRED
```

Private resources do not require CST sync.

### 11.3 CST Operations

Common CST operations:

| Operation | Meaning |
| --- | --- |
| `SEND` | Create or send a resource into CST flow |
| `UPDATE` | Update an existing CST resource due to local or BSS delta change |
| `DELETE` | Remove or retire from CST flow |
| `GET` | Reconciliation/read workflow |

#### 11.3.0 UpdateLIR in Bulk

When a push (Push Pending Jobs, or pushing one migration batch) contains **more than 50 UpdateLIR jobs**, consecutive UpdateLIRs are sent to CST grouped: up to **200 records per UpdateLIRData request** (one `data` array, results per Transaction ID, like SendLIR batching). Other operations in the same push (SendLIR, DeleteLIR) keep their place in the order. UpdateLIR steps of a partial reassignment chain are always sent on their own, and a record that fails a CST data check (or whose subnet was resized) is taken out of the group and handled on its own, so the rest of the group is still sent together. With 50 or fewer UpdateLIRs each is its own request. Max jobs per push still limits one run (e.g. 1000 jobs = 5 UpdateLIR requests of 200), and Max CST calls per hour spaces the requests. The push result message shows the UpdateLIR records per API call used.

#### 11.3.1 Fields Sent per Assignment Status

SendLIR and UpdateLIR carry only the attributes of the record's CST assignment status. The status alone decides; a released block that was a business assignment sends no customer data.

| Status | Sent besides the key fields |
| --- | --- |
| 1 Unassigned | nothing (SendLIR: transactionId, ipSubnet, asn, ipVersionId, assignmentStatusId; UpdateLIR: transactionId, assignmentStatusId) |
| 2 Internal | serviceDescription |
| 3 Business | organizationName, organizationId, customerTypeId, regionId, cityId, contact (fullName, mobileNumber, idNumber, email), assignmentDate, updateDate, description |
| 4 Individual | regionId (mandatory) and accessTechnologyId (no cityId, contact, assignmentDate, updateDate or description) |

serviceDescription is sent for Internal only and accessTechnologyId for Individual only. An organization CST received earlier for a record that is now Unassigned does not count as a difference needing an UpdateLIR.

### 11.4 BSS Delta to CST

When BSS delta sync changes a public business assignment:

- Salam LIR updates the local assignment.
- Salam LIR refreshes the normalized resource.
- Salam LIR creates a CST sync job:

```text
workflow_type = BSS_DELTA_SYNC
operation = UPDATE
```

The job is then handled by the existing CST sync process.

### 11.3.1 Termination (Release) Policy

**Released subnets are never merged locally.** Every release (single or Bulk Release), whether CST holds the subnet or not, keeps it as its own unassigned block: same resource UUID, same CIDR, status Unassigned. It is never joined with neighbouring free space, just as CST keeps the record (UpdateLIR, no DeleteLIR). A new assignment on exactly that CIDR replaces the block; one on part of it re-cuts the rest. A subnet CST never held is sent later as its own Unassigned record from Create Migration Job. When CST deletes a record (DeleteLIR in a partial reassignment or reshape), it is deleted locally too: no local record keeps that Transaction ID (it is never reused), and a free block of it becomes ordinary free space again, merged with neighbouring free space where possible. Portions sent as new records stay separate, as in CST.

On termination (single release or Bulk Release) of an assignment held in CST, only **UpdateLIR to Unassigned** is sent. The CST record and its Transaction ID are kept; **no DeleteLIR**. Locally the assignment is removed (kept in the Deleted Assignments Report) and its subnet stays as an unassigned block with the same resource UUID, matched to that CST record. A later customer on exactly the same CIDR is an **UpdateLIR** of the same Transaction ID. UpdateLIR (CST LIR 3.2) sends every permitted attribute on the same Transaction ID: on assignment all customer attributes are replaced; on unassign the record carries only `transactionId` and `assignmentStatusId: 1` (request: `{"serviceProviderId": <id>, "data": [{"transactionId": "<id>", "assignmentStatusId": 1}]}`). Fields CST forbids changing are never sent in the record: Transaction ID is only the key, Service Provider ID stays at request level, and IP Subnet, ASN and IP Version are left out.

Unassigned blocks CST already holds are never merged into larger free blocks (merging would need DeleteLIR); new free blocks are formed around them, and only free space CST does not hold yet is sent with SendLIR. Old pending release batches (UpdateLIR + DeleteLIR from earlier versions) are marked NOT_REQUIRED when a migration job includes the UpdateLIR of that record, so their DeleteLIR is never sent.

DeleteLIR is still used by a **partial reassignment** (a different CIDR inside or around a CST record), as the CST LIR partial reassignment workflow requires.

**Pending jobs planned under the old rule** are patched automatically when the API starts (idempotent): for every DeleteLIR that has not succeeded and belongs to a termination - an old per-release batch (UpdateLIR + DeleteLIR) or an "Assignment release" chain in a migration job - and whose record no active assignment overlaps, the DeleteLIR and the steps chained after it (re-sending the freed space as a new record) are marked NOT_REQUIRED ("termination keeps the CST record Unassigned"). The UpdateLIR to Unassigned stays queued, and the local free block is linked to the kept record and its Transaction ID. Partial reassignments and root-pool deletes are not touched. The patch is logged in the audit trail as "CST Pending Jobs Patched (termination keeps record)". Jobs marked NOT_REQUIRED for these reasons (termination rule, replaced by a newer migration batch, already applied) are then **removed from their batches**; other NOT_REQUIRED history, such as private-range exclusions, stays (at API start and after each migration job): a step chained after a removed one inherits its dependency, so an "Assignment release" chain keeps only its UpdateLIR to Unassigned; a batch left with no jobs is removed; batch totals are recalculated. Every removed job (id, batch, operation, CIDR, Transaction ID, reason) is kept in the audit trail as "CST Not Required Jobs Removed From Batches". An "Assignment release" planned now contains only the UpdateLIR to Unassigned (none when CST already holds it Unassigned).

**Remove Already-Applied** (CST Sync Monitor; API: `POST /cst/jobs/remove-already-applied?dry_run=true|false`) checks every PENDING, FAILED or BLOCKED job against what CST already has, shows a preview, and on confirmation removes the jobs that have nothing left to do:

- UpdateLIR: the last successful SendLIR/UpdateLIR of the same Transaction ID already carries every value the job would send (update date ignored), e.g. an UpdateLIR to Unassigned of a record CST already holds as Unassigned. A job that would change anything stays queued.
- SendLIR: CST already holds a record with exactly this CIDR **with the same values**, and no DeleteLIR of that record is waiting. A SendLIR with new data (e.g. a new customer on a CIDR CST holds as Unassigned) stays.
- DeleteLIR: the Transaction ID is already retired.

**CST dates:** assignmentDate and updateDate are sent as ISO date-times (`2026-11-21T00:00:00+03:00`). Sheet dates are converted: `11/21/2026` and other slash/dash/dot dates are read month-first, as in the IP tool and Siebel exports; day-first only when the first number is above 12 (`21/11/2026`). `yyyy/mm/dd`, month names (`21-Nov-2026`) and Excel date numbers are also accepted. A value that is not a date fails the data quality check before CST is called.

Removal works like the NOT_REQUIRED cleanup: chains keep their order, empty batches are removed, every removed job is kept in the audit trail. CST is not called.

### 11.4.1 Overlapping CST Records (Partial Reassignment)

CST rejects a SendLIR whose CIDR overlaps a record it already holds ("This IP CIDR overlaps with an existing allocation"). Two cases occur:

- Split: a block was sent as one Unassigned record (e.g. `87.101.190.112/28`) and an assignment is later made inside it (e.g. `87.101.190.120/29`).
- Local split: an assignment already in CST (e.g. a `/27`) is cut down locally (e.g. to a `/28`). CST still holds the old CIDR, so the assignment is treated as unsent and its old record joins the group.

Every path that sends new subnets to CST applies the same rule, so the result does not depend on how the subnet was created: **Create Migration Job** (review and manual migration, which also covers bulk loads), Assignment Management, pool partition and initial bootstrap. There is no separate split action. Before sending, the overlapping CST records and every unsent local subnet sharing their space are grouped, and per group:

| Step | Condition | Action | Function |
| --- | --- | --- | --- |
| 1 | Only if the record is assigned: its local resource is an assignment, its last CST payload was assigned, or its status is not recorded here | Change the record to Unassigned | UpdateLIR |
| 2 | Always | Delete the original record; its Transaction ID is retired and never reused | DeleteLIR |
| 3 | Always | Create the reassigned portion(s) with new Transaction IDs | SendLIR |
| 4 | Always | Create the remaining portion(s) with new Transaction IDs | SendLIR |

Example: original `172.20.40.0/23`, reassign `172.20.40.0/24`: UpdateLIR `/23` to Unassigned (if needed), DeleteLIR `/23`, SendLIR `172.20.40.0/24`, SendLIR `172.20.41.0/24`. The remaining portions are the saved local unassigned blocks, so they are not sent twice later.

When one local subnet has exactly the CIDR of one record, an UpdateLIR is sent instead.

**Same CIDR already in CST (UpdateLIR).** A subnet that CST holds with exactly the same CIDR is never sent again with SendLIR. When its content changed since the last successful SendLIR/UpdateLIR of that Transaction ID (assignment status, organization ID or name), an **UpdateLIR** on the existing Transaction ID is sent. Typical case: a block reported to CST as Unassigned (after a release, or by the unassigned migration) is assigned to a new customer with the same CIDR: UpdateLIR sets assignmentStatusId 3 and the new customer, keeping the Transaction ID. Assignment Management sends it immediately (auto-execute on); otherwise it appears as an UPDATE row in Create Migration Job. A sub-block of the record is a partial reassignment instead (DeleteLIR, SendLIR portions).

A subnet whose CST record was deleted (Transaction ID retired) and that has not been sent again counts as unsent: history on retired Transaction IDs is ignored when deciding what still needs sending.

A migration job is ONE batch. Plain SendLIRs come first; each partial reassignment follows as a chain (`depends_on_job_id`): every step waits only for the previous step of its own chain, so a failure holds back that partial reassignment alone. The review list marks affected subnets ("Partial reassignment: replaces CST record(s) ..."), and subnets whose earlier plain SendLIR failed with an overlap error are offered again. Pushing pending jobs runs the steps in order.

A group is blocked, and nothing is changed in CST, when a record still belongs to an active local assignment (release it or use partial reassignment first), a DeleteLIR for it is already queued, the local subnets do not cover all of a record's addresses, or another subnet in the group is not CST-ready, has an unresolved conflict or is already queued. For Assignment Management the assignment is then refused with the reason. If CST accepted the DeleteLIR but a later SendLIR failed, the assignment is kept (CST no longer holds the old record) and the error names the batch to retry.

With CST auto-execute off (controlled sync), assignments and releases do not create batches of their own. They are saved locally and wait in **Create Migration Job > Review Pending CST Transactions**, where each composite transaction is ONE row that expands into its steps:

- **Partial reassignment**: (UpdateLIR to Unassigned if assigned), DeleteLIR, SendLIR reassigned and remaining portions.
- **Assignment release** (only for a CST record with no local subnet): UpdateLIR to Unassigned, record kept. A normal release shows as an UPDATE row (see 11.3.1).

Selected rows become one migration batch; each composite is a chain inside it, run in order when pending jobs are pushed. Old per-assignment release batches that never reached CST are marked NOT_REQUIRED ("Replaced by migration batch ...") when their record is included. With auto-execute on, assignments and releases still go to CST immediately.

### 11.5 CST Scheduling

CST configuration supports scheduled sync. If scheduled sync is enabled, jobs are queued for the daily CST sync window instead of immediate external execution.

Default CST schedule in local configuration:

```text
00:30 Asia/Riyadh
```

## 12. RIPE Integration

### 12.1 Purpose

RIPE integration supports Salam public allocation discovery, RIPE allocated pool import, RIPE assignment reporting, and RIPE worklist operations.

### 12.2 Public Pool Rule

Public allocated pools should be synchronized from RIPE. Local Register Subnet is reserved for private pools and is currently disabled in the UI.

### 12.3 RIPE Areas

- RIPE Discovery
- RIPE Worklist
- RIPE allocated pools
- RIPE assignment report
- RIPE push/removal workflows

### 12.4 RIPE Allocation Discrepancies (allocation reduced / sold)

Every **Discover RIPE Pools** run compares CST-synced local root pools with RIPE:

- **Kept** = RIPE ranges under the maintainer (ITC-NOC-MNT) with status **ALLOCATED PA**. Everything else in a local pool is **sold** (another maintainer, another status, or no object). Sold ranges are hidden from the discovery list.
- A pool is only judged when at least one qualifying RIPE range overlaps it; a pool with nothing qualifying counts as **fully sold** only if it was synced as ALLOCATED PA (an ASSIGNED PI pool such as KFMC is never flagged). An empty or failed RIPE answer produces no findings.
- Each finding is **Seen once** until it shows up again in a discovery run at least an hour after the sighting that was last counted (frequent runs do not push it away; an immediate re-run does not count) or is **confirmed** by the reviewer; only then is it **Ready**.
- Findings are only computed when both RIPE maintainer queries (mnt-by and mnt-lower) succeeded; a failed query would make healthy pools look sold. When that happens the discovery message says the findings were not re-evaluated.
- Apply needs RIPE evidence at most 24 hours old (last discovery that saw the finding); otherwise run Discover RIPE Pools again.

| Case | CST holds | Apply |
| --- | --- | --- |
| Whole pool in CST | one record equal to the pool | DeleteLIR the pool record, then SendLIR each kept part (Unassigned, new Transaction IDs) |
| Subnetted in CST | several records | records fully in the kept part: no change; records in the sold part: DeleteLIR; a record crossing the boundary: DeleteLIR, then SendLIR its kept portion |
| Fully sold | anything | DeleteLIR every record |

**Blocked** while:
- any active assignment (business or internal, reservations included) or a CST record still assigned lies in the sold part; business assignments are never changed;
- anything inside the pool is not in sync with CST (not sent yet, changes not sent, or a CST job waiting/failed): sync it first, so the reduction starts from what CST really holds. Free blocks entirely in the sold part are exempt: they are dropped locally and their waiting or failed CST jobs are removed on Apply (only a job running right now blocks);
- a sub-pool in the sold part holds assignments (an assigned sub-pool cannot be sold), or a sub-pool crosses the sold/kept boundary. Sub-pools in the kept part stay unchanged; a sub-pool exactly equal to a kept part becomes that kept pool (no duplicate CIDR).

On Apply the plan is recomputed (if CST records changed since the review, Apply stops) and a **full live CST check** runs: every GetLIRData page is pulled (body `{"pageNumber", "pageSize": 1000}`, records in `data.lirDataList`, paging by `data.pagination.hasMoreData` / `pageCount`, the record count checked against `totalRecords`), paced by the CST hourly limit and never while a push runs. The pool-level records in the pool (pool, free blocks, internal) must match live CST exactly: none missing, same subnet; business and individual records known locally are not compared; any live record in the pool the local LIR does not know blocks, whatever its status. A failed or malformed page, a CST record without subnet or Transaction ID (it cannot be placed, so it is named and stops Apply), GetLIR disabled, or a disabled CST connection stops Apply. A CST job running on a record the plan deletes blocks; waiting or failed jobs on those records (and on subnets removed locally) are dropped on Apply, so they never race the new chain. Apply runs in the background (the paced pull can outlast a web request): it claims the finding in one step, so a second click is refused, and the row shows **Applying…** and then **Applied**, or returns to Ready with the reason ("Apply stopped: …"). If the API restarts during an apply, the row goes back to Ready ("Previous apply was interrupted") at start-up, or when it has been Applying for over 30 minutes; the plan is re-checked on the next Apply. An apply the running API process is still working on is never reset this way, however long its paced live check takes. Apply holds the CST push lock from the live check until its local changes are saved, so no push can send an old job in between; while a push runs, Apply stops with "A CST push is running". After Applied the discovery table refreshes. Locally the pool is archived and replaced by its kept parts (children re-linked, free blocks in the sold part removed); in CST one ordered chain (workflow RIPE_ALLOCATION_REDUCED) is queued, sent when pending jobs are pushed. Example: 93.191.104.0/21 with only 93.191.104.0/22 still ALLOCATED PA becomes DeleteLIR 93.191.104.0/21 > SendLIR 93.191.104.0/22. API: `GET /ripe/allocation-discrepancies`, `POST /ripe/allocation-discrepancies/{id}/confirm`, `POST /ripe/allocation-discrepancies/{id}/apply`.

## 13. Database Overview

Current local database:

```text
backend/ipam.db
```

Target production database:

```text
PostgreSQL
```

### 13.1 Key Tables

| Table | Purpose |
| --- | --- |
| `pools` | Source pool records |
| `assignments` | Assignment/reservation source records |
| `ip_resources` | Normalized inventory view |
| `assignment_details` | Detailed customer/service/contact assignment fields |
| `users` | Local application users |
| `audit_events` | General audit history |
| `bss_sync_audit` | Field-level BSS delta audit |
| `siebel_config` | Siebel connection and query config |
| `ripe_config` | RIPE API settings |
| `ripe_allocated_pools` | RIPE allocated pool reference data |
| `cst_config` | CST integration and schedule config |
| `cst_sync_jobs` | CST sync job queue |
| `cst_sync_batches` | CST batch tracking |
| `cst_transaction_ledger` | CST transaction and resource history |
| `bulk_batches` | Bulk import batch results |

### 13.2 Important BSS Fields

| Field | Purpose |
| --- | --- |
| `service_id` | Primary BSS lookup key |
| `bss_customer_id` | BSS customer identifier returned from BSS |
| `siebel_order_number` | Optional returned order/reference number |
| `siebel_last_sync_at` | Last time changed BSS data was applied |
| `siebel_last_checked_at` | Last time BSS was queried |
| `siebel_payload_hash` | Stable hash of raw BSS payload |
| `siebel_payload_json` | Raw BSS response snapshot |

## 14. PostgreSQL Migration Notes

The intended production database is PostgreSQL.

Recommended database/user pattern:

```sql
CREATE USER <app_user> WITH PASSWORD '<secure-password>';
CREATE DATABASE <database_name> OWNER <app_user>;
GRANT ALL PRIVILEGES ON DATABASE <database_name> TO <app_user>;
```

Use environment variables or a secret manager for database credentials. Do not commit passwords to source control or documentation.

Example SQLAlchemy-style URL shape after moving from direct SQLite calls:

```text
postgresql+psycopg://<app_user>:<url-encoded-password>@<db-host>:5432/<database_name>
```

Migration guidance:

- Keep schema creation/migration explicit and repeatable.
- Move from SQLite-specific statements to PostgreSQL-compatible SQL or an ORM/migration layer.
- Add environment variables for DB host, port, name, user, password, and SSL mode.
- Backup SQLite before migration.
- Validate counts for pools, assignments, resources, users, audit, CST jobs, RIPE settings, and BSS audit.

## 15. Local Development

### 15.1 Install Backend Dependencies

```powershell
python -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

### 15.2 Start API

```powershell
npm.cmd run api:py
```

or:

```powershell
.\scripts\start-api.ps1
```

### 15.3 Install Frontend Dependencies

```powershell
npm.cmd install
```

### 15.4 Start Web UI

```powershell
npm.cmd run web
```

Open:

```text
http://127.0.0.1:8082
```

### 15.5 Build Frontend

```powershell
npm.cmd run build
```

### 15.6 Type Check

```powershell
npx.cmd tsc --noEmit --incremental false
```

## 16. Production Deployment Notes

For RHEL VM deployment:

- Install Python runtime and backend dependencies.
- Install Node.js runtime.
- Build Next.js using `npm run build`.
- Run FastAPI with a process manager such as systemd.
- Run Next.js production server with systemd or a reverse proxy setup.
- Place Nginx or Apache in front if TLS termination and routing are required.
- Configure environment variables for API URL, authentication, DB connection, and integration endpoints.
- Ensure the API server has Oracle client connectivity for Siebel/BSS if required.
- Ensure `oracledb` is installed on the API server.

## 17. Recommended Overnight BSS Sync

Use cron or systemd timer to run BSS delta sync overnight.

Example cron entry:

```cron
0 2 * * * curl --max-time 1800 --retry 2 -s -X POST http://127.0.0.1:3001/siebel/delta-sync >> /var/log/lir-bss-sync.log 2>&1
```

Recommended schedule:

```text
02:00 Asia/Riyadh daily
```

This keeps business assignment data fresh before business hours and reduces load during working time.

## 18. Key API Endpoints

### Authentication and Users

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `POST` | `/auth/login` | Local login |
| `GET` | `/users` | List users |
| `POST` | `/users` | Create user |
| `PATCH` | `/users/{user_id}/status` | Enable/disable user |
| `PATCH` | `/users/{user_id}/password` | Reset password |

### Pools and Resources

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/pools` | List pools |
| `POST` | `/pools` | Register pool |
| `PATCH` | `/pools/{pool_id}` | Update pool |
| `POST` | `/pools/bulk` | Bulk pool import |
| `POST` | `/pools/partition` | Partition pool |
| `POST` | `/pools/join` | Join pools |
| `GET` | `/resources` | Normalized inventory |

### Assignments

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/assignments` | List assignments |
| `POST` | `/assignments` | Create assignment |
| `POST` | `/assignments/bulk` | Bulk assignment import |
| `POST` | `/assignments/bulk-release` | Bulk release (termination) by CIDR or assignmentId (`dry_run: true` previews without changes). Records held in CST get UpdateLIR to Unassigned only; record and Transaction ID kept, no DeleteLIR (see 11.3.1). The subnet stays as an unassigned block. |
| `PATCH` | `/assignments/{assignment_id}/status` | Suspend/resume/retire assignment |
| `DELETE` | `/assignments/{assignment_id}` | Release assignment |

### BSS/Siebel

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/siebel/config` | Read Siebel config |
| `PUT` | `/siebel/config` | Update Siebel config |
| `POST` | `/siebel/business-customer` | Lookup BSS details by service ID |
| `POST` | `/assignments/{assignment_id}/siebel-refresh` | Refresh one assignment from BSS |
| `POST` | `/siebel/delta-sync` | Run BSS delta sync for all active business assignments |
| `GET` | `/siebel/delta-audit` | Read BSS delta audit rows |

### CST

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/cst/config` | Read CST config |
| `PUT` | `/cst/config` | Update CST config |
| `GET` | `/cst/summary` | CST summary |
| `GET` | `/cst/jobs` | CST sync jobs |
| `GET` | `/cst/batches` | CST batches |
| `POST` | `/cst/schedule/run-day-minus-one` | Run scheduled CST processing |

### RIPE

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/ripe/config` | Read RIPE config |
| `PUT` | `/ripe/config` | Update RIPE config |
| `POST` | `/ripe/discover-roots` | Discover RIPE root pools |
| `GET` | `/ripe/allocated-pools` | List RIPE allocated pools |
| `POST` | `/ripe/allocated-pools/bulk` | Import RIPE allocated pools |

### Audit and Integrity

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/health` | API and DB health |
| `GET` | `/audit` | General audit events |
| `GET` | `/conflicts` | Integrity conflicts |

## 19. Operations Checklist

### Daily

- Check Registry Health in Administration.
- Review CST Sync Monitor for failed jobs.
- Review RIPE Worklist for pending/failed actions.
- Check BSS delta sync result if scheduled overnight.

### Weekly

- Export/report assignments if required.
- Review conflicts and orphan resources.
- Review audit trail for unusual activity.
- Confirm RIPE allocated pool sync status.

### Before Production Changes

- Backup database.
- Stop application services or place in maintenance window.
- Apply code changes.
- Install dependency changes.
- Restart API server first.
- Restart web server.
- Verify `/health` and UI login.
- Run a test assignment lookup if Siebel changed.

## 20. Troubleshooting

### 20.1 Browser Opens `/siebel/delta-sync` Directly

`/siebel/delta-sync` is a `POST` endpoint. Opening it directly in a browser sends `GET` and will not run the sync.

Use one of these instead:

```bash
curl -X POST http://127.0.0.1:3001/siebel/delta-sync
```

or click `Run BSS Delta Sync` in Administration.

### 20.2 `oracledb` Not Installed

Error:

```text
Python package oracledb is not installed on the API server
```

Fix:

```bash
pip install oracledb
```

or install from `backend/requirements.txt`.

### 20.3 Siebel Query Not Configured

The Siebel query must be configured in Administration and include `:service_id`.

### 20.4 Next.js Production Build Missing

Error:

```text
Could not find a production build in the .next directory
```

Fix:

```bash
npm run build
npm run start
```

### 20.5 502 Bad Gateway

Common causes:

- FastAPI API service is stopped.
- Next.js service is stopped.
- Reverse proxy points to the wrong port.
- Production build is missing.
- Firewall or SELinux blocks local service ports.

Check:

```bash
curl http://127.0.0.1:3001/health
curl http://127.0.0.1:8082
```

## 21. Security Notes

- Store integration passwords securely.
- Restrict Administration access to admin users.
- Use TLS in production.
- Do not expose FastAPI directly to untrusted networks without authentication and reverse proxy controls.
- Restrict Siebel/BSS database access by source IP and database user privileges.
- Rotate default/local admin passwords before production.
- Avoid committing `.next`, logs, database files, or secrets.

## 22. Known Implementation Notes

- SQLite is the current local database; PostgreSQL migration is planned.
- `Register Subnet` is disabled and should remain private-pool only when enabled.
- Public allocated pools should come from RIPE synchronization.
- BSS delta sync is scoped to business assignments with `service_id`.
- CST updates are queued only when BSS changes are detected and the resource is public.
- The resource registry home workflow tiles deep-link into specific registry panels.

## 23. Recommended Next Documentation Additions

- Production systemd unit files.
- PostgreSQL migration runbook.
- CST payload contract with external CST API once finalized.
- Exact Siebel SQL view/column mapping after BSS confirms the source view.
- RIPE operational runbook for assignment creation and removal.
