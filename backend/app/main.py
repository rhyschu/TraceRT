from __future__ import annotations

import json
import os
import re
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, field_validator

from .agent import SupportAgent
from .store import Store
from .model_config import model_config

ROOT = Path(__file__).resolve().parents[2]


class DocumentInput(BaseModel):
    base_id: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=160)
    content: str = Field(min_length=1, max_length=200_000)
    version: str = Field(default='', max_length=60, pattern=r'^(?:\d+(?:\.\d+)*)?$')
    source: str = Field(default='', max_length=1000)

    @field_validator('title', 'content')
    @classmethod
    def nonblank(cls, value: str):
        if not value.strip():
            raise ValueError('Must not be blank.')
        return value.strip()


class QuestionInput(BaseModel):
    base_id: str = Field(default='', max_length=64)
    question: str = Field(min_length=3, max_length=4000)
    version: str = Field(default='latest', max_length=60)


class BaseInput(BaseModel):
    name: str = Field(min_length=1,max_length=80)


class TicketInput(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(min_length=1, max_length=20_000)
    run_id: str | None = None


class TicketUpdate(BaseModel):
    status: Literal['open', 'in_progress', 'resolved']


def workspace(x_workspace_id: str = Header(default='roundtable')):
    if not re.fullmatch(r'[a-zA-Z0-9_-]{1,64}', x_workspace_id):
        raise HTTPException(400, 'Invalid workspace identifier.')
    return x_workspace_id


def create_app(db_path: Path | None = None, seed: bool = True):
    store = Store(db_path or Path(os.getenv('TRACERT_DATABASE', str(ROOT / 'data/tracert.db'))))

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        store.initialize()
        store.create_base('roundtable','General')
        if seed and not store.documents('roundtable'):
            for path in sorted((ROOT / 'samples').glob('*.md')):
                store.add_document('roundtable', path.stem.replace('-', ' ').title(), path.read_text(encoding='utf-8'), '1.0', '')
        yield

    app = FastAPI(title='TraceRT', version='0.1.0', lifespan=lifespan)
    agent = SupportAgent(store)

    @app.get('/api/health')
    def health():
        config=model_config()
        return {'status': 'ok', 'version': '0.1.0', 'model_configured': config.configured, 'provider':config.provider, 'model':config.model}

    @app.get('/api/documents')
    def documents(ws: str = Depends(workspace)):
        return store.documents(ws)

    @app.post('/api/documents', status_code=201)
    def add_document(body: DocumentInput, ws: str = Depends(workspace)):
        try:
            return store.add_document(ws, body.title, body.content, body.version, body.source,body.base_id)
        except ValueError as exc:
            raise HTTPException(404,str(exc)) from exc

    @app.get('/api/bases')
    def bases(ws: str = Depends(workspace)):
        return store.bases(ws)

    @app.post('/api/bases',status_code=201)
    def create_base(body: BaseInput, ws: str = Depends(workspace)):
        try:
            return store.create_base(ws,body.name)
        except ValueError as exc:
            raise HTTPException(422,str(exc)) from exc

    def scope(body: QuestionInput,ws: str):
        try:
            return store.resolve_scope(ws,body.base_id,body.version)
        except ValueError as exc:
            raise HTTPException(404,str(exc)) from exc

    @app.get('/api/documents/{document_id}')
    def document(document_id: str, ws: str = Depends(workspace)):
        doc = store.document(ws, document_id)
        if not doc:
            raise HTTPException(404, 'Document not found.')
        return doc

    @app.delete('/api/documents/{document_id}', status_code=204)
    def delete_document(document_id: str, ws: str = Depends(workspace)):
        if not store.delete_document(ws, document_id):
            raise HTTPException(404, 'Document not found.')

    @app.post('/api/ask')
    def ask(body: QuestionInput, ws: str = Depends(workspace)):
        base_id,version=scope(body,ws)
        return list(agent.events(ws, body.question, version,base_id))[-1]['data']

    @app.post('/api/ask/stream')
    def ask_stream(body: QuestionInput, ws: str = Depends(workspace)):
        base_id,version=scope(body,ws)
        def stream():
            for event in agent.events(ws, body.question, version,base_id):
                yield f"event: {event['event']}\ndata: {json.dumps(event['data'])}\n\n"
        return StreamingResponse(stream(), media_type='text/event-stream', headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'})

    @app.get('/api/runs')
    def runs(ws: str = Depends(workspace)):
        return store.runs(ws)

    @app.get('/api/tickets')
    def tickets(ws: str = Depends(workspace)):
        return store.tickets(ws)

    @app.post('/api/tickets', status_code=201)
    def create_ticket(body: TicketInput, ws: str = Depends(workspace)):
        try:
            return {'id': store.create_ticket(ws, body.title, body.description, body.run_id)}
        except ValueError as exc:
            raise HTTPException(404, str(exc)) from exc

    @app.patch('/api/tickets/{ticket_id}')
    def update_ticket(ticket_id: str, body: TicketUpdate, ws: str = Depends(workspace)):
        if not store.update_ticket(ws, ticket_id, body.status):
            raise HTTPException(404, 'Ticket not found.')
        return {'status': body.status}

    return app


app = create_app()
