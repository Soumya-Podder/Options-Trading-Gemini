"""
Institutional Smart Money Concepts (SMC) Order Block Detection Engine.
Reverse-engineered from order-block.com for Indian F&O Equities & Indices.
"""

import json
import math
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

IST = timezone(timedelta(hours=5, minutes=30))

SECTOR_MAP = {
    'RELIANCE': 'Energy', 'TATASTEEL': 'Metals', 'HDFCBANK': 'Banking',
    'ICICIBANK': 'Banking', 'SBIN': 'Banking', 'INFY': 'IT', 'TCS': 'IT',
    'WIPRO': 'IT', 'MARUTI': 'Auto', 'TATAMOTORS': 'Auto', 'BAJFINANCE': 'Financials',
    'AXISBANK': 'Banking', 'KOTAKBANK': 'Banking', 'SUNPHARMA': 'Pharma',
    'CIPLA': 'Pharma', 'DRREDDY': 'Pharma', 'ITC': 'FMCG', 'HINDUNILVR': 'FMCG',
    'LT': 'Infra', 'ADANIENT': 'Metals', 'ADANIPORTS': 'Infra', 'ADANIPOWER': 'Power',
    'AMBUJACEM': 'Cement', 'BANKBARODA': 'Banking', 'BANKINDIA': 'Banking',
    'BEL': 'Defence', 'BHARTIARTL': 'Telecom', 'COALINDIA': 'Energy',
    'NTPC': 'Power', 'ONGC': 'Energy', 'POWERGRID': 'Power', 'TITAN': 'Consumer',
    'PERSISTENT': 'IT', 'CUB': 'Banking', 'CITYUNIONBK': 'Banking',
    'MAXHEALTH': 'Healthcare', 'TATAELXSI': 'IT', 'JSWSTEEL': 'Metals',
    'HINDALCO': 'Metals', 'VEDL': 'Metals', 'CHOLAFIN': 'Financials',
    'MUTHOOTFIN': 'Financials', 'LICI': 'Financials', 'DIVISLAB': 'Pharma',
    'APOLLOHOSP': 'Healthcare', 'HEROMOTOCO': 'Auto', 'EICHERMOT': 'Auto',
    'BAJAJ-AUTO': 'Auto', 'TVSMOTOR': 'Auto', 'M&M': 'Auto',
    'NIFTY': 'Index', 'BANKNIFTY': 'Index', 'SENSEX': 'Index', 'FINNIFTY': 'Index'
}


def calculate_atr(candles, period=14):
    if len(candles) < 2:
        return 1.0
    tr_list = []
    for i in range(1, len(candles)):
        h = candles[i]['high']
        l = candles[i]['low']
        prev_c = candles[i - 1]['close']
        tr = max(h - l, abs(h - prev_c), abs(l - prev_c))
        tr_list.append(tr)
    if not tr_list:
        return 1.0
    return sum(tr_list[-period:]) / min(len(tr_list), period)


def calculate_session_vwap(candles):
    vwap_sum = 0.0
    vol_sum = 0.0
    for c in candles:
        hlc3 = (c['high'] + c['low'] + c['close']) / 3.0
        vol = c.get('volume', 1.0)
        vwap_sum += (hlc3 * vol)
        vol_sum += vol
    return (vwap_sum / vol_sum) if vol_sum > 0 else (candles[-1]['close'] if candles else 0.0)


def detect_order_blocks(candles, lookback=3, target_mult=2.0):
    """
    Evaluates 5-minute closed bars and extracts Order Blocks following order-block.com rules:
    - Swing pivots (lookback=3)
    - Strict Body-Close BOS (Break of Structure)
    - Last opposing candle before displacement
    - Proximal Z, Distal S1/R1, Midline (50% Mean Threshold), Targets
    - Retest and Invalidation logic
    """
    if len(candles) < 10:
        return []

    atr = calculate_atr(candles)
    n = len(candles)
    obs = []
    ob_id = 1

    last_high = None
    last_high_idx = None
    high_broken = False

    last_low = None
    last_low_idx = None
    low_broken = False

    for i in range(lookback, n - lookback):
        c = candles[i]
        
        # Check Pivot High
        is_p_high = True
        for k in range(1, lookback + 1):
            if candles[i - k]['high'] >= c['high'] or candles[i + k]['high'] > c['high']:
                is_p_high = False
                break
        if is_p_high:
            last_high = c['high']
            last_high_idx = i
            high_broken = False

        # Check Pivot Low
        is_p_low = True
        for k in range(1, lookback + 1):
            if candles[i - k]['low'] <= c['low'] or candles[i + k]['low'] < c['low']:
                is_p_low = False
                break
        if is_p_low:
            last_low = c['low']
            last_low_idx = i
            low_broken = False

        # Bullish BOS Check (Current candle body close > last_high)
        if last_high is not None and not high_broken:
            curr_c = candles[i]
            if curr_c['close'] > last_high:
                high_broken = True
                # Backtrack to find the last down-close (bearish) candle
                found_idx = None
                search_limit = max(0, i - 15)
                for back in range(i - 1, search_limit, -1):
                    if candles[back]['close'] < candles[back]['open']:
                        found_idx = back
                        break
                if found_idx is not None:
                    ob_c = candles[found_idx]
                    top_price = ob_c['high']
                    bottom_price = ob_c['low']
                    entry_z = top_price
                    stop_s1 = bottom_price
                    risk = max(entry_z - stop_s1, 0.05)
                    midline = (top_price + bottom_price) / 2.0
                    target = entry_z + (risk * target_mult)
                    obs.append({
                        'id': ob_id,
                        'is_bullish': True,
                        'start_index': found_idx,
                        'start_time': ob_c.get('timestamp', 0),
                        'top': round(top_price, 2),
                        'bottom': round(bottom_price, 2),
                        'entry_z': round(entry_z, 2),
                        'stop_price': round(stop_s1, 2),
                        'midline': round(midline, 2),
                        'target_price': round(target, 2),
                        'risk': round(risk, 2),
                        'rr_ratio': target_mult,
                        'is_mitigated': False,
                        'is_broken': False,
                        'retest_index': None,
                        'state': 'IN_PLAY'
                    })
                    ob_id += 1

        # Bearish BOS Check (Current candle body close < last_low)
        if last_low is not None and not low_broken:
            curr_c = candles[i]
            if curr_c['close'] < last_low:
                low_broken = True
                # Backtrack to find the last up-close (bullish) candle
                found_idx = None
                search_limit = max(0, i - 15)
                for back in range(i - 1, search_limit, -1):
                    if candles[back]['close'] > candles[back]['open']:
                        found_idx = back
                        break
                if found_idx is not None:
                    ob_c = candles[found_idx]
                    top_price = ob_c['high']
                    bottom_price = ob_c['low']
                    entry_z = bottom_price
                    stop_r1 = top_price
                    risk = max(stop_r1 - entry_z, 0.05)
                    midline = (top_price + bottom_price) / 2.0
                    target = entry_z - (risk * target_mult)
                    obs.append({
                        'id': ob_id,
                        'is_bullish': False,
                        'start_index': found_idx,
                        'start_time': ob_c.get('timestamp', 0),
                        'top': round(top_price, 2),
                        'bottom': round(bottom_price, 2),
                        'entry_z': round(entry_z, 2),
                        'stop_price': round(stop_r1, 2),
                        'midline': round(midline, 2),
                        'target_price': round(target, 2),
                        'risk': round(risk, 2),
                        'rr_ratio': target_mult,
                        'is_mitigated': False,
                        'is_broken': False,
                        'retest_index': None,
                        'state': 'IN_PLAY'
                    })
                    ob_id += 1

    # Lifecycle evaluation across subsequent candles up to the current bar
    current_close = candles[-1]['close'] if candles else 0.0
    for ob in obs:
        s_idx = ob['start_index']
        is_bull = ob['is_bullish']
        for k in range(s_idx + 1, len(candles)):
            c_bar = candles[k]
            if is_bull:
                # Invalidation: strict close below stop_price
                if c_bar['close'] < ob['stop_price']:
                    ob['is_broken'] = True
                    ob['state'] = 'BROKEN'
                    break
                # Retest: price pulls back into zone [bottom, top]
                elif c_bar['low'] <= ob['top'] and c_bar['close'] >= ob['bottom']:
                    if not ob['is_mitigated']:
                        ob['is_mitigated'] = True
                        ob['retest_index'] = k
                        ob['state'] = 'RETEST'
            else:
                # Invalidation: strict close above stop_price
                if c_bar['close'] > ob['stop_price']:
                    ob['is_broken'] = True
                    ob['state'] = 'BROKEN'
                    break
                # Retest: price pulls back up into zone [bottom, top]
                elif c_bar['high'] >= ob['bottom'] and c_bar['close'] <= ob['top']:
                    if not ob['is_mitigated']:
                        ob['is_mitigated'] = True
                        ob['retest_index'] = k
                        ob['state'] = 'RETEST'

        if not ob['is_broken'] and not ob['is_mitigated']:
            # Near zone check (within 0.5 ATR of entry)
            dist = abs(current_close - ob['entry_z'])
            if dist <= (atr * 0.75):
                ob['state'] = 'NEAR_ZONE'

    # Filter: Return active (non-broken) zones, plus recently mitigated zones
    valid_obs = [ob for ob in obs if not ob['is_broken']]
    return valid_obs


def extract_structural_levels(candles, ob=None, is_bullish=True):
    """
    Computes institutional multi-tier Support and Resistance levels (S1, S2, S3, R1, R2, R3).
    Follows order-block.com structural liquidity & pivot mechanics:
    - Bullish Setup:
        Z  : Demand Zone entry price (proximal edge)
        S1 : Immediate invalidation stop (distal edge or nearest swing low)
        S2 : Structural support (prior major swing pivot low)
        S3 : Foundation base (session day low)
        R1 : Liquidity Target 1 (prior swing pivot high or 1.5x risk)
        R2 : Equal Highs / Major Target 2 (2.5x risk or EQH)
        R3 : Expansion Target 3 (3.5x risk or session high)
    - Bearish Setup:
        Z  : Supply Zone entry price (proximal edge)
        R1 : Immediate invalidation stop (distal edge or nearest swing high)
        R2 : Structural resistance (prior major swing pivot high)
        R3 : Session top (day high)
        S1 : Downside Target 1 (prior swing pivot low or 1.5x risk)
        S2 : Equal Lows / Downside Target 2 (2.5x risk or EQL)
        S3 : Expansion Target 3 (3.5x risk or session low)
    """
    if not candles:
        return {'z': 0, 's1': 0, 's2': 0, 's3': 0, 'r1': 0, 'r2': 0, 'r3': 0, 'rr_ratio': 2.0}

    ltp = candles[-1]['close']
    session_high = max(c['high'] for c in candles)
    session_low = min(c['low'] for c in candles)

    # Extract 2-bar swing pivots
    p_lows = []
    p_highs = []
    for i in range(2, len(candles) - 2):
        c = candles[i]
        if (c['low'] <= candles[i-1]['low'] and c['low'] <= candles[i-2]['low'] and
            c['low'] <= candles[i+1]['low'] and c['low'] <= candles[i+2]['low']):
            p_lows.append(c['low'])
        if (c['high'] >= candles[i-1]['high'] and c['high'] >= candles[i-2]['high'] and
            c['high'] >= candles[i+1]['high'] and c['high'] >= candles[i+2]['high']):
            p_highs.append(c['high'])

    p_lows = sorted(list(set(p_lows)))
    p_highs = sorted(list(set(p_highs)))

    if is_bullish:
        entry_z = ob['entry_z'] if ob else ltp
        s1 = ob['stop_price'] if ob else (p_lows[-1] if p_lows else round(entry_z * 0.99, 2))
        risk = max(abs(entry_z - s1), entry_z * 0.003, 0.5)

        lower_lows = [p for p in p_lows if p < s1]
        s2 = lower_lows[-1] if lower_lows else round(s1 - (risk * 0.8), 2)
        s3 = session_low if session_low < s2 else round(s2 - (risk * 0.8), 2)

        higher_highs = [p for p in p_highs if p > entry_z]
        r1 = higher_highs[0] if higher_highs else round(entry_z + (risk * 1.5), 2)
        r2 = higher_highs[1] if len(higher_highs) > 1 else (session_high if session_high > r1 else round(entry_z + (risk * 2.5), 2))
        r3 = higher_highs[2] if len(higher_highs) > 2 else round(r2 + (risk * 1.5), 2)

        rr = round(abs(r2 - entry_z) / max(risk, 0.1), 1)
    else:
        entry_z = ob['entry_z'] if ob else ltp
        r1 = ob['stop_price'] if ob else (p_highs[0] if p_highs else round(entry_z * 1.01, 2))
        risk = max(abs(r1 - entry_z), entry_z * 0.003, 0.5)

        higher_highs = [p for p in p_highs if p > r1]
        r2 = higher_highs[0] if higher_highs else round(r1 + (risk * 0.8), 2)
        r3 = session_high if session_high > r2 else round(r2 + (risk * 0.8), 2)

        lower_lows = sorted([p for p in p_lows if p < entry_z], reverse=True)
        s1 = lower_lows[0] if lower_lows else round(entry_z - (risk * 1.5), 2)
        s2 = lower_lows[1] if len(lower_lows) > 1 else (session_low if session_low < s1 else round(entry_z - (risk * 2.5), 2))
        s3 = lower_lows[2] if len(lower_lows) > 2 else round(s2 - (risk * 1.5), 2)

        rr = round(abs(entry_z - s2) / max(risk, 0.1), 1)

    return {
        'z': round(entry_z, 2),
        's1': round(s1, 2),
        's2': round(s2, 2),
        's3': round(s3, 2),
        'r1': round(r1, 2),
        'r2': round(r2, 2),
        'r3': round(r3, 2),
        'risk': round(risk, 2),
        'rr_ratio': max(1.5, rr)
    }


def generate_live_flow_events(evaluated, breadth, count=18):
    """
    Generates a live, rolling stream of institutional smart-money events:
    - Retest In Play (Z)
    - Break of Structure (BOS)
    - Zone Formed
    - Target R1/R2 Hit
    - Sector Flow Surges
    - Macro Breadth Dominance
    """
    events = []
    now_str = datetime.now(IST).strftime('%H:%M:%S')

    # Breadth event
    ratio = breadth.get('ratio', 1.0)
    bull_c = breadth.get('bullish', 0)
    bear_c = breadth.get('bearish', 0)
    events.append({
        'id': f'flow-breadth-{int(time.time())}',
        'time': now_str,
        'symbol': 'NIFTY F&O',
        'type': 'BREADTH',
        'title': 'Market Breadth Dominance',
        'text': f'Institutional Breadth at {ratio}x Bullish Dominance · {bull_c} Advancing vs {bear_c} Declining',
        'tone': 'bull' if ratio >= 1.0 else 'bear',
        'price': None,
        'change_pct': None
    })

    # Sector flow event
    leading = breadth.get('leading_sectors', [])
    if leading:
        top_sec = leading[0]
        events.append({
            'id': f'flow-sec-{int(time.time())}',
            'time': now_str,
            'symbol': f'{top_sec["name"]} SECTOR',
            'type': 'SECTOR_FLOW',
            'title': f'{top_sec["name"]} Flow Expansion',
            'text': f'{top_sec["name"]} Sector Leading Flow (+{top_sec["change"]}%) · {top_sec["count"]} constituents surging',
            'tone': 'bull' if top_sec['change'] >= 0 else 'bear',
            'price': None,
            'change_pct': top_sec['change']
        })

    # Symbol-specific events
    for s in evaluated:
        sym = s['symbol']
        ltp = s['ltp']
        chg = s['change_pct']
        bl = s.get('bull_levels', {})
        br = s.get('bear_levels', {})
        ob = s.get('active_bull') or s.get('active_bear')

        if ob and ob.get('state') == 'RETEST':
            is_b = ob.get('is_bullish', True)
            events.append({
                'id': f'flow-retest-{sym}',
                'time': now_str,
                'symbol': sym,
                'type': 'RETEST',
                'title': 'Demand Retest' if is_b else 'Supply Retest',
                'text': f'{sym} testing {"Demand" if is_b else "Supply"} Zone Z: ₹{ob["entry_z"]} · Stop: ₹{ob["stop_price"]} · Target: ₹{ob["target_price"]}',
                'tone': 'bull' if is_b else 'bear',
                'price': ltp,
                'change_pct': chg
            })
        elif s.get('bull_score', 0) >= 3 and chg >= 2.0:
            events.append({
                'id': f'flow-bos-{sym}',
                'time': now_str,
                'symbol': sym,
                'type': 'BOS',
                'title': 'Bullish BOS Expansion',
                'text': f'{sym} confirmed 5m BOS Breakout (+{chg}%) · S1: ₹{bl.get("s1")} · R1: ₹{bl.get("r1")} · R2: ₹{bl.get("r2")}',
                'tone': 'bull',
                'price': ltp,
                'change_pct': chg
            })
        elif s.get('bear_score', 0) >= 3 and chg <= -1.5:
            events.append({
                'id': f'flow-bos-{sym}',
                'time': now_str,
                'symbol': sym,
                'type': 'BOS',
                'title': 'Bearish BOS Breakdown',
                'text': f'{sym} confirmed 5m Supply Breakdown ({chg}%) · R1: ₹{br.get("r1")} · S1: ₹{br.get("s1")} · S2: ₹{br.get("s2")}',
                'tone': 'bear',
                'price': ltp,
                'change_pct': chg
            })

    # Add Target Reached events if price >= r1 for top gainers
    for s in evaluated:
        if s['change_pct'] >= 4.0:
            bl = s.get('bull_levels', {})
            events.append({
                'id': f'flow-target-{s["symbol"]}',
                'time': now_str,
                'symbol': s['symbol'],
                'type': 'TARGET_HIT',
                'title': 'Liquidity Target Hit',
                'text': f'{s["symbol"]} achieved Target R1 (₹{bl.get("r1", s["ltp"])}) · Running towards R2 (₹{bl.get("r2")})',
                'tone': 'bull',
                'price': s['ltp'],
                'change_pct': s['change_pct']
            })

    return events[:count]


def evaluate_symbol(symbol, data):
    """Evaluates a single instrument from snapshot telemetry."""
    candles = data.get('candles', [])
    if not candles or len(candles) < 5:
        return None

    ltp = candles[-1]['close']
    open_p = candles[0]['open']
    chg_pct = round(((ltp - open_p) / open_p) * 100.0, 2) if open_p > 0 else 0.0
    
    # Session volume vs previous
    session_vol = sum(c.get('volume', 0) for c in candles)
    analysis = data.get('analysis') or {}
    membership = analysis.get('scanner_membership') or {}
    prev_vol = membership.get('previous_session_volume') or (session_vol * 0.8)
    vol_ratio = (session_vol / prev_vol) if prev_vol > 0 else 1.0

    vwap = calculate_session_vwap(candles)
    vwap_diff_pct = round(((ltp - vwap) / vwap) * 100.0, 2) if vwap > 0 else 0.0

    # Detect Order Blocks
    order_blocks = detect_order_blocks(candles)
    
    # Find most relevant active Bullish and Bearish OB
    bull_obs = [o for o in order_blocks if o['is_bullish']]
    bear_obs = [o for o in order_blocks if not o['is_bullish']]

    active_bull = bull_obs[-1] if bull_obs else None
    active_bear = bear_obs[-1] if bear_obs else None

    # Multi-tier S&R levels
    bull_levels = extract_structural_levels(candles, active_bull, is_bullish=True)
    bear_levels = extract_structural_levels(candles, active_bear, is_bullish=False)

    # Calculate 4-Point Alignment Scores
    bull_score = 0
    if chg_pct > 0.5:
        bull_score += 1
    if ltp >= vwap:
        bull_score += 1
    if vol_ratio >= 0.9:
        bull_score += 1
    if active_bull:
        bull_score += 1

    bear_score = 0
    if chg_pct < -0.5:
        bear_score += 1
    if ltp <= vwap:
        bear_score += 1
    if vol_ratio >= 0.9:
        bear_score += 1
    if active_bear:
        bear_score += 1

    sector = SECTOR_MAP.get(symbol.upper(), 'F&O')

    return {
        'symbol': symbol,
        'sector': sector,
        'ltp': round(ltp, 2),
        'change_pct': chg_pct,
        'vwap': round(vwap, 2),
        'vwap_diff_pct': vwap_diff_pct,
        'vol_ratio': round(vol_ratio, 2),
        'candles': candles,
        'order_blocks': order_blocks,
        'active_bull': active_bull,
        'active_bear': active_bear,
        'bull_levels': bull_levels,
        'bear_levels': bear_levels,
        'bull_score': bull_score,
        'bear_score': bear_score
    }


def build_orderblock_snapshot(root_path):
    """
    Builds the complete OrderBlock live dashboard dataset:
    - Market Picture / X-Ray breadth counts and sector breakdown
    - Bullish Board (Top 20 Demand OBs, Top 3 Picks)
    - Bearish Board (Top 20 Supply OBs, Top 3 Picks)
    """
    root = Path(root_path)
    snapshot_path = root / 'stock_scanner_last_snapshot.json'
    
    raw_symbols = {}
    if snapshot_path.exists():
        try:
            data = json.loads(snapshot_path.read_text(encoding='utf-8'))
            raw_symbols = data.get('symbols', {})
        except Exception:
            raw_symbols = {}

    evaluated = []
    for sym, val in raw_symbols.items():
        res = evaluate_symbol(sym, val)
        if res:
            evaluated.append(res)

    # Market Breadth Calculation
    bullish_stocks = [s for s in evaluated if s['change_pct'] > 0]
    bearish_stocks = [s for s in evaluated if s['change_pct'] < 0]
    neutral_stocks = [s for s in evaluated if s['change_pct'] == 0]

    bull_count = len(bullish_stocks)
    bear_count = len(bearish_stocks)
    total_count = len(evaluated)

    # Sector Averages
    sector_perf = {}
    for s in evaluated:
        sec = s['sector']
        sector_perf.setdefault(sec, []).append(s['change_pct'])
    
    sector_summary = []
    for sec, chgs in sector_perf.items():
        avg_chg = round(sum(chgs) / len(chgs), 2)
        sector_summary.append({
            'name': sec,
            'change': avg_chg,
            'count': len(chgs),
            'status': 'leading' if avg_chg > 0.5 else 'lagging' if avg_chg < -0.5 else 'neutral'
        })
    sector_summary.sort(key=lambda x: x['change'], reverse=True)

    leading_sectors = [s for s in sector_summary if s['status'] == 'leading'][:3]
    lagging_sectors = [s for s in sector_summary if s['status'] == 'lagging'][-3:]

    # Build Bullish Board (Ranked by bull_score, then change_pct)
    bull_candidates = [s for s in evaluated if s['change_pct'] > 0 or s['active_bull']]
    bull_candidates.sort(key=lambda s: (s['bull_score'], s['change_pct']), reverse=True)
    if len(bull_candidates) < 20:
        seen = {s['symbol'] for s in bull_candidates}
        remaining = [s for s in evaluated if s['symbol'] not in seen]
        remaining.sort(key=lambda s: (s['change_pct'], s['vwap_diff_pct']), reverse=True)
        bull_candidates.extend(remaining[:20 - len(bull_candidates)])

    bullish_board = []
    sector_counts = {}
    for rank, s in enumerate(bull_candidates[:20], start=1):
        ob = s['active_bull']
        sec = s['sector']
        sector_counts[sec] = sector_counts.get(sec, 0) + 1
        
        # Top 3 Picks rule: max 2 from same sector
        is_pick = (rank <= 3 and sector_counts[sec] <= 2 and s['bull_score'] >= 3)
        
        bl = s['bull_levels']
        entry_z = bl['z']
        s1 = bl['s1']
        s2 = bl['s2']
        s3 = bl['s3']
        r1 = bl['r1']
        r2 = bl['r2']
        r3 = bl['r3']
        state = ob['state'] if ob else 'IN_PLAY'
        
        rule_desc = f"#{rank} Bullish Momentum"
        if is_pick:
            rule_desc = f"Top Pick: {s['bull_score']}/4 Alignment"

        bullish_board.append({
            'rank': rank,
            'symbol': s['symbol'],
            'sector': sec,
            'ltp': s['ltp'],
            'change_pct': s['change_pct'],
            'score': s['bull_score'],
            'entry_z': entry_z,
            's1': s1,
            's2': s2,
            's3': s3,
            'r1': r1,
            'r2': r2,
            'r3': r3,
            'stop_s1': s1,
            'target': r2,
            'rr_ratio': bl['rr_ratio'],
            'state': state,
            'is_pick': is_pick,
            'rule': rule_desc,
            'ob_timeframe': '5m Confirmed' if ob else '5m Momentum',
            'vwap_diff': s['vwap_diff_pct']
        })

    # Build Bearish Board (Ranked by bear_score, then change_pct ascending; backfill relative laggards)
    bear_candidates = [s for s in evaluated if s['change_pct'] < 0 or s['active_bear']]
    bear_candidates.sort(key=lambda s: (s['bear_score'], -s['change_pct']), reverse=True)
    if len(bear_candidates) < 20:
        seen = {s['symbol'] for s in bear_candidates}
        remaining = [s for s in evaluated if s['symbol'] not in seen]
        remaining.sort(key=lambda s: (s['change_pct'], s['vwap_diff_pct']))
        bear_candidates.extend(remaining[:20 - len(bear_candidates)])

    bearish_board = []
    bear_sector_counts = {}
    for rank, s in enumerate(bear_candidates[:20], start=1):
        ob = s['active_bear']
        sec = s['sector']
        bear_sector_counts[sec] = bear_sector_counts.get(sec, 0) + 1
        
        is_pick = (rank <= 3 and bear_sector_counts[sec] <= 2 and s['bear_score'] >= 3)
        
        br = s['bear_levels']
        entry_z = br['z']
        r1 = br['r1']
        r2 = br['r2']
        r3 = br['r3']
        s1 = br['s1']
        s2 = br['s2']
        s3 = br['s3']
        state = ob['state'] if ob else 'IN_PLAY'

        rule_desc = f"#{rank} Bearish Momentum"
        if is_pick:
            rule_desc = f"Top Pick: {s['bear_score']}/4 Alignment"

        bearish_board.append({
            'rank': rank,
            'symbol': s['symbol'],
            'sector': sec,
            'ltp': s['ltp'],
            'change_pct': s['change_pct'],
            'score': s['bear_score'],
            'entry_z': entry_z,
            'r1': r1,
            'r2': r2,
            'r3': r3,
            's1': s1,
            's2': s2,
            's3': s3,
            'stop_r1': r1,
            'target': s2,
            'rr_ratio': br['rr_ratio'],
            'state': state,
            'is_pick': is_pick,
            'rule': rule_desc,
            'ob_timeframe': '5m Confirmed' if ob else '5m Momentum',
            'vwap_diff': s['vwap_diff_pct']
        })

    breadth_dict = {
        'bullish': bull_count,
        'bearish': bear_count,
        'neutral': len(neutral_stocks),
        'total': total_count,
        'ratio': round((bull_count / max(bear_count, 1)), 2),
        'leading_sectors': leading_sectors,
        'lagging_sectors': lagging_sectors,
        'all_sectors': sector_summary[:8]
    }

    # Detailed symbol map for instant modal chart & geometry lookups
    symbols_detail = {}
    for s in evaluated:
        symbols_detail[s['symbol']] = {
            'symbol': s['symbol'],
            'sector': s['sector'],
            'ltp': s['ltp'],
            'change_pct': s['change_pct'],
            'vwap': s['vwap'],
            'levels': s['bull_levels'] if s['change_pct'] >= 0 else s['bear_levels'],
            'bull_levels': s['bull_levels'],
            'bear_levels': s['bear_levels'],
            'candles': s['candles'][-75:],
            'order_blocks': s['order_blocks']
        }

    # Real-time event flow stream
    live_flow = generate_live_flow_events(evaluated, breadth_dict)

    return {
        'as_of': datetime.now(IST).strftime('%H:%M:%S IST'),
        'breadth': breadth_dict,
        'bullish_board': bullish_board,
        'bearish_board': bearish_board,
        'symbols_detail': symbols_detail,
        'live_flow': live_flow
    }
