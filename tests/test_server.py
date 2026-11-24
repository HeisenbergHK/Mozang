import os,sys,tempfile
from pathlib import Path
from fastapi.testclient import TestClient
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server'))
import app

def test_flow(tmp_path,monkeypatch):
    monkeypatch.setattr(app,'DB',str(tmp_path/'test.db')); monkeypatch.setenv('ADMIN_PASSWORD','test-password-123');monkeypatch.setenv('REGISTRATION_KEY','test-key')
    with TestClient(app.app) as c:
        def post(p,b,h={}):return c.post('/api/'+p,json=b,headers=h)
        def auth(t):return {'Authorization':'Bearer '+t}
        a=auth(post('login',{'name':'admin','password':'test-password-123'}).json()['token'])
        b={'profile':{'first':'Test','last':'User','email':'test@example.com'},'id':'device1','key':'test-key'}
        r=post('register',b).json();d=auth(r['token']);assert post('register',dict(b,id='device2')).status_code==409
        r2=post('register',dict(b,id='device2',pairing=r['pairing']));assert r2.status_code==200
        alarm={'label':'Meeting','date':'2027-01-01','time':'14:00','repeat':'daily','mode':'absolute','timezone':'UTC','snooze':5,'everyone':True}
        assert c.put('/api/admin/alarms/a',json=alarm,headers=a).json()['revision']==1
        assert c.put('/api/admin/alarms/b',json=alarm,headers=a).json()['conflicts']
        assert post('sync',{},d).json()['alarms'][0]['revision']==1
        assert post('ack',{'revisions':{'a':1}},d).status_code==200
        ev={'id':'event1','alarm':'a','occurrence':'a:123','kind':'dismissed','at':123};assert post('events',{'events':[ev,ev]},d).status_code==200
        state=c.get('/api/admin/state',headers=a).json();assert len(state['users'])==1 and len(state['devices'])==2 and len(state['events'])==1
        assert c.delete('/api/admin/alarms/a',headers=a).status_code==200;assert post('sync',{},d).json()['alarms']==[]
        assert post('ban',{},a).status_code==404
        assert post('admin/ban',{'email':'test@example.com','banned':True},a).status_code==200;assert post('sync',{},d).status_code==403
