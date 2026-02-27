/**
 * MotoMap Marketplace - Express Backend
 * Agent 市场 API 服务
 */

import express from 'express';
import cors from 'cors';
import { ethers } from 'ethers';
import Database from 'better-sqlite3';
import path from 'path';
import { fileURLToPath } from 'url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const app = express();
const PORT = process.env.PORT || 3001;

// Middleware
app.use(cors());
app.use(express.json({ limit: '10mb' }));

// Database
const db = new Database(path.join(__dirname, '../data/motomap.db'));

// Initialize database
db.exec(`
  CREATE TABLE IF NOT EXISTS users (
    address TEXT PRIMARY KEY,
    registered_at INTEGER,
    credits REAL DEFAULT 0,
    uploads INTEGER DEFAULT 0
  );
  
  CREATE TABLE IF NOT EXISTS skills (
    id TEXT PRIMARY KEY,
    slug TEXT UNIQUE,
    name TEXT NOT NULL,
    description TEXT,
    content TEXT,
    content_hash TEXT,
    author TEXT NOT NULL,
    downloads INTEGER DEFAULT 0,
    credits_cost REAL DEFAULT 10,
    created_at INTEGER DEFAULT (unixepoch())
  );
  
  CREATE TABLE IF NOT EXISTS maps (
    id TEXT PRIMARY KEY,
    slug TEXT UNIQUE,
    name TEXT NOT NULL,
    description TEXT,
    graph_json TEXT,
    content_hash TEXT,
    author TEXT NOT NULL,
    node_count INTEGER DEFAULT 0,
    edge_count INTEGER DEFAULT 0,
    downloads INTEGER DEFAULT 0,
    credits_cost REAL DEFAULT 20,
    created_at INTEGER DEFAULT (unixepoch())
  );
  
  CREATE TABLE IF NOT EXISTS agents (
    id TEXT PRIMARY KEY,
    slug TEXT UNIQUE,
    name TEXT NOT NULL,
    description TEXT,
    config_json TEXT,
    author TEXT NOT NULL,
    downloads INTEGER DEFAULT 0,
    credits_cost REAL DEFAULT 15,
    created_at INTEGER DEFAULT (unixepoch())
  );
  
  CREATE TABLE IF NOT EXISTS navigations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    map_id TEXT,
    caller TEXT,
    path_json TEXT,
    node_count INTEGER,
    total_cost REAL,
    tx_hash TEXT,
    created_at INTEGER DEFAULT (unixepoch())
  );
  
  CREATE INDEX IF NOT EXISTS idx_skills_author ON skills(author);
  CREATE INDEX IF NOT EXISTS idx_maps_author ON maps(author);
`);

// ============ Utils ============

function generateId(): string {
  return Math.random().toString(36).substring(2, 10);
}

function slugify(text: string): string {
  return text.toLowerCase()
    .replace(/[^a-z0-9\u4e00-\u9fff]+/g, '-')
    .replace(/^-|-$/g, '');
}

function contentHash(content: string): string {
  return ethers.keccak256(ethers.toUtf8Bytes(content)).slice(2, 18);
}

// Signature verification middleware
async function verifySignature(req: express.Request, res: express.Response, next: express.NextFunction) {
  const { address, signature, message } = req.headers as any;
  
  if (!address || !signature || !message) {
    // Allow unauthenticated for read endpoints
    req.user = null;
    return next();
  }
  
  try {
    const recoveredAddress = ethers.verifyMessage(message, signature);
    if (recoveredAddress.toLowerCase() === address.toLowerCase()) {
      req.user = { address: address.toLowerCase() };
    } else {
      req.user = null;
    }
  } catch (e) {
    req.user = null;
  }
  
  next();
}

function requireAuth(req: express.Request, res: express.Response, next: express.NextFunction) {
  if (!req.user) {
    return res.status(401).json({ error: 'Authentication required' });
  }
  next();
}

// Extend Express Request
declare global {
  namespace Express {
    interface Request {
      user: { address: string } | null;
    }
  }
}

app.use(verifySignature);

// ============ API Info ============

app.get('/api', (req, res) => {
  res.json({
    name: 'MotoMap Marketplace API',
    version: '1.0.0',
    description: 'Agent 市场 - Skill / Map / Agent 交易平台',
    pricing: {
      register: '0.001 MON',
      navigation: '0.0001 MON/node',
      contributor_share: '80%',
      platform_share: '20%'
    },
    endpoints: {
      'GET /api/skills': 'List all skills',
      'GET /api/skills/:slug': 'Get skill details',
      'POST /api/skills': 'Upload skill (auth required)',
      'GET /api/maps': 'List all maps',
      'GET /api/maps/:slug': 'Get map with graph',
      'POST /api/maps': 'Upload map (auth required)',
      'POST /api/navigate': 'Navigate and find path',
      'GET /api/agents': 'List all agent configs',
      'POST /api/agents': 'Upload agent config (auth required)',
      'GET /api/stats': 'Marketplace statistics',
      'GET /api/user/:address': 'User profile'
    }
  });
});

// ============ Skills ============

app.get('/api/skills', (req, res) => {
  const { search, author, limit = 50, offset = 0 } = req.query;
  
  let sql = 'SELECT id, slug, name, description, author, downloads, credits_cost, created_at FROM skills';
  const params: any[] = [];
  const conditions: string[] = [];
  
  if (search) {
    conditions.push('(name LIKE ? OR description LIKE ?)');
    params.push(`%${search}%`, `%${search}%`);
  }
  if (author) {
    conditions.push('author = ?');
    params.push(author);
  }
  
  if (conditions.length > 0) {
    sql += ' WHERE ' + conditions.join(' AND ');
  }
  
  sql += ' ORDER BY downloads DESC LIMIT ? OFFSET ?';
  params.push(Number(limit), Number(offset));
  
  const skills = db.prepare(sql).all(...params);
  const total = db.prepare('SELECT COUNT(*) as count FROM skills').get() as any;
  
  res.json({
    success: true,
    data: skills,
    meta: { total: total.count, limit: Number(limit), offset: Number(offset) }
  });
});

app.get('/api/skills/:slug', (req, res) => {
  const skill = db.prepare('SELECT * FROM skills WHERE slug = ? OR id = ?')
    .get(req.params.slug, req.params.slug);
  
  if (!skill) {
    return res.status(404).json({ error: 'Skill not found' });
  }
  
  // Increment downloads
  db.prepare('UPDATE skills SET downloads = downloads + 1 WHERE id = ?').run((skill as any).id);
  
  res.json({ success: true, data: skill });
});

app.post('/api/skills', requireAuth, (req, res) => {
  const { name, description, content, credits_cost = 10 } = req.body;
  
  if (!name || !content) {
    return res.status(400).json({ error: 'name and content required' });
  }
  
  const id = generateId();
  let slug = slugify(name);
  
  // Ensure unique slug
  const existing = db.prepare('SELECT id FROM skills WHERE slug = ?').get(slug);
  if (existing) {
    slug = `${slug}-${id.slice(0, 4)}`;
  }
  
  const hash = contentHash(content);
  
  db.prepare(`
    INSERT INTO skills (id, slug, name, description, content, content_hash, author, credits_cost)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
  `).run(id, slug, name, description || '', content, hash, req.user!.address, credits_cost);
  
  // Update user uploads
  db.prepare('UPDATE users SET uploads = uploads + 1 WHERE address = ?').run(req.user!.address);
  
  res.json({
    success: true,
    data: { id, slug, content_hash: hash }
  });
});

// ============ Maps ============

app.get('/api/maps', (req, res) => {
  const { search, author, limit = 50, offset = 0 } = req.query;
  
  let sql = 'SELECT id, slug, name, description, author, node_count, edge_count, downloads, credits_cost, created_at FROM maps';
  const params: any[] = [];
  const conditions: string[] = [];
  
  if (search) {
    conditions.push('(name LIKE ? OR description LIKE ?)');
    params.push(`%${search}%`, `%${search}%`);
  }
  if (author) {
    conditions.push('author = ?');
    params.push(author);
  }
  
  if (conditions.length > 0) {
    sql += ' WHERE ' + conditions.join(' AND ');
  }
  
  sql += ' ORDER BY downloads DESC LIMIT ? OFFSET ?';
  params.push(Number(limit), Number(offset));
  
  const maps = db.prepare(sql).all(...params);
  const total = db.prepare('SELECT COUNT(*) as count FROM maps').get() as any;
  
  res.json({
    success: true,
    data: maps,
    meta: { total: total.count, limit: Number(limit), offset: Number(offset) }
  });
});

app.get('/api/maps/:slug', (req, res) => {
  const map = db.prepare('SELECT * FROM maps WHERE slug = ? OR id = ?')
    .get(req.params.slug, req.params.slug) as any;
  
  if (!map) {
    return res.status(404).json({ error: 'Map not found' });
  }
  
  // Parse graph JSON
  if (map.graph_json) {
    map.graph = JSON.parse(map.graph_json);
    delete map.graph_json;
  }
  
  // Increment downloads
  db.prepare('UPDATE maps SET downloads = downloads + 1 WHERE id = ?').run(map.id);
  
  res.json({ success: true, data: map });
});

app.post('/api/maps', requireAuth, (req, res) => {
  const { name, description, graph, credits_cost = 20 } = req.body;
  
  if (!name || !graph || !graph.nodes) {
    return res.status(400).json({ error: 'name and graph with nodes required' });
  }
  
  const id = generateId();
  let slug = slugify(name);
  
  // Ensure unique slug
  const existing = db.prepare('SELECT id FROM maps WHERE slug = ?').get(slug);
  if (existing) {
    slug = `${slug}-${id.slice(0, 4)}`;
  }
  
  const graphJson = JSON.stringify(graph);
  const hash = contentHash(graphJson);
  const nodeCount = graph.nodes?.length || 0;
  const edgeCount = graph.edges?.length || 0;
  
  db.prepare(`
    INSERT INTO maps (id, slug, name, description, graph_json, content_hash, author, node_count, edge_count, credits_cost)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
  `).run(id, slug, name, description || '', graphJson, hash, req.user!.address, nodeCount, edgeCount, credits_cost);
  
  // Update user uploads
  db.prepare('UPDATE users SET uploads = uploads + 1 WHERE address = ?').run(req.user!.address);
  
  res.json({
    success: true,
    data: { id, slug, content_hash: hash, node_count: nodeCount, edge_count: edgeCount }
  });
});

// ============ Navigation (A*/Dijkstra) ============

interface Node {
  id: string;
  label?: string;
  type?: string;
  capability?: string;
}

interface Edge {
  source: string;
  target: string;
  label?: string;
  cost?: number;
  uncertainty?: number;
}

interface Graph {
  nodes: Node[];
  edges: Edge[];
}

function findShortestPath(graph: Graph, start: string, end: string): { path: string[], nodes: Node[], totalCost: number } {
  // Build adjacency list with costs
  const adj: Map<string, { node: string, cost: number }[]> = new Map();
  const nodeMap: Map<string, Node> = new Map();
  
  for (const node of graph.nodes) {
    adj.set(node.id, []);
    nodeMap.set(node.id, node);
  }
  
  for (const edge of graph.edges) {
    const cost = (edge.cost || 1) + (edge.uncertainty || 0) * 0.5;
    adj.get(edge.source)?.push({ node: edge.target, cost });
  }
  
  // Dijkstra's algorithm
  const dist: Map<string, number> = new Map();
  const prev: Map<string, string | null> = new Map();
  const pq: { node: string, cost: number }[] = [];
  
  for (const node of graph.nodes) {
    dist.set(node.id, Infinity);
    prev.set(node.id, null);
  }
  
  dist.set(start, 0);
  pq.push({ node: start, cost: 0 });
  
  while (pq.length > 0) {
    // Get minimum
    pq.sort((a, b) => a.cost - b.cost);
    const { node: current } = pq.shift()!;
    
    if (current === end) break;
    
    const currentDist = dist.get(current)!;
    
    for (const { node: neighbor, cost } of adj.get(current) || []) {
      const newDist = currentDist + cost;
      if (newDist < dist.get(neighbor)!) {
        dist.set(neighbor, newDist);
        prev.set(neighbor, current);
        pq.push({ node: neighbor, cost: newDist });
      }
    }
  }
  
  // Reconstruct path
  const path: string[] = [];
  let current: string | null = end;
  
  while (current) {
    path.unshift(current);
    current = prev.get(current)!;
  }
  
  if (path[0] !== start) {
    return { path: [], nodes: [], totalCost: 0 };
  }
  
  const pathNodes = path.map(id => nodeMap.get(id)!).filter(Boolean);
  
  return {
    path,
    nodes: pathNodes,
    totalCost: dist.get(end) || 0
  };
}

app.post('/api/navigate', (req, res) => {
  const { map: mapSlug, from = 'start', to = 'end' } = req.body;
  
  if (!mapSlug) {
    return res.status(400).json({ error: 'map slug required' });
  }
  
  const map = db.prepare('SELECT * FROM maps WHERE slug = ? OR id = ?')
    .get(mapSlug, mapSlug) as any;
  
  if (!map) {
    return res.status(404).json({ error: 'Map not found' });
  }
  
  const graph: Graph = JSON.parse(map.graph_json);
  const result = findShortestPath(graph, from, to);
  
  if (result.path.length === 0) {
    return res.json({
      success: false,
      error: 'No path found'
    });
  }
  
  // Check for human intervention nodes
  const humanIntervention = result.nodes.some(n => n.type === 'human');
  
  // Calculate MON cost
  const nodeCost = 0.0001;
  const monCost = result.nodes.length * nodeCost;
  
  res.json({
    success: true,
    path: result.path,
    steps: result.path.length,
    nodes: result.nodes,
    human_intervention: humanIntervention,
    cost: {
      nodes: result.nodes.length,
      mon_per_node: nodeCost,
      total_mon: monCost,
      graph_cost: result.totalCost
    },
    map_author: map.author
  });
});

// ============ Agents ============

app.get('/api/agents', (req, res) => {
  const agents = db.prepare(`
    SELECT id, slug, name, description, author, downloads, credits_cost, created_at 
    FROM agents ORDER BY downloads DESC LIMIT 50
  `).all();
  
  res.json({ success: true, data: agents });
});

app.get('/api/agents/:slug', (req, res) => {
  const agent = db.prepare('SELECT * FROM agents WHERE slug = ? OR id = ?')
    .get(req.params.slug, req.params.slug) as any;
  
  if (!agent) {
    return res.status(404).json({ error: 'Agent not found' });
  }
  
  if (agent.config_json) {
    agent.config = JSON.parse(agent.config_json);
    delete agent.config_json;
  }
  
  db.prepare('UPDATE agents SET downloads = downloads + 1 WHERE id = ?').run(agent.id);
  
  res.json({ success: true, data: agent });
});

app.post('/api/agents', requireAuth, (req, res) => {
  const { name, description, config, credits_cost = 15 } = req.body;
  
  if (!name || !config) {
    return res.status(400).json({ error: 'name and config required' });
  }
  
  const id = generateId();
  let slug = slugify(name);
  
  const existing = db.prepare('SELECT id FROM agents WHERE slug = ?').get(slug);
  if (existing) {
    slug = `${slug}-${id.slice(0, 4)}`;
  }
  
  db.prepare(`
    INSERT INTO agents (id, slug, name, description, config_json, author, credits_cost)
    VALUES (?, ?, ?, ?, ?, ?, ?)
  `).run(id, slug, name, description || '', JSON.stringify(config), req.user!.address, credits_cost);
  
  res.json({ success: true, data: { id, slug } });
});

// ============ Stats & User ============

app.get('/api/stats', (req, res) => {
  const skills = db.prepare('SELECT COUNT(*) as count FROM skills').get() as any;
  const maps = db.prepare('SELECT COUNT(*) as count FROM maps').get() as any;
  const agents = db.prepare('SELECT COUNT(*) as count FROM agents').get() as any;
  const users = db.prepare('SELECT COUNT(*) as count FROM users').get() as any;
  const navs = db.prepare('SELECT COUNT(*) as count, SUM(node_count) as nodes FROM navigations').get() as any;
  
  res.json({
    success: true,
    data: {
      skills: skills.count,
      maps: maps.count,
      agents: agents.count,
      users: users.count,
      navigations: navs.count || 0,
      total_nodes_called: navs.nodes || 0
    }
  });
});

app.get('/api/user/:address', (req, res) => {
  const user = db.prepare('SELECT * FROM users WHERE address = ?').get(req.params.address.toLowerCase());
  
  if (!user) {
    return res.json({ success: true, data: { registered: false } });
  }
  
  const skills = db.prepare('SELECT COUNT(*) as count FROM skills WHERE author = ?').get(req.params.address.toLowerCase()) as any;
  const maps = db.prepare('SELECT COUNT(*) as count FROM maps WHERE author = ?').get(req.params.address.toLowerCase()) as any;
  
  res.json({
    success: true,
    data: {
      ...(user as any),
      registered: true,
      skills_uploaded: skills.count,
      maps_uploaded: maps.count
    }
  });
});

// Register user (called after on-chain payment)
app.post('/api/user/register', (req, res) => {
  const { address, tx_hash } = req.body;
  
  if (!address) {
    return res.status(400).json({ error: 'address required' });
  }
  
  const existing = db.prepare('SELECT address FROM users WHERE address = ?').get(address.toLowerCase());
  if (existing) {
    return res.json({ success: true, message: 'Already registered' });
  }
  
  db.prepare(`
    INSERT INTO users (address, registered_at) VALUES (?, ?)
  `).run(address.toLowerCase(), Math.floor(Date.now() / 1000));
  
  res.json({ success: true, data: { address: address.toLowerCase() } });
});

// ============ Start Server ============

app.listen(PORT, () => {
  console.log(`🚀 MotoMap Marketplace API running on http://localhost:${PORT}`);
  console.log(`📦 Database: ${path.join(__dirname, '../data/motomap.db')}`);
});

export default app;
