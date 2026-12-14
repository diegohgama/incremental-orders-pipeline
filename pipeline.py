"""Incremental order ledger. Python 3.11+, standard library only."""
import argparse
import csv
import json
import sqlite3
import time
from datetime import date
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS events(
    id TEXT, revision INTEGER, day TEXT, cents INTEGER, status TEXT,
    PRIMARY KEY(id,revision));
CREATE TABLE IF NOT EXISTS orders(
    id TEXT PRIMARY KEY, revision INTEGER, day TEXT, cents INTEGER, status TEXT);
CREATE TABLE IF NOT EXISTS daily(
    day TEXT PRIMARY KEY, paid INTEGER, revenue INTEGER);
CREATE TABLE IF NOT EXISTS runs(
    seq INTEGER PRIMARY KEY, ts TEXT DEFAULT CURRENT_TIMESTAMP,
    source TEXT, state TEXT, ms INTEGER, details TEXT);
"""
FIELDS = ['id','revision','day','cents','status']


def parse(row):
    key, rev, day, cents, status = row
    rev, cents = int(rev), int(cents)
    if not key.strip() or key != key.strip() or rev < 1 or cents < 0:
        raise ValueError('Chave, revisão ou valor inválido')
    if date.fromisoformat(day).isoformat() != day or status not in ('paid','cancelled'):
        raise ValueError('Data ou status inválido')
    return key, rev, day, cents, status


def load(db, path):
    start = time.monotonic()
    db.executescript(SCHEMA)
    stats = dict(read=0, duplicate=0, late=0, applied=0)
    def log(state, info):
        ms = int(1000*(time.monotonic()-start))
        db.execute('INSERT INTO runs(source,state,ms,details) VALUES(?,?,?,?)',
                   (Path(path).name, state, ms, json.dumps(info, ensure_ascii=False)))
    try:
        with db, open(path, encoding='utf-8-sig', newline='') as stream:
            db.execute('BEGIN IMMEDIATE')
            reader = csv.reader(stream, strict=True)
            if next(reader, []) != FIELDS:
                raise ValueError('Cabeçalho inválido')
            affected = set()
            for row in reader:
                stats['read'] += 1
                key, rev, day, cents, status = event = parse(row)
                old = db.execute('SELECT * FROM events WHERE id=? AND revision=?',
                                 (key, rev)).fetchone()
                if old:
                    if old != event:
                        raise ValueError(f'Revisão conflitante na linha {reader.line_num}')
                    stats['duplicate'] += 1
                    continue
                db.execute('INSERT INTO events VALUES(?,?,?,?,?)', event)
                current = db.execute('SELECT revision,day FROM orders WHERE id=?',
                                     (key,)).fetchone()
                if current and current[0] > rev:
                    stats['late'] += 1
                    continue
                if current:
                    affected.add(current[1])
                affected.add(day)
                db.execute('INSERT OR REPLACE INTO orders VALUES(?,?,?,?,?)', event)
                stats['applied'] += 1
            if not stats['read']:
                raise ValueError('Lote sem linhas')
            for day in affected:
                db.execute('DELETE FROM daily WHERE day=?', (day,))
                db.execute("""INSERT INTO daily
                    SELECT day,count(*),sum(cents) FROM orders
                    WHERE day=? AND status='paid' GROUP BY day""", (day,))
            stats['days'] = len(affected)
            check(db)
            log('OK', stats)
        return stats
    except Exception as exc:
        with db:
            log('ERROR', {'reason': str(exc), 'row': stats['read']})
        raise


def check(db):
    expected = db.execute("""SELECT day,count(*),sum(cents) FROM orders
        WHERE status='paid' GROUP BY day ORDER BY day""").fetchall()
    if expected != db.execute('SELECT * FROM daily ORDER BY day').fetchall():
        raise ValueError('Divergência na receita diária')


def report(db, hours):
    check(db)
    recent = db.execute("""SELECT ts,state,ms,details,
        (julianday('now')-julianday(ts))*24 FROM runs ORDER BY seq DESC LIMIT 1""").fetchone()
    if not recent:
        raise ValueError('Sem execuções')
    print(json.dumps(dict(utc=recent[0], state=recent[1], ms=recent[2],
                          metrics=json.loads(recent[3])), ensure_ascii=False))
    for day, count, cents in db.execute('SELECT * FROM daily ORDER BY day'):
        print(day, count, f'R$ {cents//100},{cents%100:02d}')
    if recent[1] != 'OK' or recent[4] > hours:
        raise ValueError('Alerta de falha ou atraso na última execução')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('files', nargs='*')
    parser.add_argument('--db', default='orders.db')
    parser.add_argument('--hours', type=float, default=24)
    args = parser.parse_args()
    conn = sqlite3.connect(args.db)
    try:
        conn.executescript(SCHEMA)
        for filename in args.files:
            print(json.dumps(load(conn, filename)))
        report(conn, args.hours)
    except (ValueError, OSError, sqlite3.Error, csv.Error, OverflowError) as err:
        raise SystemExit(str(err))
    finally:
        conn.close()
