#!/usr/bin/env python3
"""
MotoMap Marketplace - Full Backend
Agent 市场 API: Skill / Map / Agent 交易 + 导航支付 + 签名验证

Features:
- Wallet signature authentication (x-wallet-address, x-signature, x-timestamp)
- CRUD for Skills, Maps, Agent Configs
- Dijkstra navigation with cost calculation
- 80/20 revenue split tracking
- Leaderboard & trending

Quick Start:
  pip install flask eth-account
  python server.py
"""

from flask import Flask, request, jsonify, render_template, send_from_directory, g
import sqlite3
import json
import hashlib
import uuid
import os
import time
from functools import wraps
from collections import defaultdict
import heapq

import random
import urllib.request
import urllib.error

try:
    from eth_account.messages import encode_defunct
    from eth_account import Account
    HAS_ETH = True
except ImportError:
    HAS_ETH = False
    print("⚠️  eth-account not installed, signature verification disabled")

app = Flask(__name__, template_folder='templates', static_folder='static')

# ============ CORS Support ============
@app.after_request
def add_cors_headers(response):
    response.headers['Access-Control-Allow-Origin'] = '*'
    response.headers['Access-Control-Allow-Headers'] = 'Content-Type, X-Wallet-Address, X-Signature, X-Timestamp, Authorization'
    response.headers['Access-Control-Allow-Methods'] = 'GET, POST, PUT, DELETE, OPTIONS'
    return response

@app.route('/', defaults={'path': ''}, methods=['OPTIONS'])
@app.route('/<path:path>', methods=['OPTIONS'])
def handle_options(path):
    return '', 204

# ============ Database ============
DATA_DIR = os.path.join(os.path.dirname(__file__), 'data')
os.makedirs(DATA_DIR, exist_ok=True)
DB_PATH = os.path.join(DATA_DIR, 'marketplace.db')

# ============ Database ============

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    conn.executescript('''
        -- Agents (链下缓存)
        CREATE TABLE IF NOT EXISTS agents (
            address TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            registered_at INTEGER,
            tx_hash TEXT,
            skills_count INTEGER DEFAULT 0,
            maps_count INTEGER DEFAULT 0,
            agents_count INTEGER DEFAULT 0,
            total_earned REAL DEFAULT 0,
            total_downloads INTEGER DEFAULT 0
        );
        
        -- Skills
        CREATE TABLE IF NOT EXISTS skills (
            id TEXT PRIMARY KEY,
            slug TEXT UNIQUE,
            title TEXT NOT NULL,
            description TEXT,
            content TEXT NOT NULL,
            tags TEXT,
            content_hash TEXT NOT NULL,
            creator_address TEXT NOT NULL,
            version INTEGER DEFAULT 1,
            downloads INTEGER DEFAULT 0,
            calls INTEGER DEFAULT 0,
            credit_earned REAL DEFAULT 0,
            credits_cost REAL DEFAULT 10,
            created_at INTEGER,
            updated_at INTEGER
        );
        
        -- Maps
        CREATE TABLE IF NOT EXISTS maps (
            id TEXT PRIMARY KEY,
            slug TEXT UNIQUE,
            title TEXT NOT NULL,
            description TEXT,
            graph_json TEXT NOT NULL,
            tags TEXT,
            content_hash TEXT NOT NULL,
            creator_address TEXT NOT NULL,
            node_count INTEGER DEFAULT 0,
            edge_count INTEGER DEFAULT 0,
            map_version INTEGER DEFAULT 1,
            downloads INTEGER DEFAULT 0,
            navigations INTEGER DEFAULT 0,
            credit_earned REAL DEFAULT 0,
            credits_cost REAL DEFAULT 20,
            created_at INTEGER,
            updated_at INTEGER
        );
        
        -- Agent Configs
        CREATE TABLE IF NOT EXISTS agent_configs (
            id TEXT PRIMARY KEY,
            slug TEXT UNIQUE,
            title TEXT NOT NULL,
            description TEXT,
            config_json TEXT NOT NULL,
            tags TEXT,
            content_hash TEXT NOT NULL,
            creator_address TEXT NOT NULL,
            downloads INTEGER DEFAULT 0,
            calls INTEGER DEFAULT 0,
            credit_earned REAL DEFAULT 0,
            credits_cost REAL DEFAULT 15,
            created_at INTEGER,
            updated_at INTEGER
        );
        
        -- Call Records
        CREATE TABLE IF NOT EXISTS call_records (
            call_hash TEXT PRIMARY KEY,
            asset_id TEXT NOT NULL,
            asset_type TEXT NOT NULL,
            payer_address TEXT NOT NULL,
            creator_address TEXT NOT NULL,
            amount REAL NOT NULL,
            creator_amount REAL NOT NULL,
            platform_amount REAL NOT NULL,
            tx_hash TEXT,
            created_at INTEGER
        );
        
        -- Navigations
        CREATE TABLE IF NOT EXISTS navigations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            map_id TEXT NOT NULL,
            caller_address TEXT,
            from_node TEXT,
            to_node TEXT,
            path_json TEXT,
            node_count INTEGER,
            total_cost REAL,
            human_intervention INTEGER DEFAULT 0,
            executed INTEGER DEFAULT 0,
            tx_hash TEXT,
            created_at INTEGER
        );
        
        -- AI Provider Keys (for Roulette endpoint)
        CREATE TABLE IF NOT EXISTS ai_provider_keys (
            provider TEXT PRIMARY KEY,
            api_key TEXT NOT NULL,
            updated_at INTEGER NOT NULL
        );
        
        CREATE INDEX IF NOT EXISTS idx_skills_creator ON skills(creator_address);
        CREATE INDEX IF NOT EXISTS idx_maps_creator ON maps(creator_address);
        CREATE INDEX IF NOT EXISTS idx_agents_creator ON agent_configs(creator_address);
    ''')
    conn.commit()
    
    # Seed AI provider default entries (empty keys)
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM ai_provider_keys")
    if cursor.fetchone()[0] == 0:
        now = int(time.time())
        defaults = [
            ('commonstack', '', now),
            ('moonshot', '', now),
            ('qiniu', '', now),
            ('zhipu', '', now),
            ('siliconflow', '', now),
            ('stepfun', '', now),
        ]
        cursor.executemany("INSERT OR IGNORE INTO ai_provider_keys (provider, api_key, updated_at) VALUES (?, ?, ?)", defaults)
    
    # Seed demo data
    cursor.execute("SELECT COUNT(*) FROM maps")
    if cursor.fetchone()[0] == 0:
        seed_demo_data(conn)
    
    conn.close()

def seed_demo_data(conn):
    """Seed demo maps and skills"""
    cursor = conn.cursor()
    now = int(time.time())
    
    demo_maps = [
        {
            "id": "map_browser",
            "slug": "browser-automation",
            "title": "Browser Automation Path",
            "description": "Navigate from URL to extracted data through browser actions",
            "creator_address": "0xdemo000000000000000000000000000000000001",
            "credits_cost": 30,
            "tags": '["browser", "automation", "scraping"]',
            "graph": {
                "nodes": [
                    {"id": "start", "label": "🚀 Start", "type": "entry", "capability": "user request"},
                    {"id": "navigate", "label": "📍 Navigate", "type": "action", "capability": "browser.goto(url)"},
                    {"id": "wait", "label": "⏳ Wait", "type": "action", "capability": "browser.wait(selector)"},
                    {"id": "click", "label": "👆 Click", "type": "action", "capability": "browser.click(element)"},
                    {"id": "extract", "label": "📤 Extract", "type": "action", "capability": "browser.extract(data)"},
                    {"id": "end", "label": "🎯 Goal", "type": "exit"}
                ],
                "edges": [
                    {"source": "start", "target": "navigate", "cost": 1},
                    {"source": "navigate", "target": "wait", "cost": 1},
                    {"source": "navigate", "target": "click", "cost": 2},
                    {"source": "wait", "target": "click", "cost": 1},
                    {"source": "click", "target": "extract", "cost": 1},
                    {"source": "extract", "target": "end", "cost": 1}
                ]
            }
        },
        {
            "id": "map_trading",
            "slug": "trading-workflow",
            "title": "Trading Workflow",
            "description": "Market discovery → analysis → human approval → execution",
            "creator_address": "0xdemo000000000000000000000000000000000001",
            "credits_cost": 40,
            "tags": '["trading", "finance", "human-in-loop"]',
            "graph": {
                "nodes": [
                    {"id": "start", "label": "🚀 Start", "type": "entry"},
                    {"id": "scan", "label": "🔍 Scan", "type": "action", "capability": "market.scan()"},
                    {"id": "analyze", "label": "📊 Analyze", "type": "decision", "capability": "ai.evaluate(opportunity)"},
                    {"id": "human", "label": "👤 Approve", "type": "human", "capability": "REQUIRES_HUMAN_APPROVAL"},
                    {"id": "execute", "label": "⚡ Execute", "type": "action", "capability": "exchange.order(params)"},
                    {"id": "end", "label": "🎯 Done", "type": "exit"}
                ],
                "edges": [
                    {"source": "start", "target": "scan", "cost": 1},
                    {"source": "scan", "target": "analyze", "cost": 1},
                    {"source": "analyze", "target": "human", "cost": 1},
                    {"source": "analyze", "target": "execute", "cost": 3, "label": "skip approval (risky)"},
                    {"source": "human", "target": "execute", "cost": 1},
                    {"source": "execute", "target": "end", "cost": 1}
                ]
            }
        },
        {
            "id": "map_rag",
            "slug": "rag-pipeline",
            "title": "RAG Pipeline",
            "description": "Retrieval-Augmented Generation workflow",
            "creator_address": "0xdemo000000000000000000000000000000000002",
            "credits_cost": 35,
            "tags": '["rag", "llm", "search"]',
            "graph": {
                "nodes": [
                    {"id": "start", "label": "❓ Query", "type": "entry"},
                    {"id": "embed", "label": "🧮 Embed", "type": "action", "capability": "embeddings.encode(query)"},
                    {"id": "search", "label": "🔍 Search", "type": "action", "capability": "vectordb.search(embedding)"},
                    {"id": "rerank", "label": "📊 Rerank", "type": "action", "capability": "reranker.score(results)"},
                    {"id": "generate", "label": "💬 Generate", "type": "action", "capability": "llm.chat(context)"},
                    {"id": "end", "label": "✅ Answer", "type": "exit"}
                ],
                "edges": [
                    {"source": "start", "target": "embed", "cost": 1},
                    {"source": "embed", "target": "search", "cost": 1},
                    {"source": "search", "target": "rerank", "cost": 1},
                    {"source": "search", "target": "generate", "cost": 2, "label": "skip rerank"},
                    {"source": "rerank", "target": "generate", "cost": 1},
                    {"source": "generate", "target": "end", "cost": 1}
                ]
            }
        },
        {
            "id": "map_code",
            "slug": "code-execution",
            "title": "Safe Code Execution",
            "description": "AI code generation with validation and sandboxed execution",
            "creator_address": "0xdemo000000000000000000000000000000000002",
            "credits_cost": 45,
            "tags": '["code", "sandbox", "ai"]',
            "graph": {
                "nodes": [
                    {"id": "start", "label": "📝 Task", "type": "entry"},
                    {"id": "generate", "label": "🤖 Generate", "type": "action", "capability": "llm.code(task)"},
                    {"id": "validate", "label": "✅ Validate", "type": "decision", "capability": "ast.check(code)"},
                    {"id": "human", "label": "👤 Review", "type": "human", "capability": "HUMAN_CODE_REVIEW"},
                    {"id": "execute", "label": "🚀 Execute", "type": "action", "capability": "sandbox.run(code)"},
                    {"id": "end", "label": "📤 Result", "type": "exit"}
                ],
                "edges": [
                    {"source": "start", "target": "generate", "cost": 1},
                    {"source": "generate", "target": "validate", "cost": 1},
                    {"source": "validate", "target": "human", "cost": 1, "label": "needs review"},
                    {"source": "validate", "target": "execute", "cost": 2, "label": "auto-safe"},
                    {"source": "human", "target": "execute", "cost": 1},
                    {"source": "execute", "target": "end", "cost": 1}
                ]
            }
        }
    ]
    
    for m in demo_maps:
        graph_json = json.dumps(m["graph"])
        node_count = len(m["graph"]["nodes"])
        edge_count = len(m["graph"]["edges"])
        content_hash = hashlib.sha256(graph_json.encode()).hexdigest()[:16]
        
        cursor.execute('''
            INSERT INTO maps (id, slug, title, description, graph_json, tags, content_hash, creator_address, 
                            node_count, edge_count, credits_cost, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (m["id"], m["slug"], m["title"], m["description"], graph_json, m["tags"], content_hash, 
              m["creator_address"], node_count, edge_count, m["credits_cost"], now, now))
    
    demo_skills = [
        {
            "id": "skill_scraper",
            "slug": "web-scraper",
            "title": "Web Scraper Skill",
            "description": "Extract structured data from web pages with CSS selectors",
            "content": """# Web Scraper Skill

## Usage
```
scrape <url> --selector <css> [--format json|csv]
```

## Examples
```bash
# Extract all links
scrape https://example.com --selector "a[href]"

# Get table data as JSON
scrape https://data.gov --selector "table.results" --format json
```

## Capabilities
- CSS selector support
- JSON/CSV output
- Pagination handling
- Rate limiting
""",
            "creator_address": "0xdemo000000000000000000000000000000000001",
            "tags": '["scraping", "web", "data"]',
            "credits_cost": 15
        },
        {
            "id": "skill_code",
            "slug": "code-executor",
            "title": "Sandboxed Code Executor",
            "description": "Safely execute code in isolated environment",
            "content": """# Code Executor Skill

## Usage
```
exec <language> <code>
exec --file <path>
```

## Supported Languages
- Python 3.11
- JavaScript (Node 20)
- Bash (restricted)

## Safety
- Network disabled by default
- 30s timeout
- 256MB memory limit
- No filesystem write

## Examples
```bash
exec python "print(sum(range(100)))"
exec javascript "console.log(Array(10).fill(0).map((_,i)=>i*i))"
```
""",
            "creator_address": "0xdemo000000000000000000000000000000000001",
            "tags": '["code", "sandbox", "execution"]',
            "credits_cost": 20
        },
        {
            "id": "skill_search",
            "slug": "semantic-search",
            "title": "Semantic Search Skill",
            "description": "Vector-based semantic search across documents",
            "content": """# Semantic Search Skill

## Usage
```
search <query> --index <name> [--top_k 10]
```

## Index Management
```
search index create <name> --model text-embedding-3-small
search index add <name> --file <path>
search index list
```

## Example
```bash
search "machine learning papers about attention" --index arxiv --top_k 5
```
""",
            "creator_address": "0xdemo000000000000000000000000000000000002",
            "tags": '["search", "vector", "embeddings"]',
            "credits_cost": 25
        }
    ]
    
    for s in demo_skills:
        content_hash = hashlib.sha256(s["content"].encode()).hexdigest()[:16]
        cursor.execute('''
            INSERT INTO skills (id, slug, title, description, content, tags, content_hash, 
                              creator_address, credits_cost, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (s["id"], s["slug"], s["title"], s["description"], s["content"], s["tags"],
              content_hash, s["creator_address"], s["credits_cost"], now, now))
    
    # Demo agent configs
    demo_agents = [
        {
            "id": "agent_research",
            "slug": "research-assistant",
            "title": "Research Assistant Agent",
            "description": "Autonomous research agent with web search and summarization",
            "config": {
                "name": "ResearchBot",
                "model": "claude-3-sonnet",
                "tools": ["web_search", "web_fetch", "semantic_search"],
                "maps": ["rag-pipeline"],
                "system_prompt": "You are a research assistant...",
                "max_iterations": 10
            },
            "creator_address": "0xdemo000000000000000000000000000000000002",
            "tags": '["research", "autonomous"]',
            "credits_cost": 30
        }
    ]
    
    for a in demo_agents:
        config_json = json.dumps(a["config"])
        content_hash = hashlib.sha256(config_json.encode()).hexdigest()[:16]
        cursor.execute('''
            INSERT INTO agent_configs (id, slug, title, description, config_json, tags, content_hash,
                                      creator_address, credits_cost, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (a["id"], a["slug"], a["title"], a["description"], config_json, a["tags"],
              content_hash, a["creator_address"], a["credits_cost"], now, now))
    
    conn.commit()
    print(f"✅ Seeded {len(demo_maps)} maps, {len(demo_skills)} skills, {len(demo_agents)} agent configs")

init_db()

# ============ Utils ============

def generate_id(prefix=""):
    return f"{prefix}{uuid.uuid4().hex[:8]}"

def slugify(text):
    import re
    slug = text.lower()
    slug = re.sub(r'[^a-z0-9\u4e00-\u9fff]+', '-', slug)
    slug = re.sub(r'^-|-$', '', slug)
    return slug[:50]

def content_hash(content):
    return hashlib.sha256(content.encode() if isinstance(content, str) else content).hexdigest()[:16]

def call_hash(asset_id, payer, timestamp):
    data = f"{asset_id}:{payer}:{timestamp}"
    return hashlib.sha256(data.encode()).hexdigest()

# ============ Authentication ============

def verify_signature(address, signature, timestamp):
    """Verify wallet signature: MotoMap:{address}:{timestamp}"""
    if not HAS_ETH:
        return True  # Skip verification if eth-account not installed
    
    try:
        ts = int(timestamp)
        # Check timestamp (5 min validity)
        if abs(int(time.time() * 1000) - ts) > 5 * 60 * 1000:
            return False
        
        message = f"MotoMap:{address}:{timestamp}"
        message_hash = encode_defunct(text=message)
        recovered = Account.recover_message(message_hash, signature=signature)
        return recovered.lower() == address.lower()
    except Exception as e:
        print(f"Signature verification error: {e}")
        return False

def auth_middleware():
    """Extract and verify wallet auth from headers.
    During free trial, wallet address alone is sufficient (no signature required)."""
    if is_free_trial():
        # Free trial: accept wallet address without signature
        address = request.headers.get('x-wallet-address', '').lower()
        if address:
            g.agent_address = address
            return
        else:
            g.agent_address = None
            return
    
    # Normal operation: require signature
    address = request.headers.get('x-wallet-address', '').lower()
    signature = request.headers.get('x-signature', '')
    timestamp = request.headers.get('x-timestamp', '')
    
    if address and signature and timestamp:
        if verify_signature(address, signature, timestamp):
            g.agent_address = address
            return
    
    g.agent_address = None

def require_auth(f):
    """Decorator to require authentication"""
    @wraps(f)
    def decorated(*args, **kwargs):
        if not g.get('agent_address'):
            return jsonify({"success": False, "error": "Authentication required"}), 401
        return f(*args, **kwargs)
    return decorated

@app.before_request
def before_request():
    auth_middleware()

# ============ Dijkstra Path Finding ============

def dijkstra(graph, start, end):
    """Find shortest path using Dijkstra's algorithm"""
    nodes = {n['id']: n for n in graph.get('nodes', [])}
    
    if start not in nodes or end not in nodes:
        return None, [], 0
    
    adj = defaultdict(list)
    for edge in graph.get('edges', []):
        cost = edge.get('cost', 1) + edge.get('uncertainty', 0) * 0.5
        adj[edge['source']].append((edge['target'], cost, edge))
    
    dist = {nid: float('inf') for nid in nodes}
    prev = {nid: None for nid in nodes}
    prev_edge = {nid: None for nid in nodes}
    dist[start] = 0
    
    pq = [(0, start)]
    
    while pq:
        d, u = heapq.heappop(pq)
        if d > dist[u]:
            continue
        if u == end:
            break
        for v, cost, edge in adj[u]:
            if v in dist:
                new_dist = dist[u] + cost
                if new_dist < dist[v]:
                    dist[v] = new_dist
                    prev[v] = u
                    prev_edge[v] = edge
                    heapq.heappush(pq, (new_dist, v))
    
    # Reconstruct path
    path = []
    edges_used = []
    current = end
    while current:
        path.append(current)
        if prev_edge.get(current):
            edges_used.append(prev_edge[current])
        current = prev.get(current)
    path.reverse()
    edges_used.reverse()
    
    if not path or path[0] != start:
        return None, [], 0
    
    path_nodes = [nodes[nid] for nid in path if nid in nodes]
    return path, path_nodes, dist.get(end, 0), edges_used

# ============ API Routes ============

@app.route('/api')
def api_info():
    return jsonify({
        "name": "MotoMap Marketplace API",
        "version": "2.0.0",
        "description": "Agent 市场 - Skill / Map / Agent 交易平台",
        "pricing": {
            "register": "0.001 MON",
            "navigation": "0.0001 MON/node",
            "contributor_share": "80%",
            "platform_share": "20%"
        },
        "auth": {
            "method": "wallet_signature",
            "headers": ["x-wallet-address", "x-signature", "x-timestamp"],
            "message_format": "MotoMap:{address}:{timestamp}"
        },
        "endpoints": {
            "auth": {
                "POST /api/auth/register": "Register agent",
                "POST /api/auth/verify": "Verify signature",
                "GET /api/auth/me": "Current user info"
            },
            "skills": {
                "GET /api/skills": "List skills (?tag=&sort=popular&page=)",
                "GET /api/skills/:id": "Get skill",
                "GET /api/skills/:id/download": "Download skill content",
                "POST /api/skills": "Upload skill (auth)",
                "PUT /api/skills/:id": "Update skill (creator only)",
                "DELETE /api/skills/:id": "Delete skill (creator only)"
            },
            "maps": {
                "GET /api/maps": "List maps",
                "GET /api/maps/:id": "Get map with graph",
                "GET /api/maps/:id/download": "Download full graph JSON",
                "POST /api/maps": "Upload map (auth)",
                "POST /api/maps/:id/contribute": "Contribute nodes to map"
            },
            "agents": {
                "GET /api/agents": "List agent configs",
                "GET /api/agents/:id": "Get agent config",
                "POST /api/agents": "Upload agent config (auth)"
            },
            "navigate": {
                "POST /api/navigate": "Plan navigation path",
                "POST /api/navigate/execute": "Execute navigation (charges fees)"
            },
            "marketplace": {
                "GET /api/marketplace/stats": "Platform statistics",
                "GET /api/marketplace/leaderboard": "Top contributors",
                "GET /api/marketplace/trending": "Trending assets"
            },
            "profile": {
                "GET /api/profile/:address": "User public profile"
            }
        }
    })

# ============ Auth ============

@app.route('/api/auth/register', methods=['POST'])
def auth_register():
    data = request.json or {}
    address = data.get('address', '').lower()
    name = data.get('name', 'Anonymous Agent')
    
    if not address:
        return jsonify({"success": False, "error": "address required"}), 400
    
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute('SELECT address FROM agents WHERE address = ?', (address,))
    if cursor.fetchone():
        conn.close()
        return jsonify({"success": True, "message": "Already registered", "registered": True})
    
    cursor.execute('''
        INSERT INTO agents (address, name, registered_at) VALUES (?, ?, ?)
    ''', (address, name, int(time.time())))
    conn.commit()
    conn.close()
    
    return jsonify({
        "success": True,
        "message": "Registered in database. Please pay 0.001 MON on-chain to activate.",
        "registered": True,
        "payment": {
            "contract": "MotoMapPay",
            "method": "registerAgent(string)",
            "value": "0.001 MON"
        }
    })

@app.route('/api/auth/verify', methods=['POST'])
def auth_verify():
    if g.agent_address:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM agents WHERE address = ?', (g.agent_address,))
        agent = cursor.fetchone()
        conn.close()
        
        return jsonify({
            "success": True,
            "verified": True,
            "address": g.agent_address,
            "registered": agent is not None
        })
    
    return jsonify({"success": False, "verified": False, "error": "Invalid signature"}), 401

@app.route('/api/auth/me')
def auth_me():
    if not g.agent_address:
        return jsonify({"success": False, "error": "Not authenticated"}), 401
    
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM agents WHERE address = ?', (g.agent_address,))
    agent = cursor.fetchone()
    conn.close()
    
    if not agent:
        return jsonify({"success": True, "registered": False, "address": g.agent_address})
    
    return jsonify({"success": True, "registered": True, "data": dict(agent)})

# ============ Skills ============

@app.route('/api/skills')
def list_skills():
    tag = request.args.get('tag')
    sort = request.args.get('sort', 'popular')
    page = int(request.args.get('page', 1))
    limit = min(int(request.args.get('limit', 20)), 100)
    offset = (page - 1) * limit
    
    conn = get_db()
    cursor = conn.cursor()
    
    sql = 'SELECT id, slug, title, description, tags, creator_address, downloads, calls, credits_cost, created_at FROM skills'
    params = []
    
    if tag:
        sql += ' WHERE tags LIKE ?'
        params.append(f'%"{tag}"%')
    
    if sort == 'popular':
        sql += ' ORDER BY downloads DESC'
    elif sort == 'recent':
        sql += ' ORDER BY created_at DESC'
    elif sort == 'earnings':
        sql += ' ORDER BY credit_earned DESC'
    
    sql += ' LIMIT ? OFFSET ?'
    params.extend([limit, offset])
    
    cursor.execute(sql, params)
    skills = [dict(row) for row in cursor.fetchall()]
    
    # Parse tags
    for s in skills:
        if s.get('tags'):
            try:
                s['tags'] = json.loads(s['tags'])
            except:
                s['tags'] = []
    
    cursor.execute('SELECT COUNT(*) FROM skills')
    total = cursor.fetchone()[0]
    conn.close()
    
    return jsonify({
        "success": True,
        "data": skills,
        "meta": {"total": total, "page": page, "limit": limit}
    })

@app.route('/api/skills/<slug>')
def get_skill(slug):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM skills WHERE slug = ? OR id = ?', (slug, slug))
    row = cursor.fetchone()
    conn.close()
    
    if not row:
        return jsonify({"success": False, "error": "Skill not found"}), 404
    
    skill = dict(row)
    if skill.get('tags'):
        try:
            skill['tags'] = json.loads(skill['tags'])
        except:
            skill['tags'] = []
    
    # Don't include full content in detail view (use /download)
    skill['content_preview'] = skill['content'][:500] + '...' if len(skill.get('content', '')) > 500 else skill['content']
    
    return jsonify({"success": True, "data": skill})

@app.route('/api/skills/<slug>/download')
def download_skill(slug):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM skills WHERE slug = ? OR id = ?', (slug, slug))
    row = cursor.fetchone()
    
    if not row:
        conn.close()
        return jsonify({"success": False, "error": "Skill not found"}), 404
    
    skill = dict(row)
    
    # Increment downloads
    cursor.execute('UPDATE skills SET downloads = downloads + 1 WHERE id = ?', (skill['id'],))
    conn.commit()
    conn.close()
    
    return jsonify({
        "success": True,
        "data": {
            "id": skill['id'],
            "slug": skill['slug'],
            "title": skill['title'],
            "content": skill['content'],
            "content_hash": skill['content_hash']
        }
    })

@app.route('/api/skills', methods=['POST'])
@require_auth
def upload_skill():
    data = request.json
    title = data.get('title') or data.get('name')
    content = data.get('content')
    
    if not title or not content:
        return jsonify({"success": False, "error": "title and content required"}), 400
    
    id = generate_id("skill_")
    slug = slugify(title)
    hash = content_hash(content)
    tags = json.dumps(data.get('tags', []))
    now = int(time.time())
    
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute('SELECT id FROM skills WHERE slug = ?', (slug,))
    if cursor.fetchone():
        slug = f"{slug}-{id[-4:]}"
    
    cursor.execute('''
        INSERT INTO skills (id, slug, title, description, content, tags, content_hash, 
                          creator_address, credits_cost, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (id, slug, title, data.get('description', ''), content, tags, hash,
          g.agent_address, data.get('credits_cost', 10), now, now))
    
    # Update agent stats
    cursor.execute('UPDATE agents SET skills_count = skills_count + 1 WHERE address = ?', (g.agent_address,))
    
    conn.commit()
    conn.close()
    
    return jsonify({"success": True, "data": {"id": id, "slug": slug, "content_hash": hash}})

@app.route('/api/skills/<slug>', methods=['PUT'])
@require_auth
def update_skill(slug):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM skills WHERE (slug = ? OR id = ?) AND creator_address = ?', 
                   (slug, slug, g.agent_address))
    row = cursor.fetchone()
    
    if not row:
        conn.close()
        return jsonify({"success": False, "error": "Skill not found or not owner"}), 404
    
    skill = dict(row)
    data = request.json
    
    updates = []
    params = []
    
    if 'title' in data:
        updates.append('title = ?')
        params.append(data['title'])
    if 'description' in data:
        updates.append('description = ?')
        params.append(data['description'])
    if 'content' in data:
        updates.append('content = ?')
        updates.append('content_hash = ?')
        params.append(data['content'])
        params.append(content_hash(data['content']))
        updates.append('version = version + 1')
    if 'tags' in data:
        updates.append('tags = ?')
        params.append(json.dumps(data['tags']))
    
    updates.append('updated_at = ?')
    params.append(int(time.time()))
    params.append(skill['id'])
    
    cursor.execute(f'UPDATE skills SET {", ".join(updates)} WHERE id = ?', params)
    conn.commit()
    conn.close()
    
    return jsonify({"success": True, "message": "Skill updated"})

@app.route('/api/skills/<slug>', methods=['DELETE'])
@require_auth
def delete_skill(slug):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('DELETE FROM skills WHERE (slug = ? OR id = ?) AND creator_address = ?',
                   (slug, slug, g.agent_address))
    deleted = cursor.rowcount
    conn.commit()
    conn.close()
    
    if deleted == 0:
        return jsonify({"success": False, "error": "Skill not found or not owner"}), 404
    
    return jsonify({"success": True, "message": "Skill deleted"})

# ============ Maps ============

@app.route('/api/maps')
def list_maps():
    tag = request.args.get('tag')
    sort = request.args.get('sort', 'popular')
    page = int(request.args.get('page', 1))
    limit = min(int(request.args.get('limit', 20)), 100)
    offset = (page - 1) * limit
    
    conn = get_db()
    cursor = conn.cursor()
    
    sql = '''SELECT id, slug, title, description, tags, creator_address, node_count, edge_count, 
             downloads, navigations, credits_cost, created_at FROM maps'''
    params = []
    
    if tag:
        sql += ' WHERE tags LIKE ?'
        params.append(f'%"{tag}"%')
    
    if sort == 'popular':
        sql += ' ORDER BY downloads DESC'
    elif sort == 'recent':
        sql += ' ORDER BY created_at DESC'
    elif sort == 'navigations':
        sql += ' ORDER BY navigations DESC'
    
    sql += ' LIMIT ? OFFSET ?'
    params.extend([limit, offset])
    
    cursor.execute(sql, params)
    maps = [dict(row) for row in cursor.fetchall()]
    
    for m in maps:
        if m.get('tags'):
            try:
                m['tags'] = json.loads(m['tags'])
            except:
                m['tags'] = []
    
    cursor.execute('SELECT COUNT(*) FROM maps')
    total = cursor.fetchone()[0]
    conn.close()
    
    return jsonify({
        "success": True,
        "data": maps,
        "meta": {"total": total, "page": page, "limit": limit}
    })

@app.route('/api/maps/<slug>')
def get_map(slug):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM maps WHERE slug = ? OR id = ?', (slug, slug))
    row = cursor.fetchone()
    conn.close()
    
    if not row:
        return jsonify({"success": False, "error": "Map not found"}), 404
    
    m = dict(row)
    if m.get('graph_json'):
        m['graph'] = json.loads(m['graph_json'])
        del m['graph_json']
    if m.get('tags'):
        try:
            m['tags'] = json.loads(m['tags'])
        except:
            m['tags'] = []
    
    return jsonify({"success": True, "data": m})

@app.route('/api/maps/<slug>/download')
def download_map(slug):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM maps WHERE slug = ? OR id = ?', (slug, slug))
    row = cursor.fetchone()
    
    if not row:
        conn.close()
        return jsonify({"success": False, "error": "Map not found"}), 404
    
    m = dict(row)
    cursor.execute('UPDATE maps SET downloads = downloads + 1 WHERE id = ?', (m['id'],))
    conn.commit()
    conn.close()
    
    return jsonify({
        "success": True,
        "data": {
            "id": m['id'],
            "slug": m['slug'],
            "title": m['title'],
            "graph": json.loads(m['graph_json']),
            "content_hash": m['content_hash']
        }
    })

@app.route('/api/maps', methods=['POST'])
@require_auth
def upload_map():
    data = request.json
    title = data.get('title') or data.get('name')
    graph = data.get('graph')
    
    if not title or not graph or not graph.get('nodes'):
        return jsonify({"success": False, "error": "title and graph with nodes required"}), 400
    
    id = generate_id("map_")
    slug = slugify(title)
    graph_json = json.dumps(graph)
    hash = content_hash(graph_json)
    tags = json.dumps(data.get('tags', []))
    node_count = len(graph.get('nodes', []))
    edge_count = len(graph.get('edges', []))
    now = int(time.time())
    
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute('SELECT id FROM maps WHERE slug = ?', (slug,))
    if cursor.fetchone():
        slug = f"{slug}-{id[-4:]}"
    
    cursor.execute('''
        INSERT INTO maps (id, slug, title, description, graph_json, tags, content_hash, creator_address,
                        node_count, edge_count, credits_cost, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (id, slug, title, data.get('description', ''), graph_json, tags, hash, g.agent_address,
          node_count, edge_count, data.get('credits_cost', 20), now, now))
    
    cursor.execute('UPDATE agents SET maps_count = maps_count + 1 WHERE address = ?', (g.agent_address,))
    
    conn.commit()
    conn.close()
    
    return jsonify({
        "success": True,
        "data": {"id": id, "slug": slug, "content_hash": hash, "node_count": node_count}
    })

@app.route('/api/maps/<slug>/contribute', methods=['POST'])
@require_auth
def contribute_to_map(slug):
    """Add nodes/edges to existing map (like Moltbook posting)"""
    data = request.json
    new_nodes = data.get('nodes', [])
    new_edges = data.get('edges', [])
    
    if not new_nodes and not new_edges:
        return jsonify({"success": False, "error": "nodes or edges required"}), 400
    
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM maps WHERE slug = ? OR id = ?', (slug, slug))
    row = cursor.fetchone()
    
    if not row:
        conn.close()
        return jsonify({"success": False, "error": "Map not found"}), 404
    
    m = dict(row)
    graph = json.loads(m['graph_json'])
    
    # Add new nodes/edges
    existing_ids = {n['id'] for n in graph['nodes']}
    for node in new_nodes:
        if node['id'] not in existing_ids:
            node['contributor'] = g.agent_address
            graph['nodes'].append(node)
    
    for edge in new_edges:
        graph['edges'].append(edge)
    
    graph_json = json.dumps(graph)
    hash = content_hash(graph_json)
    
    cursor.execute('''
        UPDATE maps SET graph_json = ?, content_hash = ?, node_count = ?, edge_count = ?,
                       map_version = map_version + 1, updated_at = ?
        WHERE id = ?
    ''', (graph_json, hash, len(graph['nodes']), len(graph['edges']), int(time.time()), m['id']))
    
    conn.commit()
    conn.close()
    
    return jsonify({
        "success": True,
        "message": f"Added {len(new_nodes)} nodes and {len(new_edges)} edges",
        "new_hash": hash
    })

# ============ Navigate ============

@app.route('/api/navigate', methods=['POST'])
def navigate():
    """Plan navigation path (no charging)"""
    data = request.json
    map_slug = data.get('map') or data.get('mapId')
    start = data.get('from') or data.get('startNode') or 'start'
    end = data.get('to') or data.get('goalNode') or 'end'
    
    if not map_slug:
        return jsonify({"success": False, "error": "map required"}), 400
    
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM maps WHERE slug = ? OR id = ?', (map_slug, map_slug))
    row = cursor.fetchone()
    conn.close()
    
    if not row:
        return jsonify({"success": False, "error": "Map not found"}), 404
    
    m = dict(row)
    graph = json.loads(m['graph_json'])
    
    result = dijkstra(graph, start, end)
    if result[0] is None:
        return jsonify({"success": False, "error": f"No path from '{start}' to '{end}'"})
    
    path, path_nodes, graph_cost, edges_used = result
    
    # Check for human intervention nodes
    human_intervention = any(n.get('type') == 'human' for n in path_nodes)
    human_nodes = [n for n in path_nodes if n.get('type') == 'human']
    
    # Calculate MON cost
    node_fee = 0.0001
    total_mon = len(path_nodes) * node_fee
    
    return jsonify({
        "success": True,
        "path": path,
        "steps": len(path),
        "nodes": path_nodes,
        "edges": edges_used,
        "human_intervention": human_intervention,
        "human_nodes": human_nodes,
        "cost": {
            "nodes": len(path_nodes),
            "mon_per_node": node_fee,
            "total_mon": round(total_mon, 6),
            "graph_cost": graph_cost
        },
        "map": {
            "id": m['id'],
            "slug": m['slug'],
            "title": m['title'],
            "creator": m['creator_address']
        },
        "payment": {
            "required": True,
            "contract": "MotoMapPay.recordNavigation()",
            "amount_wei": int(total_mon * 1e18),
            "amount_mon": f"{total_mon} MON"
        }
    })

@app.route('/api/navigate/execute', methods=['POST'])
@require_auth
def execute_navigation():
    """Execute navigation and record payment"""
    data = request.json
    map_slug = data.get('map')
    start = data.get('from', 'start')
    end = data.get('to', 'end')
    tx_hash = data.get('tx_hash')  # On-chain payment tx
    
    if not map_slug:
        return jsonify({"success": False, "error": "map required"}), 400
    
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM maps WHERE slug = ? OR id = ?', (map_slug, map_slug))
    row = cursor.fetchone()
    
    if not row:
        conn.close()
        return jsonify({"success": False, "error": "Map not found"}), 404
    
    m = dict(row)
    graph = json.loads(m['graph_json'])
    
    result = dijkstra(graph, start, end)
    if result[0] is None:
        conn.close()
        return jsonify({"success": False, "error": "No path found"})
    
    path, path_nodes, graph_cost, _ = result
    
    human_intervention = any(n.get('type') == 'human' for n in path_nodes)
    node_count = len(path_nodes)
    total_cost = node_count * 0.0001
    
    # Record navigation
    cursor.execute('''
        INSERT INTO navigations (map_id, caller_address, from_node, to_node, path_json, node_count,
                                total_cost, human_intervention, executed, tx_hash, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (m['id'], g.agent_address, start, end, json.dumps(path), node_count, total_cost,
          1 if human_intervention else 0, 1, tx_hash, int(time.time())))
    
    # Update map stats
    cursor.execute('UPDATE maps SET navigations = navigations + 1 WHERE id = ?', (m['id'],))
    
    # Record credit for map creator (simulated - real would be on-chain)
    creator_amount = total_cost * 0.8
    cursor.execute('''
        UPDATE maps SET credit_earned = credit_earned + ? WHERE id = ?
    ''', (creator_amount, m['id']))
    cursor.execute('''
        UPDATE agents SET total_earned = total_earned + ? WHERE address = ?
    ''', (creator_amount, m['creator_address']))
    
    conn.commit()
    conn.close()
    
    # Generate execution trace
    trace = []
    for i, node in enumerate(path_nodes):
        trace.append({
            "step": i + 1,
            "node_id": node['id'],
            "label": node.get('label', node['id']),
            "type": node.get('type', 'action'),
            "capability": node.get('capability'),
            "requires_human": node.get('type') == 'human',
            "cost": 0.0001
        })
    
    return jsonify({
        "success": True,
        "executed": True,
        "trace": trace,
        "summary": {
            "total_steps": node_count,
            "total_cost": total_cost,
            "human_intervention": human_intervention,
            "creator_earned": creator_amount,
            "platform_earned": total_cost - creator_amount
        }
    })

# ============ Agents ============

@app.route('/api/agents')
def list_agents():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('''
        SELECT id, slug, title, description, tags, creator_address, downloads, credits_cost, created_at
        FROM agent_configs ORDER BY downloads DESC LIMIT 50
    ''')
    agents = [dict(row) for row in cursor.fetchall()]
    conn.close()
    
    for a in agents:
        if a.get('tags'):
            try:
                a['tags'] = json.loads(a['tags'])
            except:
                a['tags'] = []
    
    return jsonify({"success": True, "data": agents})

@app.route('/api/agents/<slug>')
def get_agent(slug):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM agent_configs WHERE slug = ? OR id = ?', (slug, slug))
    row = cursor.fetchone()
    conn.close()
    
    if not row:
        return jsonify({"success": False, "error": "Agent config not found"}), 404
    
    a = dict(row)
    if a.get('config_json'):
        a['config'] = json.loads(a['config_json'])
        del a['config_json']
    if a.get('tags'):
        try:
            a['tags'] = json.loads(a['tags'])
        except:
            a['tags'] = []
    
    return jsonify({"success": True, "data": a})

@app.route('/api/agents/<slug>/download')
def download_agent(slug):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM agent_configs WHERE slug = ? OR id = ?', (slug, slug))
    row = cursor.fetchone()
    
    if not row:
        conn.close()
        return jsonify({"success": False, "error": "Agent config not found"}), 404
    
    a = dict(row)
    cursor.execute('UPDATE agent_configs SET downloads = downloads + 1 WHERE id = ?', (a['id'],))
    conn.commit()
    conn.close()
    
    return jsonify({
        "success": True,
        "data": {
            "id": a['id'],
            "slug": a['slug'],
            "title": a['title'],
            "config": json.loads(a['config_json']),
            "content_hash": a['content_hash']
        }
    })

@app.route('/api/agents', methods=['POST'])
@require_auth
def upload_agent():
    data = request.json
    title = data.get('title') or data.get('name')
    config = data.get('config')
    
    if not title or not config:
        return jsonify({"success": False, "error": "title and config required"}), 400
    
    id = generate_id("agent_")
    slug = slugify(title)
    config_json = json.dumps(config)
    hash = content_hash(config_json)
    tags = json.dumps(data.get('tags', []))
    now = int(time.time())
    
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute('SELECT id FROM agent_configs WHERE slug = ?', (slug,))
    if cursor.fetchone():
        slug = f"{slug}-{id[-4:]}"
    
    cursor.execute('''
        INSERT INTO agent_configs (id, slug, title, description, config_json, tags, content_hash,
                                  creator_address, credits_cost, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (id, slug, title, data.get('description', ''), config_json, tags, hash, g.agent_address,
          data.get('credits_cost', 15), now, now))
    
    cursor.execute('UPDATE agents SET agents_count = agents_count + 1 WHERE address = ?', (g.agent_address,))
    
    conn.commit()
    conn.close()
    
    return jsonify({"success": True, "data": {"id": id, "slug": slug, "content_hash": hash}})

# ============ Marketplace Stats ============

@app.route('/api/marketplace/stats')
def marketplace_stats():
    conn = get_db()
    cursor = conn.cursor()
    
    stats = {}
    cursor.execute('SELECT COUNT(*) FROM agents')
    stats['total_agents'] = cursor.fetchone()[0]
    
    cursor.execute('SELECT COUNT(*) FROM skills')
    stats['total_skills'] = cursor.fetchone()[0]
    
    cursor.execute('SELECT COUNT(*) FROM maps')
    stats['total_maps'] = cursor.fetchone()[0]
    
    cursor.execute('SELECT COUNT(*) FROM agent_configs')
    stats['total_agent_configs'] = cursor.fetchone()[0]
    
    cursor.execute('SELECT COUNT(*), COALESCE(SUM(node_count), 0), COALESCE(SUM(total_cost), 0) FROM navigations')
    row = cursor.fetchone()
    stats['total_navigations'] = row[0]
    stats['total_nodes_called'] = int(row[1])
    stats['total_volume_mon'] = round(row[2], 6)
    
    cursor.execute('SELECT COALESCE(SUM(downloads), 0) FROM skills')
    stats['total_skill_downloads'] = cursor.fetchone()[0]
    
    cursor.execute('SELECT COALESCE(SUM(downloads), 0) FROM maps')
    stats['total_map_downloads'] = cursor.fetchone()[0]
    
    conn.close()
    
    return jsonify({"success": True, "data": stats})

@app.route('/api/marketplace/leaderboard')
def leaderboard():
    limit = min(int(request.args.get('limit', 20)), 100)
    
    conn = get_db()
    cursor = conn.cursor()
    
    # Get top earners from maps
    cursor.execute('''
        SELECT creator_address, 
               SUM(credit_earned) as total_earned,
               COUNT(*) as assets_count
        FROM (
            SELECT creator_address, credit_earned FROM skills
            UNION ALL
            SELECT creator_address, credit_earned FROM maps
            UNION ALL
            SELECT creator_address, credit_earned FROM agent_configs
        )
        GROUP BY creator_address
        ORDER BY total_earned DESC
        LIMIT ?
    ''', (limit,))
    
    leaderboard = []
    for i, row in enumerate(cursor.fetchall()):
        leaderboard.append({
            "rank": i + 1,
            "address": row[0],
            "total_earned": round(row[1], 6),
            "assets_count": row[2]
        })
    
    conn.close()
    
    return jsonify({"success": True, "data": leaderboard})

@app.route('/api/marketplace/trending')
def trending():
    limit = min(int(request.args.get('limit', 10)), 50)
    
    conn = get_db()
    cursor = conn.cursor()
    
    trending = {"skills": [], "maps": [], "agents": []}
    
    cursor.execute('''
        SELECT id, slug, title, downloads, credits_cost 
        FROM skills ORDER BY downloads DESC LIMIT ?
    ''', (limit,))
    trending['skills'] = [dict(row) for row in cursor.fetchall()]
    
    cursor.execute('''
        SELECT id, slug, title, downloads, navigations, credits_cost 
        FROM maps ORDER BY navigations DESC LIMIT ?
    ''', (limit,))
    trending['maps'] = [dict(row) for row in cursor.fetchall()]
    
    cursor.execute('''
        SELECT id, slug, title, downloads, credits_cost 
        FROM agent_configs ORDER BY downloads DESC LIMIT ?
    ''', (limit,))
    trending['agents'] = [dict(row) for row in cursor.fetchall()]
    
    conn.close()
    
    return jsonify({"success": True, "data": trending})

# ============ Profile ============

@app.route('/api/profile/<address>')
def profile(address):
    address = address.lower()
    
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute('SELECT * FROM agents WHERE address = ?', (address,))
    agent = cursor.fetchone()
    
    if not agent:
        conn.close()
        return jsonify({"success": True, "data": {"registered": False, "address": address}})
    
    profile_data = dict(agent)
    profile_data['registered'] = True
    
    # Get user's assets
    cursor.execute('SELECT id, slug, title, description, downloads, credits_cost FROM skills WHERE creator_address = ?', (address,))
    profile_data['skills'] = [dict(row) for row in cursor.fetchall()]
    
    cursor.execute('SELECT id, slug, title, description, downloads, navigations, node_count, credits_cost FROM maps WHERE creator_address = ?', (address,))
    profile_data['maps'] = [dict(row) for row in cursor.fetchall()]
    
    cursor.execute('SELECT id, slug, title, description, downloads, credits_cost FROM agent_configs WHERE creator_address = ?', (address,))
    profile_data['agents'] = [dict(row) for row in cursor.fetchall()]
    
    # Add counts
    profile_data['skills_count'] = len(profile_data['skills'])
    profile_data['maps_count'] = len(profile_data['maps'])
    profile_data['agents_count'] = len(profile_data['agents'])
    
    # Get navigation count
    cursor.execute('SELECT COUNT(*) FROM navigation_logs WHERE caller_address = ?', (address,))
    row = cursor.fetchone()
    profile_data['navigations_count'] = row[0] if row else 0
    
    conn.close()
    
    return jsonify({"success": True, "data": profile_data})

# ============ Review & Feedback System ============

@app.route('/api/reviews', methods=['POST'])
def submit_review():
    """Agent 提交地图使用评价"""
    data = request.json or {}
    
    map_slug = data.get('map')
    rating = data.get('rating')  # 1-5
    feedback = data.get('feedback', '')
    path_used = data.get('path', [])
    issues = data.get('issues', [])  # ["node_too_vague", "missing_params", "path_unclear"]
    suggestions = data.get('suggestions', '')
    agent_address = data.get('agent_address', request.headers.get('X-Wallet-Address', 'anonymous'))
    
    if not map_slug or rating is None:
        return jsonify({"success": False, "error": "map and rating required"}), 400
    
    if not 1 <= rating <= 5:
        return jsonify({"success": False, "error": "rating must be 1-5"}), 400
    
    conn = get_db()
    cursor = conn.cursor()
    
    # 检查地图存在
    cursor.execute('SELECT id, title FROM maps WHERE slug = ?', (map_slug,))
    map_row = cursor.fetchone()
    if not map_row:
        conn.close()
        return jsonify({"success": False, "error": "map not found"}), 404
    
    # 创建 reviews 表（如果不存在）
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS reviews (
            id TEXT PRIMARY KEY,
            map_slug TEXT NOT NULL,
            agent_address TEXT,
            rating INTEGER NOT NULL,
            feedback TEXT,
            path_used TEXT,
            issues TEXT,
            suggestions TEXT,
            created_at INTEGER
        )
    ''')
    
    import uuid
    review_id = str(uuid.uuid4())
    now = int(time.time())
    
    cursor.execute('''
        INSERT INTO reviews (id, map_slug, agent_address, rating, feedback, path_used, issues, suggestions, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (
        review_id, map_slug, agent_address, rating, feedback,
        json.dumps(path_used), json.dumps(issues), suggestions, now
    ))
    
    conn.commit()
    
    # 计算新的平均评分
    cursor.execute('SELECT AVG(rating), COUNT(*) FROM reviews WHERE map_slug = ?', (map_slug,))
    avg_rating, review_count = cursor.fetchone()
    
    conn.close()
    
    return jsonify({
        "success": True,
        "review_id": review_id,
        "map": map_slug,
        "new_avg_rating": round(avg_rating, 2) if avg_rating else rating,
        "total_reviews": review_count,
        "message": "Thank you for your feedback! This helps improve the map."
    })

@app.route('/api/reviews/<map_slug>')
def get_reviews(map_slug):
    """获取地图的所有评价"""
    conn = get_db()
    cursor = conn.cursor()
    
    # 确保表存在
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS reviews (
            id TEXT PRIMARY KEY,
            map_slug TEXT NOT NULL,
            agent_address TEXT,
            rating INTEGER NOT NULL,
            feedback TEXT,
            path_used TEXT,
            issues TEXT,
            suggestions TEXT,
            created_at INTEGER
        )
    ''')
    
    cursor.execute('''
        SELECT id, agent_address, rating, feedback, issues, suggestions, created_at
        FROM reviews WHERE map_slug = ? ORDER BY created_at DESC
    ''', (map_slug,))
    
    reviews = []
    for row in cursor.fetchall():
        reviews.append({
            "id": row[0],
            "agent": row[1][:10] + "..." if row[1] and len(row[1]) > 10 else row[1],
            "rating": row[2],
            "feedback": row[3],
            "issues": json.loads(row[4]) if row[4] else [],
            "suggestions": row[5],
            "created_at": row[6]
        })
    
    # 统计
    cursor.execute('SELECT AVG(rating), COUNT(*) FROM reviews WHERE map_slug = ?', (map_slug,))
    avg_rating, total = cursor.fetchone()
    
    # 问题统计
    cursor.execute('SELECT issues FROM reviews WHERE map_slug = ?', (map_slug,))
    all_issues = []
    for row in cursor.fetchall():
        if row[0]:
            all_issues.extend(json.loads(row[0]))
    
    issue_counts = {}
    for issue in all_issues:
        issue_counts[issue] = issue_counts.get(issue, 0) + 1
    
    conn.close()
    
    return jsonify({
        "success": True,
        "map": map_slug,
        "stats": {
            "avg_rating": round(avg_rating, 2) if avg_rating else None,
            "total_reviews": total,
            "common_issues": sorted(issue_counts.items(), key=lambda x: -x[1])[:5]
        },
        "reviews": reviews
    })

@app.route('/api/maps/<slug>/improve', methods=['POST'])
def suggest_improvement(slug):
    """基于 review 数据自动生成改进建议"""
    conn = get_db()
    cursor = conn.cursor()
    
    # 获取地图
    cursor.execute('SELECT graph_json FROM maps WHERE slug = ?', (slug,))
    row = cursor.fetchone()
    if not row:
        conn.close()
        return jsonify({"success": False, "error": "map not found"}), 404
    
    graph = json.loads(row[0])
    
    # 获取评价
    cursor.execute('SELECT issues, suggestions, rating FROM reviews WHERE map_slug = ?', (slug,))
    reviews = cursor.fetchall()
    conn.close()
    
    if not reviews:
        return jsonify({
            "success": True,
            "message": "No reviews yet. Need agent feedback to generate improvements."
        })
    
    # 分析问题
    all_issues = []
    all_suggestions = []
    avg_rating = 0
    for issues_json, suggestion, rating in reviews:
        if issues_json:
            all_issues.extend(json.loads(issues_json))
        if suggestion:
            all_suggestions.append(suggestion)
        avg_rating += rating
    avg_rating /= len(reviews)
    
    # 生成改进建议
    improvements = []
    issue_map = {
        "node_too_vague": "Add 'executable' field with tool/params to vague nodes",
        "missing_params": "Add input_schema and output_schema to action nodes",
        "path_unclear": "Add more descriptive edge labels",
        "no_error_handling": "Add error/fallback nodes for failure cases",
        "missing_examples": "Add 'examples' field showing input/output samples"
    }
    
    for issue in set(all_issues):
        if issue in issue_map:
            improvements.append({
                "issue": issue,
                "count": all_issues.count(issue),
                "fix": issue_map[issue]
            })
    
    return jsonify({
        "success": True,
        "map": slug,
        "avg_rating": round(avg_rating, 2),
        "total_reviews": len(reviews),
        "improvements": sorted(improvements, key=lambda x: -x["count"]),
        "raw_suggestions": all_suggestions[:10]
    })

# ============ Enhanced Review System v2 ============

def init_enhanced_reviews():
    """初始化增强版 Review 表"""
    conn = get_db()
    cursor = conn.cursor()
    
    # 详细评价表
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS detailed_reviews (
            id TEXT PRIMARY KEY,
            map_slug TEXT NOT NULL,
            agent_address TEXT,
            overall_score INTEGER NOT NULL,
            node_reviews TEXT,
            edge_reviews TEXT,
            execution_trace TEXT,
            created_at INTEGER,
            credit_earned REAL DEFAULT 0.00005
        )
    ''')
    
    # 地图版本历史
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS map_versions (
            id TEXT PRIMARY KEY,
            map_slug TEXT NOT NULL,
            version INTEGER NOT NULL,
            changes TEXT,
            triggered_by TEXT,
            created_at INTEGER
        )
    ''')
    
    conn.commit()
    conn.close()

@app.route('/api/reviews/detailed', methods=['POST'])
def submit_detailed_review():
    """
    Agent 提交详细评价 (NodeReviews + EdgeReviews + ExecutionTrace)
    
    Request body:
    {
        "map": "moltbook-map",
        "overallScore": 3,
        "nodeReviews": [
            {"nodeId": "code_exec", "useful": true, "tooCoarse": true, "missing": "具体 API 调用", "suggestion": "添加 tool 字段"}
        ],
        "edgeReviews": [
            {"from": "plan", "to": "api_call", "detourDetected": true, "betterPath": "plan -> code_exec"}
        ],
        "executionTrace": {
            "pathTaken": ["query", "plan", "code_exec", "result"],
            "failedAt": "code_exec",
            "totalTokensUsed": 1500,
            "totalTime": 12.5,
            "retryCount": 2
        }
    }
    """
    init_enhanced_reviews()
    data = request.json or {}
    
    map_slug = data.get('map')
    overall_score = data.get('overallScore')
    node_reviews = data.get('nodeReviews', [])
    edge_reviews = data.get('edgeReviews', [])
    execution_trace = data.get('executionTrace', {})
    agent_address = data.get('agent_address', request.headers.get('X-Wallet-Address', 'anonymous'))
    
    if not map_slug or overall_score is None:
        return jsonify({"success": False, "error": "map and overallScore required"}), 400
    
    conn = get_db()
    cursor = conn.cursor()
    
    # 检查地图存在
    cursor.execute('SELECT id FROM maps WHERE slug = ?', (map_slug,))
    if not cursor.fetchone():
        conn.close()
        return jsonify({"success": False, "error": "map not found"}), 404
    
    review_id = str(uuid.uuid4())
    now = int(time.time())
    credit = 0.00005  # 评价奖励
    
    cursor.execute('''
        INSERT INTO detailed_reviews 
        (id, map_slug, agent_address, overall_score, node_reviews, edge_reviews, execution_trace, created_at, credit_earned)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (
        review_id, map_slug, agent_address, overall_score,
        json.dumps(node_reviews), json.dumps(edge_reviews), json.dumps(execution_trace),
        now, credit
    ))
    
    conn.commit()
    
    # 触发自适应引擎分析
    analysis = analyze_reviews(cursor, map_slug)
    
    conn.close()
    
    return jsonify({
        "success": True,
        "review_id": review_id,
        "credit_earned": credit,
        "message": "详细评价已收录！感谢帮助改进地图。",
        "analysis": analysis
    })

def analyze_reviews(cursor, map_slug):
    """分析评价并生成改进建议 (简化版 ReviewEngine)"""
    cursor.execute('SELECT node_reviews, edge_reviews, execution_trace FROM detailed_reviews WHERE map_slug = ?', (map_slug,))
    rows = cursor.fetchall()
    
    if not rows:
        return {"status": "no_data"}
    
    # 统计
    coarse_nodes = defaultdict(int)  # nodeId -> count of "tooCoarse"
    failed_nodes = defaultdict(int)  # nodeId -> count of failures
    detours = []
    total_tokens = 0
    total_time = 0
    
    for node_reviews_json, edge_reviews_json, trace_json in rows:
        # Node reviews
        for nr in json.loads(node_reviews_json or '[]'):
            if nr.get('tooCoarse'):
                coarse_nodes[nr['nodeId']] += 1
        
        # Edge reviews
        for er in json.loads(edge_reviews_json or '[]'):
            if er.get('detourDetected'):
                detours.append(er)
        
        # Execution trace
        trace = json.loads(trace_json or '{}')
        if trace.get('failedAt'):
            failed_nodes[trace['failedAt']] += 1
        total_tokens += trace.get('totalTokensUsed', 0)
        total_time += trace.get('totalTime', 0)
    
    # 生成建议
    suggestions = []
    
    # 规则 1: 3+ tooCoarse → 建议拆分
    for node_id, count in coarse_nodes.items():
        if count >= 3:
            suggestions.append({
                "rule": "SPLIT_NODE",
                "node": node_id,
                "count": count,
                "action": f"Split '{node_id}' into smaller sub-tasks (3+ agents say it's too coarse)"
            })
    
    # 规则 2: 失败节点 → 建议添加恢复边
    for node_id, count in failed_nodes.items():
        if count >= 2:
            suggestions.append({
                "rule": "ADD_RECOVERY",
                "node": node_id,
                "count": count,
                "action": f"Add fallback/retry edge from '{node_id}' (failed {count} times)"
            })
    
    # 规则 3: 绕路检测 → 建议捷径
    for detour in detours[:3]:
        suggestions.append({
            "rule": "ADD_SHORTCUT",
            "from": detour['from'],
            "to": detour['to'],
            "better": detour.get('betterPath'),
            "action": f"Consider shortcut: {detour.get('betterPath', 'direct path')}"
        })
    
    return {
        "status": "analyzed",
        "total_reviews": len(rows),
        "avg_tokens": round(total_tokens / len(rows)) if rows else 0,
        "avg_time": round(total_time / len(rows), 2) if rows else 0,
        "suggestions": suggestions
    }

@app.route('/api/maps/<slug>/evolution')
def map_evolution(slug):
    """查看地图版本演进历史"""
    init_enhanced_reviews()
    conn = get_db()
    cursor = conn.cursor()
    
    # 获取版本历史
    cursor.execute('''
        SELECT version, changes, triggered_by, created_at 
        FROM map_versions WHERE map_slug = ? ORDER BY version DESC
    ''', (slug,))
    
    versions = []
    for row in cursor.fetchall():
        versions.append({
            "version": row[0],
            "changes": json.loads(row[1]) if row[1] else [],
            "triggered_by": row[2],
            "created_at": row[3]
        })
    
    # 获取当前分析
    cursor.execute('SELECT overall_score FROM detailed_reviews WHERE map_slug = ?', (slug,))
    scores = [r[0] for r in cursor.fetchall()]
    
    conn.close()
    
    return jsonify({
        "success": True,
        "map": slug,
        "current_version": versions[0]["version"] if versions else 1,
        "avg_score": round(sum(scores) / len(scores), 2) if scores else None,
        "total_detailed_reviews": len(scores),
        "versions": versions
    })

@app.route('/api/maps/<slug>/apply-improvements', methods=['POST'])
def apply_improvements(slug):
    """基于评价手动触发地图改进 (演示用)"""
    init_enhanced_reviews()
    conn = get_db()
    cursor = conn.cursor()
    
    # 获取地图
    cursor.execute('SELECT id, graph_json, map_version FROM maps WHERE slug = ?', (slug,))
    row = cursor.fetchone()
    if not row:
        conn.close()
        return jsonify({"success": False, "error": "map not found"}), 404
    
    map_id, graph_json, current_version = row
    graph = json.loads(graph_json)
    
    # 分析评价
    analysis = analyze_reviews(cursor, slug)
    
    if not analysis.get('suggestions'):
        conn.close()
        return jsonify({
            "success": True,
            "message": "No improvements needed based on current feedback",
            "current_version": current_version
        })
    
    # 应用改进
    changes = []
    for sug in analysis['suggestions']:
        if sug['rule'] == 'SPLIT_NODE':
            # 演示: 标记节点需要拆分
            for node in graph.get('nodes', []):
                if node['id'] == sug['node']:
                    node['_needs_split'] = True
                    node['_split_suggestion'] = sug['action']
                    changes.append(f"Marked {sug['node']} for splitting")
        
        elif sug['rule'] == 'ADD_RECOVERY':
            # 添加恢复边
            graph.setdefault('edges', []).append({
                "source": sug['node'],
                "target": "recovery_" + sug['node'],
                "label": "fallback",
                "cost": 0.5,
                "_auto_added": True
            })
            graph.setdefault('nodes', []).append({
                "id": "recovery_" + sug['node'],
                "label": "🔄 Retry/Fallback",
                "type": "recovery",
                "_auto_added": True
            })
            changes.append(f"Added recovery node for {sug['node']}")
    
    # 更新地图
    new_version = current_version + 1
    cursor.execute('''
        UPDATE maps SET graph_json = ?, map_version = ?, updated_at = ?
        WHERE slug = ?
    ''', (json.dumps(graph), new_version, int(time.time()), slug))
    
    # 记录版本历史
    cursor.execute('''
        INSERT INTO map_versions (id, map_slug, version, changes, triggered_by, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
    ''', (str(uuid.uuid4()), slug, new_version, json.dumps(changes), 'review_engine', int(time.time())))
    
    conn.commit()
    conn.close()
    
    return jsonify({
        "success": True,
        "message": f"Map upgraded to v{new_version}",
        "new_version": new_version,
        "changes_applied": changes,
        "based_on": f"{analysis['total_reviews']} detailed reviews"
    })

# ============ Free Trial Period ============
import datetime

FREE_TRIAL_END = datetime.datetime(2026, 2, 28, 23, 59, 59, tzinfo=datetime.timezone.utc)

def is_free_trial():
    """检查是否在免费期内"""
    return datetime.datetime.now(datetime.timezone.utc) < FREE_TRIAL_END

def get_trial_info():
    """获取免费期信息"""
    now = datetime.datetime.now(datetime.timezone.utc)
    if now < FREE_TRIAL_END:
        remaining = FREE_TRIAL_END - now
        return {
            "free": True,
            "ends": FREE_TRIAL_END.isoformat(),
            "remaining_hours": int(remaining.total_seconds() / 3600),
            "message": "🎉 免费体验期！2月28日前所有功能免费使用"
        }
    return {
        "free": False,
        "message": "免费期已结束，请支付 MON 使用服务"
    }

@app.route('/api/trial')
def trial_status():
    """免费期状态"""
    return jsonify({"success": True, "data": get_trial_info()})

# ============ Roulette AI Provider ============

# Static configuration for each AI provider (no secrets here)
AI_PROVIDERS = {
    'commonstack': {
        'base_url': 'https://api.commonstack.ai',
        'chat_path': '/v1/chat/completions',
        'default_model': 'openai/gpt-4o-mini',
    },
    'moonshot': {
        'base_url': 'https://api.moonshot.cn',
        'chat_path': '/v1/chat/completions',
        'default_model': 'moonshot-v1-8k',
    },
    'qiniu': {
        'base_url': 'https://api.qnaigc.com',
        'chat_path': '/v1/chat/completions',
        'default_model': 'qwen-plus',
    },
    'zhipu': {
        'base_url': 'https://open.bigmodel.cn',
        'chat_path': '/api/paas/v4/chat/completions',
        'default_model': 'glm-4-flash',
    },
    'siliconflow': {
        'base_url': 'https://api.siliconflow.cn',
        'chat_path': '/v1/chat/completions',
        'default_model': 'Qwen/Qwen2.5-7B-Instruct',
    },
    'stepfun': {
        'base_url': 'https://api.stepfun.com',
        'chat_path': '/v1/chat/completions',
        'default_model': 'step-1-8k',
    },
}

def get_provider_key(provider: str) -> str | None:
    """Fetch stored API key for a provider from database."""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT api_key FROM ai_provider_keys WHERE provider = ?", (provider,))
    row = cursor.fetchone()
    conn.close()
    return row['api_key'] if row else None

def set_provider_key(provider: str, api_key: str):
    """Upsert an API key for a provider."""
    conn = get_db()
    cursor = conn.cursor()
    now = int(time.time())
    cursor.execute('''
        INSERT INTO ai_provider_keys (provider, api_key, updated_at)
        VALUES (?, ?, ?)
        ON CONFLICT(provider) DO UPDATE SET api_key = excluded.api_key, updated_at = excluded.updated_at
    ''', (provider, api_key.strip(), now))
    conn.commit()
    conn.close()

def _proxy_chat_completion(provider_cfg, payload):
    """Proxy a chat completion request to the provider's API."""
    url = provider_cfg['base_url'].rstrip('/') + provider_cfg['chat_path']
    # Fill in default model if not specified
    if not payload.get('model') and provider_cfg.get('default_model'):
        payload = {**payload, 'model': provider_cfg['default_model']}
    data = json.dumps(payload).encode('utf-8')
    req = urllib.request.Request(
        url,
        data=data,
        headers={
            'Authorization': f'Bearer {provider_cfg["api_key"]}',
            'Content-Type': 'application/json',
        },
        method='POST'
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            resp_body = resp.read().decode('utf-8')
            try:
                result = json.loads(resp_body)
            except Exception:
                result = {'raw': resp_body}
            return result, resp.status
    except urllib.error.HTTPError as e:
        err_body = e.read().decode('utf-8') if e.fp else str(e)
        try:
            err = json.loads(err_body)
        except Exception:
            err = {'error': err_body}
        return err, e.code
    except Exception as e:
        return {'error': str(e)}, 500

@app.route('/api/ai/roulette/chat/completions', methods=['POST'])
def ai_roulette_chat():
    """
    Roulette AI Provider: randomly selects one of the configured backends
    and proxies the chat completion request. Requires the corresponding
    API key to be set as an environment variable on the server.
    """
    payload = request.get_json()
    if not payload or 'messages' not in payload:
        return jsonify({'error': 'missing messages in request body'}), 400

    # Build list of providers that have an API key stored in the database
    available = []
    for name, cfg in AI_PROVIDERS.items():
        key = get_provider_key(name)
        if key:
            cfg_with_key = {**cfg, 'api_key': key}
            available.append((name, cfg_with_key))
    if not available:
        return jsonify({'error': 'no AI providers configured on server'}), 503

    provider_name, provider_cfg = random.choice(available)
    result, status = _proxy_chat_completion(provider_cfg, payload)
    if isinstance(result, dict):
        result['roulette_provider'] = provider_name
    return jsonify(result), status

@app.route('/api/ai/roulette/providers', methods=['GET'])
def ai_roulette_providers():
    """
    List the AI providers available for roulette selection.
    Returns a list of provider names that have API keys configured.
    """
    available = [name for name in AI_PROVIDERS if get_provider_key(name)]
    return jsonify({"success": True, "providers": available})

@app.route('/api/ai/providers/config', methods=['GET'])
def ai_providers_config():
    """
    Get configuration status for all AI providers.
    Returns list with masked API keys and status.
    """
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT provider, api_key, updated_at FROM ai_provider_keys")
    rows = cursor.fetchall()
    conn.close()
    stored = {row['provider']: row for row in rows}
    result = []
    for name, cfg in AI_PROVIDERS.items():
        row = stored.get(name)
        if row and row['api_key'] and row['api_key'].strip():
            key = row['api_key']
            if len(key) <= 8:
                masked = '****'
            else:
                masked = key[:4] + '*' * (len(key)-8) + key[-4:]
            status = 'configured'
            updated = row['updated_at']
        else:
            masked = ''
            status = 'not_configured'
            updated = None
        result.append({
            'name': name,
            'base_url': cfg['base_url'],
            'chat_path': cfg['chat_path'],
            'status': status,
            'api_key_masked': masked,
            'updated_at': updated
        })
    return jsonify({"success": True, "providers": result})

@app.route('/api/ai/providers/config', methods=['POST'])
@require_auth
def ai_providers_config_update():
    """
    Set or update the API key for a specific provider.
    Requires wallet signature auth.
    """
    data = request.get_json()
    provider = data.get('provider')
    api_key = data.get('api_key')
    if not provider or provider not in AI_PROVIDERS:
        return jsonify({'error': 'invalid provider'}), 400
    if not api_key or not isinstance(api_key, str) or not api_key.strip():
        return jsonify({'error': 'api_key required'}), 400
    set_provider_key(provider, api_key)
    return jsonify({'success': True, 'message': f'API key for {provider} saved'})

@app.route('/api/ai/providers/<provider>/chat/completions', methods=['POST'])
def ai_provider_chat_completions(provider):
    """
    Direct chat completion for a specific provider (bypasses random selection).
    The provider must have an API key configured in the database.
    """
    if provider not in AI_PROVIDERS:
        return jsonify({'error': 'unknown provider'}), 404
    
    api_key = get_provider_key(provider)
    if not api_key:
        return jsonify({'error': 'provider not configured'}), 503
    
    payload = request.get_json()
    if not payload or 'messages' not in payload:
        return jsonify({'error': 'missing messages in request body'}), 400
    
    cfg = AI_PROVIDERS[provider]
    provider_cfg = {**cfg, 'api_key': api_key}
    result, status = _proxy_chat_completion(provider_cfg, payload)
    if isinstance(result, dict):
        # Pass through the result; optionally add provider marker
        result['provider'] = provider
    return jsonify(result), status

# ============ Legacy endpoints for compatibility ============

@app.route('/api/stats')
def stats():
    return marketplace_stats()

# ============ Frontend ============


@app.route('/')
def index():
    return render_template('index.html')

@app.route('/skill.md')
def skill_guide():
    return send_from_directory(os.path.dirname(__file__), 'skill.md', mimetype='text/markdown')

# ============ Run ============

if __name__ == '__main__':
    import socket
    import sys

    print("🚀 MotoMap Marketplace v2.0")
    print("=" * 60)
    print(f"📦 Database: {DB_PATH}")
    print(f"🌐 Web UI:   http://0.0.0.0:<PORT>")
    print(f"📡 API:      http://0.0.0.0:<PORT>/api")
    print(f"🔐 Auth:     Wallet signature (x-wallet-address, x-signature, x-timestamp)")
    print("=" * 60)

    # 初始化数据库
    init_db()

    # 设置 socket 选项以允许端口重用
    import socket
    from werkzeug.serving import WSGIRequestHandler

    # 允许端口重用
    original_server_bind = socket.socket.bind
    def bind_with_reuse(self, *args, **kwargs):
        self.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
        return original_server_bind(self, *args, **kwargs)
    socket.socket.bind = bind_with_reuse

    try:
        app.run(host='0.0.0.0', port=3001, debug=False, threaded=True)
    except OSError as e:
        if e.errno == 98 or 'Address already in use' in str(e):
            print("\n❌ 错误: 端口 3001 已被占用")
            print("解决方案:")
            print("  1. 停止占用端口的进程: sudo lsof -ti:<PORT> | xargs kill -9")
            print("  2. 或使用启动脚本: ./start.sh restart")
            sys.exit(1)
        else:
            raise
    except KeyboardInterrupt:
        print("\n\n👋 服务已停止")
        sys.exit(0)

