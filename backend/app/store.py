from __future__ import annotations

import json
import re
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

CHUNK_SIZE = 1600
CHUNK_OVERLAP = 160
PARAGRAPH_BREAK = re.compile(r'\n\s*\n')


def chunk_document(content: str) -> list[str]:
    chunks, current = [], ''
    for paragraph in PARAGRAPH_BREAK.split(content.strip()):
        start = 0
        while start < len(paragraph):
            end = start + CHUNK_SIZE
            piece = paragraph[start:end]
            joined = f'{current}\n\n{piece}' if current else piece
            if len(joined) <= CHUNK_SIZE:
                current = joined
            else:
                chunks.append(current)
                current = piece
            if end >= len(paragraph):
                break
            start = end - CHUNK_OVERLAP
    if current:
        chunks.append(current)
    return chunks


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Store:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def db(self):
        with closing(sqlite3.connect(self.path, timeout=10)) as conn, conn:
            conn.row_factory = sqlite3.Row
            conn.execute('PRAGMA foreign_keys = ON')
            yield conn

    def initialize(self):
        with self.db() as db:
            db.executescript('''
                PRAGMA journal_mode = WAL;
                CREATE TABLE IF NOT EXISTS documents (
                    id TEXT PRIMARY KEY, workspace TEXT NOT NULL, title TEXT NOT NULL,
                    content TEXT NOT NULL, version TEXT NOT NULL, source TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS chunks (
                    id TEXT PRIMARY KEY, document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                    workspace TEXT NOT NULL, position INTEGER NOT NULL, content TEXT NOT NULL
                );
                CREATE VIRTUAL TABLE IF NOT EXISTS chunk_search USING fts5(
                    id UNINDEXED, content, tokenize='unicode61'
                );
                CREATE TABLE IF NOT EXISTS runs (
                    id TEXT PRIMARY KEY, workspace TEXT NOT NULL, question TEXT NOT NULL,
                    status TEXT NOT NULL, result TEXT, created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS tickets (
                    id TEXT PRIMARY KEY, workspace TEXT NOT NULL, title TEXT NOT NULL,
                    description TEXT NOT NULL, status TEXT NOT NULL, run_id TEXT,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS document_workspace ON documents(workspace);
                CREATE INDEX IF NOT EXISTS run_workspace ON runs(workspace);
                CREATE INDEX IF NOT EXISTS ticket_workspace ON tickets(workspace);
                CREATE TABLE IF NOT EXISTS knowledge_bases (
                    id TEXT PRIMARY KEY, workspace TEXT NOT NULL, name TEXT NOT NULL,
                    UNIQUE(workspace,name)
                );
            ''')
            db.execute('BEGIN IMMEDIATE')
            columns = {r['name'] for r in db.execute('PRAGMA table_info(documents)')}
            if 'base_id' not in columns:
                db.execute("ALTER TABLE documents ADD COLUMN base_id TEXT NOT NULL DEFAULT ''")
            db.execute('''UPDATE knowledge_bases AS original SET name='default'
                WHERE name='General' AND NOT EXISTS (
                    SELECT 1 FROM knowledge_bases AS other
                    WHERE other.workspace=original.workspace AND other.name='default'
                )''')
            for row in db.execute("SELECT DISTINCT workspace FROM documents WHERE base_id=''").fetchall():
                base_id = uuid4().hex
                db.execute('INSERT OR IGNORE INTO knowledge_bases VALUES (?,?,?)', (base_id,row['workspace'],'default'))
                base_id = db.execute('SELECT id FROM knowledge_bases WHERE workspace=? AND name=?',(row['workspace'],'default')).fetchone()['id']
                db.execute("UPDATE documents SET base_id=? WHERE workspace=? AND base_id=''",(base_id,row['workspace']))
            db.execute('CREATE INDEX IF NOT EXISTS document_base ON documents(workspace,base_id,version)')
            if db.execute('PRAGMA user_version').fetchone()[0] < 1:
                # Rebuild affected live indexes once. Runs retain their original evidence.
                oversized = {row['document_id'] for row in db.execute(
                    'SELECT DISTINCT document_id FROM chunks WHERE length(content) > ?', (CHUNK_SIZE,))}
                candidates = db.execute('SELECT * FROM documents WHERE length(content) > ?', (CHUNK_SIZE,))
                for doc in candidates:
                    if doc['id'] in oversized or any(
                        len(p) > CHUNK_SIZE for p in PARAGRAPH_BREAK.split(doc['content'].strip())
                    ):
                        self._delete_index_entries(db, doc['id'])
                        db.execute('DELETE FROM chunks WHERE document_id=?', (doc['id'],))
                        self._index_chunks(db, doc['id'], doc['workspace'], doc['title'], chunk_document(doc['content']))
                db.execute('PRAGMA user_version = 1')

    def create_base(self, workspace: str, name: str):
        name = name.strip()
        if not name or len(name)>80 or name.lower()=='all':
            raise ValueError('Choose a base name of 1–80 characters; All is reserved.')
        with self.db() as db:
            db.execute('INSERT OR IGNORE INTO knowledge_bases VALUES (?,?,?)',(uuid4().hex,workspace,name))
            return dict(db.execute('SELECT * FROM knowledge_bases WHERE workspace=? AND name=?',(workspace,name)).fetchone())

    def bases(self, workspace: str):
        with self.db() as db:
            bases = [dict(r) for r in db.execute('SELECT id,name FROM knowledge_bases WHERE workspace=? ORDER BY name',(workspace,))]
            for base in bases:
                versions = [r['version'] for r in db.execute('SELECT DISTINCT version FROM documents WHERE workspace=? AND base_id=?',(workspace,base['id']))]
                versions.sort(key=lambda v: (bool(re.fullmatch(r'\d+(?:\.\d+)*',v)),tuple(int(n) for n in v.split('.')) if re.fullmatch(r'\d+(?:\.\d+)*',v) else (),v), reverse=True)
                base.update(versions=versions,latest_version=versions[0] if versions else '1.0')
            return bases

    def resolve_scope(self, workspace: str, base_id: str, version: str = 'latest'):
        if not base_id:
            base_id = self.create_base(workspace,'default')['id']
        base = next((b for b in self.bases(workspace) if b['id']==base_id),None)
        if not base:
            raise ValueError('Knowledge base not found in this workspace.')
        if version.lower()=='all':
            return base_id, ''
        selected = base['latest_version'] if not version or version=='latest' else version
        if base['versions'] and selected not in base['versions']:
            raise ValueError('Version not found in this knowledge base.')
        return base_id, selected

    def documents(self, workspace: str):
        with self.db() as db:
            return [dict(r) for r in db.execute('''
                SELECT d.id,d.title,d.version,d.source,d.created_at,d.base_id,b.name AS base_name,COUNT(c.id) AS chunks
                FROM documents d LEFT JOIN chunks c ON d.id=c.document_id
                JOIN knowledge_bases b ON b.id=d.base_id AND b.workspace=d.workspace
                WHERE d.workspace=? GROUP BY d.id ORDER BY d.created_at DESC
            ''', (workspace,))]

    def document(self, workspace: str, document_id: str):
        with self.db() as db:
            row = db.execute('SELECT * FROM documents WHERE workspace=? AND id=?', (workspace, document_id)).fetchone()
            return dict(row) if row else None

    def add_document(self, workspace: str, title: str, content: str, version: str, source: str, base_id: str = ''):
        base_id, _ = self.resolve_scope(workspace,base_id,'all')
        if not version:
            _, version = self.resolve_scope(workspace,base_id,'latest')
        document_id = uuid4().hex
        chunks = chunk_document(content)
        with self.db() as db:
            db.execute('INSERT INTO documents (id,workspace,title,content,version,source,created_at,base_id) VALUES (?,?,?,?,?,?,?,?)',
                       (document_id, workspace, title, content, version, source, now(),base_id))
            self._index_chunks(db, document_id, workspace, title, chunks)
        return {'id': document_id, 'chunks': len(chunks), 'title': title, 'base_id':base_id, 'version':version}

    @staticmethod
    def _index_chunks(db, document_id: str, workspace: str, title: str, chunks: list[str]):
        for position, text in enumerate(chunks):
            chunk_id = uuid4().hex
            db.execute('INSERT INTO chunks VALUES (?,?,?,?,?)', (chunk_id, document_id, workspace, position, text))
            db.execute('INSERT INTO chunk_search (id,content) VALUES (?,?)', (chunk_id, title + '\n' + text))

    @staticmethod
    def _delete_index_entries(db, document_id: str):
        db.execute('DELETE FROM chunk_search WHERE id IN (SELECT id FROM chunks WHERE document_id=?)', (document_id,))

    def delete_document(self, workspace: str, document_id: str) -> bool:
        with self.db() as db:
            found = db.execute('SELECT id FROM documents WHERE workspace=? AND id=?', (workspace, document_id)).fetchone()
            if not found:
                return False
            self._delete_index_entries(db, document_id)
            db.execute('DELETE FROM documents WHERE id=? AND workspace=?', (document_id, workspace))
        return True

    def retrieve(self, workspace: str, query: str, version: str = '', limit: int = 5, base_id: str = ''):
        base_id, _ = self.resolve_scope(workspace,base_id,'all')
        stop = {'a', 'an', 'the', 'to', 'is', 'are', 'how', 'what', 'why', 'do', 'does', 'can', 'i', 'my', 'it', 'in', 'of', 'and', 'for', 'with'}
        tokens = [t for t in re.findall(r'\w+', query.lower()) if t not in stop and len(t) > 1][:24]
        if not tokens:
            return []
        expression = ' OR '.join('"' + t.replace('"', '') + '"' for t in dict.fromkeys(tokens))
        with self.db() as db:
            rows = db.execute('''
                SELECT c.id AS chunk_id,c.content,c.position,d.id AS document_id,
                       d.title,d.version,d.source,d.base_id,bm25(chunk_search) AS rank
                FROM chunk_search JOIN chunks c ON c.id=chunk_search.id
                JOIN documents d ON d.id=c.document_id
                WHERE chunk_search MATCH ? AND c.workspace=? AND d.workspace=?
                  AND d.base_id=? AND (?='' OR d.version=?)
                ORDER BY rank LIMIT ?
            ''', (expression, workspace, workspace, base_id, version, version, limit)).fetchall()
            return [dict(r) for r in rows]

    def start_run(self, workspace: str, question: str) -> str:
        run_id = uuid4().hex
        with self.db() as db:
            db.execute('INSERT INTO runs VALUES (?,?,?,?,?,?)', (run_id, workspace, question, 'running', None, now()))
        return run_id

    def finish_run(self, workspace: str, run_id: str, result: dict):
        with self.db() as db:
            db.execute('UPDATE runs SET status=?,result=? WHERE id=? AND workspace=?',
                       ('completed', json.dumps(result), run_id, workspace))

    def runs(self, workspace: str):
        with self.db() as db:
            rows = db.execute('SELECT * FROM runs WHERE workspace=? ORDER BY created_at DESC LIMIT 50', (workspace,)).fetchall()
            return [{**dict(r), 'result': json.loads(r['result']) if r['result'] else None} for r in rows]

    def tickets(self, workspace: str):
        with self.db() as db:
            return [dict(r) for r in db.execute('SELECT * FROM tickets WHERE workspace=? ORDER BY created_at DESC', (workspace,))]

    def create_ticket(self, workspace: str, title: str, description: str, run_id: str | None):
        ticket_id = uuid4().hex
        timestamp = now()
        with self.db() as db:
            if run_id and not db.execute('SELECT id FROM runs WHERE id=? AND workspace=?', (run_id, workspace)).fetchone():
                raise ValueError('Run does not belong to this workspace.')
            db.execute('INSERT INTO tickets VALUES (?,?,?,?,?,?,?,?)',
                       (ticket_id, workspace, title, description, 'open', run_id, timestamp, timestamp))
        return ticket_id

    def update_ticket(self, workspace: str, ticket_id: str, status: str):
        with self.db() as db:
            return db.execute('UPDATE tickets SET status=?,updated_at=? WHERE workspace=? AND id=?',
                              (status, now(), workspace, ticket_id)).rowcount > 0
