-- Source table: raw customer orders (upstream system)
-- customer_id is INTEGER here — this is the ground truth
CREATE TABLE IF NOT EXISTS raw_customer_orders (
    order_id     BIGSERIAL PRIMARY KEY,
    customer_id  INTEGER NOT NULL,
    order_date   DATE NOT NULL,
    product_sku  VARCHAR(50) NOT NULL,
    quantity     INTEGER NOT NULL,
    unit_price   NUMERIC(10, 2) NOT NULL,
    status       VARCHAR(20) DEFAULT 'pending',
    created_at   TIMESTAMP DEFAULT NOW()
);

-- Target table: the warehouse table the pipeline loads into
-- customer_id must be BIGINT here (downstream systems use BIGINT)
CREATE TABLE IF NOT EXISTS warehouse_customer_orders (
    order_id     BIGINT PRIMARY KEY,
    customer_id  BIGINT NOT NULL,       -- <-- expects BIGINT, not VARCHAR
    order_date   DATE NOT NULL,
    product_sku  VARCHAR(50) NOT NULL,
    quantity     INTEGER NOT NULL,
    unit_price   NUMERIC(10, 2) NOT NULL,
    order_total  NUMERIC(10, 2) NOT NULL,
    status       VARCHAR(20),
    loaded_at    TIMESTAMP DEFAULT NOW(),
    run_date     DATE NOT NULL
);

-- Pipeline job runs metadata table (used by job-telemetry MCP)
CREATE TABLE IF NOT EXISTS pipeline_job_runs (
    job_run_id    SERIAL PRIMARY KEY,
    pipeline_name VARCHAR(100) NOT NULL,
    status        VARCHAR(20) NOT NULL,  -- RUNNING, SUCCESS, FAILED
    start_time    TIMESTAMP NOT NULL,
    end_time      TIMESTAMP,
    rows_processed INTEGER,
    error_message TEXT,
    triggered_by  VARCHAR(50) DEFAULT 'scheduler',
    run_date      DATE NOT NULL
);

-- ── Seed source data ──
INSERT INTO raw_customer_orders (customer_id, order_date, product_sku, quantity, unit_price, status) VALUES
(1001, CURRENT_DATE - 2, 'SKU-A100', 2, 29.99, 'completed'),
(1002, CURRENT_DATE - 2, 'SKU-B200', 1, 149.00, 'completed'),
(1003, CURRENT_DATE - 2, 'SKU-A100', 5, 29.99, 'completed'),
(1004, CURRENT_DATE - 2, 'SKU-C300', 1, 89.50, 'completed'),
(1005, CURRENT_DATE - 2, 'SKU-B200', 2, 149.00, 'completed'),
(1001, CURRENT_DATE - 1, 'SKU-D400', 1, 199.99, 'completed'),
(1006, CURRENT_DATE - 1, 'SKU-A100', 3, 29.99, 'completed'),
(1007, CURRENT_DATE - 1, 'SKU-C300', 2, 89.50, 'completed'),
(1002, CURRENT_DATE - 1, 'SKU-E500', 1, 349.00, 'completed'),
(1008, CURRENT_DATE - 1, 'SKU-B200', 4, 149.00, 'completed'),
(1009, CURRENT_DATE,     'SKU-A100', 1, 29.99, 'completed'),
(1010, CURRENT_DATE,     'SKU-D400', 2, 199.99, 'completed'),
(1003, CURRENT_DATE,     'SKU-C300', 1, 89.50, 'completed'),
(1011, CURRENT_DATE,     'SKU-E500', 3, 349.00, 'completed'),
(1012, CURRENT_DATE,     'SKU-B200', 1, 149.00, 'completed');

-- ── Seed successful historical job runs ──
INSERT INTO pipeline_job_runs (pipeline_name, status, start_time, end_time, rows_processed, triggered_by, run_date)
VALUES
('customer_orders_daily', 'SUCCESS', NOW() - INTERVAL '3 days 2 hours 16 minutes', NOW() - INTERVAL '3 days 2 hours 9 minutes', 312, 'scheduler', CURRENT_DATE - 3),
('customer_orders_daily', 'SUCCESS', NOW() - INTERVAL '2 days 2 hours 16 minutes', NOW() - INTERVAL '2 days 2 hours 8 minutes', 287, 'scheduler', CURRENT_DATE - 2),
('customer_orders_daily', 'SUCCESS', NOW() - INTERVAL '1 day 2 hours 16 minutes',  NOW() - INTERVAL '1 day 2 hours 7 minutes',  301, 'scheduler', CURRENT_DATE - 1);
