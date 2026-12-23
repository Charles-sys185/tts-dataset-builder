"""Plan, inspect, validate and export independent TTS text datasets."""
import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import re
import sys
import unicodedata

import dataset_contract as contract


ROOT = Path(__file__).resolve().parent.parent
LENGTHS = ('短','中','长','不限')
SOURCES = ('原创','历史复用','公开来源')


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')).hexdigest()


def write_json(path, value):
    path.write_bytes(contract.json_bytes(value))


def make_plan(req):
    identifier = contract.safe_id(req, 'dataset_id', 'requirements')
    for field in ('title','objective'):
        contract.required_text(req, field, 'requirements')
    total = req.get('total')
    if type(total) is not int or total < 1 or total > 2000:
        raise ValueError('total must be 1–2000 for one build; split larger requests')
    input_policy = req.get('input_policy', 'standardized')
    source_policy = req.get('source_policy', 'new_only')
    if input_policy not in ('standardized','raw') or source_policy not in ('new_only','reuse_or_new'):
        raise ValueError('Unsupported input/source policy')
    limits = req.get('length_limits', {'short_max':15,'medium_max':45})
    if not isinstance(limits, dict) or any(type(limits.get(k)) is not int for k in ('short_max','medium_max')) or not 0 < limits['short_max'] < limits['medium_max']:
        raise ValueError('Invalid length limits')
    groups = req.get('groups')
    if not isinstance(groups, list) or not groups:
        raise ValueError('groups must be a nonempty array')
    slots, normalized_groups = [], []
    for index, group in enumerate(groups, 1):
        label = f'group {index}'
        scene = contract.required_text(group, 'scene', label)
        focus = contract.required_text(group, 'focus', label)
        difficulty, language = group.get('difficulty'), group.get('language','Chinese')
        length, count = group.get('length','不限'), group.get('count')
        terms = group.get('required_terms', [])
        if difficulty not in contract.DIFFICULTIES or language not in contract.LANGUAGES or length not in LENGTHS:
            raise ValueError(f'{label}: invalid difficulty, language or length')
        if type(count) is not int or count < 1 or count > total:
            raise ValueError(f'{label}: invalid count')
        if not isinstance(terms, list) or any(not isinstance(t,str) or not t.strip() for t in terms):
            raise ValueError(f'{label}: invalid required_terms')
        group_id=f'G{index:02d}'
        normalized_groups.append(dict(group_id=group_id,scene=scene,difficulty=difficulty,language=language,length=length,count=count,focus=focus,required_terms=terms))
        for _ in range(count):
            slots.append(dict(id=f'TTS-{len(slots)+1:03d}',group_id=group_id,scene=scene,difficulty=difficulty,language=language,length=length,focus_hint=focus,required_terms=terms))
    if total != len(slots):
        raise ValueError(f'Planned total {total} differs from group sum {len(slots)}')
    plan = dict(schema_version=1,dataset_id=identifier,title=req['title'],objective=req['objective'],total=total,input_policy=input_policy,source_policy=source_policy,length_limits=limits,groups=normalized_groups,slots=slots)
    return plan


def coverage_target(plan):
    return dict(total=plan['total'], **{axis:dict(Counter(slot[axis] for slot in plan['slots'])) for axis in contract.AXES})


def template(plan):
    rows=[]
    for s in plan['slots']:
        rows.append(dict(id=s['id'],text_id=s['id'],group_id=s['group_id'],scene=s['scene'],difficulty=s['difficulty'],language=s['language'],original_text='',standard_reading='',spoken_text=None,focus='',source_type='原创',provenance='',reading_approved=False,reading_rules_version='',review_status='pending',reviewer='',review_note=''))
    return dict(schema_version=1,dataset_id=plan['dataset_id'],revision='draft-1',state='draft',title=plan['title'],objective=plan['objective'],input_policy=plan['input_policy'],build_plan_sha256=digest(plan),plan=coverage_target(plan),cases=rows,risk_acknowledgements={})


def length_units(text):
    return len(re.findall(r'[\u3400-\u9fff]|[^\W_\u3400-\u9fff]+',text,flags=re.UNICODE))


def length_class(text, limits):
    units=length_units(text)
    return '短' if units <= limits['short_max'] else '中' if units <= limits['medium_max'] else '长'


def normalized(text):
    return ''.join(c for c in unicodedata.normalize('NFKC',text).casefold() if c.isalnum())


def inspect(data, plan):
    errors, risks=[],[]
    def error(sid, rule, message): errors.append(dict(id=sid,rule=rule,message=message))
    def risk(sid, rule, message, rid): risks.append(dict(id=sid,rule=rule,message=message,risk_id=rid))
    if data.get('build_plan_sha256') != digest(plan) or data.get('dataset_id') != plan['dataset_id'] or data.get('plan') != coverage_target(plan) or data.get('input_policy') != plan['input_policy']:
        error('批次','plan_binding','与原覆盖计划身份、配额或输入策略不一致')
    cases=data.get('cases',[])
    if not isinstance(cases,list): raise ValueError('cases must be an array')
    slots={s['id']:s for s in plan['slots']}
    observed=Counter(c.get('id','') for c in cases if isinstance(c,dict))
    by_id={c.get('id',''):c for c in cases if isinstance(c,dict)}
    group_actual=Counter(); texts={}; approved=0; reviewed=0; length_counts=Counter(); near=[]; populated=0
    if len(cases)!=plan['total']: error('批次','total',f"要求 {plan['total']} 条，实际 {len(cases)} 条")
    for sid in slots.keys()-by_id.keys(): error(sid,'missing','缺少计划样本')
    for cid in by_id.keys()-slots.keys(): error(cid,'unexpected','未在计划内的编号')
    for cid,n in observed.items():
        if n!=1: error(cid,'duplicate_id',f'编号重复 {n} 次')
    for row in cases:
        if not isinstance(row,dict): error('批次','row','样本不是对象'); continue
        sid=row.get('id','')
        slot=slots.get(sid); matching=False
        if slot:
            matching=all(row.get(k)==slot[k] for k in ('group_id','scene','difficulty','language'))
            if not matching: error(sid,'slot','场景、难度、语种或分组偏离计划槽位')
        required=('original_text','standard_reading','spoken_text','focus','provenance')
        absent=[k for k in required if not isinstance(row.get(k),str) or not row[k].strip()]
        if absent: error(sid,'required','缺少 '+', '.join(absent)); continue
        populated+=1
        if slot and matching and observed[sid]==1: group_actual[slot['group_id']]+=1
        raw,standard,spoken=(row[k] for k in required[:3])
        expected=standard if plan['input_policy']=='standardized' else raw
        if expected!=spoken: error(sid,'reading_input','实际输入与本批输入策略不一致')
        actual_length=length_class(spoken,plan['length_limits']);length_counts[actual_length]+=1
        if slot and slot['length']!='不限' and slot['length']!=actual_length: error(sid,'length',f"计划 {slot['length']}，实际 {actual_length}（{length_units(spoken)} 单位）")
        if slot:
            for term in slot['required_terms']:
                if term not in raw: error(sid,'required_term',f'原文缺指定词 {term}')
        if row.get('source_type') not in SOURCES or (plan['source_policy']=='new_only' and row.get('source_type')!='原创'):
            error(sid,'source','来源类型不符合本批要求')
        if row.get('text_id')!=sid:
            error(sid,'text_id','本批独立文本 ID 必须与用例 ID 一致')
        if row.get('reading_approved') is True and isinstance(row.get('reading_rules_version'),str) and row['reading_rules_version'].strip(): approved+=1
        else: error(sid,'reading_pending','读法待确认')
        if row.get('review_status')=='pass' and isinstance(row.get('reviewer'),str) and row['reviewer'].strip(): reviewed+=1
        else: error(sid,'review_pending','内容审核待完成或需修改')
        for k in ('original_text','spoken_text'):
            key=normalized(row[k]); marker=(k,key)
            if key and marker in texts: error(sid,'duplicate_text',f'{k} 与 {texts[marker]} 归一后重复')
            elif key: texts[marker]=sid
        canonical=normalized(raw)
        if len(canonical)>=8: near.append((sid,canonical,{canonical[i:i+2] for i in range(len(canonical)-1)}))
        if row.get('language')=='Chinese' and re.search(r'[0-9=%℃×÷²³]',standard):
            risk(sid,'reading_symbol','中文标准读法仍有数字或数学符号，核对是否准确',f'reading:{sid}')
    for index,(sid,key,grams) in enumerate(near):
        for other,other_key,other_grams in near[index+1:]:
            if key!=other_key and 2*len(grams&other_grams)/(len(grams)+len(other_grams))>=0.82:
                a,b=sorted((sid,other)); risk(a,'near_duplicate',f'与 {b} 文本近似，需要确认不同考点',f'near:{a}:{b}')
    decisions=data.get('risk_acknowledgements',{})
    if not isinstance(decisions,dict): error('批次','risk_ack','风险复核记录应为对象');decisions={}
    for r in risks:
        reason=decisions.get(r['risk_id'],'');r['acknowledged']=isinstance(reason,str) and bool(reason.strip());r['reason']=reason if isinstance(reason,str) else ''
    # Reuse v0.3.0 contract for the final platform-format checks.
    contract_summary=None
    if not errors:
        try:
            # Keep the reviewed input untouched; the compatibility validator accepts a file.
            import tempfile
            with tempfile.TemporaryDirectory() as temp:
                path=Path(temp)/'data.json';write_json(path,data)
                _,contract_summary=contract.check(path)
        except (ValueError,OSError,KeyError,TypeError) as exc: error('批次','platform_contract',str(exc))
    group_rows=[{**g,'actual':group_actual[g['group_id']],'gap':g['count']-group_actual[g['group_id']]} for g in plan['groups']]
    for g in group_rows:
        if g['gap']: error(g['group_id'],'group_gap',f"计划 {g['count']} 条，满足槽位 {g['actual']} 条")
    platform_issues=list(contract_summary['bumi_csv_issues']) if contract_summary else []
    if plan['input_policy']=='raw' and any(isinstance(c,dict) and c.get('spoken_text')!=c.get('standard_reading') for c in cases):
        platform_issues.append('原文直入与标准读法不同，需核对平台独立参考字段')
    unresolved=[r for r in risks if not r['acknowledged']]
    return dict(dataset_id=plan['dataset_id'],planned=plan['total'],actual=populated,rows=len(cases),reviewed=reviewed,reading_approved=approved,groups=group_rows,length_counts=dict(length_counts),errors=errors,risks=risks,unresolved_risks=len(unresolved),ready=not errors and not unresolved,platform_csv_compatible=not errors and not platform_issues,platform_issues=platform_issues,plan_sha256=digest(plan),dataset_sha256=digest(data))


def render(path,plan,data,report):
    candidates={'质检报告':'check-report.json','审核清单 CSV':'样本清单.csv','审核清单 Excel':'样本清单.xlsx','平台导入 CSV':'dataset.csv'}
    exports={label:name for label,name in candidates.items() if (path.parent/name).is_file()}
    payload=json.dumps(dict(plan=plan,data=data,report=report,exports=exports),ensure_ascii=False).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
    page=(ROOT/'assets/inspector.html').read_text(encoding='utf-8')
    path.write_text(page.replace('__DATA_PAYLOAD__',payload),encoding='utf-8')


HEADERS=('用例ID','文本内容','难度','场景','语种','评分重点','标准读法','数据来源','审核状态')


def human_rows(cases):
    return [(c['id'],c['original_text'],c['difficulty'],c['scene'],c['language'],c['focus'],c['standard_reading'],c['provenance'],c['review_status']) for c in cases]


def save_human_csv(path,cases):
    with path.open('w',encoding='utf-8-sig',newline='') as file:
        writer=csv.writer(file);writer.writerow(HEADERS)
        # Retain exact text in frozen JSON; prevent spreadsheet CSV formula execution.
        for row in human_rows(cases): writer.writerow(["'"+v if v.lstrip().startswith(('=','+','-','@')) else v for v in row])


def save_xlsx(path,cases,report):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.utils import get_column_letter
    workbook=Workbook();sheet=workbook.active;sheet.title='评测样本'
    sheet.append(HEADERS)
    for row in human_rows(cases):
        sheet.append(row)
        for cell in sheet[sheet.max_row]: cell.data_type='s'
        sheet.row_dimensions[sheet.max_row].height=54 if len(row[1])<80 else 100
    for j,width in enumerate((14,57,9,19,12,44,57,24,12),1): sheet.column_dimensions[get_column_letter(j)].width=width
    summary=workbook.create_sheet('覆盖与审核');summary.append(('场景','难度','语种','计划','符合计划','缺口','考点'))
    for g in report['groups']: summary.append((g['scene'],g['difficulty'],g['language'],g['count'],g['actual'],g['gap'],g['focus']))
    for j,width in enumerate((21,11,14,12,15,10,55),1): summary.column_dimensions[get_column_letter(j)].width=width
    for tab in (sheet,summary):
        tab.freeze_panes='B2';tab.auto_filter.ref=tab.dimensions
        for cell in tab[1]: cell.fill=PatternFill('solid',fgColor='183D57');cell.font=Font(color='FFFFFF',bold=True);cell.alignment=Alignment(vertical='center')
        tab.row_dimensions[1].height=27
        for row in tab.iter_rows(min_row=2):
            for cell in row:
                cell.alignment=Alignment(vertical='top',wrap_text=True)
                if cell.row%2==0: cell.fill=PatternFill('solid',fgColor='F0F5F8')
    workbook.save(path)


def main():
    parser=argparse.ArgumentParser(description=__doc__);subs=parser.add_subparsers(dest='cmd',required=True)
    p=subs.add_parser('plan');p.add_argument('requirements',type=Path);p.add_argument('--out',type=Path,required=True)
    for command in ('check','inspect','finalize'):
        p=subs.add_parser(command);p.add_argument('dataset',type=Path);p.add_argument('--plan',type=Path,required=True)
        if command!='check': p.add_argument('--out',type=Path,required=True)
        if command=='finalize': p.add_argument('--xlsx',action='store_true')
    a=parser.parse_args()
    try:
        if a.cmd=='plan':
            plan=make_plan(contract.read(a.requirements));a.out.mkdir(parents=True,exist_ok=False)
            write_json(a.out/'plan.json',plan);write_json(a.out/'draft-template.json',template(plan))
            print(json.dumps({'planned':plan['total'],'groups':len(plan['groups']),'out':str(a.out)},ensure_ascii=False));return 0
        plan=contract.read(a.plan);data=contract.read(a.dataset);report=inspect(data,plan)
        if a.cmd=='inspect':
            a.out.mkdir(parents=True,exist_ok=False);write_json(a.out/'check-report.json',report);render(a.out/'dataset.inspector.html',plan,data,report)
        if a.cmd=='finalize':
            if not report['ready']: raise ValueError('Dataset has unresolved coverage, review or risk checks')
            if a.xlsx:
                import openpyxl  # Check optional dependency before creating output.
            contract.freeze(a.dataset,a.out,json_only=not report['platform_csv_compatible'])
            final=contract.read(a.out/'dataset-frozen.json');report=inspect(final,plan)
            save_human_csv(a.out/'样本清单.csv',final['cases'])
            if a.xlsx:save_xlsx(a.out/'样本清单.xlsx',final['cases'],report)
            write_json(a.out/'check-report.json',report);render(a.out/'dataset.inspector.html',plan,final,report)
            files={path.name:hashlib.sha256(path.read_bytes()).hexdigest() for path in a.out.iterdir() if path.is_file()}
            write_json(a.out/'artifact-hashes.json',files)
        print(json.dumps(report,ensure_ascii=False,indent=2));return 0 if report['ready'] else 2
    except (ValueError,OSError,KeyError,TypeError,ImportError) as exc:
        print(f'builder: {exc}',file=sys.stderr);return 2


if __name__=='__main__':sys.exit(main())
