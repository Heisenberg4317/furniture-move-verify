"""Batch existing evidence. No image classification. One JSON array of jobs, relative to manifest."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
from copy import deepcopy
from tempfile import TemporaryDirectory


def read(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))


def dump(p,obj):
    p.write_text(json.dumps(obj,ensure_ascii=False,allow_nan=False,indent=2)+'\n',encoding='utf8')


def hashfile(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def engine():
    base=Path(__file__).resolve().parent.parent
    return digest({p.relative_to(base).as_posix():hashfile(p) for p in
                   [base/'SKILL.md',*base.glob('references/*.md'),*base.glob('scripts/*.py')]
                   if not p.name.startswith('test_')})


def legend_view(data):
    """Keep geometry intact and move repeated long labels into the existing legend."""
    view=deepcopy(data)
    # The selected floor and spans are already computed in compute().
    view.pop('room_fit',None)
    for i, wall in enumerate(view.get('boundary_segments',[]),1):
        if not wall.get('label') or 'normal_confidence' not in wall:
            continue
        if wall.get('interior_unit_normal') is None:
            view.setdefault('annotations',[]).append(dict(text=f'W{i}',point=[
                (a+b)/2 for a,b in zip(*wall['points'])]))
        # render_topview keeps the full name in the legend, so remove just
        # the duplicate map text after rendering by exact text & colour.
    for i, gap in enumerate(view.get('openings',[]),1):
        view.setdefault('notes',[]).append(f"开口{i}  {gap['label']}")
        gap['label']=f'开口{i}'
    return view


def compute(kind,data,folder,legend=False):
    if kind=='score':
        from compact_metrics import expand
        from score_verification import evaluate
        result=evaluate(expand(data))
        summary={k:result[k] for k in ('case_id','verdict','weighted_score','full_move_verdict',
                 'weighted_verdict','completion','clean_single_omission','configured_target_group_weight',
                 'weighted_threshold','acceptance_profile')}
    elif kind=='plan':
        from regularize_room import regularize
        from render_topview import render
        result=regularize(data) if 'room_fit' in data else data
        target=folder/'plan.svg'
        render(legend_view(result) if legend else result,target)
        if legend:
            import xml.etree.ElementTree as ET
            tree=ET.parse(target)
            root=tree.getroot()
            labels={s.get('label') for s in result.get('boundary_segments',[]) if 'normal_confidence' in s}
            for el in list(root):
                if el.tag.endswith('}text') and el.get('fill')=='#383e42' and el.text in labels:
                    root.remove(el)
            tree.write(target,encoding='utf-8',xml_declaration=True)
        summary={'mode':result.get('room_decision',{}).get('mode','legacy'),
                 'objects':len(result.get('objects',[]))}
    elif kind=='tilt':
        from calibrate_tilted_corner import calibrate
        result=calibrate(data)
        summary={'deviation_deg':result['deviation_deg']}
    else:
        raise ValueError("op must be score, plan or tilt")
    dump(folder/'result.json',result)
    return summary


def process(manifest,out,check=False,force=False,current=False,legend=False):
    manifest=Path(manifest).resolve()
    out=Path(out).resolve()
    jobs=read(manifest)
    if not isinstance(jobs,list) or not jobs:
        raise ValueError("Expected a nonempty job list")
    ids=set()
    for j in jobs:
        key=j['id']
        if not re.fullmatch(r'[a-zA-Z0-9_-]{1,96}',key) or key.lower() in ids:
            raise ValueError(f"Invalid or duplicate job ID {key}")
        ids.add(key.lower())
        if not isinstance(j.get('bind',[]),list):
            raise ValueError('bind must list dependency files')
        if j['op'] not in ('score','plan','tilt'):
            raise ValueError('Invalid op')
    out.mkdir(parents=True,exist_ok=True)
    report=out/('pending.json' if check else 'summary.json')
    if any((manifest.parent/p).resolve()==report for p in [manifest,*[p for j in jobs for p in [j['data'],*j.get('bind',[])]]]):
        raise ValueError('Separate output and input')
    script_hash=engine()
    rows=[]
    for j in jobs:
        row={'id':j['id'],'op':j['op']}
        rows.append(row)
        try:
            deps=[manifest.parent/p for p in j.get('bind',[])]
            original=manifest.parent/j['data']
            dependency_hashes=[hashfile(p) for p in deps]
            row['bound']=bool(deps)
            if not original.is_file() and check:
                row['state']='new'
                continue
            payload=read(original)
            apply_defaults=current and j['op']=='score'
            compact_legend=legend and j['op']=='plan'
            if apply_defaults:
                row['original_config']=payload.get('config',{})
                payload['config']=dict(acceptance_profile='weighted',target_group_weight=.7,weighted_threshold=60)
            if deps and j['op']=='plan' and payload.get('input_sha256') and payload['input_sha256']!=dependency_hashes[0]:
                raise ValueError('Photo SHA256 differs from layout. Inspect source and update evidence.')
            fingerprint=digest([j,hashfile(original),dependency_hashes,script_hash,apply_defaults,compact_legend])
            dest=out/('job_'+j['id'])/fingerprint
            receipt=dest/'receipt.json'
            record=read(receipt) if receipt.exists() else {}
            names=['result.json']+(['plan.svg'] if j['op']=='plan' else [])
            hit=(deps and not force and record.get('key')==fingerprint and
                 all((dest/n).is_file() and record.get('artifacts',{}).get(n)==hashfile(dest/n) for n in names))
            if hit:
                row.update(state='same',result=record['result'])
            elif check:
                row['state']='inspect'
                continue
            else:
                dest.mkdir(exist_ok=True,parents=True)
                with TemporaryDirectory(dir=dest) as tmp:
                    staging=Path(tmp)
                    summary=compute(j['op'],payload,staging,compact_legend)
                    record=dict(key=fingerprint,result=summary,dependencies=dependency_hashes,
                                artifacts={n:hashfile(staging/n) for n in names})
                    dump(staging/'receipt.json',record)
                    for n in names+['receipt.json']:
                        (staging/n).replace(dest/n)
                row.update(state='computed',result=summary)
            row['directory']=dest.relative_to(out).as_posix()
        except Exception as exc:
            row.update(state='error',error=str(exc))
    counts=Counter(r['state'] for r in rows)
    decisions=Counter(r['result']['verdict'] for r in rows if r['op']=='score' and 'result' in r)
    result={'counts':dict(counts),'verdicts':dict(decisions),'jobs':rows}
    dump(report,result)
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('manifest',type=Path)
    p.add_argument('--out',required=True,type=Path)
    p.add_argument('--check',action='store_true',help='Only list new/changed jobs, do not compute')
    p.add_argument('--force',action='store_true',help='Recompute deterministic stages')
    p.add_argument('--current',action='store_true',help='Score using current skill defaults, recording previous config')
    p.add_argument('--legend',action='store_true',help='Move long repeated wall labels into SVG legend')
    args=p.parse_args()
    res=process(args.manifest,args.out,args.check,args.force,args.current,args.legend)
    print(json.dumps({k:res[k] for k in ('counts','verdicts')},separators=(',',':')))
    if res['counts'].get('error'):
        raise SystemExit(1)
