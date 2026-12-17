# Entity-relationship diagram

Generated from the SQLAlchemy models by `python -m scripts.erd` (53 tables). Do not edit by hand.

Conventions: UUID primary keys, money in integer paise, enum-like columns are strings validated by Python StrEnums, timestamps are timezone-aware.

## Identity & access

```mermaid
erDiagram
    users {
        string name
        string email UK
        string phone
        string password_hash
        timestamptz email_verified_at
        string status
        bool must_change_password
        string mfa_secret
        bool mfa_enabled
        int mfa_last_step
        timestamptz last_login_at
        uuid id PK
        timestamptz created_at
        timestamptz updated_at
    }
    roles {
        int id PK
        string name UK
    }
    user_roles {
        uuid user_id PK,FK
        int role_id PK,FK
    }
    auth_sessions {
        uuid user_id FK
        string refresh_token_hash UK
        string previous_token_hash
        bool mfa_verified
        timestamptz expires_at
        timestamptz revoked_at
        string revoked_reason
        string user_agent
        timestamptz created_at
        timestamptz last_used_at
        uuid id PK
    }
    verification_tokens {
        uuid user_id FK
        string purpose
        string token_hash UK
        timestamptz expires_at
        timestamptz used_at
        timestamptz created_at
        uuid id PK
    }
    consents {
        uuid user_id FK
        string kind
        string version
        timestamptz accepted_at
        uuid id PK
    }
    roles ||--o{ user_roles : role_id
    users ||--o{ auth_sessions : user_id
    users ||--o{ consents : user_id
    users ||--o{ user_roles : user_id
    users ||--o{ verification_tokens : user_id
```

## Companies

```mermaid
erDiagram
    companies {
        uuid owner_id FK
        string name
        string slug UK
        uuid logo_asset_id FK
        string industry
        string website
        string email
        string phone
        text address
        string city
        string state
        string postal_code
        string country
        string gstin
        string employee_count
        string brand_primary
        string brand_accent
        json employee_editable_fields
        string status
        text verification_notes
        timestamptz verified_at
        uuid id PK
        timestamptz created_at
        timestamptz updated_at
    }
    departments {
        uuid company_id FK
        string name
        uuid id PK
        timestamptz created_at
        timestamptz updated_at
    }
    company_members {
        uuid company_id FK
        uuid user_id FK
        uuid department_id FK
        string employee_code
        string designation
        string role
        string status
        date joined_at
        timestamptz departed_at
        uuid id PK
        timestamptz created_at
        timestamptz updated_at
    }
    company_invitations {
        uuid company_id FK
        string email
        string name
        string token_hash UK
        string role
        uuid department_id FK
        string designation
        string employee_code
        string phone
        string profile_type
        date joined_at
        timestamptz expires_at
        string status
        uuid invited_by_id FK
        timestamptz accepted_at
        uuid id PK
        timestamptz created_at
        timestamptz updated_at
    }
    bulk_import_jobs {
        uuid company_id FK
        uuid uploader_id FK
        string filename
        string storage_key
        int total_rows
        int success_count
        int failure_count
        string status
        json rows
        uuid id PK
        timestamptz created_at
        timestamptz updated_at
    }
    companies ||--o{ bulk_import_jobs : company_id
    companies ||--o{ company_invitations : company_id
    companies ||--o{ company_members : company_id
    companies ||--o{ departments : company_id
    departments ||--o{ company_invitations : department_id
    departments ||--o{ company_members : department_id
```

## Profiles

```mermaid
erDiagram
    profiles {
        uuid user_id FK
        uuid company_id FK
        string type
        string slug UK
        string display_name
        string title
        uuid photo_asset_id FK
        string email
        string phone
        string location
        text about
        text additional_info
        string theme
        uuid cover_asset_id FK
        string visibility
        string status
        uuid published_version_id FK
        timestamptz published_at
        uuid id PK
        timestamptz created_at
        timestamptz updated_at
    }
    visiting_card_details {
        uuid profile_id FK,UK
        string business_name
        uuid business_logo_asset_id FK
        text business_description
        string industry
        string whatsapp
        string website
        text address
        string maps_url
        json hours
        uuid card_front_asset_id FK
        uuid card_back_asset_id FK
        text ocr_text
        string ocr_engine
        timestamptz ocr_at
        text card_qr_text
        uuid brochure_asset_id FK
        string card_design
        uuid id PK
    }
    customer_submissions {
        string reference UK
        string status
        string full_name
        string company_name
        string mobile
        string email
        string card_design
        json details
        json original
        text notes
        timestamptz consent_at
        string consent_version
        string form_key UK
        string dedupe_key UK
        string source_hash
        timestamptz reviewed_at
        uuid profile_id FK,UK
        uuid id PK
        timestamptz created_at
        timestamptz updated_at
    }
    resume_details {
        uuid profile_id FK,UK
        text objective
        text summary
        int experience_years
        string current_company
        uuid resume_asset_id FK
        string availability
        string portfolio_url
        string whatsapp
        uuid id PK
    }
    education {
        string institution
        string degree
        string specialization
        string start_date
        string end_date
        string grade
        uuid profile_id FK
        int display_order
        uuid id PK
    }
    work_experience {
        string company
        string role
        string start_date
        string end_date
        bool is_current
        text responsibilities
        uuid profile_id FK
        int display_order
        uuid id PK
    }
    skills {
        string name
        string category
        string proficiency
        uuid profile_id FK
        int display_order
        uuid id PK
    }
    projects {
        string title
        text description
        json technologies
        string link
        uuid profile_id FK
        int display_order
        uuid id PK
    }
    certifications {
        string name
        string issuer
        string issue_date
        string expiry_date
        string credential_id
        string credential_url
        uuid profile_id FK
        int display_order
        uuid id PK
    }
    achievements {
        string title
        text description
        string date
        uuid profile_id FK
        int display_order
        uuid id PK
    }
    languages {
        string name
        string proficiency
        uuid profile_id FK
        int display_order
        uuid id PK
    }
    social_links {
        string platform
        string url
        uuid profile_id FK
        int display_order
        uuid id PK
    }
    business_services {
        string kind
        string name
        text description
        uuid profile_id FK
        int display_order
        uuid id PK
    }
    gallery_items {
        uuid asset_id FK
        string caption
        uuid profile_id FK
        int display_order
        uuid id PK
    }
    profile_versions {
        uuid profile_id FK
        int version_number
        json content
        uuid created_by_id FK
        timestamptz created_at
        uuid id PK
    }
    profile_reviews {
        uuid profile_id FK
        uuid version_id FK
        uuid reviewer_id FK
        string decision
        text remarks
        timestamptz created_at
        uuid id PK
    }
    profile_privacy {
        uuid profile_id FK
        string field
        string rule
        uuid id PK
    }
    profile_access_grants {
        uuid profile_id FK
        uuid viewer_id FK
        string token_hash UK
        string label
        timestamptz expires_at
        timestamptz revoked_at
        uuid created_by_id FK
        timestamptz created_at
        uuid id PK
    }
    profile_access_requests {
        uuid profile_id FK
        uuid requester_id FK
        string message
        string status
        timestamptz requested_at
        timestamptz reviewed_at
        uuid id PK
    }
    profile_events {
        uuid profile_id FK
        string event_type
        string source
        string detail
        string session_hash
        timestamptz occurred_at
        uuid id PK
    }
    media_assets {
        uuid owner_id FK
        uuid company_id FK
        string kind
        string storage_key UK
        string mime
        int bytes
        int width
        int height
        string access_level
        string scan_status
        string original_name
        uuid id PK
        timestamptz created_at
        timestamptz updated_at
    }
    media_assets ||--o{ gallery_items : asset_id
    media_assets ||--o{ profiles : cover_asset_id
    media_assets ||--o{ profiles : photo_asset_id
    media_assets ||--o{ resume_details : resume_asset_id
    media_assets ||--o{ visiting_card_details : brochure_asset_id
    media_assets ||--o{ visiting_card_details : business_logo_asset_id
    media_assets ||--o{ visiting_card_details : card_back_asset_id
    media_assets ||--o{ visiting_card_details : card_front_asset_id
    profile_versions ||--o{ profile_reviews : version_id
    profile_versions ||--o{ profiles : published_version_id
    profiles ||--o{ achievements : profile_id
    profiles ||--o{ business_services : profile_id
    profiles ||--o{ certifications : profile_id
    profiles ||--o{ education : profile_id
    profiles ||--o{ gallery_items : profile_id
    profiles ||--o{ languages : profile_id
    profiles ||--o{ profile_access_grants : profile_id
    profiles ||--o{ profile_access_requests : profile_id
    profiles ||--o{ profile_events : profile_id
    profiles ||--o{ profile_privacy : profile_id
    profiles ||--o{ profile_reviews : profile_id
    profiles ||--o{ profile_versions : profile_id
    profiles ||--o{ projects : profile_id
    profiles ||--o{ skills : profile_id
    profiles ||--o{ social_links : profile_id
    profiles ||--o{ work_experience : profile_id
    profiles ||--o| customer_submissions : profile_id
    profiles ||--o| resume_details : profile_id
    profiles ||--o| visiting_card_details : profile_id
```

## QR & cards

```mermaid
erDiagram
    qr_codes {
        uuid profile_id FK
        string token UK
        string url
        string label
        string status
        timestamptz revoked_at
        uuid replaced_by_id FK
        uuid svg_asset_id FK
        uuid png_asset_id FK
        uuid id PK
        timestamptz created_at
        timestamptz updated_at
    }
    qr_scan_logs {
        uuid qr_id FK
        timestamptz scanned_at
        string device
        string browser
        string session_hash
        string access_result
        uuid id PK
    }
    card_templates {
        string code UK
        string name
        text description
        string type
        string orientation
        bool premium
        bool active
        int sort_order
        uuid current_version_id FK
        uuid created_by_id FK
        uuid id PK
        timestamptz created_at
        timestamptz updated_at
    }
    template_versions {
        uuid template_id FK
        int version
        json spec
        uuid created_by_id FK
        timestamptz created_at
        uuid id PK
    }
    card_designs {
        uuid profile_id FK
        uuid template_version_id FK
        uuid qr_code_id FK
        string name
        json settings
        int version
        string status
        text review_remarks
        timestamptz submitted_at
        timestamptz approved_at
        uuid approved_by_id FK
        json approved_layout
        uuid pdf_asset_id FK
        uuid id PK
        timestamptz created_at
        timestamptz updated_at
    }
    card_templates ||--o{ template_versions : template_id
    qr_codes ||--o{ card_designs : qr_code_id
    qr_codes ||--o{ qr_scan_logs : qr_id
    template_versions ||--o{ card_designs : template_version_id
    template_versions ||--o{ card_templates : current_version_id
```

## Commerce & operations

```mermaid
erDiagram
    products {
        string sku UK
        string name
        string material
        string finish
        int price_paise
        json tiers
        bool active
        uuid id PK
        timestamptz created_at
        timestamptz updated_at
    }
    addresses {
        uuid user_id FK
        string recipient
        string phone
        string line1
        string line2
        string city
        string state
        string postal_code
        string country
        bool is_default
        uuid id PK
        timestamptz created_at
        timestamptz updated_at
    }
    orders {
        string order_number UK
        uuid user_id FK
        uuid company_id FK
        json shipping
        int subtotal_paise
        int discount_paise
        int tax_paise
        int shipping_paise
        int total_paise
        string currency
        string status
        string payment_status
        text customer_notes
        text admin_notes
        timestamptz paid_at
        timestamptz cancelled_at
        text cancel_reason
        uuid id PK
        timestamptz created_at
        timestamptz updated_at
    }
    order_items {
        uuid order_id FK
        uuid profile_id FK
        uuid design_id FK
        int design_version
        json design_snapshot
        uuid product_id FK
        string finish
        int quantity
        int unit_price_paise
        int list_price_paise
        int total_paise
        uuid print_asset_id FK
        json print_files
        string status
        uuid id PK
    }
    payments {
        uuid order_id FK
        string gateway
        bool is_simulated
        string gateway_order_id UK
        string gateway_payment_id UK
        int amount_paise
        int refunded_paise
        string currency
        string method
        string status
        text failure_reason
        timestamptz paid_at
        json raw
        uuid id PK
        timestamptz created_at
        timestamptz updated_at
    }
    refunds {
        uuid payment_id FK
        string gateway_refund_id UK
        int amount_paise
        string status
        text reason
        uuid created_by_id FK
        uuid id PK
        timestamptz created_at
        timestamptz updated_at
    }
    invoices {
        uuid order_id FK,UK
        string invoice_number UK
        uuid pdf_asset_id FK
        timestamptz issued_at
        uuid id PK
    }
    order_status_history {
        uuid order_id FK
        string old_status
        string new_status
        uuid actor_id FK
        text remarks
        timestamptz created_at
        uuid id PK
    }
    webhook_events {
        string gateway
        string event_id UK
        string event_type
        json payload
        string result
        timestamptz received_at
        uuid id PK
    }
    print_jobs {
        uuid order_item_id FK
        uuid operator_id FK
        uuid print_asset_id FK
        int quantity
        string status
        string qc_status
        int rejected_quantity
        text notes
        uuid reprint_of_id FK
        timestamptz completed_at
        uuid id PK
        timestamptz created_at
        timestamptz updated_at
    }
    shipments {
        uuid order_id FK
        string courier
        string tracking_number
        string tracking_url
        string status
        timestamptz dispatched_at
        date estimated_delivery
        timestamptz delivered_at
        uuid id PK
        timestamptz created_at
        timestamptz updated_at
    }
    order_items ||--o{ print_jobs : order_item_id
    orders ||--o{ order_items : order_id
    orders ||--o{ order_status_history : order_id
    orders ||--o{ payments : order_id
    orders ||--o{ shipments : order_id
    orders ||--o| invoices : order_id
    payments ||--o{ refunds : payment_id
    products ||--o{ order_items : product_id
```

## System

```mermaid
erDiagram
    settings {
        string key PK
        json value
        timestamptz updated_at
    }
    notifications {
        uuid user_id FK
        string title
        text message
        string type
        string link
        timestamptz read_at
        timestamptz created_at
        uuid id PK
    }
    audit_logs {
        uuid actor_id FK
        string action
        string entity_type
        string entity_id
        json metadata
        timestamptz created_at
        uuid id PK
    }
    email_outbox {
        string to_email
        string subject
        text body
        bool sent
        text error
        timestamptz created_at
        uuid id PK
    }
    stored_files {
        string key PK
        largebinary content
        string content_type
        int size
        timestamptz created_at
    }
```

## Cross-group relationships

| Table | Column | References |
|---|---|---|
| qr_codes | profile_id | profiles.id |
| qr_codes | svg_asset_id | media_assets.id |
| qr_codes | png_asset_id | media_assets.id |
| card_templates | created_by_id | users.id |
| template_versions | created_by_id | users.id |
| card_designs | profile_id | profiles.id |
| card_designs | pdf_asset_id | media_assets.id |
| card_designs | approved_by_id | users.id |
| addresses | user_id | users.id |
| orders | company_id | companies.id |
| orders | user_id | users.id |
| order_items | print_asset_id | media_assets.id |
| order_items | design_id | card_designs.id |
| order_items | profile_id | profiles.id |
| refunds | created_by_id | users.id |
| invoices | pdf_asset_id | media_assets.id |
| order_status_history | actor_id | users.id |
| companies | logo_asset_id | media_assets.id |
| companies | owner_id | users.id |
| company_members | user_id | users.id |
| company_invitations | invited_by_id | users.id |
| bulk_import_jobs | uploader_id | users.id |
| media_assets | owner_id | users.id |
| media_assets | company_id | companies.id |
| print_jobs | print_asset_id | media_assets.id |
| print_jobs | operator_id | users.id |
| profiles | company_id | companies.id |
| profiles | user_id | users.id |
| profile_versions | created_by_id | users.id |
| profile_reviews | reviewer_id | users.id |
| profile_access_grants | viewer_id | users.id |
| profile_access_grants | created_by_id | users.id |
| profile_access_requests | requester_id | users.id |
| notifications | user_id | users.id |
| audit_logs | actor_id | users.id |
