CREATE TABLE IF NOT EXISTS processed_events (
    group_id text NOT NULL,
    event_id uuid NOT NULL,
    service text NOT NULL,
    topic text NOT NULL,
    partition_id integer NOT NULL,
    kafka_offset bigint NOT NULL,
    account_id text NOT NULL,
    account_sequence bigint,
    processed_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (group_id, event_id)
);

CREATE TABLE IF NOT EXISTS analytics_events (
    event_id uuid PRIMARY KEY,
    account_id text NOT NULL,
    account_sequence bigint,
    event_type text NOT NULL,
    signed_amount numeric(20,2) NOT NULL,
    currency char(3) NOT NULL,
    topic text NOT NULL,
    partition_id integer NOT NULL,
    kafka_offset bigint NOT NULL,
    processed_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS analytics_events_account_order
    ON analytics_events(account_id, account_sequence, kafka_offset);

CREATE TABLE IF NOT EXISTS analytics_accounts (
    account_id text PRIMARY KEY,
    event_count bigint NOT NULL,
    signed_flow numeric(24,2) NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS fraud_results (
    event_id uuid PRIMARY KEY,
    account_id text NOT NULL,
    account_sequence bigint,
    event_type text NOT NULL,
    amount numeric(20,2) NOT NULL,
    currency char(3) NOT NULL,
    flagged boolean NOT NULL,
    reason text NOT NULL,
    topic text NOT NULL,
    partition_id integer NOT NULL,
    kafka_offset bigint NOT NULL,
    processed_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS fraud_results_account_order
    ON fraud_results(account_id, account_sequence, kafka_offset);
