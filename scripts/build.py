import json, shutil, pathlib, zipfile
root=pathlib.Path(__file__).resolve().parents[1];out=root/'dist';out.mkdir(exist_ok=True)
for browser in ['chrome','firefox']:
    p=out/browser;shutil.copytree(root/'extension',p,dirs_exist_ok=True)
    manifest=dict(manifest_version=3,name='Hamzang',version='0.1.2',description='Local-first synchronized alarms',permissions=['alarms','storage','tabs','scripting','unlimitedStorage'],host_permissions=['http://*/*','https://*/*'],action={'default_popup':'popup.html','default_title':'Hamzang'},background={'service_worker':'background.js'} if browser=='chrome' else {'scripts':['core.js','background.js']})
    if browser=='firefox':manifest['browser_specific_settings']={'gecko':{'id':'hamzang@local.invalid','strict_min_version':'128.0'}}
    (p/'manifest.json').write_text(json.dumps(manifest,indent=2))
    with zipfile.ZipFile(out/f'hamzang-{browser}.zip','w',zipfile.ZIP_DEFLATED) as z:
        for f in p.iterdir():z.write(f,f.name)
