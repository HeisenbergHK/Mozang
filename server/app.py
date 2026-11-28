import os, sqlite3, json, secrets, hashlib, hmac, time, base64
from datetime import datetime, date, timedelta
from zoneinfo import ZoneInfo
from contextlib import contextmanager
from pathlib import Path
from fastapi import FastAPI, HTTPException, Depends, Header, Request
from fastapi.responses import HTMLResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
DB=os.getenv('DB_PATH','hamzang.db')
app=FastAPI(title='Mozang',version='0.1.5')
app.add_middleware(CORSMiddleware,allow_origins=['*'],allow_methods=['*'],allow_headers=['*'])
@contextmanager
def db():
    c=sqlite3.connect(DB,timeout=20); c.row_factory=sqlite3.Row
    try:
        with c: yield c
    finally: c.close()
def token(): return secrets.token_urlsafe(32)
def digest(v): return hashlib.sha256(v.encode()).hexdigest()
def password(v,s=None):
    s=s or secrets.token_hex(16); return s+':'+hashlib.pbkdf2_hmac('sha256',v.encode(),s.encode(),300000).hex()
def now(): return int(time.time()*1000)
def init():
    with db() as c:
        c.executescript('''CREATE TABLE IF NOT EXISTS admins(name TEXT PRIMARY KEY, hash TEXT, super INTEGER);
        CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, name TEXT, expires INTEGER);
        CREATE TABLE IF NOT EXISTS users(email TEXT PRIMARY KEY, profile TEXT, banned INTEGER DEFAULT 0, pairing TEXT);
        CREATE TABLE IF NOT EXISTS devices(id TEXT PRIMARY KEY,email TEXT,token TEXT,name TEXT,last INTEGER,ack TEXT DEFAULT '{}',timezone TEXT);
        CREATE TABLE IF NOT EXISTS groups_(id TEXT PRIMARY KEY,name TEXT,members TEXT);
        CREATE TABLE IF NOT EXISTS alarms(id TEXT PRIMARY KEY, config TEXT, revision INTEGER, creator TEXT);
        CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY,device TEXT,email TEXT,alarm TEXT,occurrence TEXT,kind TEXT,at INTEGER,data TEXT);
        CREATE TABLE IF NOT EXISTS notices(id INTEGER PRIMARY KEY AUTOINCREMENT,kind TEXT,body TEXT,at INTEGER);
        CREATE TABLE IF NOT EXISTS reads(admin TEXT,notice INTEGER,PRIMARY KEY(admin,notice));''')
        p=os.getenv('ADMIN_PASSWORD'); k=os.getenv('REGISTRATION_KEY')
        if not p or not k: raise RuntimeError('Set ADMIN_PASSWORD and REGISTRATION_KEY')
        c.execute('INSERT OR IGNORE INTO admins VALUES(?,?,1)',(os.getenv('ADMIN_USER','admin'),password(p)))
@app.on_event('startup')
def startup(): init()
def fail(msg,status=400): raise HTTPException(status,msg)
def admin(authorization:str=Header('')):
    with db() as c:
        r=c.execute('SELECT a.name,a.super FROM sessions s JOIN admins a ON a.name=s.name WHERE s.token=? AND expires>?',(digest(authorization.removeprefix('Bearer ')),now())).fetchone()
    if not r: fail('Unauthorized',401)
    return dict(r)
def device(authorization:str=Header('')):
    with db() as c:
        r=c.execute('SELECT d.*,u.banned FROM devices d JOIN users u ON u.email=d.email WHERE token=?',(digest(authorization.removeprefix('Bearer ')),)).fetchone()
    if not r: fail('Unauthorized',401)
    if r['banned']: fail('Banned',403)
    return dict(r)
def notice(c,kind,body): c.execute('INSERT INTO notices(kind,body,at) VALUES(?,?,?)',(kind,json.dumps(body),now()))
def rows(c,q,args=()): return [dict(r) for r in c.execute(q,args)]
def targets(c,a):
    emails=set(a.get('users',[]))
    if a.get('everyone'): emails.update(r[0] for r in c.execute('SELECT email FROM users WHERE banned=0'))
    for g in a.get('groups',[]):
        r=c.execute('SELECT members FROM groups_ WHERE id=?',(g,)).fetchone()
        if r: emails.update(json.loads(r[0]))
    return emails
def overlaps(a,b,zones):
    # Enumerate a bounded future horizon, including timezone transitions.
    if a.get('enabled') is False or b.get('enabled') is False: return False
    def occurrences(x,zone):
        start=date.fromisoformat(x['date']); end=max(start,date.today())+timedelta(days=370)
        d=max(start,date.today()-timedelta(days=1)); result=set()
        if x['repeat']=='once': d=start; end=start
        tz=ZoneInfo(x.get('timezone','UTC') if x.get('mode')=='absolute' else zone)
        while d<=end:
            if x['repeat'] in ('once','daily') or (x['repeat']=='weekly' and d.weekday()==start.weekday()) or (x['repeat']=='custom' and (d.weekday()+1)%7 in x.get('days',[])):
                t=datetime.fromisoformat(f"{d.isoformat()}T{x['time']}").replace(tzinfo=tz).timestamp(); result.add(t)
            d+=timedelta(days=1)
        return result
    return any(occurrences(a,z)&occurrences(b,z) for z in zones or ['UTC'])
def configs(c,email):
    result=[]
    for r in c.execute('SELECT * FROM alarms'):
        a=json.loads(r['config'])
        if email in targets(c,a): result.append(dict(a,id=r['id'],revision=r['revision'],creator=r['creator']))
    return result
@app.get('/',response_class=HTMLResponse)
def home(): return (Path(__file__).parent/'dashboard.html').read_text()
@app.post('/api/login')
def login(b:dict):
    with db() as c:
        r=c.execute('SELECT * FROM admins WHERE name=?',(b.get('name'),)).fetchone()
        if not r or not hmac.compare_digest(r['hash'],password(b.get('password',''),r['hash'].split(':')[0])): fail('Invalid credentials',401)
        t=token(); c.execute('INSERT INTO sessions VALUES(?,?,?)',(digest(t),r['name'],now()+86400000)); return {'token':t,'super':bool(r['super'])}
@app.post('/api/register')
def register(b:dict):
    if not hmac.compare_digest(str(b.get('key','')),os.environ['REGISTRATION_KEY']): fail('Invalid key',401)
    p=b.get('profile',{}); email=str(p.get('email','')).strip().lower()
    if '@' not in email or not p.get('first') or not p.get('last') or not b.get('id'): fail('Invalid profile')
    with db() as c:
        u=c.execute('SELECT * FROM users WHERE email=?',(email,)).fetchone()
        if u and u['banned']: fail('Banned',403)
        if u and not hmac.compare_digest(u['pairing'],digest(str(b.get('pairing','')))): fail('Existing email requires pairing code',409)
        pairing=token() if not u else b['pairing']
        if not u: c.execute('INSERT INTO users VALUES(?,?,0,?)',(email,json.dumps(p),digest(pairing)))
        if c.execute('SELECT 1 FROM devices WHERE id=?',(b['id'],)).fetchone(): fail('Device already registered',409)
        t=token(); c.execute('INSERT INTO devices(id,email,token,name,last,timezone) VALUES(?,?,?,?,?,?)',(b['id'],email,digest(t),b.get('name','Browser'),now(),b.get('timezone','UTC')))
        notice(c,'registration',{'email':email,'device':b['id']}); return {'token':t,'pairing':pairing}
@app.post('/api/sync')
def sync(b:dict,d=Depends(device)):
    with db() as c:
        c.execute('UPDATE devices SET last=?,timezone=? WHERE id=?',(now(),b.get('timezone','UTC'),d['id']))
        return {'alarms':configs(c,d['email']),'serverTime':now()}
@app.post('/api/ack')
def ack(b:dict,d=Depends(device)):
    with db() as c: c.execute('UPDATE devices SET ack=?,last=? WHERE id=?',(json.dumps(b.get('revisions',{})),now(),d['id']))
    return {'ok':True}
@app.post('/api/events')
def events(b:dict,d=Depends(device)):
    accepted=[]
    with db() as c:
        for e in b.get('events',[]):
            if e.get('kind') not in ['triggered','sound_stopped','snoozed','dismissed','missed']: continue
            if not e.get('alarm') or not e.get('id'): continue
            c.execute('INSERT OR IGNORE INTO events VALUES(?,?,?,?,?,?,?,?)',(e['id'],d['id'],d['email'],e['alarm'],e['occurrence'],e['kind'],e['at'],json.dumps(e.get('data',{}))))
            accepted.append(e['id'])
    return {'accepted':accepted}
@app.get('/api/admin/state')
def state(a=Depends(admin)):
    with db() as c:
        users=rows(c,'SELECT email,profile,banned FROM users'); devices=rows(c,'SELECT id,email,name,last,ack,timezone FROM devices'); groups=rows(c,'SELECT * FROM groups_'); alarms=rows(c,'SELECT * FROM alarms'); events=rows(c,'SELECT * FROM events ORDER BY at DESC LIMIT 2000'); notices=rows(c,'SELECT n.*,r.notice IS NOT NULL AS read FROM notices n LEFT JOIN reads r ON r.notice=n.id AND r.admin=? ORDER BY n.id DESC',(a['name'],)); admins=rows(c,'SELECT name,super FROM admins')
        for u in users: u['profile']=json.loads(u['profile']); u['desired']={x['id']:x['revision'] for x in configs(c,u['email'])}
        for d in devices: d['ack']=json.loads(d['ack'])
        for g in groups:g['members']=json.loads(g['members'])
        for x in alarms:x['config']=json.loads(x['config'])
        for n in notices:n['body']=json.loads(n['body'])
        return dict(users=users,devices=devices,groups=groups,alarms=alarms,events=events,notices=notices,admins=admins,me=a)
@app.put('/api/admin/alarms/{id}')
def save_alarm(id:str,b:dict,a=Depends(admin)):
    if not b.get('label') or not b.get('date') or not b.get('time') or not 1<=int(b.get('snooze',5))<=1440: fail('Invalid alarm')
    if b.get('repeat') not in ['once','daily','weekly','custom']: fail('Invalid recurrence')
    try:
        date.fromisoformat(b['date']); datetime.strptime(b['time'],'%H:%M'); ZoneInfo(b.get('timezone','UTC'))
    except (ValueError,KeyError): fail('Invalid date, time or timezone')
    if b.get('repeat')=='custom' and not b.get('days'): fail('Choose weekdays')
    image=b.get('image') or ''
    if image and (not image.startswith(('data:image/png;base64,','data:image/jpeg;base64,')) or len(image)>2_900_000): fail('Photo must be a PNG or JPEG under 2 MB')
    b['image']=image
    with db() as c:
        c.execute('BEGIN IMMEDIATE'); conflicts=[]
        for r in c.execute('SELECT * FROM alarms WHERE id!=?',(id,)):
            x=json.loads(r['config']); overlap=targets(c,x)&targets(c,b)
            affected=[email for email in overlap if overlaps(x,b,[v[0] for v in c.execute('SELECT DISTINCT timezone FROM devices WHERE email=?',(email,))])]
            if affected: conflicts.append({'alarm':x['label'],'creator':r['creator'],'users':sorted(affected)})
        if conflicts and not b.get('confirmConflict'): return {'conflicts':conflicts}
        b.pop('confirmConflict',None); r=c.execute('SELECT revision,creator FROM alarms WHERE id=?',(id,)).fetchone(); rev=r['revision']+1 if r else 1
        c.execute('INSERT OR REPLACE INTO alarms VALUES(?,?,?,?)',(id,json.dumps(b),rev,r['creator'] if r else a['name'])); notice(c,'alarm_updated',{'alarm':id,'admin':a['name'],'revision':rev}); return {'revision':rev}
@app.delete('/api/admin/alarms/{id}')
def delete_alarm(id:str,a=Depends(admin)):
    with db() as c: c.execute('DELETE FROM alarms WHERE id=?',(id,)); notice(c,'alarm_deleted',{'alarm':id,'admin':a['name']})
    return {'ok':True}
@app.put('/api/admin/groups/{id}')
def group(id:str,b:dict,a=Depends(admin)):
    with db() as c: c.execute('INSERT OR REPLACE INTO groups_ VALUES(?,?,?)',(id,b['name'],json.dumps(b.get('members',[]))))
    return {'ok':True}
@app.delete('/api/admin/groups/{id}')
def delgroup(id:str,a=Depends(admin)):
    with db() as c: c.execute('DELETE FROM groups_ WHERE id=?',(id,))
    return {'ok':True}
@app.post('/api/admin/ban')
def ban(b:dict,a=Depends(admin)):
    with db() as c: c.execute('UPDATE users SET banned=? WHERE email=?',(int(b['banned']),b['email'])); notice(c,'ban_changed',{'email':b['email'],'admin':a['name'],'banned':b['banned']})
    return {'ok':True}
@app.post('/api/admin/read')
def read(b:dict,a=Depends(admin)):
    with db() as c: c.execute('INSERT OR IGNORE INTO reads SELECT ?,id FROM notices',(a['name'],))
    return {'ok':True}
@app.post('/api/admin/admins')
def add_admin(b:dict,a=Depends(admin)):
    if not a['super']: fail('Forbidden',403)
    if len(b.get('password',''))<12: fail('Password must be at least 12 characters')
    with db() as c:
        try:c.execute('INSERT INTO admins VALUES(?,?,0)',(b['name'],password(b['password'])))
        except sqlite3.IntegrityError:fail('Admin already exists',409)
    return {'ok':True}
@app.delete('/api/admin/admins/{name}')
def remove_admin(name:str,a=Depends(admin)):
    if not a['super']: fail('Forbidden',403)
    with db() as c: c.execute('DELETE FROM admins WHERE name=? AND super=0',(name,)); c.execute('DELETE FROM sessions WHERE name=?',(name,))
    return {'ok':True}
from fastapi.responses import FileResponse
@app.get('/icon.png')
def icon(): return FileResponse(Path(__file__).parent/'icon.png',media_type='image/png')
@app.get('/style.css')
def css(): return FileResponse(Path(__file__).parent/'style.css',media_type='text/css')
@app.get('/dashboard.js')
def js(): return FileResponse(Path(__file__).parent/'dashboard.js',media_type='application/javascript')
@app.get('/shamsi.js')
def shamsi_js(): return FileResponse(Path(__file__).parent/'shamsi.js',media_type='application/javascript')
