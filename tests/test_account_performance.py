import copy
import datetime as dt
import unittest
from northstar import account_performance as ap
from northstar import portfolio_fit

NOW=dt.datetime(2025,1,6,tzinfo=dt.timezone.utc).timestamp()
def stamp(date):return dt.datetime.fromisoformat(date).replace(tzinfo=dt.timezone.utc).timestamp()
def quote(values,currency='NOK',events=None):
    return {'currency':currency,'account_history_version':1,'history':[{'time':stamp(d),'close':v*.5,'account_close':v,'raw_close':v} for d,v in values], 'events':events or []}
def event(id,date,type,cash=0,qty=0,ratio=None):
    return {'id':id,'uid':str(id),'date':date,'type':type,'net_cash':cash,'currency':'NOK','symbol':'A.OL' if type in ('buy','sell','split') else '', 'quantity':qty,'fee':None,**({'split_ratio':ratio} if ratio is not None else {})}
def setup(events,prices,opening_shares=10,opening_cash=100,opening_cost=10,legacy=False):
    opening={'symbol':'A.OL','currency':'NOK','shares':opening_shares,'cost':opening_cost}
    positions={'A.OL':dict(opening)}
    for e in sorted(events,key=ap.event_order):ap.apply_event(positions,e)
    baseline={'cutoff_date':'2025-01-01','opening_cash_nok':opening_cash,'opening_positions':[opening]}
    if legacy:baseline.pop('opening_positions')
    snapshot={'ledger_reconciled':True,'positions':list(positions.values()),'quotes':{'A.OL':prices},
              'manual_portfolio_preferences':{'cash_nok':opening_cash+sum(e['net_cash'] for e in events)}}
    return snapshot,baseline

class AccountPerformanceTests(unittest.TestCase):
    def test_estimated_return_starts_after_the_latest_long_history_gap(self):
        prices=quote([('2025-01-01',10),('2025-01-10',11),('2025-01-11',12),('2025-01-12',12)])
        prices.update(price=12,asof=stamp('2025-01-13'),fetched=stamp('2025-01-13'))
        snapshot={'ledger_reconciled':False,'positions':[{'symbol':'A.OL','currency':'NOK','shares':2}],
                  'quotes':{'A.OL':prices},'manual_portfolio_preferences':{'cash_nok':100}}

        value=ap.view(snapshot,None,[],stamp('2025-01-15'),allow_prior_close=True)

        self.assertEqual(value['status'],'estimated')
        self.assertEqual(value['from'],'2025-01-10')
        self.assertEqual(value['investment_pnl_nok'],2)

    def test_missing_close_coverage_is_grouped_by_holding(self):
        a=quote([('2025-01-06',10),('2025-01-07',10),('2025-01-08',10),('2025-01-09',10),('2025-01-10',10)])
        b=quote([('2025-01-06',10),('2025-01-08',10),('2025-01-10',10)])
        for prices in (a,b):prices.update(price=10,asof=stamp('2025-01-13'))
        snapshot={'ledger_reconciled':False,
                  'positions':[{'symbol':'A.OL','currency':'NOK','shares':1},
                               {'symbol':'B.OL','currency':'NOK','shares':1}],
                  'quotes':{'A.OL':a,'B.OL':b},'manual_portfolio_preferences':{'cash_nok':0}}

        value=ap.view(snapshot,None,[],stamp('2025-01-14'))

        self.assertEqual(value['status'],'unavailable')
        self.assertIn('B.OL: missing exact-date account closes on 2 dates, from 2025-01-07 to 2025-01-09.',value['coverage'])
        self.assertFalse(any('missing exact-date account close on' in reason for reason in value['coverage']))

    def test_legacy_holding_uses_the_same_canonical_quote_for_value_and_sizing(self):
        snapshot={'positions':[{'symbol':'A','currency':'NOK','shares':10}],
                  'quotes':{'A.OL':{'price':100,'currency':'NOK','asof':NOW},
                            'A':{'price':200,'currency':'NOK','asof':NOW}},
                  'manual_portfolio_preferences':{'cash_nok':0}}
        profile=portfolio_fit.preferences(snapshot['manual_portfolio_preferences'])

        account=ap.current_summary(snapshot,NOW)
        sizing=portfolio_fit.context(snapshot,profile,NOW)

        self.assertEqual(account['current_value_nok'],1000)
        self.assertEqual(sizing['total_nok'],1000)

    def test_current_holdings_history_is_available_without_ledger_performance(self):
        prices=quote([('2025-01-02',10),('2025-01-03',12)])
        prices.update(price=13,currency='NOK',asof=NOW)
        snapshot={'ledger_reconciled':False,
                  'positions':[{'symbol':'A.OL','currency':'NOK','shares':2}],
                  'quotes':{'A.OL':prices},
                  'manual_portfolio_preferences':{'cash_nok':100}}

        result=ap.view(snapshot,None,[],NOW)

        self.assertEqual(result['status'],'estimated')
        self.assertEqual(result['investment_pnl_nok'],4)
        self.assertEqual(result['current_holdings_value_history'],[
            {'date':'2025-01-02','value_nok':120},
            {'date':'2025-01-03','value_nok':124},
        ])

    def test_multiple_same_day_splits_match_in_full_history(self):
        rows=[event(1,'2025-01-02','split',ratio=2),
              event(2,'2025-01-02','split',ratio=3)]
        prices=quote([('2025-01-01',100),('2025-01-02',100/6),('2025-01-03',100/6)],
                     events=[{'time':stamp('2025-01-02'),'kind':'split','ratio':2},
                             {'time':stamp('2025-01-02'),'kind':'split','ratio':3}])
        prices['fetched']=stamp('2025-01-03T16:00')
        snapshot,baseline=setup(rows,prices)

        result=ap.view(snapshot,baseline,rows,stamp('2025-01-06T06:00'))

        self.assertEqual(result['status'],'available')
        self.assertFalse(any('split' in reason for reason in result['coverage']))

    def test_new_listing_without_previous_close_still_counts_in_account_return(self):
        prices = quote([])
        prices.update(price=110, asof=stamp('2025-01-06T12:00'))
        rows = [event(1, '2025-01-06', 'buy', -1050, 10)]
        snapshot, baseline = setup(rows, prices, opening_shares=0, opening_cash=2000)

        today = ap.view(snapshot, baseline, rows, stamp('2025-01-06T13:00'))['today']
        self.assertEqual(today['coverage'], [])
        self.assertEqual(today['change_nok'], 50)
        self.assertEqual(today['change_pct'], 2.5)
        self.assertIsNone(today['holdings'][0]['change_nok'])

    def test_completed_session_requires_a_dated_close(self):
        prices = quote([('2025-01-02', 10)])
        prices.update(price=12, asof=stamp('2025-01-03T12:00'))
        snapshot, baseline = setup([], prices)
        now = stamp('2025-01-06T06:00')

        today = ap.view(snapshot, baseline, [], now)['today']
        self.assertEqual(today['date'], '2025-01-03')
        self.assertFalse(today['live'])
        self.assertIsNone(today['change_nok'])
        self.assertIn('A.OL: missing close on 2025-01-03.', today['coverage'])

        prices['history'].extend(quote([('2025-01-03', 11)])['history'])
        prices['fetched'] = stamp('2025-01-03T12:01')
        today = ap.view(snapshot, baseline, [], now)['today']
        self.assertIsNone(today['change_nok'])
        self.assertIn('A.OL: missing close on 2025-01-03.', today['coverage'])

        prices['fetched'] = stamp('2025-01-03T16:00')
        today = ap.view(snapshot, baseline, [], now)['today']
        self.assertEqual(today['change_nok'], 10)
        self.assertEqual(today['coverage'], [])

    def test_incomplete_live_quotes_fall_back_to_latest_fully_priced_session(self):
        current=quote([('2025-01-02',10),('2025-01-03',11)])
        current.update(price=12,asof=stamp('2025-01-06T16:00'),fetched=stamp('2025-01-06T16:00'))
        delayed=quote([('2025-01-02',20),('2025-01-03',21)])
        delayed.update(price=21,asof=stamp('2025-01-03T16:00'),fetched=stamp('2025-01-03T16:00'))
        snapshot,baseline=setup([],current,opening_shares=10,opening_cash=100)
        snapshot['positions'].append({'symbol':'B.OL','currency':'NOK','shares':10,'cost':10})
        snapshot['quotes']['B.OL']=delayed
        baseline['opening_positions'].append({'symbol':'B.OL','currency':'NOK','shares':10,'cost':10})

        today=ap.view(snapshot,baseline,[],stamp('2025-01-06T16:00'))['today']

        self.assertEqual(today['date'],'2025-01-03')
        self.assertFalse(today['live'])
        self.assertEqual(today['change_nok'],20)
        self.assertEqual(today['coverage'],[])

    def test_oslo_closing_auction_quote_fills_pending_daily_bar(self):
        prices = quote([(date, 10) for date in ('2026-11-19', '2026-11-20', '2026-11-23', '2026-11-24')]
                       + [('2026-11-25', 11)])
        prices.update(price=12, asof=stamp('2026-11-25T15:25:14'),
                      fetched=stamp('2026-11-25T15:26'),
                      regular_session_end=stamp('2026-11-25T15:30'))
        snapshot, baseline = setup([], prices)
        now = stamp('2026-11-26T03:00')

        value = ap.view(snapshot, baseline, [], now)
        self.assertEqual(value['today']['coverage'], [])
        self.assertEqual(value['today']['change_nok'], 20)
        self.assertEqual(value['last_7_days']['coverage'], [])
        self.assertEqual(value['last_7_days']['change_nok'], 20)

        prices['asof'] = stamp('2026-11-25T15:19')
        today = ap.view(snapshot, baseline, [], now)['today']
        self.assertIsNone(today['change_nok'])
        self.assertIn('A.OL: missing close on 2026-11-25.', today['coverage'])

        prices.update(asof=stamp('2026-11-25T15:25:14'), fetched=stamp('2026-11-25T15:31'))
        today = ap.view(snapshot, baseline, [], now)['today']
        self.assertEqual(today['change_nok'], 10)

    def test_full_history_uses_auction_then_prefers_published_close(self):
        prices = quote([('2025-01-01', 10), ('2025-01-02', 11)])
        prices.update(price=12, asof=stamp('2025-01-03T15:25:14'),
                      fetched=stamp('2025-01-03T15:26'))
        snapshot, baseline = setup([], prices)

        same_day = ap.view(snapshot, baseline, [], stamp('2025-01-03T16:00'))
        self.assertEqual(same_day['to'], '2025-01-02')
        now = stamp('2025-01-06T06:00')
        pending = ap.view(snapshot, baseline, [], now)
        self.assertEqual(pending['to'], '2025-01-03')
        self.assertEqual(pending['ending_value_nok'], 220)
        self.assertEqual(pending['today']['ending_nok'], 220)

        prices['history'].extend(quote([('2025-01-03', 13)])['history'])
        prices.update(asof=stamp('2025-01-03T15:20'), fetched=stamp('2025-01-03T15:21'))
        before_auction = ap.view(snapshot, baseline, [], now)
        self.assertEqual(before_auction['to'], '2025-01-02')
        self.assertIsNone(before_auction['today']['ending_nok'])

        prices.update(asof=stamp('2025-01-03T15:25:14'), fetched=stamp('2025-01-03T15:26'))
        provisional = ap.view(snapshot, baseline, [], now)
        self.assertEqual(provisional['ending_value_nok'], 220)
        self.assertEqual(provisional['today']['ending_nok'], 220)

        prices['fetched'] = stamp('2025-01-03T16:00')
        published = ap.view(snapshot, baseline, [], now)
        self.assertEqual(published['ending_value_nok'], 230)
        self.assertEqual(published['today']['ending_nok'], 230)

        same_session = ap.view(snapshot, baseline, [], stamp('2025-01-03T16:05'))
        self.assertEqual(same_session['today']['ending_nok'], 230)
        self.assertEqual(same_session['to'], '2025-01-02')

    def test_previous_oslo_session_skips_easter_closures(self):
        self.assertEqual(ap.previous_oslo_session(dt.date(2026, 4, 7)), dt.date(2026, 4, 1))

    def test_today_full_sale_needs_only_the_previous_close_and_sale_proceeds(self):
        events = [event(1, '2025-01-06', 'sell', cash=110, qty=1)]
        prices = quote([('2025-01-03', 100)])
        prices['fetched'] = stamp('2025-01-03T16:00')
        snapshot, baseline = setup(events, prices,
                                   opening_shares=1, opening_cash=0)
        today = ap.view(snapshot, baseline, events, now=NOW + 14 * 3600)['today']
        self.assertEqual(today['change_nok'], 10)
        self.assertEqual(today['change_pct'], 10)
        self.assertEqual(today['coverage'], [])

    def test_today_rejects_a_same_date_us_equity_quote_before_us_open(self):
        prices = quote([('2025-01-03', 10)], currency='USD')
        prices.update(price=12, asof=stamp('2025-01-06T14:25'), fetched=stamp('2025-01-06T14:32'))
        snapshot, baseline = setup([], prices)
        snapshot['positions'] = [{'symbol': 'US', 'currency': 'USD', 'shares': 10}]
        fx = quote([('2025-01-03', 10)])
        fx.update(price=10, asof=stamp('2025-01-06T07:00'), fetched=stamp('2025-01-06T14:32'))
        snapshot['quotes'] = {'US': prices, 'NOK=X': fx}
        now = stamp('2025-01-06T14:32')

        today = ap.view(snapshot, baseline, [], now)['today']
        self.assertEqual(today['date'], '2025-01-03')
        self.assertFalse(today['live'])
        self.assertIsNone(today['change_nok'])
        self.assertIn('US: missing close on 2025-01-02.', today['coverage'])

        prices['asof'] = stamp('2025-01-06T14:30')
        today = ap.view(snapshot, baseline, [], now)['today']
        self.assertEqual(today['change_nok'], 200)

    def test_current_value_and_today_movement_use_current_quotes_and_recorded_cash(self):
        q=quote([('2025-01-03',10)])
        q.update(price=12,asof=stamp('2025-01-06')+12*3600)
        q['history'][0]['raw_close']=20
        snapshot={'positions':[{'symbol':'A.OL','currency':'NOK','shares':10}],
                 'quotes':{'A.OL':q},'manual_portfolio_preferences':{'cash_nok':100},'ledger_reconciled':True}
        value=ap.current_summary(snapshot,stamp('2025-01-06')+21*3600)
        self.assertEqual(value['current_value_nok'],220)
        self.assertEqual(value['today_change_nok'],20)
        self.assertEqual(value['today_change_pct'],10)
        self.assertEqual(value['today_date'],'2025-01-06')
        self.assertIsNone(ap.current_summary(snapshot,stamp('2025-01-06')+21*3600,
            [event(4,'2025-01-06','buy',-10,1)])['today_change_nok'])
        snapshot['ledger_reconciled']=False
        self.assertEqual(ap.current_summary(snapshot,stamp('2025-01-06')+21*3600)['today_change_nok'],20)
        snapshot['quotes']['A.OL']['asof']=stamp('2025-01-05')
        self.assertEqual(ap.current_summary(snapshot,stamp('2025-01-06')+21*3600)['today_change_nok'],20)
        snapshot['quotes']={}
        self.assertIsNone(ap.current_summary(snapshot,stamp('2025-01-06')+21*3600)['current_value_nok'])

    def test_empty_account_does_not_invent_zero_value(self):
        snapshot={'positions':[],'quotes':{},'manual_portfolio_preferences':{'cash_nok':0}}
        self.assertIsNone(ap.current_summary(snapshot,NOW)['current_value_nok'])

    def test_dividend_cash_does_not_double_count_adjusted_prices(self):
        rows=[event(1,'2025-01-02','dividend',5)]
        s,b=setup(rows,quote([('2025-01-01',10),('2025-01-02',9.5)]))
        value=ap.view(s,b,rows,NOW)
        self.assertEqual(value['status'],'available');self.assertEqual(value['investment_pnl_nok'],0)
        self.assertEqual(value['daily_linked_return_pct'],0);self.assertEqual(value['income_nok'],5)

    def test_contributions_fees_and_realised_book_pnl(self):
        rows=[event(1,'2025-01-02','dividend',5),event(2,'2025-01-03','deposit',100),event(3,'2025-01-03','buy',-100,10),event(4,'2025-01-04','sell',45,5)]
        rows[2]['fee']=5;rows[3]['fee']=2.5
        s,b=setup(rows,quote([('2025-01-01',10),('2025-01-02',9.5),('2025-01-03',9.5),('2025-01-04',9.5)]))
        value=ap.view(s,b,rows,NOW)
        self.assertEqual(value['opening_value_nok'],200);self.assertEqual(value['ending_value_nok'],292.5)
        self.assertEqual(value['net_contributions_nok'],100);self.assertEqual(value['investment_pnl_nok'],-7.5)
        self.assertEqual(value['reported_fees_nok'],7.5);self.assertEqual(value['realized_trade_pnl_nok'],-5)
        self.assertAlmostEqual(value['modified_dietz_pct'],-7.5/(200+100/3)*100)
        self.assertAlmostEqual(value['daily_linked_return_pct'],(.975*292.5/295-1)*100)

    def test_legacy_quantities_reconstruct_but_cost_basis_is_not_invented(self):
        rows=[event(1,'2025-01-02','buy',-100,10),event(2,'2025-01-03','sell',100,5)]
        s,b=setup(rows,quote([('2025-01-01',10),('2025-01-02',10),('2025-01-03',10)]),legacy=True)
        value=ap.view(s,b,rows,NOW)
        self.assertEqual(value['opening_value_nok'],200);self.assertIsNone(value['realized_trade_pnl_nok'])
        self.assertIn('reconstructed',value['opening_basis'])

    def test_chart_preserves_verified_days_when_a_required_close_is_missing(self):
        rows = [event(1, '2025-01-02', 'deposit', 100)]
        snapshot, baseline = setup(rows, quote([('2025-01-01', 10), ('2025-01-03', 11)]))

        value = ap.view(snapshot, baseline, rows, NOW)

        self.assertEqual(value['status'], 'unavailable')
        self.assertEqual(value['curve'], [])
        self.assertIsNone(value['investment_pnl_nok'])
        self.assertEqual(value['chart_value_history'], [
            {'date': '2025-01-01', 'value_nok': 200},
            {'date': '2025-01-02', 'value_nok': None},
            {'date': '2025-01-03', 'value_nok': 310},
        ])

    def test_saturday_deposit_uses_friday_close_for_oslo_holdings(self):
        rows = [event(1, '2026-11-21', 'deposit', 100)]
        snapshot, baseline = setup(rows, quote([
            ('2026-11-20', 10), ('2026-11-23', 12),
        ]))
        baseline['cutoff_date'] = '2026-11-20'

        value = ap.view(snapshot, baseline, rows, stamp('2026-11-24'))

        self.assertEqual(value['status'], 'available')
        self.assertEqual(value['net_contributions_nok'], 100)
        self.assertEqual(value['investment_pnl_nok'], 20)
        self.assertAlmostEqual(value['daily_linked_return_pct'], 20 / 300 * 100)

    def test_saturday_deposit_cannot_substitute_for_a_missing_friday_close(self):
        rows = [event(1, '2026-11-21', 'deposit', 100)]
        snapshot, baseline = setup(rows, quote([
            ('2026-11-19', 10), ('2026-11-23', 12),
        ]))
        baseline['cutoff_date'] = '2026-11-19'

        value = ap.view(snapshot, baseline, rows, stamp('2026-11-24'))

        self.assertIsNone(value['investment_pnl_nok'])
        self.assertIn('A.OL: missing exact-date account close on 2026-11-21.', value['coverage'])

    def test_split_requires_ledger_ratio_and_historical_share_unit_prices(self):
        rows=[event(1,'2025-01-02','split',ratio=2)]
        q=quote([('2025-01-01',100),('2025-01-02',50)],events=[{'time':stamp('2025-01-02'),'kind':'split','ratio':2}])
        s,b=setup(rows,q,opening_shares=1,opening_cash=0,opening_cost=100)
        self.assertEqual(ap.view(s,b,rows,NOW)['investment_pnl_nok'],0)
        s,b=setup([],q,opening_shares=1,opening_cash=0,opening_cost=100)
        value=ap.view(s,b,[],NOW);self.assertEqual(value['status'],'unavailable')
        self.assertTrue(any('matching recorded ratio' in x for x in value['coverage']))

    def test_usd_opening_holdings_use_dated_fx_and_flag_missing_sessions(self):
        p={'symbol':'US','currency':'USD','shares':2,'cost':100}
        s={'ledger_reconciled':True,'positions':[p], 'quotes':{'US':quote([('2025-01-01',100),('2025-01-03',100)],'USD'),
              'NOK=X':quote([('2025-01-01',10),('2025-01-02',10.5),('2025-01-03',11)])},'manual_portfolio_preferences':{'cash_nok':0}}
        b={'cutoff_date':'2025-01-01','opening_positions':[p],'opening_cash_nok':0}
        self.assertEqual(ap.view(s,b,[],NOW)['status'],'unavailable')
        value=ap.view(s,b,[],NOW,allow_prior_close=True)
        self.assertEqual(value['status'],'estimated');self.assertEqual(value['investment_pnl_nok'],200)
        self.assertEqual(value['carried_valuations'],1)
        self.assertAlmostEqual(value['daily_linked_return_pct'],10)

    def test_unreconciled_history_is_estimated_but_old_price_basis_is_rejected(self):
        q=quote([('2025-01-01',10),('2025-01-02',11)])
        s,b=setup([],q);s['ledger_reconciled']=False
        value=ap.view(s,b,[],NOW)
        self.assertEqual(value['status'],'estimated')
        self.assertEqual(value['investment_pnl_nok'],10)
        self.assertTrue(value['curve'])
        s['ledger_reconciled']=True;s['quotes']['A.OL']['currency']='USD'
        self.assertIsNone(ap.view(s,b,[],NOW)['investment_pnl_nok'])
        s['quotes']['A.OL']['currency']='NOK';s['quotes']['A.OL'].pop('account_history_version')
        value=ap.view(s,b,[],NOW);self.assertIsNone(value['investment_pnl_nok']);self.assertEqual(value['curve'],[])

    def test_read_only_and_zero_prior_capital_are_explicit(self):
        rows=[event(1,'2025-01-02','deposit',100)]
        s,b=setup(rows,quote([('2025-01-01',10),('2025-01-02',10),('2025-01-03',10)]),opening_shares=0,opening_cash=0)
        old=copy.deepcopy((s,b,rows));value=ap.view(s,b,rows,NOW)
        self.assertEqual((s,b,rows),old);self.assertIsNone(value['daily_linked_return_pct'])
        self.assertEqual(value['investment_pnl_nok'],0)

    def test_new_positions_have_known_buy_basis_without_opening_cost(self):
        rows=[event(1,'2025-01-02','buy',-100,10),event(2,'2025-01-03','sell',110,10)]
        s,b=setup(rows,quote([('2025-01-01',10),('2025-01-02',10),('2025-01-03',11)]),opening_shares=0,opening_cash=100)
        value=ap.view(s,b,rows,NOW)
        self.assertEqual(value['realized_trade_pnl_nok'],10);self.assertEqual(value['investment_pnl_nok'],10)

    def test_standalone_fee_is_reported_once_without_double_subtraction(self):
        rows=[event(1,'2025-01-02','fee',-5)]
        rows[0]['fee']=5
        s,b=setup(rows,quote([('2025-01-01',10),('2025-01-02',10)]),opening_shares=0,opening_cash=100)
        value=ap.view(s,b,rows,NOW)
        self.assertEqual(value['reported_fees_nok'],5)
        self.assertEqual(value['investment_pnl_nok'],-5)

class AccountPriceBasisTests(unittest.TestCase):
    def test_provider_split_only_close_is_restored_to_old_share_units(self):
        import app,io,json
        from unittest.mock import patch
        dates=[stamp('2025-01-01'),stamp('2025-01-02')]
        payload={'chart':{'result':[{'meta':{'regularMarketPrice':50,'currency':'NOK','regularMarketTime':dates[-1]},'timestamp':dates,
                 'indicators':{'quote':[{'close':[50,50]}],'adjclose':[{'adjclose':[45,50]}]},
                 'events':{'splits':{'s':{'date':dates[-1],'numerator':2,'denominator':1}}}}]}}
        with patch.object(app,'urlopen',return_value=io.BytesIO(json.dumps(payload).encode())):value=app.fetch_quote('A.OL')
        self.assertEqual([p['close'] for p in value['history']],[45,50])
        self.assertEqual([p['raw_close'] for p in value['history']],[50,50])
        self.assertEqual([p['account_close'] for p in value['history']],[100,50])
        payload['chart']['result'][0]['events']['splits']['s']['date']=stamp('2025-01-03')
        with patch.object(app,'urlopen',return_value=io.BytesIO(json.dumps(payload).encode())):value=app.fetch_quote('A.OL')
        self.assertEqual([p['account_close'] for p in value['history']],[50,50])
