-- Sofzenix Smart Digital Identity Platform: MySQL 8.4 schema, exactly as the Alembic migrations create it
-- (reference only; generated with: DATABASE_URL=mysql+pymysql://... alembic upgrade head --sql).
-- A Docker installation creates it automatically; see docs/PRODUCTION_DEPLOYMENT.md, section 6a.

CREATE TABLE alembic_version (
    version_num VARCHAR(32) NOT NULL, 
    CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

-- Running upgrade  -> 618c53e46d8e

CREATE TABLE email_outbox (
    to_email VARCHAR(254) NOT NULL, 
    subject VARCHAR(300) NOT NULL, 
    body MEDIUMTEXT NOT NULL, 
    sent BOOL NOT NULL, 
    error MEDIUMTEXT, 
    created_at DATETIME(6) NOT NULL, 
    id CHAR(32) NOT NULL, 
    CONSTRAINT pk_email_outbox PRIMARY KEY (id)
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE INDEX ix_email_outbox_to_email ON email_outbox (to_email);

CREATE TABLE products (
    sku VARCHAR(40) NOT NULL, 
    name VARCHAR(120) NOT NULL, 
    material VARCHAR(60) NOT NULL, 
    finish VARCHAR(20) NOT NULL, 
    price_paise INTEGER NOT NULL, 
    tiers JSON NOT NULL, 
    active BOOL NOT NULL, 
    id CHAR(32) NOT NULL, 
    created_at DATETIME(6) NOT NULL, 
    updated_at DATETIME(6) NOT NULL, 
    CONSTRAINT pk_products PRIMARY KEY (id), 
    CONSTRAINT uq_products_sku UNIQUE (sku)
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE roles (
    id INTEGER NOT NULL AUTO_INCREMENT, 
    name VARCHAR(32) NOT NULL, 
    CONSTRAINT pk_roles PRIMARY KEY (id), 
    CONSTRAINT uq_roles_name UNIQUE (name)
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE settings (
    `key` VARCHAR(64) NOT NULL, 
    value JSON NOT NULL, 
    updated_at DATETIME(6) NOT NULL, 
    CONSTRAINT pk_settings PRIMARY KEY (`key`)
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE users (
    name VARCHAR(200) NOT NULL, 
    email VARCHAR(254) NOT NULL, 
    phone VARCHAR(32), 
    password_hash VARCHAR(255) NOT NULL, 
    email_verified_at DATETIME(6), 
    status VARCHAR(16) NOT NULL, 
    must_change_password BOOL NOT NULL, 
    mfa_secret VARCHAR(64), 
    mfa_enabled BOOL NOT NULL, 
    last_login_at DATETIME(6), 
    id CHAR(32) NOT NULL, 
    created_at DATETIME(6) NOT NULL, 
    updated_at DATETIME(6) NOT NULL, 
    CONSTRAINT pk_users PRIMARY KEY (id)
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE UNIQUE INDEX ix_users_email ON users (email);

CREATE INDEX ix_users_status ON users (status);

CREATE TABLE webhook_events (
    gateway VARCHAR(20) NOT NULL, 
    event_id VARCHAR(120) NOT NULL, 
    event_type VARCHAR(64) NOT NULL, 
    payload JSON NOT NULL, 
    result VARCHAR(32), 
    received_at DATETIME(6) NOT NULL, 
    id CHAR(32) NOT NULL, 
    CONSTRAINT pk_webhook_events PRIMARY KEY (id), 
    CONSTRAINT uq_webhook_events_event_id UNIQUE (event_id)
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE addresses (
    user_id CHAR(32) NOT NULL, 
    recipient VARCHAR(200) NOT NULL, 
    phone VARCHAR(32) NOT NULL, 
    line1 VARCHAR(300) NOT NULL, 
    line2 VARCHAR(300), 
    city VARCHAR(120) NOT NULL, 
    state VARCHAR(120) NOT NULL, 
    postal_code VARCHAR(16) NOT NULL, 
    country VARCHAR(2) NOT NULL, 
    is_default BOOL NOT NULL, 
    id CHAR(32) NOT NULL, 
    created_at DATETIME(6) NOT NULL, 
    updated_at DATETIME(6) NOT NULL, 
    CONSTRAINT pk_addresses PRIMARY KEY (id), 
    CONSTRAINT fk_addresses_user_id_users FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE INDEX ix_addresses_user_id ON addresses (user_id);

CREATE TABLE audit_logs (
    actor_id CHAR(32), 
    action VARCHAR(64) NOT NULL, 
    entity_type VARCHAR(40) NOT NULL, 
    entity_id VARCHAR(64), 
    metadata JSON NOT NULL, 
    created_at DATETIME(6) NOT NULL, 
    id CHAR(32) NOT NULL, 
    CONSTRAINT pk_audit_logs PRIMARY KEY (id), 
    CONSTRAINT fk_audit_logs_actor_id_users FOREIGN KEY(actor_id) REFERENCES users (id) ON DELETE SET NULL
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE INDEX ix_audit_logs_action ON audit_logs (action);

CREATE INDEX ix_audit_logs_actor_id ON audit_logs (actor_id);

CREATE INDEX ix_audit_logs_created_at ON audit_logs (created_at);

CREATE TABLE auth_sessions (
    user_id CHAR(32) NOT NULL, 
    refresh_token_hash VARCHAR(64) NOT NULL, 
    previous_token_hash VARCHAR(64), 
    mfa_verified BOOL NOT NULL, 
    expires_at DATETIME(6) NOT NULL, 
    revoked_at DATETIME(6), 
    revoked_reason VARCHAR(64), 
    user_agent VARCHAR(300), 
    created_at DATETIME(6) NOT NULL, 
    last_used_at DATETIME(6) NOT NULL, 
    id CHAR(32) NOT NULL, 
    CONSTRAINT pk_auth_sessions PRIMARY KEY (id), 
    CONSTRAINT fk_auth_sessions_user_id_users FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
    CONSTRAINT uq_auth_sessions_refresh_token_hash UNIQUE (refresh_token_hash)
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE INDEX ix_auth_sessions_previous_token_hash ON auth_sessions (previous_token_hash);

CREATE INDEX ix_auth_sessions_user_id ON auth_sessions (user_id);

CREATE TABLE card_templates (
    code VARCHAR(40) NOT NULL, 
    name VARCHAR(120) NOT NULL, 
    description MEDIUMTEXT, 
    type VARCHAR(16) NOT NULL, 
    orientation VARCHAR(16) NOT NULL, 
    premium BOOL NOT NULL, 
    active BOOL NOT NULL, 
    sort_order INTEGER NOT NULL, 
    current_version_id CHAR(32), 
    created_by_id CHAR(32), 
    id CHAR(32) NOT NULL, 
    created_at DATETIME(6) NOT NULL, 
    updated_at DATETIME(6) NOT NULL, 
    CONSTRAINT pk_card_templates PRIMARY KEY (id), 
    CONSTRAINT fk_card_templates_created_by_id_users FOREIGN KEY(created_by_id) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT uq_card_templates_code UNIQUE (code)
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE companies (
    owner_id CHAR(32), 
    name VARCHAR(200) NOT NULL, 
    slug VARCHAR(120) NOT NULL, 
    logo_asset_id CHAR(32), 
    industry VARCHAR(120), 
    website VARCHAR(300), 
    email VARCHAR(254) NOT NULL, 
    phone VARCHAR(32), 
    address MEDIUMTEXT, 
    city VARCHAR(120), 
    state VARCHAR(120), 
    postal_code VARCHAR(16), 
    country VARCHAR(2) NOT NULL, 
    gstin VARCHAR(15), 
    employee_count VARCHAR(16), 
    brand_primary VARCHAR(7) NOT NULL, 
    brand_accent VARCHAR(7) NOT NULL, 
    employee_editable_fields JSON NOT NULL, 
    status VARCHAR(16) NOT NULL, 
    verification_notes MEDIUMTEXT, 
    verified_at DATETIME(6), 
    id CHAR(32) NOT NULL, 
    created_at DATETIME(6) NOT NULL, 
    updated_at DATETIME(6) NOT NULL, 
    CONSTRAINT pk_companies PRIMARY KEY (id), 
    CONSTRAINT fk_companies_owner_id_users FOREIGN KEY(owner_id) REFERENCES users (id) ON DELETE SET NULL
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE UNIQUE INDEX ix_companies_slug ON companies (slug);

CREATE INDEX ix_companies_status ON companies (status);

CREATE TABLE consents (
    user_id CHAR(32) NOT NULL, 
    kind VARCHAR(32) NOT NULL, 
    version VARCHAR(16) NOT NULL, 
    accepted_at DATETIME(6) NOT NULL, 
    id CHAR(32) NOT NULL, 
    CONSTRAINT pk_consents PRIMARY KEY (id), 
    CONSTRAINT fk_consents_user_id_users FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE INDEX ix_consents_user_id ON consents (user_id);

CREATE TABLE media_assets (
    owner_id CHAR(32), 
    company_id CHAR(32), 
    kind VARCHAR(20) NOT NULL, 
    storage_key VARCHAR(300) NOT NULL, 
    mime VARCHAR(80) NOT NULL, 
    bytes INTEGER NOT NULL, 
    width INTEGER, 
    height INTEGER, 
    access_level VARCHAR(16) NOT NULL, 
    scan_status VARCHAR(16) NOT NULL, 
    original_name VARCHAR(255), 
    id CHAR(32) NOT NULL, 
    created_at DATETIME(6) NOT NULL, 
    updated_at DATETIME(6) NOT NULL, 
    CONSTRAINT pk_media_assets PRIMARY KEY (id), 
    CONSTRAINT fk_media_assets_owner_id_users FOREIGN KEY(owner_id) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT uq_media_assets_storage_key UNIQUE (storage_key)
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE INDEX ix_media_assets_company_id ON media_assets (company_id);

CREATE INDEX ix_media_assets_owner_id ON media_assets (owner_id);

CREATE TABLE notifications (
    user_id CHAR(32) NOT NULL, 
    title VARCHAR(200) NOT NULL, 
    message MEDIUMTEXT NOT NULL, 
    type VARCHAR(32) NOT NULL, 
    link VARCHAR(300), 
    read_at DATETIME(6), 
    created_at DATETIME(6) NOT NULL, 
    id CHAR(32) NOT NULL, 
    CONSTRAINT pk_notifications PRIMARY KEY (id), 
    CONSTRAINT fk_notifications_user_id_users FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE INDEX ix_notifications_created_at ON notifications (created_at);

CREATE INDEX ix_notifications_user_id ON notifications (user_id);

CREATE TABLE user_roles (
    user_id CHAR(32) NOT NULL, 
    role_id INTEGER NOT NULL, 
    CONSTRAINT pk_user_roles PRIMARY KEY (user_id, role_id), 
    CONSTRAINT fk_user_roles_role_id_roles FOREIGN KEY(role_id) REFERENCES roles (id) ON DELETE CASCADE, 
    CONSTRAINT fk_user_roles_user_id_users FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE verification_tokens (
    user_id CHAR(32) NOT NULL, 
    purpose VARCHAR(24) NOT NULL, 
    token_hash VARCHAR(64) NOT NULL, 
    expires_at DATETIME(6) NOT NULL, 
    used_at DATETIME(6), 
    created_at DATETIME(6) NOT NULL, 
    id CHAR(32) NOT NULL, 
    CONSTRAINT pk_verification_tokens PRIMARY KEY (id), 
    CONSTRAINT fk_verification_tokens_user_id_users FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
    CONSTRAINT uq_verification_tokens_token_hash UNIQUE (token_hash)
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE INDEX ix_verification_tokens_user_id ON verification_tokens (user_id);

CREATE TABLE bulk_import_jobs (
    company_id CHAR(32) NOT NULL, 
    uploader_id CHAR(32), 
    filename VARCHAR(255) NOT NULL, 
    storage_key VARCHAR(300), 
    total_rows INTEGER NOT NULL, 
    success_count INTEGER NOT NULL, 
    failure_count INTEGER NOT NULL, 
    status VARCHAR(16) NOT NULL, 
    `rows` JSON NOT NULL, 
    id CHAR(32) NOT NULL, 
    created_at DATETIME(6) NOT NULL, 
    updated_at DATETIME(6) NOT NULL, 
    CONSTRAINT pk_bulk_import_jobs PRIMARY KEY (id), 
    CONSTRAINT fk_bulk_import_jobs_company_id_companies FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
    CONSTRAINT fk_bulk_import_jobs_uploader_id_users FOREIGN KEY(uploader_id) REFERENCES users (id) ON DELETE SET NULL
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE INDEX ix_bulk_import_jobs_company_id ON bulk_import_jobs (company_id);

CREATE TABLE departments (
    company_id CHAR(32) NOT NULL, 
    name VARCHAR(120) NOT NULL, 
    id CHAR(32) NOT NULL, 
    created_at DATETIME(6) NOT NULL, 
    updated_at DATETIME(6) NOT NULL, 
    CONSTRAINT pk_departments PRIMARY KEY (id), 
    CONSTRAINT fk_departments_company_id_companies FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
    CONSTRAINT uq_departments_company_id_name UNIQUE (company_id, name)
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE INDEX ix_departments_company_id ON departments (company_id);

CREATE TABLE orders (
    order_number VARCHAR(32) NOT NULL, 
    user_id CHAR(32) NOT NULL, 
    company_id CHAR(32), 
    shipping JSON NOT NULL, 
    subtotal_paise INTEGER NOT NULL, 
    discount_paise INTEGER NOT NULL, 
    tax_paise INTEGER NOT NULL, 
    shipping_paise INTEGER NOT NULL, 
    total_paise INTEGER NOT NULL, 
    currency VARCHAR(3) NOT NULL, 
    status VARCHAR(24) NOT NULL, 
    payment_status VARCHAR(24) NOT NULL, 
    customer_notes MEDIUMTEXT, 
    admin_notes MEDIUMTEXT, 
    paid_at DATETIME(6), 
    cancelled_at DATETIME(6), 
    cancel_reason MEDIUMTEXT, 
    id CHAR(32) NOT NULL, 
    created_at DATETIME(6) NOT NULL, 
    updated_at DATETIME(6) NOT NULL, 
    CONSTRAINT pk_orders PRIMARY KEY (id), 
    CONSTRAINT ck_orders_total_nonneg CHECK (total_paise >= 0), 
    CONSTRAINT fk_orders_company_id_companies FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE RESTRICT, 
    CONSTRAINT fk_orders_user_id_users FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE RESTRICT
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE INDEX ix_orders_company_id ON orders (company_id);

CREATE UNIQUE INDEX ix_orders_order_number ON orders (order_number);

CREATE INDEX ix_orders_payment_status ON orders (payment_status);

CREATE INDEX ix_orders_status ON orders (status);

CREATE INDEX ix_orders_user_id ON orders (user_id);

CREATE TABLE profiles (
    user_id CHAR(32) NOT NULL, 
    company_id CHAR(32), 
    type VARCHAR(16) NOT NULL, 
    slug VARCHAR(80) NOT NULL, 
    display_name VARCHAR(200) NOT NULL, 
    title VARCHAR(200), 
    photo_asset_id CHAR(32), 
    email VARCHAR(254), 
    phone VARCHAR(32), 
    location VARCHAR(200), 
    about MEDIUMTEXT, 
    visibility VARCHAR(16) NOT NULL, 
    status VARCHAR(20) NOT NULL, 
    published_version_id CHAR(32), 
    published_at DATETIME(6), 
    id CHAR(32) NOT NULL, 
    created_at DATETIME(6) NOT NULL, 
    updated_at DATETIME(6) NOT NULL, 
    CONSTRAINT pk_profiles PRIMARY KEY (id), 
    CONSTRAINT fk_profiles_company_id_companies FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE RESTRICT, 
    CONSTRAINT fk_profiles_photo_asset_id_media_assets FOREIGN KEY(photo_asset_id) REFERENCES media_assets (id) ON DELETE SET NULL, 
    CONSTRAINT fk_profiles_user_id_users FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE INDEX ix_profiles_company_id ON profiles (company_id);

CREATE UNIQUE INDEX ix_profiles_slug ON profiles (slug);

CREATE INDEX ix_profiles_status ON profiles (status);

CREATE INDEX ix_profiles_user_id ON profiles (user_id);

CREATE TABLE template_versions (
    template_id CHAR(32) NOT NULL, 
    version INTEGER NOT NULL, 
    spec JSON NOT NULL, 
    created_by_id CHAR(32), 
    created_at DATETIME(6) NOT NULL, 
    id CHAR(32) NOT NULL, 
    CONSTRAINT pk_template_versions PRIMARY KEY (id), 
    CONSTRAINT fk_template_versions_created_by_id_users FOREIGN KEY(created_by_id) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT fk_template_versions_template_id_card_templates FOREIGN KEY(template_id) REFERENCES card_templates (id) ON DELETE CASCADE, 
    CONSTRAINT uq_template_versions_template_id_version UNIQUE (template_id, version)
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE INDEX ix_template_versions_template_id ON template_versions (template_id);

CREATE TABLE achievements (
    title VARCHAR(200) NOT NULL, 
    description MEDIUMTEXT, 
    date VARCHAR(10), 
    profile_id CHAR(32) NOT NULL, 
    display_order INTEGER NOT NULL, 
    id CHAR(32) NOT NULL, 
    CONSTRAINT pk_achievements PRIMARY KEY (id), 
    CONSTRAINT fk_achievements_profile_id_profiles FOREIGN KEY(profile_id) REFERENCES profiles (id) ON DELETE CASCADE
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE INDEX ix_achievements_profile_id ON achievements (profile_id);

CREATE TABLE business_services (
    kind VARCHAR(16) NOT NULL, 
    name VARCHAR(200) NOT NULL, 
    description MEDIUMTEXT, 
    profile_id CHAR(32) NOT NULL, 
    display_order INTEGER NOT NULL, 
    id CHAR(32) NOT NULL, 
    CONSTRAINT pk_business_services PRIMARY KEY (id), 
    CONSTRAINT fk_business_services_profile_id_profiles FOREIGN KEY(profile_id) REFERENCES profiles (id) ON DELETE CASCADE
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE INDEX ix_business_services_profile_id ON business_services (profile_id);

CREATE TABLE certifications (
    name VARCHAR(200) NOT NULL, 
    issuer VARCHAR(200), 
    issue_date VARCHAR(10), 
    expiry_date VARCHAR(10), 
    credential_id VARCHAR(120), 
    credential_url VARCHAR(300), 
    profile_id CHAR(32) NOT NULL, 
    display_order INTEGER NOT NULL, 
    id CHAR(32) NOT NULL, 
    CONSTRAINT pk_certifications PRIMARY KEY (id), 
    CONSTRAINT fk_certifications_profile_id_profiles FOREIGN KEY(profile_id) REFERENCES profiles (id) ON DELETE CASCADE
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE INDEX ix_certifications_profile_id ON certifications (profile_id);

CREATE TABLE company_invitations (
    company_id CHAR(32) NOT NULL, 
    email VARCHAR(254) NOT NULL, 
    name VARCHAR(200), 
    token_hash VARCHAR(64) NOT NULL, 
    `role` VARCHAR(16) NOT NULL, 
    department_id CHAR(32), 
    designation VARCHAR(200), 
    employee_code VARCHAR(64), 
    phone VARCHAR(32), 
    profile_type VARCHAR(16), 
    joined_at DATE, 
    expires_at DATETIME(6) NOT NULL, 
    status VARCHAR(16) NOT NULL, 
    invited_by_id CHAR(32), 
    accepted_at DATETIME(6), 
    id CHAR(32) NOT NULL, 
    created_at DATETIME(6) NOT NULL, 
    updated_at DATETIME(6) NOT NULL, 
    CONSTRAINT pk_company_invitations PRIMARY KEY (id), 
    CONSTRAINT fk_company_invitations_company_id_companies FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
    CONSTRAINT fk_company_invitations_department_id_departments FOREIGN KEY(department_id) REFERENCES departments (id) ON DELETE SET NULL, 
    CONSTRAINT fk_company_invitations_invited_by_id_users FOREIGN KEY(invited_by_id) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT uq_company_invitations_token_hash UNIQUE (token_hash)
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE INDEX ix_company_invitations_company_id ON company_invitations (company_id);

CREATE INDEX ix_company_invitations_email ON company_invitations (email);

CREATE TABLE company_members (
    company_id CHAR(32) NOT NULL, 
    user_id CHAR(32) NOT NULL, 
    department_id CHAR(32), 
    employee_code VARCHAR(64), 
    designation VARCHAR(200), 
    `role` VARCHAR(16) NOT NULL, 
    status VARCHAR(16) NOT NULL, 
    joined_at DATE, 
    departed_at DATETIME(6), 
    id CHAR(32) NOT NULL, 
    created_at DATETIME(6) NOT NULL, 
    updated_at DATETIME(6) NOT NULL, 
    CONSTRAINT pk_company_members PRIMARY KEY (id), 
    CONSTRAINT fk_company_members_company_id_companies FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE, 
    CONSTRAINT fk_company_members_department_id_departments FOREIGN KEY(department_id) REFERENCES departments (id) ON DELETE SET NULL, 
    CONSTRAINT fk_company_members_user_id_users FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
    CONSTRAINT uq_company_members_company_id_employee_code UNIQUE (company_id, employee_code), 
    CONSTRAINT uq_company_members_company_id_user_id UNIQUE (company_id, user_id)
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE INDEX ix_company_members_company_id ON company_members (company_id);

CREATE INDEX ix_company_members_status ON company_members (status);

CREATE INDEX ix_company_members_user_id ON company_members (user_id);

CREATE TABLE education (
    institution VARCHAR(200) NOT NULL, 
    degree VARCHAR(200), 
    specialization VARCHAR(200), 
    start_date VARCHAR(10), 
    end_date VARCHAR(10), 
    grade VARCHAR(40), 
    profile_id CHAR(32) NOT NULL, 
    display_order INTEGER NOT NULL, 
    id CHAR(32) NOT NULL, 
    CONSTRAINT pk_education PRIMARY KEY (id), 
    CONSTRAINT fk_education_profile_id_profiles FOREIGN KEY(profile_id) REFERENCES profiles (id) ON DELETE CASCADE
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE INDEX ix_education_profile_id ON education (profile_id);

CREATE TABLE gallery_items (
    asset_id CHAR(32) NOT NULL, 
    caption VARCHAR(200), 
    profile_id CHAR(32) NOT NULL, 
    display_order INTEGER NOT NULL, 
    id CHAR(32) NOT NULL, 
    CONSTRAINT pk_gallery_items PRIMARY KEY (id), 
    CONSTRAINT fk_gallery_items_asset_id_media_assets FOREIGN KEY(asset_id) REFERENCES media_assets (id) ON DELETE CASCADE, 
    CONSTRAINT fk_gallery_items_profile_id_profiles FOREIGN KEY(profile_id) REFERENCES profiles (id) ON DELETE CASCADE
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE INDEX ix_gallery_items_profile_id ON gallery_items (profile_id);

CREATE TABLE invoices (
    order_id CHAR(32) NOT NULL, 
    invoice_number VARCHAR(32) NOT NULL, 
    pdf_asset_id CHAR(32), 
    issued_at DATETIME(6) NOT NULL, 
    id CHAR(32) NOT NULL, 
    CONSTRAINT pk_invoices PRIMARY KEY (id), 
    CONSTRAINT fk_invoices_order_id_orders FOREIGN KEY(order_id) REFERENCES orders (id) ON DELETE RESTRICT, 
    CONSTRAINT fk_invoices_pdf_asset_id_media_assets FOREIGN KEY(pdf_asset_id) REFERENCES media_assets (id) ON DELETE SET NULL, 
    CONSTRAINT uq_invoices_invoice_number UNIQUE (invoice_number), 
    CONSTRAINT uq_invoices_order_id UNIQUE (order_id)
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE languages (
    name VARCHAR(80) NOT NULL, 
    proficiency VARCHAR(20), 
    profile_id CHAR(32) NOT NULL, 
    display_order INTEGER NOT NULL, 
    id CHAR(32) NOT NULL, 
    CONSTRAINT pk_languages PRIMARY KEY (id), 
    CONSTRAINT fk_languages_profile_id_profiles FOREIGN KEY(profile_id) REFERENCES profiles (id) ON DELETE CASCADE
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE INDEX ix_languages_profile_id ON languages (profile_id);

CREATE TABLE order_status_history (
    order_id CHAR(32) NOT NULL, 
    old_status VARCHAR(24), 
    new_status VARCHAR(24) NOT NULL, 
    actor_id CHAR(32), 
    remarks MEDIUMTEXT, 
    created_at DATETIME(6) NOT NULL, 
    id CHAR(32) NOT NULL, 
    CONSTRAINT pk_order_status_history PRIMARY KEY (id), 
    CONSTRAINT fk_order_status_history_actor_id_users FOREIGN KEY(actor_id) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT fk_order_status_history_order_id_orders FOREIGN KEY(order_id) REFERENCES orders (id) ON DELETE CASCADE
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE INDEX ix_order_status_history_order_id ON order_status_history (order_id);

CREATE TABLE payments (
    order_id CHAR(32) NOT NULL, 
    gateway VARCHAR(20) NOT NULL, 
    is_simulated BOOL NOT NULL, 
    gateway_order_id VARCHAR(64) NOT NULL, 
    gateway_payment_id VARCHAR(64), 
    amount_paise INTEGER NOT NULL, 
    refunded_paise INTEGER NOT NULL, 
    currency VARCHAR(3) NOT NULL, 
    method VARCHAR(32), 
    status VARCHAR(24) NOT NULL, 
    failure_reason MEDIUMTEXT, 
    paid_at DATETIME(6), 
    raw JSON NOT NULL, 
    id CHAR(32) NOT NULL, 
    created_at DATETIME(6) NOT NULL, 
    updated_at DATETIME(6) NOT NULL, 
    CONSTRAINT pk_payments PRIMARY KEY (id), 
    CONSTRAINT fk_payments_order_id_orders FOREIGN KEY(order_id) REFERENCES orders (id) ON DELETE RESTRICT, 
    CONSTRAINT uq_payments_gateway_order_id UNIQUE (gateway_order_id), 
    CONSTRAINT uq_payments_gateway_payment_id UNIQUE (gateway_payment_id)
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE INDEX ix_payments_order_id ON payments (order_id);

CREATE INDEX ix_payments_status ON payments (status);

CREATE TABLE profile_access_grants (
    profile_id CHAR(32) NOT NULL, 
    viewer_id CHAR(32), 
    token_hash VARCHAR(64), 
    label VARCHAR(120), 
    expires_at DATETIME(6), 
    revoked_at DATETIME(6), 
    created_by_id CHAR(32), 
    created_at DATETIME(6) NOT NULL, 
    id CHAR(32) NOT NULL, 
    CONSTRAINT pk_profile_access_grants PRIMARY KEY (id), 
    CONSTRAINT fk_profile_access_grants_created_by_id_users FOREIGN KEY(created_by_id) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT fk_profile_access_grants_profile_id_profiles FOREIGN KEY(profile_id) REFERENCES profiles (id) ON DELETE CASCADE, 
    CONSTRAINT fk_profile_access_grants_viewer_id_users FOREIGN KEY(viewer_id) REFERENCES users (id) ON DELETE CASCADE, 
    CONSTRAINT uq_profile_access_grants_token_hash UNIQUE (token_hash)
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE INDEX ix_profile_access_grants_profile_id ON profile_access_grants (profile_id);

CREATE INDEX ix_profile_access_grants_viewer_id ON profile_access_grants (viewer_id);

CREATE TABLE profile_access_requests (
    profile_id CHAR(32) NOT NULL, 
    requester_id CHAR(32) NOT NULL, 
    message VARCHAR(500), 
    status VARCHAR(16) NOT NULL, 
    requested_at DATETIME(6) NOT NULL, 
    reviewed_at DATETIME(6), 
    id CHAR(32) NOT NULL, 
    CONSTRAINT pk_profile_access_requests PRIMARY KEY (id), 
    CONSTRAINT fk_profile_access_requests_profile_id_profiles FOREIGN KEY(profile_id) REFERENCES profiles (id) ON DELETE CASCADE, 
    CONSTRAINT fk_profile_access_requests_requester_id_users FOREIGN KEY(requester_id) REFERENCES users (id) ON DELETE CASCADE
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE INDEX ix_profile_access_requests_profile_id ON profile_access_requests (profile_id);

CREATE INDEX ix_profile_access_requests_requester_id ON profile_access_requests (requester_id);

CREATE TABLE profile_events (
    profile_id CHAR(32) NOT NULL, 
    event_type VARCHAR(24) NOT NULL, 
    source VARCHAR(16), 
    detail VARCHAR(40), 
    session_hash VARCHAR(64), 
    occurred_at DATETIME(6) NOT NULL, 
    id CHAR(32) NOT NULL, 
    CONSTRAINT pk_profile_events PRIMARY KEY (id), 
    CONSTRAINT fk_profile_events_profile_id_profiles FOREIGN KEY(profile_id) REFERENCES profiles (id) ON DELETE CASCADE
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE INDEX ix_profile_events_profile_time ON profile_events (profile_id, occurred_at);

CREATE TABLE profile_privacy (
    profile_id CHAR(32) NOT NULL, 
    field VARCHAR(32) NOT NULL, 
    rule VARCHAR(16) NOT NULL, 
    id CHAR(32) NOT NULL, 
    CONSTRAINT pk_profile_privacy PRIMARY KEY (id), 
    CONSTRAINT fk_profile_privacy_profile_id_profiles FOREIGN KEY(profile_id) REFERENCES profiles (id) ON DELETE CASCADE, 
    CONSTRAINT uq_profile_privacy_profile_id_field UNIQUE (profile_id, field)
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE profile_versions (
    profile_id CHAR(32) NOT NULL, 
    version_number INTEGER NOT NULL, 
    content JSON NOT NULL, 
    created_by_id CHAR(32), 
    created_at DATETIME(6) NOT NULL, 
    id CHAR(32) NOT NULL, 
    CONSTRAINT pk_profile_versions PRIMARY KEY (id), 
    CONSTRAINT fk_profile_versions_created_by_id_users FOREIGN KEY(created_by_id) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT fk_profile_versions_profile_id_profiles FOREIGN KEY(profile_id) REFERENCES profiles (id) ON DELETE CASCADE, 
    CONSTRAINT uq_profile_versions_profile_id_version_number UNIQUE (profile_id, version_number)
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE INDEX ix_profile_versions_profile_id ON profile_versions (profile_id);

CREATE TABLE projects (
    title VARCHAR(200) NOT NULL, 
    description MEDIUMTEXT, 
    technologies JSON NOT NULL, 
    link VARCHAR(300), 
    profile_id CHAR(32) NOT NULL, 
    display_order INTEGER NOT NULL, 
    id CHAR(32) NOT NULL, 
    CONSTRAINT pk_projects PRIMARY KEY (id), 
    CONSTRAINT fk_projects_profile_id_profiles FOREIGN KEY(profile_id) REFERENCES profiles (id) ON DELETE CASCADE
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE INDEX ix_projects_profile_id ON projects (profile_id);

CREATE TABLE qr_codes (
    profile_id CHAR(32) NOT NULL, 
    token VARCHAR(48) NOT NULL, 
    url VARCHAR(300) NOT NULL, 
    label VARCHAR(80) NOT NULL, 
    status VARCHAR(16) NOT NULL, 
    revoked_at DATETIME(6), 
    replaced_by_id CHAR(32), 
    svg_asset_id CHAR(32), 
    png_asset_id CHAR(32), 
    id CHAR(32) NOT NULL, 
    created_at DATETIME(6) NOT NULL, 
    updated_at DATETIME(6) NOT NULL, 
    CONSTRAINT pk_qr_codes PRIMARY KEY (id), 
    CONSTRAINT fk_qr_codes_png_asset_id_media_assets FOREIGN KEY(png_asset_id) REFERENCES media_assets (id) ON DELETE SET NULL, 
    CONSTRAINT fk_qr_codes_profile_id_profiles FOREIGN KEY(profile_id) REFERENCES profiles (id) ON DELETE CASCADE, 
    CONSTRAINT fk_qr_codes_replaced_by_id_qr_codes FOREIGN KEY(replaced_by_id) REFERENCES qr_codes (id) ON DELETE SET NULL, 
    CONSTRAINT fk_qr_codes_svg_asset_id_media_assets FOREIGN KEY(svg_asset_id) REFERENCES media_assets (id) ON DELETE SET NULL
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE INDEX ix_qr_codes_profile_id ON qr_codes (profile_id);

CREATE UNIQUE INDEX ix_qr_codes_token ON qr_codes (token);

CREATE TABLE resume_details (
    profile_id CHAR(32) NOT NULL, 
    objective MEDIUMTEXT, 
    summary MEDIUMTEXT, 
    experience_years INTEGER, 
    current_company VARCHAR(200), 
    resume_asset_id CHAR(32), 
    availability VARCHAR(32), 
    portfolio_url VARCHAR(300), 
    whatsapp VARCHAR(32), 
    id CHAR(32) NOT NULL, 
    CONSTRAINT pk_resume_details PRIMARY KEY (id), 
    CONSTRAINT fk_resume_details_profile_id_profiles FOREIGN KEY(profile_id) REFERENCES profiles (id) ON DELETE CASCADE, 
    CONSTRAINT fk_resume_details_resume_asset_id_media_assets FOREIGN KEY(resume_asset_id) REFERENCES media_assets (id) ON DELETE SET NULL, 
    CONSTRAINT uq_resume_details_profile_id UNIQUE (profile_id)
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE shipments (
    order_id CHAR(32) NOT NULL, 
    courier VARCHAR(120) NOT NULL, 
    tracking_number VARCHAR(120) NOT NULL, 
    tracking_url VARCHAR(500), 
    status VARCHAR(16) NOT NULL, 
    dispatched_at DATETIME(6), 
    estimated_delivery DATE, 
    delivered_at DATETIME(6), 
    id CHAR(32) NOT NULL, 
    created_at DATETIME(6) NOT NULL, 
    updated_at DATETIME(6) NOT NULL, 
    CONSTRAINT pk_shipments PRIMARY KEY (id), 
    CONSTRAINT fk_shipments_order_id_orders FOREIGN KEY(order_id) REFERENCES orders (id) ON DELETE CASCADE
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE INDEX ix_shipments_order_id ON shipments (order_id);

CREATE TABLE skills (
    name VARCHAR(80) NOT NULL, 
    category VARCHAR(80), 
    proficiency VARCHAR(20), 
    profile_id CHAR(32) NOT NULL, 
    display_order INTEGER NOT NULL, 
    id CHAR(32) NOT NULL, 
    CONSTRAINT pk_skills PRIMARY KEY (id), 
    CONSTRAINT fk_skills_profile_id_profiles FOREIGN KEY(profile_id) REFERENCES profiles (id) ON DELETE CASCADE
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE INDEX ix_skills_profile_id ON skills (profile_id);

CREATE TABLE social_links (
    platform VARCHAR(32) NOT NULL, 
    url VARCHAR(300) NOT NULL, 
    profile_id CHAR(32) NOT NULL, 
    display_order INTEGER NOT NULL, 
    id CHAR(32) NOT NULL, 
    CONSTRAINT pk_social_links PRIMARY KEY (id), 
    CONSTRAINT fk_social_links_profile_id_profiles FOREIGN KEY(profile_id) REFERENCES profiles (id) ON DELETE CASCADE
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE INDEX ix_social_links_profile_id ON social_links (profile_id);

CREATE TABLE visiting_card_details (
    profile_id CHAR(32) NOT NULL, 
    business_name VARCHAR(200), 
    business_logo_asset_id CHAR(32), 
    business_description MEDIUMTEXT, 
    industry VARCHAR(120), 
    whatsapp VARCHAR(32), 
    website VARCHAR(300), 
    address MEDIUMTEXT, 
    maps_url VARCHAR(500), 
    hours JSON NOT NULL, 
    id CHAR(32) NOT NULL, 
    CONSTRAINT pk_visiting_card_details PRIMARY KEY (id), 
    CONSTRAINT fk_visiting_card_details_business_logo_asset_id_media_assets FOREIGN KEY(business_logo_asset_id) REFERENCES media_assets (id) ON DELETE SET NULL, 
    CONSTRAINT fk_visiting_card_details_profile_id_profiles FOREIGN KEY(profile_id) REFERENCES profiles (id) ON DELETE CASCADE, 
    CONSTRAINT uq_visiting_card_details_profile_id UNIQUE (profile_id)
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE TABLE work_experience (
    company VARCHAR(200) NOT NULL, 
    `role` VARCHAR(200) NOT NULL, 
    start_date VARCHAR(10), 
    end_date VARCHAR(10), 
    is_current BOOL NOT NULL, 
    responsibilities MEDIUMTEXT, 
    profile_id CHAR(32) NOT NULL, 
    display_order INTEGER NOT NULL, 
    id CHAR(32) NOT NULL, 
    CONSTRAINT pk_work_experience PRIMARY KEY (id), 
    CONSTRAINT fk_work_experience_profile_id_profiles FOREIGN KEY(profile_id) REFERENCES profiles (id) ON DELETE CASCADE
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE INDEX ix_work_experience_profile_id ON work_experience (profile_id);

CREATE TABLE card_designs (
    profile_id CHAR(32) NOT NULL, 
    template_version_id CHAR(32) NOT NULL, 
    qr_code_id CHAR(32), 
    name VARCHAR(120) NOT NULL, 
    settings JSON NOT NULL, 
    version INTEGER NOT NULL, 
    status VARCHAR(20) NOT NULL, 
    review_remarks MEDIUMTEXT, 
    submitted_at DATETIME(6), 
    approved_at DATETIME(6), 
    approved_by_id CHAR(32), 
    approved_layout JSON, 
    pdf_asset_id CHAR(32), 
    id CHAR(32) NOT NULL, 
    created_at DATETIME(6) NOT NULL, 
    updated_at DATETIME(6) NOT NULL, 
    CONSTRAINT pk_card_designs PRIMARY KEY (id), 
    CONSTRAINT fk_card_designs_approved_by_id_users FOREIGN KEY(approved_by_id) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT fk_card_designs_pdf_asset_id_media_assets FOREIGN KEY(pdf_asset_id) REFERENCES media_assets (id) ON DELETE SET NULL, 
    CONSTRAINT fk_card_designs_profile_id_profiles FOREIGN KEY(profile_id) REFERENCES profiles (id) ON DELETE CASCADE, 
    CONSTRAINT fk_card_designs_qr_code_id_qr_codes FOREIGN KEY(qr_code_id) REFERENCES qr_codes (id) ON DELETE SET NULL, 
    CONSTRAINT fk_card_designs_template_version_id_template_versions FOREIGN KEY(template_version_id) REFERENCES template_versions (id) ON DELETE RESTRICT
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE INDEX ix_card_designs_profile_id ON card_designs (profile_id);

CREATE INDEX ix_card_designs_status ON card_designs (status);

CREATE TABLE profile_reviews (
    profile_id CHAR(32) NOT NULL, 
    version_id CHAR(32), 
    reviewer_id CHAR(32), 
    decision VARCHAR(24) NOT NULL, 
    remarks MEDIUMTEXT, 
    created_at DATETIME(6) NOT NULL, 
    id CHAR(32) NOT NULL, 
    CONSTRAINT pk_profile_reviews PRIMARY KEY (id), 
    CONSTRAINT fk_profile_reviews_profile_id_profiles FOREIGN KEY(profile_id) REFERENCES profiles (id) ON DELETE CASCADE, 
    CONSTRAINT fk_profile_reviews_reviewer_id_users FOREIGN KEY(reviewer_id) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT fk_profile_reviews_version_id_profile_versions FOREIGN KEY(version_id) REFERENCES profile_versions (id) ON DELETE SET NULL
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE INDEX ix_profile_reviews_profile_id ON profile_reviews (profile_id);

CREATE TABLE qr_scan_logs (
    qr_id CHAR(32) NOT NULL, 
    scanned_at DATETIME(6) NOT NULL, 
    device VARCHAR(32), 
    browser VARCHAR(32), 
    session_hash VARCHAR(64), 
    access_result VARCHAR(16) NOT NULL, 
    id CHAR(32) NOT NULL, 
    CONSTRAINT pk_qr_scan_logs PRIMARY KEY (id), 
    CONSTRAINT fk_qr_scan_logs_qr_id_qr_codes FOREIGN KEY(qr_id) REFERENCES qr_codes (id) ON DELETE CASCADE
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE INDEX ix_qr_scan_logs_qr_time ON qr_scan_logs (qr_id, scanned_at);

CREATE TABLE refunds (
    payment_id CHAR(32) NOT NULL, 
    gateway_refund_id VARCHAR(64), 
    amount_paise INTEGER NOT NULL, 
    status VARCHAR(16) NOT NULL, 
    reason MEDIUMTEXT, 
    created_by_id CHAR(32), 
    id CHAR(32) NOT NULL, 
    created_at DATETIME(6) NOT NULL, 
    updated_at DATETIME(6) NOT NULL, 
    CONSTRAINT pk_refunds PRIMARY KEY (id), 
    CONSTRAINT fk_refunds_created_by_id_users FOREIGN KEY(created_by_id) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT fk_refunds_payment_id_payments FOREIGN KEY(payment_id) REFERENCES payments (id) ON DELETE RESTRICT, 
    CONSTRAINT uq_refunds_gateway_refund_id UNIQUE (gateway_refund_id)
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE INDEX ix_refunds_payment_id ON refunds (payment_id);

CREATE TABLE order_items (
    order_id CHAR(32) NOT NULL, 
    profile_id CHAR(32) NOT NULL, 
    design_id CHAR(32) NOT NULL, 
    design_version INTEGER NOT NULL, 
    design_snapshot JSON NOT NULL, 
    product_id CHAR(32) NOT NULL, 
    finish VARCHAR(20) NOT NULL, 
    quantity INTEGER NOT NULL, 
    unit_price_paise INTEGER NOT NULL, 
    list_price_paise INTEGER NOT NULL, 
    total_paise INTEGER NOT NULL, 
    print_asset_id CHAR(32), 
    print_files JSON NOT NULL, 
    status VARCHAR(24) NOT NULL, 
    id CHAR(32) NOT NULL, 
    CONSTRAINT pk_order_items PRIMARY KEY (id), 
    CONSTRAINT ck_order_items_qty_positive CHECK (quantity > 0), 
    CONSTRAINT fk_order_items_design_id_card_designs FOREIGN KEY(design_id) REFERENCES card_designs (id) ON DELETE RESTRICT, 
    CONSTRAINT fk_order_items_order_id_orders FOREIGN KEY(order_id) REFERENCES orders (id) ON DELETE CASCADE, 
    CONSTRAINT fk_order_items_print_asset_id_media_assets FOREIGN KEY(print_asset_id) REFERENCES media_assets (id) ON DELETE SET NULL, 
    CONSTRAINT fk_order_items_product_id_products FOREIGN KEY(product_id) REFERENCES products (id) ON DELETE RESTRICT, 
    CONSTRAINT fk_order_items_profile_id_profiles FOREIGN KEY(profile_id) REFERENCES profiles (id) ON DELETE RESTRICT
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE INDEX ix_order_items_order_id ON order_items (order_id);

CREATE TABLE print_jobs (
    order_item_id CHAR(32) NOT NULL, 
    operator_id CHAR(32), 
    print_asset_id CHAR(32), 
    quantity INTEGER NOT NULL, 
    status VARCHAR(16) NOT NULL, 
    qc_status VARCHAR(16), 
    rejected_quantity INTEGER NOT NULL, 
    notes MEDIUMTEXT, 
    reprint_of_id CHAR(32), 
    completed_at DATETIME(6), 
    id CHAR(32) NOT NULL, 
    created_at DATETIME(6) NOT NULL, 
    updated_at DATETIME(6) NOT NULL, 
    CONSTRAINT pk_print_jobs PRIMARY KEY (id), 
    CONSTRAINT fk_print_jobs_operator_id_users FOREIGN KEY(operator_id) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT fk_print_jobs_order_item_id_order_items FOREIGN KEY(order_item_id) REFERENCES order_items (id) ON DELETE CASCADE, 
    CONSTRAINT fk_print_jobs_print_asset_id_media_assets FOREIGN KEY(print_asset_id) REFERENCES media_assets (id) ON DELETE SET NULL, 
    CONSTRAINT fk_print_jobs_reprint_of_id_print_jobs FOREIGN KEY(reprint_of_id) REFERENCES print_jobs (id) ON DELETE SET NULL
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE INDEX ix_print_jobs_operator_id ON print_jobs (operator_id);

CREATE INDEX ix_print_jobs_order_item_id ON print_jobs (order_item_id);

CREATE INDEX ix_print_jobs_status ON print_jobs (status);

ALTER TABLE card_templates ADD CONSTRAINT fk_card_templates_current_version_id_template_versions FOREIGN KEY(current_version_id) REFERENCES template_versions (id) ON DELETE SET NULL;

ALTER TABLE companies ADD CONSTRAINT fk_companies_logo_asset_id_media_assets FOREIGN KEY(logo_asset_id) REFERENCES media_assets (id) ON DELETE SET NULL;

ALTER TABLE media_assets ADD CONSTRAINT fk_media_assets_company_id_companies FOREIGN KEY(company_id) REFERENCES companies (id) ON DELETE CASCADE;

ALTER TABLE profiles ADD CONSTRAINT fk_profiles_published_version_id_profile_versions FOREIGN KEY(published_version_id) REFERENCES profile_versions (id) ON DELETE SET NULL;

INSERT INTO alembic_version (version_num) VALUES ('618c53e46d8e');

-- Running upgrade 618c53e46d8e -> 6f560843da06

ALTER TABLE users ADD COLUMN mfa_last_step INTEGER;

UPDATE alembic_version SET version_num='6f560843da06' WHERE alembic_version.version_num = '618c53e46d8e';

-- Running upgrade 6f560843da06 -> 7a1c2e9b4d10

ALTER TABLE profiles ADD COLUMN theme VARCHAR(20) NOT NULL DEFAULT 'classic';

ALTER TABLE profiles ADD COLUMN cover_asset_id CHAR(32);

ALTER TABLE profiles ADD CONSTRAINT fk_profiles_cover_asset_id_media_assets FOREIGN KEY(cover_asset_id) REFERENCES media_assets (id) ON DELETE SET NULL;

UPDATE alembic_version SET version_num='7a1c2e9b4d10' WHERE alembic_version.version_num = '6f560843da06';

-- Running upgrade 7a1c2e9b4d10 -> b3d5f7a9c1e2

ALTER TABLE profiles ADD COLUMN additional_info MEDIUMTEXT;

UPDATE alembic_version SET version_num='b3d5f7a9c1e2' WHERE alembic_version.version_num = '7a1c2e9b4d10';

-- Running upgrade b3d5f7a9c1e2 -> c4e6a8b0d2f3

CREATE TABLE stored_files (
    `key` VARCHAR(300) NOT NULL, 
    content LONGBLOB NOT NULL, 
    content_type VARCHAR(100) NOT NULL, 
    size INTEGER NOT NULL, 
    created_at DATETIME(6) NOT NULL, 
    CONSTRAINT pk_stored_files PRIMARY KEY (`key`)
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

UPDATE alembic_version SET version_num='c4e6a8b0d2f3' WHERE alembic_version.version_num = 'b3d5f7a9c1e2';

-- Running upgrade c4e6a8b0d2f3 -> d6f8b0c2e4a5

ALTER TABLE visiting_card_details ADD COLUMN card_front_asset_id CHAR(32);

ALTER TABLE visiting_card_details ADD COLUMN card_back_asset_id CHAR(32);

ALTER TABLE visiting_card_details ADD COLUMN ocr_text MEDIUMTEXT;

ALTER TABLE visiting_card_details ADD COLUMN ocr_engine VARCHAR(80);

ALTER TABLE visiting_card_details ADD COLUMN ocr_at DATETIME(6);

ALTER TABLE visiting_card_details ADD COLUMN card_qr_text MEDIUMTEXT;

ALTER TABLE visiting_card_details ADD CONSTRAINT fk_visiting_card_details_card_front_asset_id_media_assets FOREIGN KEY(card_front_asset_id) REFERENCES media_assets (id) ON DELETE SET NULL;

ALTER TABLE visiting_card_details ADD CONSTRAINT fk_visiting_card_details_card_back_asset_id_media_assets FOREIGN KEY(card_back_asset_id) REFERENCES media_assets (id) ON DELETE SET NULL;

UPDATE alembic_version SET version_num='d6f8b0c2e4a5' WHERE alembic_version.version_num = 'c4e6a8b0d2f3';

-- Running upgrade d6f8b0c2e4a5 -> e7a9c1d3f5b7

ALTER TABLE visiting_card_details ADD COLUMN brochure_asset_id CHAR(32);

ALTER TABLE visiting_card_details ADD CONSTRAINT fk_visiting_card_details_brochure_asset_id_media_assets FOREIGN KEY(brochure_asset_id) REFERENCES media_assets (id) ON DELETE SET NULL;

UPDATE alembic_version SET version_num='e7a9c1d3f5b7' WHERE alembic_version.version_num = 'd6f8b0c2e4a5';

-- Running upgrade e7a9c1d3f5b7 -> f8b0d2e4a6c9

CREATE TABLE customer_submissions (
    reference VARCHAR(16) NOT NULL, 
    status VARCHAR(16) NOT NULL, 
    full_name VARCHAR(200) NOT NULL, 
    company_name VARCHAR(200), 
    mobile VARCHAR(32), 
    email VARCHAR(254), 
    card_design VARCHAR(40), 
    details JSON NOT NULL, 
    original JSON NOT NULL, 
    notes MEDIUMTEXT, 
    consent_at DATETIME(6) NOT NULL, 
    consent_version VARCHAR(20) NOT NULL, 
    form_key VARCHAR(64) NOT NULL, 
    dedupe_key VARCHAR(64) NOT NULL, 
    source_hash VARCHAR(64) NOT NULL, 
    reviewed_at DATETIME(6), 
    profile_id CHAR(32), 
    id CHAR(32) NOT NULL, 
    created_at DATETIME(6) NOT NULL, 
    updated_at DATETIME(6) NOT NULL, 
    CONSTRAINT pk_customer_submissions PRIMARY KEY (id), 
    CONSTRAINT fk_customer_submissions_profile_id_profiles FOREIGN KEY(profile_id) REFERENCES profiles (id) ON DELETE SET NULL, 
    CONSTRAINT uq_customer_submissions_reference UNIQUE (reference), 
    CONSTRAINT uq_customer_submissions_form_key UNIQUE (form_key), 
    CONSTRAINT uq_customer_submissions_dedupe_key UNIQUE (dedupe_key), 
    CONSTRAINT uq_customer_submissions_profile_id UNIQUE (profile_id)
)ENGINE=InnoDB CHARSET=utf8mb4 COLLATE utf8mb4_0900_bin;

CREATE INDEX ix_customer_submissions_status ON customer_submissions (status);

CREATE INDEX ix_customer_submissions_source_hash ON customer_submissions (source_hash);

ALTER TABLE visiting_card_details ADD COLUMN card_design VARCHAR(40);

UPDATE alembic_version SET version_num='f8b0d2e4a6c9' WHERE alembic_version.version_num = 'e7a9c1d3f5b7';

