import unittest
from pathlib import Path
from types import SimpleNamespace
from copy import deepcopy
from unittest.mock import Mock
from test_data import scratch_directory
from test_portfolio_learning import snapshot,proposal,features
from qantity.execution import ExecutionMeetup,minimal_portfolio,normalize_execution_result,validate_proposals,PROPOSAL_FIELDS
from qantity.common import write_json,read_json
from qantity.portfolio import size_council

def full_proposal():
    p={k:'supplied test value' for k in PROPOSAL_FIELDS}
    p.update(proposal_id='P1',ticker='AAA',venue='KASE',currency='KZT',side='BUY',order_type='LIMIT',
             quantity=2,lot_size=1,lookback_sessions=21,holding_sessions=3,
             limit_price=100,trigger_price=100,stop_price=95,target_price=110,
             fee_rate=0.001,minimum_fee=0,estimated_slippage_bps=10,
             max_spread_bps=30,max_participation=0.01,source_refs=[{'source_url':'fixture://test'}],
             live_conditions=['Verify actual book'],when='After trigger; cancel16:00',exit_at_end=True)
    return p

class ExecutionTests(unittest.TestCase):
    def test_lexical_normalization_preserves_economics_and_raw(self):
        raw={'proposals':[dict(full_proposal(),side='buy',order_type='conditional_limit',venue='KASE local')]}
        new=normalize_execution_result(raw)
        self.assertEqual(new['proposals'][0]['order_type'],'LIMIT')
        self.assertEqual(new['proposals'][0]['quantity'],2)
        self.assertEqual(raw['proposals'][0]['side'],'buy')
        self.assertEqual(new['proposals'][0]['limit_price'],raw['proposals'][0]['limit_price'])

    def test_private_packet_only_three_guards_and_chart_evidence_remains_clean(self):
        obj=ExecutionMeetup.__new__(ExecutionMeetup)
        obj.folder=Path(__file__).parent/'nonexistent_execution_test/meetup'
        obj.context={'as_of':'2026-12-01T14:19:00+05:00','portfolio':dict(snapshot(),secret_note='omit',fills=[{'private':'omit'}]),
                     'public_evidence':{'AAA':{'identity':{'ticker':'AAA'},'news':[{'body':'issuer'}],'history':[]}}}
        obj.public=SimpleNamespace(isolation_attestation=lambda:{'passed':True})
        first=obj.packet('broker_guard','first')
        second=obj.packet('price_guard','first')
        self.assertEqual(first['portfolio'],second['portfolio'])
        self.assertNotIn('fills',first['portfolio'])
        self.assertNotIn('secret_note',first['portfolio'])
        self.assertNotIn('news',second['evidence']['AAA'])
        with self.assertRaises(ValueError):obj.packet('outsider','first')
        with self.assertRaises(ValueError):obj.packet('checker','first')

    def test_closed_instrument_and_unbounded_quantities_rejected(self):
        context={'eligible_identity':{'AAA':{}},'scope':{'AAA':{'status':'open'}},
                 'terms':{'KZT':{'fee_rate':0.001,'minimum_fee':0,'estimated_slippage_bps':10}}}
        p=full_proposal()
        validate_proposals({'proposals':[p]},context)
        for field,value in (('quantity',1.5),('limit_price',float('inf')),('fee_rate',0)):
            broken=dict(p,**{field:value})
            with self.assertRaises(ValueError):validate_proposals({'proposals':[broken]},context)
        context['scope']['AAA']['status']='closed'
        with self.assertRaises(ValueError):validate_proposals({'proposals':[p]},context)

    def test_configured_cash_reserve_is_not_spent_across_proposals(self):
        result=size_council([proposal(quantity=20),proposal('BBB',quantity=20)],snapshot(),
                            {'cash_reserve_fraction':0.2},set(),features('AAA','BBB'))
        self.assertGreaterEqual(result['reservations']['remaining_cash']['KZT'],200)
        self.assertEqual(result['reservations']['minimum_cash_reserve']['KZT'],200)
        self.assertEqual(len(result['orders']),1)

    def test_approval_intersection_does_not_invent_a_vote_or_replace_original(self):
        with scratch_directory() as root:
            obj=ExecutionMeetup.__new__(ExecutionMeetup)
            obj.folder=Path(root)/'meetup';obj.run=Path(root)/'2026-11-26'
            obj.context={'as_of':'2026-11-26T14:19:00+05:00','portfolio':snapshot(),
                'rules':{},'scope':{'AAA':{'status':'open'}},'features':features('AAA')}
            obj.state={};obj.save=Mock()
            chair={'status':'complete','proposals':[full_proposal()],'holding_actions':[],'no_auction_orders':True}
            path=obj.folder/'results/strategist_guard_chair.json'
            write_json(path,chair,immutable=True);raw=path.read_bytes()
            for role in ('broker_guard','price_guard'):
                write_json(obj.folder/'results'/(role+'_approval.json'),{'status':'complete','approved_proposal_ids':['P1']})
            obj.assemble()
            self.assertEqual(len(read_json(obj.folder/'execution_plan.json')['conditional_orders']),1)
            write_json(obj.folder/'results/broker_guard_approval.json',{'status':'complete','approved_proposal_ids':[]})
            obj.assemble()
            self.assertEqual(read_json(obj.folder/'execution_plan.json')['conditional_orders'],[])
            self.assertEqual(path.read_bytes(),raw)
            self.assertEqual(len(list((obj.folder/'hypothesis_versions').glob('*.json'))),1)

    def test_report_uses_corrected_final_decision_and_keeps_original(self):
        with scratch_directory() as root:
            obj=ExecutionMeetup.__new__(ExecutionMeetup)
            obj.folder=Path(root)/'meetup';obj.state={}
            obj.context={'as_of':'2026-11-26T14:19:00+05:00','portfolio':snapshot()}
            original={'status':'partial','supplemental_decisions':[{'ticker':'OXY_KZ','reason':'superseded exclusion'}]}
            path=obj.folder/'results/strategist_guard_first.json'
            write_json(path,original,immutable=True);raw=path.read_bytes()
            final={'published_at':'2026-11-26T14:30:00+05:00','conditional_orders':[],
                   'holding_actions':[],'sizing':{},'disagreements':[]}
            obj.write_report(final,{'supplemental_decisions':[{'ticker':'OXY_KZ','reason':'eligible results considered; wait'}]}, {})
            report=(obj.folder/'execution_plan.md').read_text(encoding='utf-8')
            self.assertIn('eligible results considered; wait',report)
            self.assertNotIn('superseded exclusion',report)
            self.assertEqual(path.read_bytes(),raw)

if __name__=='__main__':unittest.main()
