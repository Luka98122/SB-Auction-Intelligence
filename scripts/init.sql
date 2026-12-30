CREATE TABLE IF NOT EXISTS auctions (
    auction_uuid VARCHAR(64) PRIMARY KEY,
    seller_uuid VARCHAR(64),
    buyer_uuid VARCHAR(64),
    final_price BIGINT,
    bin BOOLEAN,
    end_time DATETIME,
    item_bytes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- We index end_time so you can easily pull data in chronological batches later
CREATE INDEX idx_end_time ON auctions(end_time);

-- Holds every column the daily totals need, so the recap and the status page don't have to read
-- the items themselves. Without it those queries take minutes once there are a million sales.
CREATE INDEX idx_day_stats ON auctions(end_time, final_price, bin, buyer_uuid, seller_uuid);
