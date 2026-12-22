import json
import os
import re
import sqlite3
import time
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv

ROOT=Path(__file__).resolve().parents[1]
load_dotenv(ROOT/'.env')
STORAGE=Path(os.getenv('PM_STORAGE',str(ROOT/'storage'))).resolve()
STORAGE.mkdir(parents=True,exist_ok=True)

def uid():
    return uuid4().hex

def connect():
    c=sqlite3.connect(STORAGE/'papermotion.sqlite3',timeout=30)
    c.row_factory=sqlite3.Row
    return c

def initialize():
    with connect() as c:
        c.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY,data TEXT NOT NULL,rev INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,project TEXT,kind TEXT,state TEXT,progress INTEGER,message TEXT,created REAL,updated REAL);
        CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY,ts REAL,project TEXT,participant TEXT,kind TEXT,detail TEXT);
        CREATE TABLE IF NOT EXISTS memo(hash TEXT PRIMARY KEY,result TEXT);
        CREATE TABLE IF NOT EXISTS charges(id TEXT PRIMARY KEY,project TEXT,kind TEXT,model TEXT,estimated REAL,tokens_in INTEGER,tokens_out INTEGER,ts REAL);
        UPDATE jobs SET state='interrupted',message='Server restarted. Start a new job to retry.' WHERE state IN ('queued','running','cancelling');
        """)

def get(pid):
    with connect() as c:
        row=c.execute('select data,rev from projects where id=?',(pid,)).fetchone()
    if row:
        return {**json.loads(row['data']),'revision':row['rev']}
    return None

def put(pid, data, expected=None):
    data={k:v for k,v in data.items() if k!='revision'}
    with connect() as c:
        if expected is None:
            c.execute('insert into projects values (?,?,0)',(pid,json.dumps(data)))
        else:
            cur=c.execute('update projects set data=?,rev=rev+1 where id=? and rev=?',(json.dumps(data),pid,expected))
            if cur.rowcount!=1:
                raise ValueError('This project changed in another session. Refresh and retry.')
    return get(pid)

def event(pid, kind, detail):
    project=get(pid)
    if project:
        with connect() as c:
            c.execute('insert into events(ts,project,participant,kind,detail) values(?,?,?,?,?)',
                      (time.time(),pid,project['participant'],kind,re.sub(r'sk-ant-[A-Za-z0-9_-]+','[redacted]',json.dumps(detail))))

def usage(pid):
    with connect() as c:
        rows=c.execute('select kind,model,estimated,tokens_in,tokens_out,ts from charges where project=? order by ts',(pid,)).fetchall()
    return [dict(row) for row in rows]
