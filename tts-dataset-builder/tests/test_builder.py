import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import builder
import dataset_contract as contract


class BuilderTests(unittest.TestCase):
    def setUp(self):
        self.requirements={'dataset_id':'fixture','title':'fixture','objective':'check','total':2,'groups':[
            {'scene':'闲聊','difficulty':'低','count':1,'focus':'问候'},
            {'scene':'提醒','difficulty':'中','count':1,'focus':'数字时间','required_terms':['19:30']},
        ]}
        self.plan=builder.make_plan(self.requirements)
        self.data=builder.template(self.plan)
        self.fill(self.data['cases'][0],'早安，今天想聊什么？','早安，今天想聊什么？')
        self.fill(self.data['cases'][1],'今晚19:30记得出门。','今晚七点半记得出门。')

    def fill(self,row,raw,standard):
        row.update(original_text=raw,standard_reading=standard,spoken_text=standard,focus='清楚自然地表达关键信息',provenance='原创测试文本',reading_approved=True,reading_rules_version='fixture',review_status='pass',reviewer='fixture review')

    def check(self):return builder.inspect(self.data,self.plan)

    def test_valid_and_independent_contract(self):
        result=self.check();self.assertTrue(result['ready']);self.assertEqual(result['actual'],2);self.assertTrue(result['platform_csv_compatible'])
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'dataset.json';builder.write_json(p,self.data);out=Path(d)/'final'
            contract.freeze(p,out);frozen,summary=contract.check(out/'dataset-frozen.json');self.assertEqual(summary['cases'],2)
            self.assertEqual(frozen['cases'][1]['spoken_text'],'今晚七点半记得出门。')

    def test_empty_plan_slots_are_not_generated_texts(self):
        report=builder.inspect(builder.template(self.plan),self.plan)
        self.assertEqual(report['actual'],0);self.assertEqual(report['rows'],2);self.assertFalse(report['ready'])
        self.assertEqual(sum(g['gap'] for g in report['groups']),2)

    def test_group_total_conflict(self):
        self.requirements['total']=3
        with self.assertRaisesRegex(ValueError,'group sum'):builder.make_plan(self.requirements)

    def test_same_marginal_counts_wrong_scene_difficulty(self):
        a,b=self.data['cases'];a['difficulty'],b['difficulty']=b['difficulty'],a['difficulty']
        report=self.check();self.assertFalse(report['ready']);self.assertEqual(sum(e['rule']=='slot' for e in report['errors']),2)

    def test_required_term_and_missing_review(self):
        row=self.data['cases'][1];row.update(original_text='明天记得出门。',review_status='pending')
        rules={e['rule'] for e in self.check()['errors']};self.assertIn('required_term',rules);self.assertIn('review_pending',rules)

    def test_incorrect_actual_input(self):
        self.data['cases'][1]['spoken_text']='今晚八点半出门。'
        self.assertIn('reading_input',{e['rule'] for e in self.check()['errors']})

    def test_raw_mode_keeps_independent_reference_and_blocks_csv(self):
        self.requirements['input_policy']='raw';self.plan=builder.make_plan(self.requirements);self.data=builder.template(self.plan)
        self.fill(self.data['cases'][0],'早安。','早安。');self.fill(self.data['cases'][1],'今晚19:30出门。','今晚七点半出门。')
        self.data['cases'][1]['spoken_text']='今晚19:30出门。'
        result=self.check();self.assertTrue(result['ready']);self.assertFalse(result['platform_csv_compatible'])

    def test_punctuation_duplicate(self):
        self.fill(self.data['cases'][0],'今晚19:30记得出门！','今晚七点半记得出门！')
        self.assertIn('duplicate_text',{e['rule'] for e in self.check()['errors']})

    def test_symbol_risk_must_be_reviewed(self):
        self.data['cases'][1]['standard_reading']='今晚19:30记得出门。';self.data['cases'][1]['spoken_text']=self.data['cases'][1]['standard_reading']
        result=self.check();self.assertEqual(result['unresolved_risks'],1);self.assertFalse(result['ready'])
        self.data['risk_acknowledgements']['reading:TTS-002']='该例专项保留设备读法占位，已按目标协议核对。'
        self.assertTrue(self.check()['ready'])

    def test_plan_digest_tamper(self):
        self.data['build_plan_sha256']='0'*64
        self.assertIn('plan_binding',{e['rule'] for e in self.check()['errors']})

    def test_length_is_independent(self):
        self.requirements['groups'][0]['length']='长';self.plan=builder.make_plan(self.requirements);self.data=builder.template(self.plan)
        self.fill(self.data['cases'][0],'早安。','早安。');self.fill(self.data['cases'][1],'今晚19:30出门。','今晚七点半出门。')
        self.assertIn('length',{e['rule'] for e in self.check()['errors']})


if __name__=='__main__':unittest.main()
