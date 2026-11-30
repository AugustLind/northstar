"""Ledger-derived account returns, distinct from hypothetical current-weight proxies.

NOK cash ledger; USD opening holdings are translated with dated USD/NOK observations.
Returns use dated net broker cash, without subtracting informational fees again.
"""
import datetime as dt
import math
import time
from zoneinfo import ZoneInfo
from northstar import portfolio_fit as pf

VERSION='ledger-performance-v1'
METHOD=('Account valuations use historical-share-unit closes, recorded quantities and dated NOK cash. '
        'Net broker cash already includes fees and withholding; reported fee fields are informational. '
        'Dividend income is recognised on its recorded cash date, not inferred from adjusted prices. '
        'Daily-linked returns assume external deposits/withdrawals occur at day end; transaction exports contain no intraday timing. '
        'Manual broker-cash overwrites are dated cash adjustments, not external contributions, and affect measured account P&L. '
        'Modified Dietz is a date-weighted approximation, not certified true time-weighted or broker-reported performance. '
        'USD holdings use same-date USD/NOK; issuer business-currency exposure is not inferred. '
        'No missing trades, unsupported transfers, accruals, corporate actions or historical cost bases are invented.')


def finite(v):return isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v)
def day(stamp):return dt.datetime.fromtimestamp(stamp,dt.timezone.utc).date().isoformat()
def event_order(e):return (e['date'],0 if e['type']=='split' else 1 if e['type']=='buy' else 2,e.get('id',0),e.get('uid',''))


def current_summary(snapshot,now,events=()):
    """Current quote valuation and same-session movement, kept separate from ledger history."""
    positions=snapshot.get('positions',[]);quotes=snapshot.get('quotes',{})
    profile=snapshot.get('manual_portfolio_preferences',{});cash=profile.get('cash_nok')
    result={'current_value_nok':None,'current_asof':None,'current_status':'unavailable',
            'today_change_nok':None,'today_change_pct':None,'today_date':None,'current_date':None,
            'current_coverage':[],'current_price_basis':'Provider quote; recorded quantities and NOK cash.'}
    def cover(message):
        if message not in result['current_coverage']:result['current_coverage'].append(message)
    if not finite(cash):
        cover('Recorded cash is unavailable.');return result
    held=[p for p in positions if finite(p.get('shares')) and p['shares']>0]
    if not held and cash==0:
        cover('Add holdings or record account cash to show a current value.')
        return result
    fx=quotes.get('NOK=X');total=cash;asofs=[];session_dates=[];change=0.;change_base=cash;valuation_valid=True
    today=dt.datetime.fromtimestamp(now,ZoneInfo('Europe/Oslo')).date().isoformat()
    movement_valid=not any(e.get('date')==today for e in events)
    for p in held:
        symbol=pf.canonical(p['symbol'],p['currency']);q=quotes.get(symbol) or quotes.get(p['symbol'])
        if not q or not finite(q.get('price')) or q['price']<=0 or not finite(q.get('asof')):
            cover(symbol+': no stored quote is available.');movement_valid=False;valuation_valid=False;continue
        if now-q['asof']>=4*86400:cover(symbol+': showing the latest stored quote, which is more than four days old.')
        if q.get('currency')!=p['currency']:
            cover(symbol+': quote currency does not match the recorded holding.');movement_valid=False;valuation_valid=False;continue
        conversion=1.;fxrow=None
        if p['currency']=='USD':
            fxrow=fx
            if (not fxrow or not finite(fxrow.get('price')) or fxrow['price']<=0 or not finite(fxrow.get('asof'))
                or fxrow.get('currency')!='NOK'):
                cover('USD/NOK: no stored NOK conversion rate is available.');movement_valid=False;valuation_valid=False;continue
            conversion=fxrow['price'];asofs.append(fxrow['asof'])
        elif p['currency']!='NOK':
            cover(symbol+': unsupported account currency.');movement_valid=False;valuation_valid=False;continue
        total+=p['shares']*q['price']*conversion;asofs.append(q['asof'])
        qday=dt.datetime.fromtimestamp(q['asof'],ZoneInfo('Europe/Oslo')).date().isoformat()
        session_dates.append(qday)
        prior=[point for point in q.get('history',[]) if q.get('account_history_version')==1 and
               finite(point.get('account_close')) and point['account_close']>0 and
               dt.datetime.fromtimestamp(point.get('time',0),ZoneInfo('Europe/Oslo')).date().isoformat()<qday]
        if not prior:
            movement_valid=False
        previous_point=max(prior,key=lambda point:point['time']) if prior else None
        previous=previous_point['account_close'] if previous_point else None
        previous_date=(dt.datetime.fromtimestamp(previous_point['time'],ZoneInfo('Europe/Oslo')).date().isoformat()
                       if previous_point else None)
        if previous_date and any(e.get('date','') > previous_date for e in events):
            movement_valid=False
        if previous_date and (dt.date.fromisoformat(qday)-dt.date.fromisoformat(previous_date)).days>4:
            movement_valid=False
        if p['currency']=='USD':
            fxday=dt.datetime.fromtimestamp(fxrow['asof'],ZoneInfo('Europe/Oslo')).date().isoformat()
            fxprior=[point for point in fxrow.get('history',[]) if fxrow.get('account_history_version')==1 and
                     finite(point.get('account_close')) and point['account_close']>0 and
                     dt.datetime.fromtimestamp(point.get('time',0),ZoneInfo('Europe/Oslo')).date().isoformat()<fxday]
            fxprevious=max(fxprior,key=lambda point:point['time']) if fxprior else None
            fxprevious_date=(dt.datetime.fromtimestamp(fxprevious['time'],ZoneInfo('Europe/Oslo')).date().isoformat()
                             if fxprevious else None)
            if (not fxprevious or previous is None or
                (dt.date.fromisoformat(fxday)-dt.date.fromisoformat(fxprevious_date)).days>4):movement_valid=False
            else:
                priorfx=fxprevious['account_close']
                change+=p['shares']*(q['price']*conversion-previous*priorfx)
                change_base+=p['shares']*previous*priorfx
        elif previous is not None:
            change+=p['shares']*(q['price']-previous)
            change_base+=p['shares']*previous
    result.update(current_value_nok=total if valuation_valid else None,
                  current_asof=min(asofs) if asofs else None,current_status='available' if valuation_valid else 'unavailable',
                  current_date=today,today_date=min(session_dates) if session_dates else today)
    if movement_valid and change_base>0:
        result.update(today_change_nok=change,today_change_pct=change/change_base*100)
    else:
        cover('Session movement needs stored prices for the latest session and a nearby prior close; same-day trades lack intraday timing.')
    return result


def current_holdings_value_history(snapshot,now):
    """Value today's holdings at historical closes; this is not account performance."""
    positions=[p for p in snapshot.get('positions',[])
              if finite(p.get('shares')) and p['shares']>0]
    if not positions:return []
    quotes=snapshot.get('quotes',{})
    today=dt.datetime.fromtimestamp(now,OSLO).date()
    def prices_for(quote,currency):
        if not quote or quote.get('currency')!=currency or quote.get('account_history_version')!=1:return {}
        prices={}
        for bar in quote.get('history',[]):
            if not isinstance(bar,dict):continue
            stamp=bar.get('time');close=bar.get('account_close')
            if not finite(stamp) or not finite(close) or close<=0:continue
            try:date=dt.datetime.fromtimestamp(stamp,OSLO).date()
            except (OverflowError,OSError,ValueError):continue
            if date<today:prices[date.isoformat()]=close
        return prices
    series=[]
    for position in positions:
        symbol=pf.canonical(position['symbol'],position['currency'])
        quote=quotes.get(symbol) or quotes.get(position['symbol'])
        prices=prices_for(quote,position['currency'])
        fx_prices={}
        if position['currency']=='USD':
            fx_prices=prices_for(quotes.get('NOK=X'),'NOK')
            prices={date:value*fx_prices[date] for date,value in prices.items() if date in fx_prices}
        elif position['currency']!='NOK':
            return []
        if not prices:return []
        series.append((position['shares'],prices))
    dates=set.intersection(*(set(prices) for _,prices in series))
    cash=snapshot.get('manual_portfolio_preferences',{}).get('cash_nok')
    if not finite(cash):return []
    return [{'date':date,'value_nok':cash+sum(shares*prices[date] for shares,prices in series)}
            for date in sorted(dates)]


def positions_map(rows):
    result={}
    for p in rows:
        if p['shares']<0:raise ValueError('Negative holdings cannot be reconstructed.')
        symbol=pf.canonical(p['symbol'],p['currency'])
        if symbol in result:raise ValueError('Resolve duplicate bare/.OL holdings before measuring account returns.')
        result[symbol]={'symbol':symbol,'currency':p['currency'],'shares':p['shares'],'cost':p.get('cost')}
    return result


def apply_event(holdings,e,reverse=False):
    if e['type'] not in ('buy','sell','split'):return
    symbol=pf.canonical(e['symbol']);p=holdings.setdefault(symbol,{'symbol':symbol,'currency':'NOK','shares':0.,'cost':None})
    if p['currency']!='NOK':raise ValueError('This ledger supports NOK-settled Oslo trades; USD trades require a separate supported ledger.')
    if e['type']=='split':
        ratio=e.get('split_ratio')
        if not finite(ratio) or ratio<=0:raise ValueError('A verified positive split ratio is required.')
        p['shares']*=1/ratio if reverse else ratio
        if not reverse and p.get('cost') is not None:p['cost']/=ratio
    else:
        delta=e['quantity']*(1 if e['type']=='buy' else -1)*(-1 if reverse else 1)
        if not finite(delta) or p['shares']+delta < -1e-8:raise ValueError('Recorded trades cannot reconstruct nonnegative opening quantities.')
        if not reverse and e['type']=='buy':
            book=0. if p['shares']<=1e-10 else p['shares']*p['cost'] if p.get('cost') is not None else None
            p['cost']=(book+abs(e['net_cash']))/(p['shares']+delta) if book is not None and p['shares']+delta else None
        p['shares']=max(0,p['shares']+delta)


OSLO = ZoneInfo('Europe/Oslo')
NEW_YORK = ZoneInfo('America/New_York')


def oslo_session(date):
    """Regular Oslo Børs sessions, including the exchange's recurring closures."""
    if date.weekday() >= 5 or (date.month, date.day) in {
        (1, 1), (5, 1), (5, 17), (12, 24), (12, 25), (12, 26), (12, 31)
    }:
        return False
    # Gregorian Easter (Meeus/Jones/Butcher).
    year = date.year
    cycle = year % 19
    century, year_in_century = divmod(year, 100)
    leap_centuries, century_remainder = divmod(century, 4)
    correction = (century - (century + 8) // 25 + 1) // 3
    epact = (19 * cycle + century - leap_centuries - correction + 15) % 30
    leap_years, year_remainder = divmod(year_in_century, 4)
    weekday = (32 + 2 * century_remainder + 2 * leap_years - epact - year_remainder) % 7
    month, day_index = divmod(epact + weekday - 7 * ((cycle + 11 * epact + 22 * weekday) // 451) + 114, 31)
    easter = dt.date(year, month, day_index + 1)
    return (date - easter).days not in {-3, -2, 1, 39, 50}


def previous_oslo_session(date):
    date -= dt.timedelta(days=1)
    while not oslo_session(date):
        date -= dt.timedelta(days=1)
    return date


def oslo_auction_close(symbol, quote, now):
    """Return the reporting date and price set by a completed Oslo auction."""
    if not symbol.endswith('.OL') or quote.get('currency') != 'NOK':
        return None
    stamp, price = quote.get('asof'), quote.get('price')
    observed = quote.get('fetched', stamp)
    if not (finite(stamp) and finite(observed) and stamp <= observed <= now
            and finite(price) and price > 0):
        return None
    local = dt.datetime.fromtimestamp(stamp, OSLO)
    # The auction sets the close before trading-at-last ends at 16:30.
    if local.time() >= dt.time(16, 25) and oslo_session(local.date()):
        return local.date(), price
    return None


def completed_session_close(symbol, quote, source_date, now):
    """Prefer a published daily bar over eligible closing-auction evidence."""
    if symbol == 'NOK=X':
        close = dt.datetime.combine(source_date + dt.timedelta(days=1), dt.time.min, OSLO).timestamp()
    else:
        close = quote.get('regular_session_end')
        if not finite(close) or dt.datetime.fromtimestamp(close, OSLO).date() != source_date:
            zone, closing = (NEW_YORK, dt.time(16)) if quote.get('currency') == 'USD' else (OSLO, dt.time(16, 30))
            close = dt.datetime.combine(source_date, closing, zone).timestamp()
    observed = quote.get('fetched', quote.get('asof'))
    if finite(observed) and close <= observed <= now:
        for bar in reversed(quote.get('history', [])):
            stamp, value = bar.get('time'), bar.get('account_close')
            if (finite(stamp) and stamp <= observed
                and dt.datetime.fromtimestamp(stamp, OSLO).date() == source_date
                and finite(value) and value > 0):
                return value
    auction = oslo_auction_close(symbol, quote, now)
    if auction:
        auction_date, closing_price = auction
        if auction_date == source_date:
            return closing_price
    return None


def portfolio_performance(snapshot, baseline, events, now):
    """Measure Today and the calendar week on the same ledger and price basis."""
    local_now = dt.datetime.fromtimestamp(now, OSLO)
    date = local_now.date()
    opening = dt.datetime.combine(date, dt.time(9), OSLO).timestamp()

    def session_quote(quote, symbol):
        stamp = quote.get('asof')
        value = quote.get('price')
        if symbol == 'NOK=X':
            first = dt.datetime.combine(date, dt.time.min, OSLO).timestamp()
        elif quote.get('currency') == 'USD':
            first = dt.datetime.combine(date, dt.time(9, 30), NEW_YORK).timestamp()
        else:
            first = opening
        return finite(stamp) and first <= stamp <= now and finite(value) and value > 0

    quotes = dict(snapshot['quotes'])
    held_symbols = []
    for row in snapshot['positions']:
        symbol = pf.canonical(row['symbol'], row['currency'])
        quotes.setdefault(symbol, quotes.get(row['symbol'], {}))
        if row['shares'] > 0:
            held_symbols.append(symbol)

    def current_price_available(symbol):
        quote=quotes.get(symbol,{})
        currency=quote.get('currency')
        if currency not in ('NOK','USD'):
            return False
        if currency=='NOK' and completed_session_close(symbol,quote,date,now) is not None:
            return True
        if not session_quote(quote,symbol):
            return False
        return currency!='USD' or session_quote(quotes.get('NOK=X',{}),'NOK=X')

    # A live account movement needs a current valuation for every holding.
    # Otherwise report the latest completed session rather than a mixed-date result.
    live = (oslo_session(date) and now >= opening and
            (not held_symbols or all(current_price_available(symbol) for symbol in held_symbols)))
    session_date = date if live else previous_oslo_session(date)
    week_start = date - dt.timedelta(days=6)
    week_end = session_date

    def quote_day(timestamp):
        return dt.datetime.fromtimestamp(timestamp, OSLO).date()

    def price(symbol, currency, report_date, latest, coverage):
        quote = quotes.get(symbol, {})
        source_date = report_date if oslo_session(report_date) else previous_oslo_session(report_date)
        if quote.get('currency') == currency:
            use_close = not latest or (currency == 'NOK' and symbol.endswith('.OL'))
            if use_close and quote.get('account_history_version') == 1:
                value = completed_session_close(symbol, quote, source_date, now)
                if value is not None:
                    return value
            if latest and session_quote(quote, symbol):
                return quote['price']
        if coverage is not None:
            coverage.append(f'{symbol}: missing {"session quote" if latest else "close"} on {source_date}.')
        return None

    def nok_price(symbol, currency, report_date, coverage):
        latest = live and report_date == date
        asset = price(symbol, currency, report_date, latest, coverage)
        fx = price('NOK=X', 'NOK', report_date, latest, coverage) if currency == 'USD' else 1
        return asset * fx if asset is not None and fx is not None else None

    def provider_splits(symbol, start, end):
        ratios = {}
        for action in quotes.get(symbol, {}).get('events', []):
            if action.get('kind') == 'split':
                action_date = quote_day(action['time'])
                if start < action_date <= end:
                    ratios[action_date] = ratios.get(action_date, 1.) * action['ratio']
        return ratios

    def measure(dates):
        prior, end = dates[0], dates[-1]
        result = {'date': end.isoformat(), 'previous_date': prior.isoformat(), 'live': live,
                  'coverage': [], 'holdings': [], 'opening_nok': None, 'ending_nok': None,
                  'change_nok': None, 'change_pct': None, 'net_external_nok': None, 'curve': []}
        coverage = result['coverage']
        opening = prior.isoformat()
        since_prior = sorted((e for e in events if e['date'] > opening), key=event_order)
        reconciled = (baseline and baseline.get('cutoff_date')
                      and baseline['cutoff_date'] <= opening)
        if not reconciled:
            coverage.append('Account performance needs a verified or reconstructed opening before the period.')
        try:
            holdings = positions_map(snapshot['positions'])
            cash = snapshot['manual_portfolio_preferences']['cash_nok']
            if any(e.get('currency') != 'NOK' or not finite(e.get('net_cash')) or
                   e['type'] not in {'buy', 'sell', 'split', 'deposit', 'withdrawal', 'dividend', 'interest', 'fee', 'cash_adjustment'}
                   for e in since_prior):
                raise ValueError('Unsupported ledger activity in the measurement period.')
            for event in reversed(since_prior):
                apply_event(holdings, event, reverse=True)
                cash -= event['net_cash']
        except (ValueError, KeyError, TypeError) as error:
            coverage.append(str(error))
            return result

        external = 0.
        linked = 1.
        previous_value = None
        curve = []
        opening_prices = {}
        unmatched_splits = set()
        pending = iter(since_prior)
        event = next(pending, None)
        for report_date in dates:
            external_today = 0.
            ledger_splits = {}
            held_before = {symbol for symbol, row in holdings.items() if row['shares'] > 0}
            while event and event['date'] <= report_date.isoformat():
                if event['type'] in ('deposit', 'withdrawal'):
                    external_today += event['net_cash']
                if event['type'] == 'split':
                    ratios = ledger_splits.setdefault(pf.canonical(event['symbol']), {})
                    action_date = dt.date.fromisoformat(event['date'])
                    ratios[action_date] = ratios.get(action_date, 1.) * event['split_ratio']
                apply_event(holdings, event)
                cash += event['net_cash']
                event = next(pending, None)
            external += external_today
            held = {symbol for symbol, row in holdings.items() if row['shares'] > 0}
            if report_date != prior:
                for symbol in held_before | held:
                    provider = provider_splits(symbol, previous_date, report_date)
                    ledger = ledger_splits.get(symbol, {})
                    for action_date in provider.keys() | ledger.keys():
                        if not math.isclose(ledger.get(action_date, 1.), provider.get(action_date, 1.)):
                            unmatched_splits.add(symbol)
                            coverage.append(f'{symbol}: provider and ledger splits need reconciliation.')
            prices = {symbol: nok_price(symbol, holdings[symbol]['currency'], report_date, coverage)
                      for symbol in sorted(held)}
            if report_date == prior:
                opening_prices = prices
            value = (cash + sum(holdings[symbol]['shares'] * price for symbol, price in prices.items())
                     if all(price is not None for price in prices.values()) else None)
            if report_date != prior:
                if (linked is not None and previous_value is not None and previous_value > 0
                    and value is not None and value >= external_today):
                    linked *= (value - external_today) / previous_value
                else:
                    linked = None
            curve.append({'date': report_date.isoformat(), 'value_nok': value,
                          'adjusted_value_nok': value - external if value is not None else None})
            previous_value = value
            previous_date = report_date

        if reconciled:
            result['net_external_nok'] = external
        for symbol, after in prices.items():
            before = opening_prices.get(symbol)
            if symbol not in opening_prices:
                before = nok_price(symbol, holdings[symbol]['currency'], prior, None)
            split_factor = math.prod(provider_splits(symbol, prior, end).values())
            comparable = before / split_factor if before is not None else None
            change = after - comparable if symbol not in unmatched_splits and comparable and after is not None else None
            result['holdings'].append({'symbol': symbol, 'change_nok': change,
                                       'change_pct': change / comparable * 100 if change is not None else None})
        if reconciled and not coverage:
            begin = curve[0]['adjusted_value_nok']
            change = value - begin - external
            percent = None
            if linked is not None:
                percent = change / begin * 100 if len(dates) == 2 else (linked - 1) * 100
            result.update(opening_nok=begin, ending_nok=value, change_nok=change,
                          change_pct=percent, curve=curve)
        result['coverage'] = list(dict.fromkeys(coverage))
        return result

    prior = previous_oslo_session(session_date)
    today = measure((prior, session_date))
    week_prior = week_start - dt.timedelta(days=1)
    days = [week_prior + dt.timedelta(days=i) for i in range((week_end - week_prior).days + 1)]
    week = measure(days)
    week.update(window_start=week_start.isoformat(), window_end=date.isoformat(),
                closed_dates=[d.isoformat() for d in days[1:] if not oslo_session(d)])
    return today, week


def view(snapshot,baseline,events,now=None,allow_prior_close=False):
    now=time.time() if now is None else now
    out={'version':VERSION,'generated':now,'status':'unavailable','method':METHOD,'curve':[],'coverage':[],
         'opening_value_nok':None,'ending_value_nok':None,'net_contributions_nok':None,'investment_pnl_nok':None,
         'daily_linked_return_pct':None,'modified_dietz_pct':None,'realized_trade_pnl_nok':None,
         'income_nok':None,'reported_fees_nok':None,'carried_valuations':0,'excluded_later_events':0,'opening_basis':None}
    out.update(current_summary(snapshot,now,events))
    estimated_opening=False
    if not baseline or snapshot.get('ledger_reconciled') is not True:
        # Start the estimate after the latest long gap in its required price history.
        quotes=snapshot.get('quotes',{});positions=snapshot.get('positions',[])
        held=[p for p in snapshot.get('positions',[]) if p.get('shares',0)>0]
        current_symbols={pf.canonical(p['symbol'],p['currency']) for p in held}
        if any(p['currency']=='USD' for p in held):current_symbols.add('NOK=X')

        def quote_dates(symbol):
            q=quotes.get(symbol) or next((quotes.get(p['symbol']) for p in positions
                if pf.canonical(p['symbol'],p['currency'])==symbol),None)
            return sorted({day(point['time']) for point in (q or {}).get('history',[])
                if q and q.get('account_history_version')==1 and finite(point.get('account_close'))
                and point['account_close']>0})

        def continuous_cutoff(symbols):
            histories=[quote_dates(symbol) for symbol in sorted(symbols)]
            if not histories or any(not history for history in histories):return None
            common=set.intersection(*(set(history) for history in histories))
            if not common:return None
            floor='0001-01-01'
            for history in histories:
                start=history[0]
                for previous,current in zip(history,history[1:]):
                    if (dt.date.fromisoformat(current)-dt.date.fromisoformat(previous)).days>4:
                        start=current
                floor=max(floor,start)
            return min((date for date in common if date>=floor),default=None)

        cutoff=continuous_cutoff(current_symbols)
        trade_events=[e for e in events if e.get('type') in ('buy','sell','split') and e.get('symbol')]
        while cutoff:
            required=current_symbols|{pf.canonical(e['symbol']) for e in trade_events if e['date']>cutoff}
            updated=continuous_cutoff(required)
            if not updated:cutoff=None;break
            if updated<=cutoff:break
            cutoff=updated
        if cutoff:
            profile=snapshot.get('manual_portfolio_preferences',{})
            baseline={'cutoff_date':cutoff,
                      'opening_cash_nok':profile.get('cash_nok',0)-sum(e.get('net_cash',0) for e in events if e.get('date','')>cutoff)}
            estimated_opening=True
    out['current_holdings_value_history']=current_holdings_value_history(snapshot,now)
    out['today'], out['last_7_days'] = portfolio_performance(snapshot,baseline,events,now)
    if out['today'].get('change_nok') is not None:
        out['current_coverage']=[message for message in out.get('current_coverage',[])
            if not message.startswith('Session movement needs stored prices')]
    def block(reason):
        missing=': missing exact-date account close on '
        if missing in reason:
            symbol,date=reason.split(missing,1)
            dates=missing_close_dates.setdefault(symbol,set())
            dates.add(date.rstrip('.'))
            return
        if reason not in out['coverage']:out['coverage'].append(reason)
    missing_close_dates={}

    def summarize_missing_closes():
        for symbol,dates in sorted(missing_close_dates.items()):
            ordered=sorted(dates)
            if len(ordered)==1:
                message=f'{symbol}: missing exact-date account close on {ordered[0]}.'
            else:
                message=f'{symbol}: missing exact-date account closes on {len(ordered)} dates, from {ordered[0]} to {ordered[-1]}.'
            if message not in out['coverage']:out['coverage'].append(message)
    if not baseline:
        block('Account return is unavailable because no shared historical price date is stored.');return out
    cutoff=baseline['cutoff_date'];today=day(now);yesterday=(dt.date.fromisoformat(today)-dt.timedelta(days=1)).isoformat()
    if cutoff>=yesterday:
        block('At least one completed UTC day after the verified opening cutoff is required.');return out
    selected=sorted((e for e in events if e['date']>cutoff),key=event_order)
    if any(e.get('currency')!='NOK' or e['type'] not in ('buy','sell','split','deposit','withdrawal','dividend','interest','fee','cash_adjustment')
           or not finite(e.get('net_cash')) for e in selected):
        block('Unsupported transaction currency/type or nonfinite cash amount prevents a complete account calculation.');return out
    try:
        if 'opening_positions' in baseline:
            opening=positions_map(baseline['opening_positions']);out['opening_basis']='Verified stored opening positions and cost bases.'
        else:
            opening=positions_map(snapshot['positions'])
            for e in reversed(selected):apply_event(opening,e,reverse=True)
            for p in opening.values():p['cost']=None
            out['opening_basis']='Opening quantities reconstructed backwards from current records and recorded events. Historical average costs cannot be recovered reliably; realised trade P&L is unavailable.'
        check={s:dict(p) for s,p in opening.items()};cash=baseline['opening_cash_nok']
        for e in selected:apply_event(check,e);cash+=e['net_cash']
        current=positions_map(snapshot['positions'])
        if any(abs(check.get(s,{}).get('shares',0)-current.get(s,{}).get('shares',0))>1e-7 for s in set(check)|set(current)) or abs(cash-snapshot['manual_portfolio_preferences']['cash_nok'])>.01:
            block('The opening snapshot plus imported events does not reproduce current holdings/cash.');return out
    except (ValueError,KeyError,TypeError) as error:
        block(str(error));return out
    historical={s:dict(p) for s,p in opening.items()}
    for e in selected:
        if e['date']<=yesterday:apply_event(historical,e)
    active=[s for s,p in historical.items() if p['shares']>1e-10]
    symbols={s for s,p in opening.items() if p['shares']>1e-10}|{pf.canonical(e['symbol']) for e in selected if e['type'] in ('buy','sell','split') and e['date']<=yesterday}
    if any(p['currency']=='USD' and p['shares']>1e-10 for p in opening.values()):symbols.add('NOK=X')
    prices={};splits={};quotes=snapshot['quotes']
    for s in symbols:
        q=quotes.get(s) or next((quotes.get(p['symbol']) for p in snapshot['positions'] if pf.canonical(p['symbol'],p['currency'])==s),None)
        if not q:prices[s]={};block(s+': no historical prices.');continue
        expected_currency='NOK' if s=='NOK=X' else opening.get(s,{}).get('currency','NOK')
        if q.get('currency')!=expected_currency:
            prices[s]={};block(s+': quote currency does not match the recorded asset or FX basis.');continue
        if q.get('account_history_version')!=1:
            prices[s]={};block(s+': refresh market data to store the separate account-valuation price basis.');continue
        prices[s]={day(p['time']):p['account_close'] for p in q.get('history',[]) if finite(p.get('account_close')) and p['account_close']>0 and day(p['time'])<=yesterday}
        observed = q.get('fetched', q.get('asof'))
        if expected_currency == 'NOK' and s.endswith('.OL') and finite(observed):
            # The fetch day's bar may still be provisional. The latest quote
            # can also fill a pending close from an earlier Oslo session.
            if observed > now:
                prices[s].clear()
            else:
                session_dates = {dt.datetime.fromtimestamp(observed, OSLO).date()}
                auction = oslo_auction_close(s, q, now)
                if auction:
                    auction_date, _ = auction
                    session_dates.add(auction_date)
                for source_date in session_dates:
                    source_day = source_date.isoformat()
                    if source_day <= yesterday:
                        close = completed_session_close(s, q, source_date, now)
                        if close is None:
                            prices[s].pop(source_day, None)
                        else:
                            prices[s][source_day] = close
        splits[s]={}
        for action in q.get('events',[]):
            if action.get('kind')=='split' and finite(action.get('ratio')) and action['ratio']>0:
                action_date=day(action['time'])
                splits[s][action_date]=splits[s].get(action_date,1.)*action['ratio']
    end=yesterday
    for s in active+(['NOK=X'] if any(historical[s]['currency']=='USD' for s in active) else []):
        if not prices.get(s):block(s+': account price history is unavailable.');continue
        end=min(end,max(prices[s]))
    if out['coverage']:
        summarize_missing_closes();return out
    if end<=cutoff:block('Opening cutoff is outside available account price history.');return out
    out.update({'from':cutoff,'to':end})
    selected=[e for e in selected if e['date']<=end]
    out['excluded_later_events']=sum(e['date']>end for e in events if e['date']>cutoff)
    calendar={cutoff,end}|{e['date'] for e in selected}
    # Union means an absent held-asset price is visible; it cannot disappear in an intersection.
    for s,rows in prices.items():calendar.update(d for d in rows if cutoff<=d<=end)
    cash=baseline['opening_cash_nok'];holdings={s:dict(p) for s,p in opening.items()};flows=[];curve=[];linked=1.;linked_valid=True;realized=0.;realized_valid=True
    out['income_nok']=sum(e['net_cash'] for e in selected if e['type'] in ('dividend','interest'))
    out['reported_fees_nok']=sum(abs(e['net_cash']) if e['type']=='fee' else e['fee'] if finite(e.get('fee')) else 0 for e in selected) # informational; never deducted again
    groups={}
    for e in selected:groups.setdefault(e['date'],[]).append(e)
    def price(s,date,currency):
        closes=prices.get(s,{})
        if date in closes:return closes[date],False
        report_date=dt.date.fromisoformat(date)
        if currency=='NOK' and s.endswith('.OL') and not oslo_session(report_date):
            session=previous_oslo_session(report_date).isoformat()
            provider_split=any(session<d<=date for d in splits.get(s,{}))
            ledger_split=any(session<e['date']<=date and e['type']=='split' and
                             pf.canonical(e['symbol'])==s for e in selected)
            if provider_split or ledger_split:
                block(s+': split between the last Oslo session and '+date+' prevents a comparable close.')
                return None,False
            if session in closes:return closes[session],False
        earlier=[d for d in closes if d<date]
        if allow_prior_close and earlier:
            previous=max(earlier)
            if (dt.date.fromisoformat(date)-dt.date.fromisoformat(previous)).days<=4:return prices[s][previous],True
        block(s+': missing exact-date account close on '+date+'.');return None,False
    chart_values=[];chart_basis_valid=True
    for date in sorted(calendar):
        rows=groups.get(date,[]);external=sum(e['net_cash'] for e in rows if e['type'] in ('deposit','withdrawal'))
        for s,p in holdings.items():
            provider_ratio=splits.get(s,{}).get(date)
            ledger_ratios=[e['split_ratio'] for e in rows if e['type']=='split' and pf.canonical(e['symbol'])==s]
            ledger_ratio=math.prod(ledger_ratios) if ledger_ratios else None
            if p['shares']>1e-10 and (provider_ratio is not None or ledger_ratio is not None) and (provider_ratio is None or ledger_ratio is None or abs(provider_ratio-ledger_ratio)>1e-8):
                block(s+': provider/ledger split on '+date+' needs an explicitly matching recorded ratio.')
                chart_basis_valid=False
        for e in rows:
            if e['type']=='sell':
                p=holdings.get(pf.canonical(e['symbol']))
                if p and p.get('cost') is not None:realized+=e['net_cash']-e['quantity']*p['cost']
                else:realized_valid=False
            apply_event(holdings,e);cash+=e['net_cash']
            if e['type'] in ('deposit','withdrawal'):flows.append((date,e['net_cash']))
        valuation_day=date in (cutoff,end) or bool(rows) or any(p['shares']>1e-10 and (date in prices.get(s,{}) or p['currency']=='USD' and date in prices.get('NOK=X',{})) for s,p in holdings.items())
        if not valuation_day:continue
        value=cash;carried=False;valid=True
        for s,p in holdings.items():
            if p['shares']<=1e-10:continue
            close,was_carried=price(s,date,p['currency']);carried|=was_carried
            fx=1.
            if p['currency']=='USD':fx,fx_carried=price('NOK=X',date,'NOK');carried|=fx_carried
            elif p['currency']!='NOK':block(s+': unsupported valuation currency.');valid=False
            if close is None or fx is None:valid=False
            else:value+=p['shares']*close*fx
        chart_values.append({'date':date,'value_nok':value if valid and chart_basis_valid else None})
        if not valid:continue
        if curve:
            previous=curve[-1]['value_nok']
            if previous<=0 or value-external<0:linked_valid=False
            else:linked*=(value-external)/previous
        if carried:out['carried_valuations']+=1
        curve.append({'date':date,'time':dt.datetime.fromisoformat(date).replace(tzinfo=dt.timezone.utc).timestamp(),
                      'value_nok':value,'cash_nok':cash,'external_cash_nok':external,'close':linked if linked_valid else None,'prior_close_used':carried})
    summarize_missing_closes()
    if out['coverage'] or not curve or curve[0]['date']!=cutoff or curve[-1]['date']!=end:
        out['coverage']=out['coverage'][:25]
        out['chart_value_history']=chart_values
        return out
    start_value=curve[0]['value_nok'];end_value=curve[-1]['value_nok'];net=sum(v for d,v in flows)
    pnl=end_value-start_value-net;duration=(dt.date.fromisoformat(end)-dt.date.fromisoformat(cutoff)).days
    weighted=start_value+sum((dt.date.fromisoformat(end)-dt.date.fromisoformat(d)).days/duration*v for d,v in flows)
    out.update(status='estimated' if out['carried_valuations'] or estimated_opening else 'available',curve=curve,opening_value_nok=start_value,
        ending_value_nok=end_value,net_contributions_nok=net,investment_pnl_nok=pnl,
        daily_linked_return_pct=(linked-1)*100 if linked_valid else None,modified_dietz_pct=pnl/weighted*100 if weighted>0 and pnl/weighted>=-1 else None,
        realized_trade_pnl_nok=realized if realized_valid and 'opening_positions' in baseline else None)
    if not linked_valid:out['coverage'].append('Daily linking is undefined for zero prior capital or incompatible end-of-day cash-flow timing; NOK P&L remains measurable.')
    if out['carried_valuations']:out['coverage'].append('Prior closes were explicitly allowed (at most four calendar days). Returns are estimates across those valuations.')
    if estimated_opening:out['coverage'].append('Estimated account return starts after the latest long gap in shared stored prices. Starting holdings and cash are reconstructed from current records and recorded transactions; earlier or unrecorded activity may be missing.')
    summarize_missing_closes()
    return out
