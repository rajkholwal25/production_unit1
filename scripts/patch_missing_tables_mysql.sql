-- Run on unit_1 when tables are missing (error 1146).
-- Prefer: python -m flask ensure-tables  OR  flask db upgrade  on the app server.

USE unit_1;

CREATE TABLE IF NOT EXISTS item_master (
    id INTEGER NOT NULL AUTO_INCREMENT,
    item_code VARCHAR(128) NOT NULL,
    item_name VARCHAR(128) NOT NULL,
    item_type VARCHAR(16) NOT NULL,
    parent_fg_code VARCHAR(128),
    process_code VARCHAR(32),
    material_type VARCHAR(32),
    thickness NUMERIC(10, 3),
    coating VARCHAR(16),
    pattern_id INTEGER,
    bom_template_id INTEGER,
    generated_fg_id INTEGER,
    warehouse_code VARCHAR(64),
    items_group_code INTEGER,
    invntry_uom VARCHAR(16),
    sal_unit_msr VARCHAR(16),
    buy_unit_msr VARCHAR(16),
    sales_item BOOL,
    sap_pushed BOOL,
    sap_pushed_at DATETIME,
    created_at DATETIME,
    updated_at DATETIME,
    PRIMARY KEY (id),
    UNIQUE KEY uq_item_master_item_code (item_code),
    FOREIGN KEY(pattern_id) REFERENCES patterns (id),
    FOREIGN KEY(bom_template_id) REFERENCES bom_templates (id),
    FOREIGN KEY(generated_fg_id) REFERENCES generated_fg_items (id)
);

CREATE TABLE IF NOT EXISTS job_status_history (
    id INTEGER NOT NULL AUTO_INCREMENT,
    job_id VARCHAR(20) NOT NULL,
    from_status VARCHAR(30),
    to_status VARCHAR(30) NOT NULL,
    changed_at DATETIME NOT NULL,
    changed_by INTEGER NOT NULL,
    reason TEXT,
    PRIMARY KEY (id),
    FOREIGN KEY(job_id) REFERENCES job_master (job_no) ON DELETE CASCADE,
    FOREIGN KEY(changed_by) REFERENCES users (id) ON DELETE RESTRICT,
    KEY ix_job_status_history_job_id (job_id)
);
