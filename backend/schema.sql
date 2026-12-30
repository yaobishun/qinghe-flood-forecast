CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, username TEXT, role TEXT, expires REAL);
CREATE TABLE IF NOT EXISTS requests(actor TEXT, key TEXT, digest TEXT, result TEXT, PRIMARY KEY(actor,key));
CREATE TABLE IF NOT EXISTS datasets(id TEXT PRIMARY KEY,name TEXT,created TEXT,raw TEXT,state TEXT,series TEXT,issues TEXT,n INTEGER);
CREATE TABLE IF NOT EXISTS schemes(id INTEGER PRIMARY KEY, active INTEGER NOT NULL, selected INTEGER, archived INTEGER DEFAULT 0,next_run REAL);
CREATE UNIQUE INDEX IF NOT EXISTS one_active ON schemes(active) WHERE active=1;
CREATE TABLE IF NOT EXISTS versions(sid INTEGER REFERENCES schemes(id),version INTEGER,config TEXT,created TEXT,actor TEXT,PRIMARY KEY(sid,version));
CREATE TABLE IF NOT EXISTS forecasts(
 id TEXT PRIMARY KEY,dataset TEXT REFERENCES datasets(id),scheme INTEGER,version INTEGER,source TEXT REFERENCES forecasts(id),
 actor TEXT,created TEXT,status TEXT CHECK(status IN ('queued','running','done','failed')),
 snapshot TEXT NOT NULL,result TEXT,error TEXT,duration REAL,
 purpose TEXT NOT NULL DEFAULT 'forecast' CHECK(purpose IN ('forecast','replay','retry')),
 FOREIGN KEY(scheme,version) REFERENCES versions(sid,version));
CREATE INDEX IF NOT EXISTS queued_jobs ON forecasts(status,created);
CREATE TABLE IF NOT EXISTS products(fid TEXT PRIMARY KEY REFERENCES forecasts(id),document TEXT);
CREATE TABLE IF NOT EXISTS audits(id INTEGER PRIMARY KEY,at TEXT,actor TEXT,action TEXT,target TEXT,detail TEXT);
CREATE TABLE IF NOT EXISTS alerts(id TEXT PRIMARY KEY,at TEXT,kind TEXT,message TEXT);
CREATE TABLE IF NOT EXISTS metadata(key TEXT PRIMARY KEY,value TEXT);
CREATE TRIGGER IF NOT EXISTS immutable_log_u BEFORE UPDATE ON audits BEGIN SELECT RAISE(ABORT,'append only'); END;
CREATE TRIGGER IF NOT EXISTS immutable_log_d BEFORE DELETE ON audits BEGIN SELECT RAISE(ABORT,'append only'); END;
CREATE TRIGGER IF NOT EXISTS immutable_snapshot BEFORE UPDATE OF snapshot ON forecasts BEGIN SELECT RAISE(ABORT,'immutable snapshot'); END;
CREATE TRIGGER IF NOT EXISTS immutable_version BEFORE UPDATE ON versions BEGIN SELECT RAISE(ABORT,'immutable version'); END;
