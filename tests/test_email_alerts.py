import importlib.util
import json
from pathlib import Path
import smtplib
import ssl
import tempfile
import unittest
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from unittest.mock import Mock, patch

import app
from northstar import decision_policy
from northstar import email_alerts as mail
from test_trade_plan import NOW, card


def environment(**changes):
    return {'NORTHSTAR_EMAIL_ENABLED': '1', 'NORTHSTAR_SMTP_HOST': 'smtp.example.com',
            'NORTHSTAR_SMTP_PORT': '587', 'NORTHSTAR_SMTP_SECURITY': 'starttls',
            'NORTHSTAR_SMTP_USERNAME': 'sender@example.com', 'NORTHSTAR_SMTP_PASSWORD': 'private-password',
            'NORTHSTAR_EMAIL_FROM': 'sender@example.com', 'NORTHSTAR_EMAIL_TO': 'investor@example.com',
            'NORTHSTAR_PAGES_ORIGIN': 'https://owner.github.io', **changes}


def plain_content(message):
    body=message.get_body(preferencelist=('plain',))
    return body.get_content() if body else message.get_content()


class EmailPlanTests(unittest.TestCase):
    def test_weekly_account_figures_use_only_reconciled_periods(self):
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(app,'DB',Path(directory)/'portfolio.db'), \
             patch.object(app,'read_meta',return_value={'cutoff_date':'2026-01-01'}), \
             patch.object(app.account_performance,'current_summary',return_value={
                 'current_status':'available','current_value_nok':1248600,'current_asof':NOW,
                 'current_coverage':[]}), \
             patch.object(app.account_performance,'portfolio_performance',return_value=(
                 {'date':'2027-01-15','change_nok':1120,'change_pct':0.09,'coverage':[]},
                 {'date':'2027-01-17','change_nok':8420,'change_pct':0.68,'coverage':[]})):
            snapshot={'manual_portfolio_preferences':{'cash_nok':82000},'ledger_reconciled':True}
            figures=app.weekly_account_figures(snapshot,NOW)
            self.assertEqual(figures['portfolio_value_nok'],1248600)
            self.assertEqual(figures['latest_session']['date'],'2027-01-15')
            self.assertEqual(figures['last_7_days']['change_nok'],8420)
            self.assertEqual(figures['cash_nok'],82000)
            self.assertAlmostEqual(figures['cash_pct'],82000/1248600*100)

        with tempfile.TemporaryDirectory() as directory, \
             patch.object(app,'DB',Path(directory)/'portfolio.db'), \
             patch.object(app,'read_meta',return_value=None), \
             patch.object(app.account_performance,'current_summary',return_value={
                 'current_status':'unavailable','current_value_nok':None,
                 'current_coverage':['Quote stale']}), \
             patch.object(app.account_performance,'portfolio_performance',return_value=(
                 {'date':'2027-01-15','change_nok':1120,'change_pct':0.09,'coverage':['Ledger not reconciled']},
                 {'date':'2027-01-17','change_nok':8420,'change_pct':0.68,'coverage':['Ledger not reconciled']})):
            figures=app.weekly_account_figures({
                'manual_portfolio_preferences':{'cash_nok':82000},'ledger_reconciled':False},NOW)
            self.assertIsNone(figures['portfolio_value_nok'])
            self.assertIsNone(figures['latest_session']['change_nok'])
            self.assertIsNone(figures['last_7_days']['change_pct'])
            self.assertIsNone(figures['cash_nok'])
            self.assertIn('Ledger not reconciled',figures['coverage'])

    def test_weekly_candidates_use_current_promoted_recommendations_with_reasons(self):
        fresh=card('B.OL')
        fresh['reasons']=['All four trend conditions and liquidity filters pass.']
        held=[{**card('H'+str(i)+'.OL',i), 'held':True} for i in range(1,11)]
        cases=[
            ('fresh', [fresh], {}, NOW, ['B.OL']),
            ('stale quote', [{**fresh,'asof':NOW-5*86400}], {}, NOW, []),
            ('stale report', [fresh], {}, NOW-2*86400, []),
            ('promoted cap', held+[card('B.OL',11)], {'max_positions':10}, NOW, []),
            ('ineligible', [{**fresh,'rank_eligible':False}], {}, NOW, []),
        ]
        for name,cards,model,generated,expected in cases:
            with self.subTest(name=name):
                snapshot={'positions':[], 'quotes':{}, 'portfolio_preferences':{}}
                report={'generated':generated,'policy_version':decision_policy.VERSION,
                        'cards':cards,'promoted_model':model}
                with patch.object(app,'state',return_value=snapshot), \
                     patch.object(app,'read_meta',return_value=report), \
                     patch.object(app.trade_plan,'build',return_value={'buys':[],'holdings':[]}), \
                     patch.object(app.daily_board,'build',return_value={'reviews':[]}), \
                     patch.object(app,'ledger_view',return_value={}), \
                     patch.object(app.portfolio_risk,'view',return_value={}), \
                     patch.object(app.time,'time',return_value=NOW):
                    result,_=app.email_plan()
                summary=result['weekly_summary']
                self.assertEqual([item.split(' — ')[0] for item in summary['candidates']],expected)
                if expected:
                    self.assertIn(fresh['reasons'][0],summary['candidates'][0])
                if name=='stale report':
                    self.assertIn('Research report: stale or missing',summary['data_status'])
                if name=='stale quote':
                    self.assertIn('B.OL',summary['data_status'])

    def test_collects_dashboard_reviews_and_only_material_risk_warnings(self):
        snapshot={'positions':[{'symbol':'A.OL','currency':'NOK','shares':2,'long_term':True}],
                  'quotes':{'A.OL':{'asof':NOW,'price':100,'currency':'NOK',
                                     'history':[{'time':NOW-86400,'close':99},{'time':NOW,'close':100}]}},
                  'portfolio_preferences':{'risk_warning_pct':20}}
        report={'generated':NOW}
        plan={'buys':[],'holdings':[{'symbol':'B'+str(i)+'.OL','sell_shares':1,
                                     'technical_action':'Review sell threshold','reasons':[]}
                                    for i in range(5)]}
        board_review={'id':'issuer','kind':'announcement','symbol':'A.OL','title':'A.OL: issuer notice',
                      'detail':'Read the notice.','url':'https://issuer.example/notice','source_asof':NOW,
                      'priority':95}
        risk={'status':'available','volatility_pct':12.3,'var95_pct':2.4,
              'risk_warning_pct':20,'risk_warnings':[
            {'label':'Historical 95% daily VaR','loss_pct':22},
            {'label':'A.OL long-term holding · shock','loss_pct':20},
            {'label':'All equities −20%','loss_pct':20}]}
        with patch.object(app,'state',return_value=snapshot), \
             patch.object(app,'read_meta',return_value={}), \
             patch.object(app.trade_plan,'build',return_value=plan), \
             patch.object(app.daily_board,'build',return_value={'reviews':[board_review]}), \
             patch.object(app,'ledger_view',return_value={}), \
             patch.object(app.portfolio_risk,'view',return_value=risk), \
             patch.object(app.time,'time',return_value=NOW):
            result, current_plan=app.email_plan()
        self.assertIs(current_plan,plan)
        self.assertEqual(result['long_term_symbols'],['A.OL'])
        self.assertEqual([a['kind'] for a in result['review_alerts']],['announcement','risk','risk'])
        self.assertEqual(result['review_alerts'][1]['source_asof'],NOW)
        self.assertIn('Long-term designation',result['review_alerts'][2]['detail'])
        self.assertEqual(result['weekly_summary']['last_close_date'],
                         datetime.fromtimestamp(NOW-86400,timezone.utc).astimezone(ZoneInfo('Europe/Oslo')).date().isoformat())
        self.assertIn('Historical 95% daily VaR',result['review_alerts'][1]['title'])
        self.assertEqual(len(result['weekly_summary']['holdings_attention']),5)
        self.assertIn('A.OL: issuer notice',result['weekly_summary']['holdings_attention'][0])
        self.assertIn('https://issuer.example/notice',result['weekly_summary']['holdings_attention'][0])
        self.assertIn('Research report: stale or missing',result['weekly_summary']['data_status'])


class ConfigurationTests(unittest.TestCase):
    def test_dashboard_link_uses_pages_or_self_hosted_https_origin(self):
        self.assertEqual(mail.dashboard_url({'NORTHSTAR_PAGES_ORIGIN':'https://owner.github.io'}),
                         'https://owner.github.io/northstar/#recommendations')
        self.assertEqual(mail.dashboard_url({'NORTHSTAR_PUBLIC_ORIGIN':'https://stocks.example'},'portfolio'),
                         'https://stocks.example/recommendations#portfolio')
        self.assertIsNone(mail.dashboard_url({'NORTHSTAR_PUBLIC_ORIGIN':'http://localhost:8000'}))

    def test_weekly_slots_follow_oslo_wall_clock_across_dst(self):
        oslo=ZoneInfo('Europe/Oslo')
        spring=datetime(2026,3,29,10,tzinfo=oslo).timestamp()
        autumn=datetime(2026,10,25,10,tzinfo=oslo).timestamp()
        self.assertEqual(mail.weekly_slot(spring),('2026-03-29',spring))
        self.assertEqual(mail.weekly_slot(autumn),('2026-10-25',autumn))
        before=datetime(2026,3,29,9,59,tzinfo=oslo).timestamp()
        self.assertEqual(mail.weekly_slot(before)[0],'2026-03-22')

    def test_disabled_and_incomplete_settings_cannot_send(self):
        config = mail.configuration({})
        self.assertFalse(config['enabled'])
        self.assertFalse(config['configured'])
        self.assertTrue(mail.configuration(environment())['configured'])
        for changes in ({'NORTHSTAR_SMTP_SECURITY': 'none'}, {'NORTHSTAR_SMTP_PORT': '0'},
                        {'NORTHSTAR_SMTP_PORT': 'garbage'}, {'NORTHSTAR_EMAIL_TO': 'a@example.com,b@example.com'},
                        {'NORTHSTAR_EMAIL_TO': 'a@example.com\nBcc: someone@example.com'},
                        {'NORTHSTAR_SMTP_HOST': 'https://smtp.example.com'}, {'NORTHSTAR_SMTP_PASSWORD': ''}):
            with self.subTest(changes=changes):
                self.assertFalse(mail.configuration(environment(**changes))['configured'])

    def test_setup_serializes_systemd_values_without_interpolation(self):
        path = Path(__file__).resolve().parent.parent/'scripts/setup-email.py'
        spec = importlib.util.spec_from_file_location('setup_email', path)
        setup = importlib.util.module_from_spec(spec);spec.loader.exec_module(setup)
        text = setup.environment_text({'NORTHSTAR_SMTP_PASSWORD': 'a"b\\c$%`'})
        self.assertEqual(text, 'NORTHSTAR_SMTP_PASSWORD="a\\"b\\\\c$%`"\n')
        with self.assertRaises(ValueError):
            setup.environment_text({'NORTHSTAR_SMTP_PASSWORD': 'a\nb'})

    def test_tls_precedes_authentication_and_ssl_uses_verified_context(self):
        for mode in ('starttls', 'ssl'):
            config = mail.configuration(environment(NORTHSTAR_SMTP_SECURITY=mode))
            client = Mock();client.send_message.return_value = {}
            with patch('northstar.email_alerts.smtplib.SMTP', return_value=client) as smtp, \
                 patch('northstar.email_alerts.smtplib.SMTP_SSL', return_value=client) as smtp_ssl:
                mail.deliver(config, Mock())
            methods = [call[0] for call in client.mock_calls]
            self.assertLess(methods.index('login'), methods.index('send_message'))
            if mode == 'starttls':
                self.assertLess(methods.index('starttls'), methods.index('login'))
                smtp.assert_called_once();smtp_ssl.assert_not_called()
                context = client.starttls.call_args.kwargs['context']
            else:
                smtp.assert_not_called();smtp_ssl.assert_called_once()
                context = smtp_ssl.call_args.kwargs['context']
            self.assertTrue(context.check_hostname)
            self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)

    def test_failed_quit_after_acceptance_does_not_cause_retry(self):
        client = Mock();client.send_message.return_value = {};client.quit.side_effect = OSError('quit failed')
        with patch('northstar.email_alerts.smtplib.SMTP', return_value=client):
            mail.deliver(mail.configuration(environment()), Mock())
        client.close.assert_called_once()


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = patch.object(app, 'DB', Path(self.temp.name)/'portfolio.db');self.db.start()
        self.env = environment()
        self.report = {'generated': NOW, 'policy_version': decision_policy.VERSION,
                       'recommendation_changes': [{'symbol': 'B.OL', 'direction': 'buy', 'shares': 9,
                                                   'change_id': 'first', 'change': 'New'}]}
        self.plan = {'buys': [{'symbol': 'B.OL', 'buy_shares': 9, 'price': 100, 'quote_asof': NOW,
                              'reason': 'Meets entry policy and portfolio limits.'}], 'holdings': []}
        self.worker = self.new_worker()
        self.delivery = patch('northstar.email_alerts.deliver');self.send = self.delivery.start()

    def tearDown(self):
        self.delivery.stop();self.db.stop();self.temp.cleanup()

    def new_worker(self):
        return mail.Worker(app.connect, app.read_meta, app.write_meta,
                           lambda: (self.report, self.plan), self.env)

    def rows(self):
        with app.connect() as db:
            mail.schema(db)
            return [dict(row) for row in db.execute('SELECT * FROM email_outbox ORDER BY created,id')]

    def test_send_once_across_polling_scans_and_worker_restart(self):
        self.worker.tick(NOW)
        self.report['recommendation_changes'][0]['change'] = 'Unchanged'
        self.worker.tick(NOW+60)
        self.new_worker().tick(NOW+120)
        self.send.assert_called_once()
        message = self.send.call_args.args[1]
        self.assertIn('review buy of 9 shares', message.get_content())
        self.assertIn('https://owner.github.io/northstar/#recommendations', message.get_content())
        self.assertNotIn('private-password', message.as_string())
        self.assertEqual(self.rows()[0]['status'], 'sent')

    def test_weekly_summary_sends_without_changes_and_marks_late_catchup(self):
        self.report.update(recommendation_changes=[],weekly_summary={
            'last_close_date':'2027-01-14','holdings_attention':[],'candidates':[],
            'account_figures':{
                'portfolio_value_nok':1248600,'portfolio_value_asof':NOW,
                'last_7_days':{'change_nok':8420,'change_pct':0.68,'date':'2027-01-17'},
                'latest_session':{'change_nok':1120,'change_pct':0.09,'date':'2027-01-15'},
                'cash_nok':82000,'cash_pct':6.57},
            'data_status':'No stale or missing tracked quote data.'})
        sunday=datetime(2027,1,17,10,tzinfo=ZoneInfo('Europe/Oslo')).timestamp()
        self.worker.tick(sunday+3600)
        self.assertEqual(self.send.call_count,1)
        message=self.send.call_args.args[1]
        self.assertIn('late weekly catch-up',message['Subject'].lower())
        content=plain_content(message)
        self.assertIn('Latest completed close: 2027-01-14.',content)
        self.assertIn('A fresh quote is needed before placing an order.',content)
        self.assertIn('No holdings currently need attention.',content)
        self.assertIn('No new holding or candidate changes were detected.',content)
        self.assertIn('Recommendations: https://owner.github.io/northstar/#recommendations',content)
        self.assertIn('Portfolio: https://owner.github.io/northstar/#portfolio',content)
        html_body=message.get_body(preferencelist=('html',))
        self.assertIsNotNone(html_body)
        self.assertIn('NOK 1 248 600',html_body.get_content())
        self.assertIn('NOK +8 420',html_body.get_content())
        self.assertIn('NOK +1 120',html_body.get_content())
        self.assertIn('NOK 82 000',html_body.get_content())
        self.assertNotIn('Risk context',html_body.get_content())
        self.assertNotIn(' — ',content)
        self.assertNotIn('Portfolio risk:',content)
        self.worker.tick(sunday+7200)
        self.assertEqual(self.send.call_count,1)

    def test_weekly_retry_discards_missed_week_backlog_after_restart(self):
        self.report.update(recommendation_changes=[],weekly_summary={
            'last_close_date':'2027-01-14','holdings_attention':['A.OL — review sell signal.'],
            'candidates':['B.OL — 2027-01-14 close'],
            'risk':'Historical VaR warning: 22% loss.','data_status':'Stale or missing: B.OL quote stale.'})
        sunday=datetime(2027,1,17,10,tzinfo=ZoneInfo('Europe/Oslo')).timestamp()
        self.send.side_effect=TimeoutError()
        self.worker.tick(sunday)
        self.assertEqual(self.rows()[0]['kind'],'weekly')
        self.send.side_effect=None
        next_sunday=datetime(2027,2,7,10,tzinfo=ZoneInfo('Europe/Oslo')).timestamp()
        self.new_worker().tick(next_sunday+3600)
        weekly=[row for row in self.rows() if row['kind']=='weekly']
        self.assertEqual(len(weekly),2)
        self.assertEqual(sum(row['status']=='sent' for row in weekly),1)
        self.assertEqual(sum(row['status']=='cancelled' for row in weekly),1)
        self.assertEqual(self.send.call_count,2)
        self.assertIn('late weekly catch-up',self.send.call_args.args[1]['Subject'].lower())
        content=plain_content(self.send.call_args.args[1])
        self.assertIn('A.OL · review sell signal.',content)
        self.assertIn('B.OL · 2027-01-14 close',content)
        self.assertIn('Stale or missing: B.OL quote stale.',content)

    def test_delayed_weekly_retry_refreshes_summary_and_late_label(self):
        sunday=datetime(2027,1,17,10,tzinfo=ZoneInfo('Europe/Oslo')).timestamp()
        self.report.update(recommendation_changes=[],weekly_summary={
            'last_close_date':'2027-01-15','candidates':['B.OL — original candidate'],
            'data_status':'No stale or missing tracked quote data.'})
        self.send.side_effect=TimeoutError()
        self.worker.tick(sunday)
        self.report['weekly_summary'].update(last_close_date='2027-01-18',candidates=[],
                                            data_status='B.OL quote stale; candidate withheld.')
        self.send.side_effect=None
        self.new_worker().tick(sunday+86400)
        message=self.send.call_args.args[1]
        self.assertIn('late weekly catch-up',message['Subject'].lower())
        content=plain_content(message)
        self.assertNotIn('original candidate',content)
        self.assertIn('B.OL quote stale; candidate withheld.',content)
        self.assertIn('Latest completed close: 2027-01-18.',content)
        self.assertNotIn('close as of Sunday',content)
        self.assertEqual(len([row for row in self.rows() if row['kind']=='weekly']),1)
        self.new_worker().tick(sunday+86460)
        self.assertEqual(self.send.call_count,2)

    def test_recent_review_alerts_include_freshness_links_and_deduplicate(self):
        self.report['review_alerts']=[{'id':'notice-1','kind':'announcement','symbol':'B.OL','priority':95,
            'title':'B.OL: material update','detail':'Review the issuer notice.','source_asof':NOW,
            'url':'https://issuer.example/notice'}]
        self.worker.tick(NOW)
        content=self.send.call_args.args[1].get_content()
        self.assertIn('B.OL: material update',content)
        self.assertIn('Urgency: High-priority review.',content)
        self.assertIn('Source data: 2027-01-15 08:00 UTC.',content)
        self.assertIn('https://issuer.example/notice',content)
        self.worker.tick(NOW+60)
        self.assertEqual(self.send.call_count,1)

    def test_self_hosted_review_email_links_to_analysis(self):
        self.env.pop('NORTHSTAR_PAGES_ORIGIN')
        self.env['NORTHSTAR_PUBLIC_ORIGIN']='https://stocks.example'
        self.worker.tick(NOW)
        content=self.send.call_args.args[1].get_content()
        self.assertIn('https://stocks.example/recommendations#recommendations',content)

    def test_suggestion_email_discloses_the_actual_fee_assumptions(self):
        self.plan['buys'][0].update(fee_nok=25,total_nok=925)
        self.plan['holdings']=[{'symbol':'A.OL','sell_shares':4,'price':100,'quote_asof':NOW,
                              'fee_nok':12,'net_proceeds_nok':388,'reasons':['Review concentration.']}]
        self.report['recommendation_changes'].append({'symbol':'A.OL','direction':'sell',
            'shares':4,'change_id':'sale','change':'New'})
        self.worker.tick(NOW)
        content=self.send.call_args.args[1].get_content()
        self.assertIn('Estimated buy fee: 25 NOK',content)
        self.assertIn('Estimated sell fee: 12 NOK',content)
        self.assertIn('net proceeds before tax: 388 NOK',content)
        self.assertNotIn('includes 79 NOK',content)
        self.assertNotIn('exclude selling costs',content)

    def test_stale_review_data_is_not_sent(self):
        self.report['recommendation_changes']=[]
        self.plan['buys']=[]
        self.report['review_alerts']=[{'id':'old-risk','kind':'risk','title':'Old risk',
            'detail':'Should be withheld.','source_asof':NOW-8*86400}]
        self.worker.tick(NOW)
        self.send.assert_not_called()
        self.assertEqual(self.rows(),[])

    def test_risk_changes_and_recurrence_send_but_unchanged_warnings_do_not(self):
        self.report.update(recommendation_changes=[],risk_review_complete=True)
        self.plan['buys']=[]
        warning={'id':'var95','kind':'risk','title':'Review historical VaR','detail':'Risk review.',
                 'source_asof':NOW,'loss_pct':21,'warning_pct':20}
        self.report['review_alerts']=[warning]
        self.worker.tick(NOW)
        self.assertEqual(self.send.call_count,1)
        warning['loss_pct']=22
        self.new_worker().tick(NOW+60)
        self.assertEqual(self.send.call_count,1)
        warning['loss_pct']=50
        self.new_worker().tick(NOW+120)
        self.assertEqual(self.send.call_count,2)
        self.report['review_alerts']=[]
        self.new_worker().tick(NOW+180)
        self.report['review_alerts']=[warning]
        self.new_worker().tick(NOW+240)
        self.assertEqual(self.send.call_count,3)
        warning['warning_pct']=30
        self.new_worker().tick(NOW+300)
        self.assertEqual(self.send.call_count,4)
        # Missing risk evidence must not reset an episode and repeat the same warning.
        self.report.update(risk_review_complete=False,review_alerts=[])
        self.new_worker().tick(NOW+360)
        self.report.update(risk_review_complete=True,review_alerts=[warning])
        self.new_worker().tick(NOW+420)
        self.assertEqual(self.send.call_count,4)

    def test_existing_sent_risk_warning_is_retained_when_change_tracking_starts(self):
        self.report['recommendation_changes']=[]
        self.plan['buys']=[]
        warning={'id':'var95','kind':'risk','title':'Historical VaR review',
                 'detail':'Review risk.','source_asof':NOW}
        self.report['review_alerts']=[warning]
        self.worker.tick(NOW)
        self.assertEqual(self.send.call_count,1)
        # Existing outbox records predate numerical risk-episode tracking.
        warning.update(loss_pct=21,warning_pct=20)
        self.report['risk_review_complete']=True
        self.new_worker().tick(NOW+60)
        self.assertEqual(self.send.call_count,1)
        warning['loss_pct']=50
        self.new_worker().tick(NOW+120)
        self.assertEqual(self.send.call_count,2)

    def test_long_term_designation_does_not_hide_or_recast_sale_review(self):
        self.report['long_term_symbols']=['A.OL']
        self.plan['holdings']=[{'symbol':'A.OL','sell_shares':4,'price':90,'quote_asof':NOW,
                                'reasons':['Significant risk remains under review.']}]
        self.report['recommendation_changes'].append({'symbol':'A.OL','direction':'sell',
            'shares':4,'change_id':'long-term-risk','change':'New'})
        self.worker.tick(NOW)
        content=self.send.call_args.args[1].get_content()
        self.assertIn('review sell of 4 shares',content)
        self.assertIn('Change: New. Urgency: High-priority holding review.',content)
        self.assertIn('Long-term designation noted; this is a review prompt and does not direct a sale.',content)

    def test_failure_retries_persistently_without_requiring_new_change(self):
        self.send.side_effect = smtplib.SMTPAuthenticationError(535, b'private-password echoed')
        self.worker.tick(NOW)
        self.assertEqual(self.rows()[0]['status'], 'pending')
        status = self.worker.status()
        self.assertIn('authentication', status['error'])
        self.assertNotIn('private-password', json.dumps(status))
        self.report['recommendation_changes'][0]['change'] = 'Unchanged'
        self.new_worker().tick(NOW+30)
        self.assertEqual(self.send.call_count, 1)
        self.assertIn('authentication', self.worker.status()['error'])
        self.send.side_effect = None
        self.new_worker().tick(NOW+60)
        self.assertEqual(self.send.call_count, 2)
        self.assertEqual(self.rows()[0]['status'], 'sent')
        self.assertIsNone(self.worker.status()['error'])

    def test_successful_retry_clears_worker_error_without_sending_an_email(self):
        self.worker.tick(NOW)
        last_sent = self.worker.status()['last_sent']
        current_plan = self.worker.current_plan
        self.worker.current_plan = Mock(side_effect=RuntimeError('Plan unavailable'))
        with self.assertLogs('northstar.email_alerts', level='ERROR') as logs:
            with patch.object(self.worker.wake, 'wait', side_effect=lambda _: self.worker.stop.set()):
                self.worker.loop()
        self.assertIn('RuntimeError', logs.output[0])
        self.assertNotIn('Plan unavailable', logs.output[0])
        self.assertIn('worker failed', self.worker.status()['error'])

        self.worker.current_plan = current_plan
        self.worker.tick(NOW + 60)

        self.assertIsNone(self.worker.status()['error'])
        self.assertEqual(self.worker.status()['last_sent'], last_sent)
        self.send.assert_called_once()

    def test_stale_blocked_or_superseded_suggestions_are_not_retried(self):
        self.send.side_effect = TimeoutError()
        self.worker.tick(NOW)
        self.plan['buys'] = []
        self.worker.tick(NOW+60)
        self.assertEqual(self.send.call_count, 1)
        self.assertEqual(self.rows()[0]['status'], 'cancelled')

    def test_stale_report_cancels_pending_and_sends_nothing(self):
        self.send.side_effect = TimeoutError()
        self.worker.tick(NOW)
        self.worker.tick(NOW+2*86400)
        self.assertEqual(self.send.call_count, 1)
        self.assertEqual(self.rows()[0]['status'], 'cancelled')

    def test_current_quantity_must_match_saved_recommendation(self):
        self.plan['buys'][0]['buy_shares'] = 8
        self.worker.tick(NOW)
        self.send.assert_not_called()
        self.assertEqual(self.rows(), [])

    def test_new_change_sends_but_minor_drift_does_not_resend(self):
        self.worker.tick(NOW)
        self.plan['buys'][0]['buy_shares'] = 10
        change = self.report['recommendation_changes'][0]
        change.update(shares=10, change='Unchanged')
        self.worker.tick(NOW+60)
        self.assertEqual(self.send.call_count, 1)
        change.update(change_id='second', change='Updated')
        self.worker.tick(NOW+120)
        self.assertEqual(self.send.call_count, 2)

    def test_pause_cancels_queue_and_resume_can_send_current_suggestion(self):
        self.send.side_effect = TimeoutError()
        self.worker.tick(NOW)
        self.worker.set_enabled(False)
        self.send.side_effect = None
        self.worker.tick(NOW+60)
        self.assertEqual(self.send.call_count, 1)
        self.worker.set_enabled(True)
        self.worker.tick(NOW+120)
        self.assertEqual(self.send.call_count, 2)
        self.assertEqual(self.rows()[0]['status'], 'sent')

    def test_withdrawal_only_sends_after_original_was_sent(self):
        self.worker.tick(NOW)
        self.report['recommendation_changes'][0]['change'] = 'Withdrawn'
        self.plan['buys'] = []
        self.worker.tick(NOW+60)
        self.assertEqual(self.send.call_count, 2)
        self.assertIn('previous buy suggestion withdrawn', self.send.call_args.args[1].get_content())
        self.worker.tick(NOW+120)
        self.assertEqual(self.send.call_count, 2)

    def test_unsent_original_does_not_generate_withdrawal_email(self):
        self.report['recommendation_changes'][0]['change'] = 'Withdrawn'
        self.plan['buys'] = []
        self.worker.tick(NOW)
        self.send.assert_not_called()

    def test_withdrawal_retry_survives_a_later_scan_without_changes(self):
        self.worker.tick(NOW)
        self.report['recommendation_changes'][0]['change'] = 'Withdrawn'
        self.plan['buys'] = []
        self.send.side_effect = TimeoutError()
        self.worker.tick(NOW+60)
        self.report['recommendation_changes'] = []
        self.send.side_effect = None
        self.worker.tick(NOW+120)
        self.assertEqual(self.send.call_count, 3)
        self.assertEqual(sum(r['status'] == 'sent' for r in self.rows()), 2)

    def test_test_mail_requires_configuration_and_is_rate_limited(self):
        self.report = None;self.plan = {'buys': [], 'holdings': []}
        self.worker.queue_test(NOW)
        with self.assertRaises(ValueError):
            self.worker.queue_test(NOW+30)
        self.worker.tick(NOW)
        self.send.assert_called_once()
        self.assertEqual(self.send.call_args.args[1]['Subject'], 'Northstar: email test')
        self.worker.set_enabled(False)
        with self.assertRaises(ValueError):
            self.worker.queue_test(NOW+120)

    def test_test_email_bypasses_broken_plan_and_pending_suggestions(self):
        self.send.side_effect = TimeoutError()
        self.worker.tick(NOW)
        self.send.side_effect = None
        self.worker.current_plan = Mock(side_effect=RuntimeError('Plan unavailable'))
        self.worker.queue_test(NOW+61)
        self.worker.tick(NOW+61)
        self.worker.current_plan.assert_not_called()
        self.assertEqual(self.send.call_count, 2)
        self.assertEqual(self.send.call_args.args[1]['Subject'], 'Northstar: email test')
        self.assertEqual(next(r for r in self.rows() if r['kind'] == 'test')['status'], 'sent')
        self.assertEqual(next(r for r in self.rows() if r['kind'] == 'suggestion')['status'], 'pending')

    def test_incomplete_configuration_never_contacts_smtp(self):
        del self.env['NORTHSTAR_SMTP_PASSWORD']
        self.worker.tick(NOW)
        self.send.assert_not_called()
        with self.assertRaises(ValueError):
            self.worker.queue_test(NOW)
        self.assertFalse(self.worker.status()['active'])

    def test_server_kill_switch_cannot_be_overridden_from_dashboard(self):
        self.env['NORTHSTAR_EMAIL_ENABLED'] = '0'
        self.worker.tick(NOW)
        self.send.assert_not_called()
        with self.assertRaises(ValueError):
            self.worker.set_enabled(True)
        self.assertFalse(self.worker.status()['server_enabled'])

    def test_parallel_worker_does_not_send_claimed_events_again(self):
        def during_delivery(*args):
            self.new_worker().tick(NOW+1)
        self.send.side_effect = during_delivery
        self.worker.tick(NOW)
        self.send.assert_called_once()
        self.assertEqual(self.rows()[0]['status'], 'sent')

    def test_buy_and_sell_changes_are_grouped_and_include_their_reasons(self):
        self.plan['holdings'] = [{'symbol': 'A.OL', 'sell_shares': 4, 'price': 90,
                                 'quote_asof': NOW, 'reasons': ['Confirmed sell review.']}]
        self.report['recommendation_changes'].append({'symbol': 'A.OL', 'direction': 'sell',
                                                      'shares': 4, 'change_id': 'sale', 'change': 'New'})
        self.worker.tick(NOW)
        self.send.assert_called_once()
        content = self.send.call_args.args[1].get_content()
        self.assertIn('review buy of 9 shares', content)
        self.assertIn('review sell of 4 shares', content)
        self.assertIn('Confirmed sell review.', content)
        self.assertIn('2 portfolio review', self.send.call_args.args[1]['Subject'])

    def test_restart_recovers_expired_sending_lease(self):
        self.send.side_effect = TimeoutError()
        self.worker.tick(NOW)
        with app.connect() as db:
            db.execute("UPDATE email_outbox SET status='sending',updated=?", (NOW,))
        self.send.side_effect = None
        self.new_worker().tick(NOW+mail.LEASE_SECONDS+1)
        self.assertEqual(self.send.call_count, 2)
        self.assertEqual(self.rows()[0]['status'], 'sent')

    def test_changed_recipient_has_its_own_deduplication_history(self):
        self.worker.tick(NOW)
        self.env['NORTHSTAR_EMAIL_TO'] = 'other@example.com'
        self.worker.tick(NOW+60)
        self.assertEqual(self.send.call_count, 2)
        self.assertEqual(self.send.call_args.args[1]['To'], 'other@example.com')

    def test_status_never_exposes_smtp_credentials_or_addresses(self):
        status = json.dumps(self.worker.status())
        for private in ('private-password', 'sender@example.com', 'investor@example.com', 'smtp.example.com'):
            self.assertNotIn(private, status)
