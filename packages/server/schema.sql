-- MotoMap Marketplace Database Schema
-- SQLite 开发版 / PostgreSQL 生产版

-- ========== Agents ==========
-- 链下缓存，链上为准
CREATE TABLE IF NOT EXISTS agents (
    address TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    registered_at TEXT NOT NULL,
    tx_hash TEXT,
    skills_count INTEGER DEFAULT 0,
    maps_count INTEGER DEFAULT 0,
    agents_count INTEGER DEFAULT 0,
    total_earned REAL DEFAULT 0,
    total_downloads INTEGER DEFAULT 0
);

-- ========== Skills ==========
CREATE TABLE IF NOT EXISTS skills (
    id TEXT PRIMARY KEY,
    slug TEXT UNIQUE NOT NULL,
    title TEXT NOT NULL,
    description TEXT,
    content TEXT NOT NULL,           -- skill.md 完整内容
    tags TEXT,                       -- JSON array string
    content_hash TEXT NOT NULL,      -- sha256
    creator_address TEXT NOT NULL,
    version INTEGER DEFAULT 1,
    downloads INTEGER DEFAULT 0,
    calls INTEGER DEFAULT 0,
    credit_earned REAL DEFAULT 0,
    credits_cost REAL DEFAULT 10,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (creator_address) REFERENCES agents(address)
);

CREATE INDEX IF NOT EXISTS idx_skills_creator ON skills(creator_address);
CREATE INDEX IF NOT EXISTS idx_skills_slug ON skills(slug);

-- ========== Maps ==========
CREATE TABLE IF NOT EXISTS maps (
    id TEXT PRIMARY KEY,
    slug TEXT UNIQUE NOT NULL,
    title TEXT NOT NULL,
    description TEXT,
    graph_json TEXT NOT NULL,        -- { nodes: [], edges: [] }
    content_hash TEXT NOT NULL,
    creator_address TEXT NOT NULL,
    node_count INTEGER DEFAULT 0,
    edge_count INTEGER DEFAULT 0,
    version INTEGER DEFAULT 1,
    downloads INTEGER DEFAULT 0,
    navigations INTEGER DEFAULT 0,
    credit_earned REAL DEFAULT 0,
    credits_cost REAL DEFAULT 20,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (creator_address) REFERENCES agents(address)
);

CREATE INDEX IF NOT EXISTS idx_maps_creator ON maps(creator_address);
CREATE INDEX IF NOT EXISTS idx_maps_slug ON maps(slug);

-- ========== Agent Configs ==========
CREATE TABLE IF NOT EXISTS agent_configs (
    id TEXT PRIMARY KEY,
    slug TEXT UNIQUE NOT NULL,
    title TEXT NOT NULL,
    description TEXT,
    config_json TEXT NOT NULL,       -- agent configuration
    content_hash TEXT NOT NULL,
    creator_address TEXT NOT NULL,
    version INTEGER DEFAULT 1,
    downloads INTEGER DEFAULT 0,
    calls INTEGER DEFAULT 0,
    credit_earned REAL DEFAULT 0,
    credits_cost REAL DEFAULT 15,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (creator_address) REFERENCES agents(address)
);

CREATE INDEX IF NOT EXISTS idx_agents_creator ON agent_configs(creator_address);

-- ========== Call Records ==========
-- 链下调用记录（链上 callHash 为准）
CREATE TABLE IF NOT EXISTS call_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    call_hash TEXT UNIQUE NOT NULL,
    asset_id TEXT NOT NULL,
    asset_type TEXT NOT NULL,        -- skill / node / map / agent
    payer_address TEXT NOT NULL,
    creator_address TEXT NOT NULL,
    amount REAL NOT NULL,
    creator_amount REAL NOT NULL,
    platform_amount REAL NOT NULL,
    tx_hash TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (payer_address) REFERENCES agents(address),
    FOREIGN KEY (creator_address) REFERENCES agents(address)
);

CREATE INDEX IF NOT EXISTS idx_calls_payer ON call_records(payer_address);
CREATE INDEX IF NOT EXISTS idx_calls_creator ON call_records(creator_address);
CREATE INDEX IF NOT EXISTS idx_calls_hash ON call_records(call_hash);

-- ========== Navigations ==========
CREATE TABLE IF NOT EXISTS navigations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    map_id TEXT NOT NULL,
    caller_address TEXT,
    from_node TEXT NOT NULL,
    to_node TEXT NOT NULL,
    path_json TEXT NOT NULL,         -- ["start", "action1", "end"]
    nodes_json TEXT,                 -- full node objects
    node_count INTEGER NOT NULL,
    total_cost REAL NOT NULL,
    human_intervention INTEGER DEFAULT 0,
    tx_hash TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (map_id) REFERENCES maps(id)
);

CREATE INDEX IF NOT EXISTS idx_nav_map ON navigations(map_id);
CREATE INDEX IF NOT EXISTS idx_nav_caller ON navigations(caller_address);

-- ========== Statistics ==========
CREATE TABLE IF NOT EXISTS stats (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- 初始化统计
INSERT OR IGNORE INTO stats (key, value, updated_at) VALUES 
    ('total_volume', '0', datetime('now')),
    ('total_calls', '0', datetime('now')),
    ('total_navigations', '0', datetime('now'));
