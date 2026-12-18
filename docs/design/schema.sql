-- =====================================================================
-- CMS database schema (reference DDL for docs/06-database.md)
-- Target: SQLite 3.35+ for the demo, portable to PostgreSQL (see 06-database.md §7).
-- Enumerations mirror docs/review/model.yaml and are enforced with CHECK constraints;
-- tests/design/test_schema.py verifies they stay in sync with the model.
-- In Flask these tables become SQLAlchemy models (app/models/*.py); this file is the
-- reviewed design they must match.
-- =====================================================================
PRAGMA foreign_keys = ON;

-- ---------------------------------------------------------------------
-- 1. Identity, roles, organisation
-- ---------------------------------------------------------------------
CREATE TABLE teams (
    id            INTEGER PRIMARY KEY,
    name          TEXT    NOT NULL UNIQUE,
    kind          TEXT    NOT NULL CHECK (kind IN ('triage', 'study', 'internal_dept', 'committee')),
    lead_user_id  INTEGER REFERENCES users(id),          -- team lead (A-43)
    is_active     INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE providers (
    id                 INTEGER PRIMARY KEY,
    name               TEXT    NOT NULL UNIQUE,
    sector             TEXT    NOT NULL CHECK (sector IN ('telecom', 'space', 'tech')),
    integration_mode   TEXT    NOT NULL CHECK (integration_mode IN ('portal', 'api_portal')),   -- A-24
    verify_endpoint    TEXT,                                -- report verification URL (mock, A-26)
    is_active          INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE users (
    id               INTEGER PRIMARY KEY,
    kind             TEXT    NOT NULL CHECK (kind IN ('beneficiary', 'staff', 'provider')),
    full_name        TEXT    NOT NULL,
    email            TEXT    UNIQUE,
    mobile           TEXT    UNIQUE,
    password_hash    TEXT,                                   -- NFR-01; NULL for Nafath/mobile-only accounts
    team_id          INTEGER REFERENCES teams(id),           -- staff only
    provider_id      INTEGER REFERENCES providers(id),       -- provider users only
    is_active        INTEGER NOT NULL DEFAULT 1,             -- disabled, never deleted (FR-DOC-03)
    failed_logins    INTEGER NOT NULL DEFAULT 0,             -- FR-AUTH-06
    locked_until     TEXT,
    created_at       TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (kind <> 'provider' OR provider_id IS NOT NULL),
    CHECK (kind <> 'beneficiary' OR (team_id IS NULL AND provider_id IS NULL))
);

-- A user may hold several roles (e.g. a lead who also triages). Roles = model.yaml roles
-- except system/ai/public, which are not login accounts.
CREATE TABLE user_roles (
    user_id  INTEGER NOT NULL REFERENCES users(id),
    role     TEXT    NOT NULL CHECK (role IN ('beneficiary', 'provider', 'triage', 'lead', 'researcher',
                                              'dept', 'committee', 'delegate', 'manager', 'exec', 'admin')),
    PRIMARY KEY (user_id, role)
);

CREATE TABLE beneficiary_profiles (
    user_id          INTEGER PRIMARY KEY REFERENCES users(id),
    beneficiary_type TEXT    NOT NULL CHECK (beneficiary_type IN ('citizen', 'resident', 'visitor')),   -- FR-AUTH-04
    id_type          TEXT    NOT NULL CHECK (id_type IN ('national_id', 'iqama', 'passport')),
    id_number        TEXT    NOT NULL,                        -- PII (A-11): never exposed to providers
    nationality      TEXT,
    verified_via     TEXT    NOT NULL CHECK (verified_via IN ('nafath', 'email_otp', 'mobile_otp')),   -- A-01
    UNIQUE (id_type, id_number)
);

CREATE TABLE staff_leaves (                                  -- A-43, FR-TRG-08
    id        INTEGER PRIMARY KEY,
    user_id   INTEGER NOT NULL REFERENCES users(id),
    starts_on TEXT    NOT NULL,
    ends_on   TEXT    NOT NULL,
    CHECK (ends_on >= starts_on)
);

CREATE TABLE otp_codes (                                     -- FR-AUTH-01/02, 5-minute validity
    id          INTEGER PRIMARY KEY,
    user_id     INTEGER REFERENCES users(id),
    destination TEXT    NOT NULL,
    code_hash   TEXT    NOT NULL,                            -- hashed like a password
    purpose     TEXT    NOT NULL CHECK (purpose IN ('login', 'activate', 'reset')),
    expires_at  TEXT    NOT NULL,
    attempts    INTEGER NOT NULL DEFAULT 0,
    used_at     TEXT
);

CREATE TABLE provider_api_keys (                             -- FR-ADM-05, NFR-15
    id          INTEGER PRIMARY KEY,
    provider_id INTEGER NOT NULL REFERENCES providers(id),
    key_prefix  TEXT    NOT NULL,                            -- shown in the UI (cms_live_...3f9a)
    key_hash    TEXT    NOT NULL UNIQUE,                     -- the key itself is shown once, never stored
    created_at  TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    revoked_at  TEXT
);

-- ---------------------------------------------------------------------
-- 2. Configuration (rules in the database, not in code: ecosystem-vision §4)
-- ---------------------------------------------------------------------
CREATE TABLE categories (                                    -- FR-ADM-03, A-03
    id               INTEGER PRIMARY KEY,
    name             TEXT    NOT NULL UNIQUE,
    public_label     TEXT    NOT NULL,                       -- wording shown to the beneficiary (B-10)
    sectors          TEXT    NOT NULL,                       -- JSON list of sectors
    default_team_id  INTEGER REFERENCES teams(id),
    always_sensitive INTEGER NOT NULL DEFAULT 0,             -- e.g. privacy (A-22)
    out_of_scope_to  TEXT,                                   -- e.g. postal -> transport authority (A-15)
    is_active        INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE category_keywords (                             -- A-18: keyword suggestion rules
    id          INTEGER PRIMARY KEY,
    category_id INTEGER NOT NULL REFERENCES categories(id),
    keyword     TEXT    NOT NULL,
    UNIQUE (category_id, keyword)
);

CREATE TABLE sla_policies (                                  -- FR-ADM-04, A-05; one row per clock (x complexity)
    id          INTEGER PRIMARY KEY,
    clock       TEXT    NOT NULL CHECK (clock IN ('triage', 'completion', 'referral', 'evaluation', 'assignment',
                                                  'study', 'approval', 'committee', 'delegate', 'implementation', 'request')),
    complexity  TEXT    CHECK (complexity IN ('simple', 'medium', 'complex')),
    workdays    INTEGER NOT NULL CHECK (workdays > 0),
    warn_ratio  REAL    NOT NULL DEFAULT 0.8,                -- A-06
    valid_from  TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,  -- changes never touch running clocks
    UNIQUE (clock, complexity, valid_from)
);

CREATE TABLE holidays (                                      -- A-33
    day  TEXT PRIMARY KEY,
    name TEXT NOT NULL
);

-- ---------------------------------------------------------------------
-- 3. Complaint core
-- ---------------------------------------------------------------------
CREATE TABLE complaints (
    id                     INTEGER PRIMARY KEY,
    ref_no                 TEXT    UNIQUE,                   -- CMP-YYYY-NNNNN, set on submit (FR-CMP-05)
    beneficiary_id         INTEGER NOT NULL REFERENCES users(id),
    provider_id            INTEGER NOT NULL REFERENCES providers(id),
    sector                 TEXT    NOT NULL CHECK (sector IN ('telecom', 'space', 'tech')),
    category_id            INTEGER REFERENCES categories(id),            -- confirmed by triage
    beneficiary_category_id INTEGER REFERENCES categories(id),           -- what the beneficiary picked
    subject                TEXT    NOT NULL,
    description            TEXT    NOT NULL,
    service_number         TEXT    NOT NULL,
    billed_amount          NUMERIC,
    expected_amount        NUMERIC,
    billing_period         TEXT,
    address_city           TEXT,                              -- PII snapshot, hidden from providers (A-11)
    address_district       TEXT,
    -- provider report (A-02, A-23, A-27)
    report_no              TEXT    NOT NULL,
    report_opened_on       TEXT,                              -- official date from the provider
    report_opened_on_claimed TEXT,                            -- temporary, only when verification is pending (A-27)
    report_status          TEXT,
    report_verification    TEXT    NOT NULL DEFAULT 'pending'
                           CHECK (report_verification IN ('verified_api', 'pending', 'verified_manual')),   -- A-39
    -- triage outcome
    complexity             TEXT    CHECK (complexity IN ('simple', 'medium', 'complex')),                  -- A-21
    sensitive              INTEGER NOT NULL DEFAULT 0,                                                     -- A-22
    recomplaint_after_silence INTEGER NOT NULL DEFAULT 0,                                                  -- A-52
    team_id                INTEGER REFERENCES teams(id),
    researcher_id          INTEGER REFERENCES users(id),
    delegate_id            INTEGER REFERENCES users(id),
    -- lifecycle
    state                  TEXT    NOT NULL DEFAULT 'draft'
                           CHECK (state IN ('draft', 'submitted', 'triage', 'awaiting_completion', 'referred',
                                            'awaiting_evaluation', 'assigned', 'in_study', 'awaiting_info',
                                            'pending_approval', 'at_committee', 'at_delegate', 'decision_issued',
                                            'implementation', 'closed', 'withdrawn')),
    closure_reason         TEXT    CHECK (closure_reason IN ('incomplete', 'triage_rejected', 'resolved_by_referral',
                                                             'resolved_by_silence', 'decided_no_action', 'implemented',
                                                             'non_compliance_referred')),   -- = model transition reasons
    triage_reject_reason   TEXT    CHECK (triage_reject_reason IN ('out_of_scope', 'duplicate',
                                                                   'not_reviewed_with_provider', 'incomplete_after_deadline')),   -- A-04 = model reason_in_a04
    seen_by_committee      INTEGER NOT NULL DEFAULT 0,        -- A-50 routing guard
    completion_count       INTEGER NOT NULL DEFAULT 0,        -- loop limits (A-42)
    lead_return_count      INTEGER NOT NULL DEFAULT 0,
    committee_return_count INTEGER NOT NULL DEFAULT 0,
    version                INTEGER NOT NULL DEFAULT 1,        -- optimistic locking: two actors, one complaint
    created_at             TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    submitted_at           TEXT,
    closed_at              TEXT,
    CHECK (state = 'draft' OR ref_no IS NOT NULL),
    CHECK (state IN ('closed', 'withdrawn') OR closure_reason IS NULL),
    CHECK (state <> 'closed' OR closure_reason IS NOT NULL),
    CHECK (closure_reason IS NULL OR closure_reason <> 'triage_rejected' OR triage_reject_reason IS NOT NULL)
);
CREATE INDEX ix_complaints_state            ON complaints(state);
CREATE INDEX ix_complaints_beneficiary      ON complaints(beneficiary_id, state);
CREATE INDEX ix_complaints_provider         ON complaints(provider_id, state);
CREATE INDEX ix_complaints_researcher       ON complaints(researcher_id, state);
CREATE INDEX ix_complaints_team             ON complaints(team_id, state);
CREATE INDEX ix_complaints_duplicate_check  ON complaints(beneficiary_id, provider_id, service_number);   -- FR-CMP-09
CREATE INDEX ix_complaints_analytics        ON complaints(provider_id, category_id, submitted_at);       -- FR-RPT-02

-- One row per running/stopped SLA clock. Pausing (A-29) and continuation across states (study
-- clock shared by in_study/awaiting_info) are rows here, not columns on complaints.
CREATE TABLE sla_clocks (
    id           INTEGER PRIMARY KEY,
    complaint_id INTEGER NOT NULL REFERENCES complaints(id),
    request_id   INTEGER REFERENCES requests(id),            -- per-request clock (A-40)
    clock        TEXT    NOT NULL CHECK (clock IN ('triage', 'completion', 'referral', 'evaluation', 'assignment',
                                                   'study', 'approval', 'committee', 'delegate', 'implementation', 'request')),
    started_at   TEXT    NOT NULL,
    due_at       TEXT    NOT NULL,                            -- computed with the business-day calendar
    paused_at    TEXT,
    warned_at    TEXT,                                        -- 80% alert sent
    breached_at  TEXT,                                        -- 100% escalation fired
    stopped_at   TEXT
);
CREATE INDEX ix_sla_running ON sla_clocks(due_at) WHERE stopped_at IS NULL;   -- the scheduler's only query
CREATE INDEX ix_sla_complaint ON sla_clocks(complaint_id, clock);                -- clock_for_state, per case page
CREATE INDEX ix_sla_request ON sla_clocks(request_id);

-- Requests: completion (triage -> beneficiary), info (researcher -> provider / dept / beneficiary).
-- Several can be open at once; the complaint leaves awaiting_info only when the last one closes (A-40).
CREATE TABLE requests (
    id                 INTEGER PRIMARY KEY,
    ref_no             TEXT    NOT NULL UNIQUE,              -- INF-2026-0233, CLR-2026-0091
    complaint_id       INTEGER NOT NULL REFERENCES complaints(id),
    kind               TEXT    NOT NULL CHECK (kind IN ('completion', 'info')),
    target             TEXT    NOT NULL CHECK (target IN ('provider', 'dept', 'beneficiary')),
    target_provider_id INTEGER REFERENCES providers(id),
    target_team_id     INTEGER REFERENCES teams(id),         -- internal department
    created_by         INTEGER NOT NULL REFERENCES users(id),
    status             TEXT    NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'answered', 'no_response', 'cancelled')),
    extended           INTEGER NOT NULL DEFAULT 0,           -- FR-INV-05: once
    channel            TEXT    CHECK (channel IN ('portal', 'api')),
    sent_at            TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    answered_at        TEXT,
    CHECK (target <> 'provider' OR target_provider_id IS NOT NULL),
    CHECK (target <> 'dept' OR target_team_id IS NOT NULL)
);
CREATE INDEX ix_requests_open ON requests(complaint_id) WHERE status = 'open';

CREATE TABLE request_questions (                             -- one answer per question (R-03, P-03)
    id         INTEGER PRIMARY KEY,
    request_id INTEGER NOT NULL REFERENCES requests(id),
    seq        INTEGER NOT NULL,
    question   TEXT    NOT NULL,
    answer     TEXT,
    UNIQUE (request_id, seq)
);

-- Provider inbox: one row per item the provider must act on, whatever the channel (FR-INT-03, A-24).
CREATE TABLE inbox_items (
    id           INTEGER PRIMARY KEY,
    provider_id  INTEGER NOT NULL REFERENCES providers(id),
    complaint_id INTEGER NOT NULL REFERENCES complaints(id),
    kind         TEXT    NOT NULL CHECK (kind IN ('referral', 'info_request', 'decision')),
    request_id   INTEGER REFERENCES requests(id),
    decision_id  INTEGER REFERENCES decisions(id),
    status       TEXT    NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'done', 'expired')),
    pulled_at    TEXT,                                        -- last GET /api/v1/inbox that returned it
    created_at   TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX ix_inbox_provider_open ON inbox_items(provider_id, status);
CREATE INDEX ix_inbox_complaint ON inbox_items(complaint_id, provider_id);     -- provider scope (own_inbox_items)

CREATE TABLE referral_responses (                            -- A-35
    id             INTEGER PRIMARY KEY,
    complaint_id   INTEGER NOT NULL UNIQUE REFERENCES complaints(id),
    outcome        TEXT    NOT NULL CHECK (outcome IN ('resolved', 'partially_resolved', 'no_fault')),
    refunded_amount NUMERIC NOT NULL DEFAULT 0,
    body           TEXT    NOT NULL,
    channel        TEXT    NOT NULL CHECK (channel IN ('portal', 'api')),    -- FR-INT-05: same row either way
    responded_by   INTEGER REFERENCES users(id),             -- NULL when it came through the API key
    responded_at   TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE evaluations (                                   -- UC-17, A-36, A-45, A-47
    id           INTEGER PRIMARY KEY,
    complaint_id INTEGER NOT NULL UNIQUE REFERENCES complaints(id),
    verdict      TEXT    NOT NULL CHECK (verdict IN ('accepted', 'rejected', 'deemed_accepted')),
    reasons      TEXT,                                        -- JSON list of predefined reasons (visible to provider)
    explanation  TEXT,                                        -- free text: internal only (A-47)
    evaluated_at TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (verdict <> 'rejected' OR reasons IS NOT NULL)
);

-- AI classification suggestion: logged so its accuracy can be measured (SRS §7.3, A-18).
CREATE TABLE classification_suggestions (
    id                   INTEGER PRIMARY KEY,
    complaint_id         INTEGER NOT NULL REFERENCES complaints(id),
    suggested_category_id INTEGER NOT NULL REFERENCES categories(id),
    suggested_team_id    INTEGER REFERENCES teams(id),
    matched_keywords     TEXT    NOT NULL,                   -- JSON: the reason shown to the triage officer
    outcome              TEXT    CHECK (outcome IN ('accepted', 'modified')),
    decided_by           INTEGER REFERENCES users(id),        -- always a human
    decided_at           TEXT,
    created_at           TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- ---------------------------------------------------------------------
-- 4. Study, result, committee, decision, follow-up
-- ---------------------------------------------------------------------
CREATE TABLE results (                                       -- FR-COM-01
    id                       INTEGER PRIMARY KEY,
    complaint_id             INTEGER NOT NULL REFERENCES complaints(id),
    author_id                INTEGER NOT NULL REFERENCES users(id),
    summary                  TEXT    NOT NULL,
    facts                    TEXT    NOT NULL,
    analysis                 TEXT    NOT NULL,
    recommendation           TEXT    NOT NULL,
    proposed_type            TEXT    NOT NULL CHECK (proposed_type IN ('accept_action', 'accept_compensation',
                                                                       'settlement', 'reject')),   -- A-08
    violation_referral       INTEGER NOT NULL DEFAULT 0,
    status                   TEXT    NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'submitted', 'approved', 'returned')),
    reviewed_by              INTEGER REFERENCES users(id),
    review_notes             TEXT,
    submitted_at             TEXT,
    reviewed_at              TEXT,
    CHECK (reviewed_by IS NULL OR reviewed_by <> author_id),                 -- separation of duties (A-42)
    CHECK (status <> 'returned' OR review_notes IS NOT NULL)                 -- FR-COM-02
);

CREATE TABLE committee_divisions (                           -- A-53
    id       INTEGER PRIMARY KEY,
    name     TEXT    NOT NULL UNIQUE,
    weekdays TEXT    NOT NULL                                 -- JSON, e.g. ["sun","tue"]
);

CREATE TABLE committee_sessions (                            -- FR-COM-03
    id          INTEGER PRIMARY KEY,
    division_id INTEGER NOT NULL REFERENCES committee_divisions(id),
    held_on     TEXT    NOT NULL,
    status      TEXT    NOT NULL DEFAULT 'scheduled' CHECK (status IN ('scheduled', 'locked', 'held')),
    UNIQUE (division_id, held_on)
);

CREATE TABLE agenda_items (
    session_id   INTEGER NOT NULL REFERENCES committee_sessions(id),
    complaint_id INTEGER NOT NULL REFERENCES complaints(id),
    seq          INTEGER NOT NULL,
    PRIMARY KEY (session_id, complaint_id)
);

-- Decisions are final and immutable (FR-DOC-03, C-02): see trigger below.
CREATE TABLE decisions (
    id                 INTEGER PRIMARY KEY,
    complaint_id       INTEGER NOT NULL UNIQUE REFERENCES complaints(id),
    decision_type      TEXT    NOT NULL CHECK (decision_type IN ('accept_action', 'accept_compensation',
                                                                 'settlement', 'reject')),     -- A-08
    body               TEXT    NOT NULL,
    issued_via         TEXT    NOT NULL CHECK (issued_via IN ('committee', 'delegate')),       -- A-50
    issued_by          INTEGER NOT NULL REFERENCES users(id),
    session_id         INTEGER REFERENCES committee_sessions(id),
    implementation_workdays INTEGER,
    implementation_due TEXT,
    violation_referral INTEGER NOT NULL DEFAULT 0,
    sampled_for_review INTEGER NOT NULL DEFAULT 0,             -- 10% committee sample of delegated decisions (FR-COM-08)
    issued_at          TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (issued_via <> 'committee' OR session_id IS NOT NULL),
    CHECK (decision_type = 'reject' OR implementation_workdays IS NOT NULL OR decision_type = 'settlement')
);

CREATE TABLE decision_actions (                              -- A-34: one evidence trail per required action
    id           INTEGER PRIMARY KEY,
    decision_id  INTEGER NOT NULL REFERENCES decisions(id),
    seq          INTEGER NOT NULL,
    description  TEXT    NOT NULL,
    status       TEXT    NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'submitted', 'accepted', 'rejected')),
    reject_count INTEGER NOT NULL DEFAULT 0,                  -- 2 rejections -> non-compliance (FR-FUP-05)
    UNIQUE (decision_id, seq)
);

CREATE TABLE evidence (
    id                 INTEGER PRIMARY KEY,
    decision_action_id INTEGER NOT NULL REFERENCES decision_actions(id),
    attachment_id      INTEGER NOT NULL REFERENCES attachments(id),
    note               TEXT,
    verdict            TEXT    CHECK (verdict IN ('accepted', 'rejected')),
    verdict_reason     TEXT,
    verified_by        INTEGER REFERENCES users(id),
    uploaded_at        TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (verdict <> 'rejected' OR verdict_reason IS NOT NULL)
);

CREATE TABLE escalations (                                   -- A-48, UC-19, E-01
    id               INTEGER PRIMARY KEY,
    complaint_id     INTEGER NOT NULL REFERENCES complaints(id),
    clock_id         INTEGER NOT NULL REFERENCES sla_clocks(id),
    level            TEXT    NOT NULL CHECK (level IN ('warn', 'lead', 'manager', 'exec')),   -- A-58: lead, then manager
    recipient_id     INTEGER REFERENCES users(id),
    ai_suggestion    TEXT,                                    -- JSON: summary, proposed alternative + reason, draft message
    outcome          TEXT    CHECK (outcome IN ('approved', 'modified', 'dismissed', 'resolved_by_owner')),   -- the owner acted first
    decided_by       INTEGER REFERENCES users(id),            -- the machine never applies it (A-48)
    created_at       TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    decided_at       TEXT
);

CREATE TABLE surveys (                                       -- A-17, FR-FUP-04
    complaint_id    INTEGER PRIMARY KEY REFERENCES complaints(id),
    rating          INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    needed_to_call  INTEGER NOT NULL,
    comment         TEXT,
    answered_at     TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- ---------------------------------------------------------------------
-- 5. Documents and correspondence (FR-DOC-02, FR-DOC-04)
-- ---------------------------------------------------------------------
CREATE TABLE attachments (
    id            INTEGER PRIMARY KEY,
    complaint_id  INTEGER NOT NULL REFERENCES complaints(id),
    uploaded_by   INTEGER REFERENCES users(id),
    source        TEXT    NOT NULL CHECK (source IN ('beneficiary', 'provider', 'staff', 'dept', 'committee')),
    original_name TEXT    NOT NULL,
    stored_name   TEXT    NOT NULL UNIQUE,                    -- random name on disk (NFR-06)
    mime_type     TEXT    NOT NULL CHECK (mime_type IN ('application/pdf', 'image/jpeg', 'image/png', 'text/csv')),
    size_bytes    INTEGER NOT NULL CHECK (size_bytes <= 5242880),   -- A-12: 5MB
    sha256        TEXT    NOT NULL,
    visibility    TEXT    NOT NULL CHECK (visibility IN ('internal', 'beneficiary', 'provider', 'all')),
    created_at    TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX ix_attachments_complaint ON attachments(complaint_id, visibility);

CREATE TABLE messages (
    id           INTEGER PRIMARY KEY,
    complaint_id INTEGER NOT NULL REFERENCES complaints(id),
    author_id    INTEGER REFERENCES users(id),
    kind         TEXT    NOT NULL CHECK (kind IN ('message', 'internal_note', 'system')),
    visibility   TEXT    NOT NULL CHECK (visibility IN ('internal', 'beneficiary', 'provider', 'all')),
    body         TEXT    NOT NULL,
    created_at   TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (kind <> 'internal_note' OR visibility = 'internal')               -- FR-INV-04
);

-- ---------------------------------------------------------------------
-- 6. Audit, events, notifications, integration
-- ---------------------------------------------------------------------
-- Append-only audit trail (FR-DOC-01/03, NFR-10, NFR-14). Each row stores the hash of the
-- previous row, so a silent edit by someone with database access is detectable.
CREATE TABLE audit_log (
    id            INTEGER PRIMARY KEY,
    complaint_id  INTEGER REFERENCES complaints(id),
    actor_user_id INTEGER REFERENCES users(id),
    actor_role    TEXT    NOT NULL,                           -- includes 'system' and 'ai'
    action        TEXT    NOT NULL,
    transition_id TEXT,                                       -- T01..T28 from the model
    from_state    TEXT,
    to_state      TEXT,
    details       TEXT,                                       -- JSON
    prev_hash     TEXT,
    row_hash      TEXT    NOT NULL,
    created_at    TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX ix_audit_complaint ON audit_log(complaint_id, id);

CREATE TRIGGER audit_log_no_update BEFORE UPDATE ON audit_log
BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END;
CREATE TRIGGER audit_log_no_delete BEFORE DELETE ON audit_log
BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END;
CREATE TRIGGER decisions_no_update BEFORE UPDATE ON decisions
WHEN NEW.sampled_for_review = OLD.sampled_for_review          -- only the sampling flag may be set later
BEGIN SELECT RAISE(ABORT, 'decisions are final'); END;
CREATE TRIGGER decisions_no_delete BEFORE DELETE ON decisions
BEGIN SELECT RAISE(ABORT, 'decisions are final'); END;

-- Transactional outbox: the state machine writes the domain event in the same transaction as the
-- state change; consumers (notifications, provider adapters, analytics) read it afterwards.
CREATE TABLE domain_events (
    id           INTEGER PRIMARY KEY,
    complaint_id INTEGER REFERENCES complaints(id),
    name         TEXT    NOT NULL CHECK (name IN (
                    'ComplaintSubmitted', 'TriageStarted', 'CompletionRequested', 'CompletionProvided',
                    'ComplaintClosed', 'ComplaintReferred', 'ComplaintAssigned', 'ComplaintWithdrawn',
                    'ProviderResponded', 'ProviderNoResponse', 'ResolutionAccepted', 'ResolutionRejected',
                    'ResolutionDeemedAccepted', 'ResearcherAssigned', 'InfoRequested', 'InfoReceived',
                    'InfoNoResponse', 'ResultSubmitted', 'ResultApproved', 'ResultReturned',
                    'ReferredToCommittee', 'FurtherStudyRequested', 'DecisionIssued',
                    'ImplementationStarted', 'ViolationReferred',
                    'SlaWarned', 'SlaBreached', 'EscalationRaised')),
    payload      TEXT    NOT NULL,                            -- JSON
    created_at   TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE event_deliveries (                              -- one row per consumer, so each retries alone
    event_id     INTEGER NOT NULL REFERENCES domain_events(id),
    consumer     TEXT    NOT NULL CHECK (consumer IN ('notifications', 'provider_adapter', 'analytics')),
    status       TEXT    NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'done', 'failed')),
    attempts     INTEGER NOT NULL DEFAULT 0,
    last_error   TEXT,
    processed_at TEXT,
    PRIMARY KEY (event_id, consumer)
);
CREATE INDEX ix_deliveries_pending ON event_deliveries(consumer) WHERE status = 'pending';

CREATE TABLE notifications (                                 -- FR-NTF-04, A-10 (SMS/email simulated)
    id           INTEGER PRIMARY KEY,
    user_id      INTEGER NOT NULL REFERENCES users(id),
    complaint_id INTEGER REFERENCES complaints(id),
    event_id     INTEGER REFERENCES domain_events(id),
    template     TEXT    NOT NULL,
    channel      TEXT    NOT NULL CHECK (channel IN ('in_app', 'sms', 'email')),
    body         TEXT    NOT NULL,
    created_at   TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    read_at      TEXT,
    UNIQUE (event_id, user_id, channel)                        -- idempotent consumer: a retry never double-sends
);
CREATE INDEX ix_notifications_unread ON notifications(user_id) WHERE read_at IS NULL;
CREATE INDEX ix_notifications_event ON notifications(event_id, user_id);       -- de-duplication on every insert

CREATE TABLE integration_log (                               -- FR-INT-07
    id           INTEGER PRIMARY KEY,
    provider_id  INTEGER NOT NULL REFERENCES providers(id),
    direction    TEXT    NOT NULL CHECK (direction IN ('outbound', 'inbound')),
    operation    TEXT    NOT NULL,                            -- verify_report, GET /inbox, POST response ...
    complaint_id INTEGER REFERENCES complaints(id),
    status       TEXT    NOT NULL CHECK (status IN ('ok', 'not_found', 'error', 'timeout', 'rejected')),
    http_status  INTEGER,
    latency_ms   INTEGER,
    attempt      INTEGER NOT NULL DEFAULT 1,                  -- A-25: up to 3
    created_at   TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX ix_integration_provider ON integration_log(provider_id, created_at);

-- Simulated provider system (A-26): the "other side" of report verification, for demos and tests.
CREATE TABLE mock_provider_tickets (
    provider_id    INTEGER NOT NULL REFERENCES providers(id),
    report_no      TEXT    NOT NULL,
    service_number TEXT    NOT NULL,
    opened_on      TEXT    NOT NULL,
    status         TEXT    NOT NULL,
    PRIMARY KEY (provider_id, report_no)
);

-- ---------------------------------------------------------------------
-- 7. Views per audience (A-11, A-38, NFR-05)
-- The provider portal and /api/v1 read complaints ONLY through this view, so personal data
-- (name, ID number, address, contact, the beneficiary's free-text rejection explanation) cannot
-- leak through a forgotten field in a template or serializer.
-- ---------------------------------------------------------------------
CREATE VIEW v_provider_complaints AS
SELECT c.id, c.ref_no, c.provider_id, c.subject, c.description, c.service_number,
       c.report_no, c.report_opened_on, c.category_id, c.complexity, c.state,
       c.billed_amount, c.expected_amount, c.billing_period,
       e.verdict AS evaluation_verdict, e.reasons AS rejection_reasons
FROM complaints c
LEFT JOIN evaluations e ON e.complaint_id = c.id
WHERE c.state IN ('referred', 'awaiting_evaluation', 'awaiting_info', 'decision_issued', 'implementation', 'closed')
  AND EXISTS (SELECT 1 FROM inbox_items i WHERE i.complaint_id = c.id AND i.provider_id = c.provider_id);   -- own_inbox_items

CREATE VIEW v_provider_attachments AS
SELECT a.id, a.complaint_id, a.original_name, a.mime_type, a.size_bytes, a.created_at
FROM attachments a
WHERE a.visibility IN ('provider', 'all');

-- Round-2 review: indexes for the queries the worklists and pages actually run
CREATE INDEX ix_escalations_open ON escalations(recipient_id, level, outcome);
CREATE INDEX ix_escalations_complaint ON escalations(complaint_id, clock_id);
CREATE INDEX ix_messages_complaint ON messages(complaint_id);
CREATE INDEX ix_otp_user ON otp_codes(user_id, purpose);
