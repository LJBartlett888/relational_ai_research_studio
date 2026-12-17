"""SQLite persistence for local research studio. No API credentials are stored."""
import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

HOME = Path(os.getenv('RELATIONAL_AI_HOME', str(Path.home() / 'RelationalAIStudio')))
HOME.mkdir(parents=True, exist_ok=True)
DB = HOME / 'research.sqlite3'


def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def connect():
    conn = sqlite3.connect(DB, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys=ON')
    conn.execute('PRAGMA busy_timeout=30000')
    return conn


def initialize():
    with connect() as con:
        con.executescript('''
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS datasets(
          id INTEGER PRIMARY KEY, name TEXT NOT NULL, hash TEXT UNIQUE NOT NULL,
          imported TEXT NOT NULL, row_count INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS posts(
          id INTEGER PRIMARY KEY, dataset_id INTEGER NOT NULL REFERENCES datasets(id),
          row_number INTEGER NOT NULL, post_id TEXT, content TEXT,
          human_label TEXT, original_json TEXT NOT NULL, UNIQUE(dataset_id,row_number));
        CREATE TABLE IF NOT EXISTS codebooks(
          id INTEGER PRIMARY KEY, name TEXT NOT NULL, content TEXT NOT NULL,
          hash TEXT NOT NULL UNIQUE, created TEXT NOT NULL, notes TEXT);
        CREATE TABLE IF NOT EXISTS runs(
          id INTEGER PRIMARY KEY, created TEXT NOT NULL, dataset_id INTEGER NOT NULL REFERENCES datasets(id),
          codebook_id INTEGER NOT NULL REFERENCES codebooks(id), provider TEXT NOT NULL,
          model TEXT NOT NULL, settings_json TEXT NOT NULL,
          status TEXT NOT NULL DEFAULT 'pending', name TEXT NOT NULL, researcher TEXT,
          notes TEXT, sample_size INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS predictions(
          id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL REFERENCES runs(id),
          post_id INTEGER NOT NULL REFERENCES posts(id), classification TEXT NOT NULL,
          explanation TEXT, evidence TEXT, raw TEXT, input_tokens INTEGER,
          output_tokens INTEGER, elapsed REAL, error TEXT, created TEXT NOT NULL,
          UNIQUE(run_id,post_id));
        CREATE TABLE IF NOT EXISTS reviews(
          id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL REFERENCES runs(id),
          post_id INTEGER NOT NULL REFERENCES posts(id), researcher TEXT NOT NULL,
          decision TEXT NOT NULL, error_type TEXT, note TEXT,
          created TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS journal(
          id INTEGER PRIMARY KEY, created TEXT NOT NULL, researcher TEXT,
          title TEXT NOT NULL, note TEXT NOT NULL, run_id INTEGER REFERENCES runs(id),
          codebook_id INTEGER REFERENCES codebooks(id));
        ''')


def rows(sql, params=()):
    with connect() as con:
        return [dict(r) for r in con.execute(sql, params).fetchall()]


def write(sql, params=()):
    with connect() as con:
        cur = con.execute(sql, params)
        return cur.lastrowid


def add_dataset(df, name, digest, id_col, content_col, human_col):
    existing = rows('SELECT id FROM datasets WHERE hash=?', (digest,))
    if existing:
        return existing[0]['id'], False
    import pandas as pd
    with connect() as con:
        cur = con.execute('INSERT INTO datasets(name,hash,imported,row_count) VALUES(?,?,?,?)',
                          (name,digest,now(),len(df)))
        dataset_id = cur.lastrowid
        for n, (_, r) in enumerate(df.iterrows(),1):
            obj = {str(k): (None if pd.isna(v) else str(v)) for k,v in r.items()}
            content = obj.get(str(content_col)) or ''
            pid = obj.get(str(id_col)) if id_col else str(n)
            label = (obj.get(str(human_col)) or '').strip().upper() if human_col else ''
            con.execute('INSERT INTO posts(dataset_id,row_number,post_id,content,human_label,original_json) VALUES(?,?,?,?,?,?)',
                        (dataset_id,n,pid,content,label,json.dumps(obj,ensure_ascii=False)))
    return dataset_id, True


def add_codebook(name, content, digest, notes=''):
    existing = rows('SELECT id FROM codebooks WHERE hash=?', (digest,))
    if existing:
        return existing[0]['id'], False
    return write('INSERT INTO codebooks(name,content,hash,created,notes) VALUES(?,?,?,?,?)',
                 (name,content,digest,now(),notes)), True


def add_run(dataset_id, codebook_id, provider, model, settings, count, name, researcher, notes):
    return write('''INSERT INTO runs(created,dataset_id,codebook_id,provider,model,settings_json,status,name,researcher,notes,sample_size)
            VALUES(?,?,?,?,?,?,?,?,?,?,?)''',
                 (now(),dataset_id,codebook_id,provider,model,json.dumps(settings), 'pending',name,researcher,notes,count))


def add_prediction(run_id, post_id, label, explanation='', evidence='', raw='', input_tokens=None, output_tokens=None, elapsed=None, error=''):
    write('''INSERT OR IGNORE INTO predictions(run_id,post_id,classification,explanation,evidence,raw,input_tokens,output_tokens,elapsed,error,created)
             VALUES(?,?,?,?,?,?,?,?,?,?,?)''',
          (run_id,post_id,label,explanation,evidence,raw,input_tokens,output_tokens,elapsed,error,now()))


def set_run_status(run_id, status):
    write('UPDATE runs SET status=? WHERE id=?',(status,run_id))
