"""Local design skill routing, installation and development memory."""
import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

import development_memory
import project_integration

ROOT = Path(__file__).resolve().parents[1]
REG = {x['id']: x for x in json.loads((ROOT/'catalog/registry.json').read_text(encoding='utf-8'))['skills']}
PROFILES = json.loads((ROOT/'profiles/profiles.json').read_text(encoding='utf-8'))

def route(task='', profile=None, budget=2):
    if not 0 <= budget <= 3:
        raise ValueError('budget must be between 0 and 3')
    if profile is None:
        t=task.casefold()
        scores={k:sum(word.casefold() in t for word in v['keywords']) for k,v in PROFILES.items()}
        maximum=max(scores.values(),default=0)
        matches=[k for k,v in scores.items() if v==maximum and maximum>0]
        if len(matches)!=1:
            return {'profile':None,'selected':[],'pending':[],'alternatives':matches}
        profile=matches[0]
    entries=[REG[k] for k in PROFILES[profile]['skills']]
    ready=[{'id':x['id'],'path':str(ROOT/x['path']/'SKILL.md')} for x in entries if x['status']=='local-ready']
    return {'profile':profile,'selected':ready[:budget],'pending':[x['id'] for x in entries if x['status']=='pending-review']}

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def install(skill_id, destination, apply=False):
    entry=REG[skill_id]
    if entry['status']!='local-ready':
        raise ValueError('Not approved for installation: '+skill_id)
    source=ROOT/entry['path']/'SKILL.md'
    dest=Path(destination).expanduser().resolve()/skill_id
    if dest.exists() or dest.is_symlink():
        if not dest.is_symlink() and dest.is_dir() and (dest/'SKILL.md').is_file() and not (dest/'SKILL.md').is_symlink() and digest(dest/'SKILL.md')==digest(source):
            return {'status':'unchanged','destination':str(dest)}
        raise ValueError('Destination already exists; refusing overwrite: '+str(dest))
    if apply:
        dest.mkdir(parents=True,exist_ok=False)
        shutil.copyfile(source,dest/'SKILL.md')
    return {'status':'installed' if apply else 'dry-run','destination':str(dest)}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='command',required=True)
    sub.add_parser('list'); sub.add_parser('profiles')
    r=sub.add_parser('route'); r.add_argument('--task',default='');r.add_argument('--profile',choices=PROFILES);r.add_argument('--budget',type=int,default=2)
    i=sub.add_parser('install');i.add_argument('skill',choices=REG);i.add_argument('--destination',required=True);i.add_argument('--apply',action='store_true')
    memory = development_memory.add_commands(sub, ROOT / '.dsl-memory')
    project_integration.add_commands(memory)
    a=p.parse_args()
    try:
        if a.command == 'memory':
            result = a.run(a)
            sys.stdout.reconfigure(encoding='utf-8')
        else:
            result={'list':lambda:list(REG.values()),'profiles':lambda:PROFILES,'route':lambda:route(a.task,a.profile,a.budget),'install':lambda:install(a.skill,a.destination,a.apply)}[a.command]()
    except (ValueError,OSError) as e:
        p.error(str(e))
    if getattr(a, 'compact_output', False):
        print(project_integration.compact_json(result))
    else:
        print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=='__main__': main()
