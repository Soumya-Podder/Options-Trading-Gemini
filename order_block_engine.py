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
    # IT & Tech
    'INFY': 'IT', 'TCS': 'IT', 'WIPRO': 'IT', 'HCLTECH': 'IT', 'TECHM': 'IT',
    'PERSISTENT': 'IT', 'TATAELXSI': 'IT', 'COFORGE': 'IT', 'LTTS': 'IT',
    'LTIM': 'IT', 'MPHASIS': 'IT', 'KAYNES': 'IT',
    # Banking
    'HDFCBANK': 'Banking', 'ICICIBANK': 'Banking', 'SBIN': 'Banking', 'AXISBANK': 'Banking',
    'KOTAKBANK': 'Banking', 'BANKBARODA': 'Banking', 'BANKINDIA': 'Banking', 'PNB': 'Banking',
    'INDUSINDBK': 'Banking', 'IDFCFIRSTB': 'Banking', 'CUB': 'Banking', 'CITYUNIONBK': 'Banking',
    'CANBK': 'Banking', 'FEDERALBNK': 'Banking', 'AUBANK': 'Banking',
    # Financials & Fintech
    'BAJFINANCE': 'Financials', 'BAJAJFINSV': 'Financials', 'CHOLAFIN': 'Financials',
    'MUTHOOTFIN': 'Financials', 'LICI': 'Financials', 'SHRIRAMFIN': 'Financials',
    'MANAPPURAM': 'Financials', 'POLICYBZR': 'Financials', 'JIOFIN': 'Financials',
    'M&MFIN': 'Financials', 'SBICARD': 'Financials', 'HDFCLIFE': 'Financials',
    'SBILIFE': 'Financials', 'ICICIPRULI': 'Financials', 'PFC': 'Financials', 'RECLTD': 'Financials',
    # Energy & Power
    'RELIANCE': 'Energy', 'ONGC': 'Energy', 'COALINDIA': 'Energy', 'BPCL': 'Energy',
    'IOC': 'Energy', 'OIL': 'Energy', 'NTPC': 'Power', 'POWERGRID': 'Power',
    'ADANIPOWER': 'Power', 'ADANIGREEN': 'Energy', 'TATAPOWER': 'Power',
    'PREMIERENE': 'Energy', 'WAAREEENER': 'Energy', 'IEX': 'Power',
    # Metals & Mining
    'TATASTEEL': 'Metals', 'JSWSTEEL': 'Metals', 'HINDALCO': 'Metals', 'VEDL': 'Metals',
    'JINDALSTEL': 'Metals', 'NATIONALUM': 'Metals', 'SAIL': 'Metals', 'NMDC': 'Metals',
    'APLAPOLLO': 'Metals', 'ADANIENT': 'Metals', 'VMM': 'Metals',
    # Auto & Ancillaries
    'MARUTI': 'Auto', 'TATAMOTORS': 'Auto', 'M&M': 'Auto', 'BAJAJ-AUTO': 'Auto',
    'HEROMOTOCO': 'Auto', 'EICHERMOT': 'Auto', 'TVSMOTOR': 'Auto', 'ASHOKLEY': 'Auto',
    'BHARATFORG': 'Auto', 'MOTHERSON': 'Auto', 'BALKRISIND': 'Auto',
    # Pharma & Healthcare
    'SUNPHARMA': 'Pharma', 'CIPLA': 'Pharma', 'DRREDDY': 'Pharma', 'DIVISLAB': 'Pharma',
    'LAURUSLABS': 'Pharma', 'TORNTPHARM': 'Pharma', 'ALKEM': 'Pharma', 'BIOCON': 'Pharma',
    'LUPIN': 'Pharma', 'AUROPHARMA': 'Pharma', 'ZYDUSLIFE': 'Pharma', 'GLENMARK': 'Pharma',
    'APOLLOHOSP': 'Healthcare', 'MAXHEALTH': 'Healthcare', 'FORTIS': 'Healthcare',
    # Cement & Infra
    'AMBUJACEM': 'Cement', 'ULTRACEMCO': 'Cement', 'SHREECEM': 'Cement', 'ACC': 'Cement',
    'DALBHARAT': 'Cement', 'LT': 'Infra', 'ADANIPORTS': 'Infra', 'GMRINFRA': 'Infra',
    # FMCG & Consumer
    'ITC': 'FMCG', 'HINDUNILVR': 'FMCG', 'NESTLEIND': 'FMCG', 'BRITANNIA': 'FMCG',
    'DABUR': 'FMCG', 'GODREJCP': 'FMCG', 'MARICO': 'FMCG', 'COLPAL': 'FMCG',
    'TITAN': 'Consumer', 'DMART': 'Consumer', 'TRENT': 'Consumer', 'KALYANKJIL': 'Consumer',
    'PAGEIND': 'Consumer', 'HAVELLS': 'Consumer', 'DIXON': 'Consumer',
    # Chemicals & Industrial
    'UPL': 'Chemicals', 'PIIND': 'Chemicals', 'SRF': 'Chemicals', 'DEEPAKNTR': 'Chemicals',
    'TATACHEM': 'Chemicals', 'SOLARINDS': 'Chemicals', 'NAVINFLUOR': 'Chemicals',
    'BHEL': 'Capital Goods',
    # Defence & Telecom
    'BEL': 'Defence', 'HAL': 'Defence', 'MAZDOCK': 'Defence', 'BDL': 'Defence',
    'BHARTIARTL': 'Telecom', 'IDEA': 'Telecom', 'INDUSTOWER': 'Telecom',
    # Indices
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


def _make_order_block_record(ob_id, is_bullish, found_idx, bos_idx, candles, target_mult):
    """Build a causal order-block record with institutional BOS relative volume."""
    ob_c = candles[found_idx]
    bos_c = candles[bos_idx]
    top_price = ob_c['high']
    bottom_price = ob_c['low']
    entry_z = top_price if is_bullish else bottom_price
    stop_price = bottom_price if is_bullish else top_price
    risk = max(abs(entry_z - stop_price), 0.05)
    midline = (top_price + bottom_price) / 2.0
    target = entry_z + (risk * target_mult) if is_bullish else entry_z - (risk * target_mult)
    prior_vols = [
        float(candles[k].get('volume', 0) or 0)
        for k in range(max(0, bos_idx - 10), bos_idx)
        if float(candles[k].get('volume', 0) or 0) > 0
    ]
    bos_vol = float(bos_c.get('volume', 0) or 0)
    bos_rvol = round(bos_vol / (sum(prior_vols) / len(prior_vols)), 2) if prior_vols and bos_vol > 0 else 1.0
    return {
        'id': ob_id,
        'is_bullish': is_bullish,
        'start_index': found_idx,
        'bos_index': bos_idx,
        'start_time': ob_c.get('timestamp', 0),
        'bos_time': bos_c.get('timestamp', 0),
        'bos_volume': round(bos_vol, 2),
        'bos_rvol': bos_rvol,
        'top': round(top_price, 2),
        'bottom': round(bottom_price, 2),
        'entry_z': round(entry_z, 2),
        'stop_price': round(stop_price, 2),
        'midline': round(midline, 2),
        'target_price': round(target, 2),
        'risk': round(risk, 2),
        'rr_ratio': target_mult,
        'is_mitigated': False,
        'is_broken': False,
        'retest_index': None,
        'last_retest_index': None,
        'state': 'IN_PLAY',
    }


def detect_order_blocks(candles, lookback=3, target_mult=2.0):
    """
    Strictly causal 5-minute Order Block detector (no look-ahead, no tail lag):
    - Confirms swing pivot at p_idx = i - lookback once `lookback` right-hand bars close
    - Requires body-close BOS with directional body (>= 45% of range) and >= 0.10 ATR clearance
    - Evaluates retests and invalidations strictly AFTER the BOS candle (`bos_index + 1`)
    """
    if len(candles) < max(10, 2 * lookback + 2):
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

    for i in range(2 * lookback, n):
        p_idx = i - lookback
        p_c = candles[p_idx]

        # Confirm Pivot High causally at bar i (all indices <= i)
        is_p_high = True
        for k in range(1, lookback + 1):
            if candles[p_idx - k]['high'] >= p_c['high'] or candles[p_idx + k]['high'] > p_c['high']:
                is_p_high = False
                break
        if is_p_high:
            last_high = p_c['high']
            last_high_idx = p_idx
            high_broken = False

        # Confirm Pivot Low causally at bar i (all indices <= i)
        is_p_low = True
        for k in range(1, lookback + 1):
            if candles[p_idx - k]['low'] <= p_c['low'] or candles[p_idx + k]['low'] < p_c['low']:
                is_p_low = False
                break
        if is_p_low:
            last_low = p_c['low']
            last_low_idx = p_idx
            low_broken = False

        curr_c = candles[i]
        bos_atr = calculate_atr(candles[max(0, i - 14):i + 1])
        curr_range = max(curr_c['high'] - curr_c['low'], 1e-6)
        curr_body_ratio = abs(curr_c['close'] - curr_c['open']) / curr_range

        # Bullish BOS Check on bar i (including the latest closed bar n - 1)
        if last_high is not None and not high_broken:
            if (
                curr_c['close'] > last_high
                and curr_c['close'] > curr_c['open']
                and (curr_c['close'] - last_high) >= 0.10 * bos_atr
                and curr_body_ratio >= 0.45
            ):
                high_broken = True
                found_idx = None
                search_limit = max(0, i - 15)
                for back in range(i - 1, search_limit - 1, -1):
                    if candles[back]['close'] < candles[back]['open']:
                        found_idx = back
                        break
                if found_idx is not None:
                    obs.append(_make_order_block_record(ob_id, True, found_idx, i, candles, target_mult))
                    ob_id += 1

        # Bearish BOS Check on bar i (including the latest closed bar n - 1)
        if last_low is not None and not low_broken:
            if (
                curr_c['close'] < last_low
                and curr_c['close'] < curr_c['open']
                and (last_low - curr_c['close']) >= 0.10 * bos_atr
                and curr_body_ratio >= 0.45
            ):
                low_broken = True
                found_idx = None
                search_limit = max(0, i - 15)
                for back in range(i - 1, search_limit - 1, -1):
                    if candles[back]['close'] > candles[back]['open']:
                        found_idx = back
                        break
                if found_idx is not None:
                    obs.append(_make_order_block_record(ob_id, False, found_idx, i, candles, target_mult))
                    ob_id += 1

    # Evaluate lifecycle strictly AFTER the BOS candle closes
    current_close = candles[-1]['close'] if candles else 0.0
    for ob in obs:
        scan_start = ob['bos_index'] + 1
        is_bull = ob['is_bullish']
        for k in range(scan_start, n):
            c_bar = candles[k]
            if is_bull:
                if c_bar['close'] < ob['stop_price']:
                    ob['is_broken'] = True
                    ob['state'] = 'BROKEN'
                    break
                elif c_bar['low'] <= ob['top'] and c_bar['close'] >= ob['bottom']:
                    if not ob['is_mitigated']:
                        ob['is_mitigated'] = True
                        ob['retest_index'] = k
                    ob['last_retest_index'] = k
            else:
                if c_bar['close'] > ob['stop_price']:
                    ob['is_broken'] = True
                    ob['state'] = 'BROKEN'
                    break
                elif c_bar['high'] >= ob['bottom'] and c_bar['close'] <= ob['top']:
                    if not ob['is_mitigated']:
                        ob['is_mitigated'] = True
                        ob['retest_index'] = k
                    ob['last_retest_index'] = k

        if not ob['is_broken']:
            if ob['is_mitigated']:
                ob['state'] = 'RETEST' if (ob['last_retest_index'] is not None and ob['last_retest_index'] >= n - 2) else 'MITIGATED'
            else:
                dist = abs(current_close - ob['entry_z'])
                ob['state'] = 'NEAR_ZONE' if dist <= (atr * 0.75) else 'IN_PLAY'

    valid_obs = [ob for ob in obs if not ob['is_broken']]
    return valid_obs


def _swing_pivots(candles):
    """Extract causal 2-bar high/low swing pivots from an OHLC candle list."""
    lows, highs = [], []
    for i in range(2, len(candles) - 2):
        c = candles[i]
        if (c['low'] <= candles[i - 1]['low'] and c['low'] <= candles[i - 2]['low'] and
                c['low'] <= candles[i + 1]['low'] and c['low'] <= candles[i + 2]['low']):
            lows.append(c['low'])
        if (c['high'] >= candles[i - 1]['high'] and c['high'] >= candles[i - 2]['high'] and
                c['high'] >= candles[i + 1]['high'] and c['high'] >= candles[i + 2]['high']):
            highs.append(c['high'])
    return lows, highs


def extract_structural_levels(candles, ob=None, is_bullish=True, ltp=None):
    """
    Computes spot-anchored multi-tier Support and Resistance levels (S1..S3, R1..R3):
    - Bullish Setup: S1..S3 strictly below spot/OB invalidation; R1..R3 strictly above spot
    - Bearish Setup: R1..R3 strictly above spot/OB invalidation; S1..S3 strictly below spot
    Uses both 5m pivots and 15m aggregated swing pivots so genuine overhead/underfoot S&R walls hold.
    """
    if not candles:
        return {'z': 0, 's1': 0, 's2': 0, 's3': 0, 'r1': 0, 'r2': 0, 'r3': 0, 'rr_ratio': 2.0}

    ref_spot = float(ltp) if ltp and float(ltp) > 0 else float(candles[-1]['close'])
    session_high = max(c['high'] for c in candles)
    session_low = min(c['low'] for c in candles)

    p_lows_5, p_highs_5 = _swing_pivots(candles)
    candles_15m = [
        {
            'high': max(c['high'] for c in candles[j:j + 3]),
            'low': min(c['low'] for c in candles[j:j + 3]),
            'open': candles[j]['open'],
            'close': candles[j + 2]['close'],
        }
        for j in range(0, len(candles) - 2, 3)
    ]
    p_lows_15, p_highs_15 = _swing_pivots(candles_15m) if len(candles_15m) >= 5 else ([], [])
    p_lows = sorted(set(p_lows_5 + p_lows_15))
    p_highs = sorted(set(p_highs_5 + p_highs_15))

    if is_bullish:
        entry_z = ob['entry_z'] if ob else ref_spot
        lows_below_spot = [p for p in p_lows if p < ref_spot * 0.9995]
        s1 = ob['stop_price'] if ob else (lows_below_spot[-1] if lows_below_spot else round(ref_spot * 0.99, 2))
        risk = max(abs(ref_spot - s1), ref_spot * 0.003, 0.5)

        lower_lows = [p for p in p_lows if p < s1]
        s2 = lower_lows[-1] if lower_lows else round(s1 - (risk * 0.8), 2)
        s3 = session_low if session_low < s2 else round(s2 - (risk * 0.8), 2)

        higher_highs = [p for p in p_highs if p > ref_spot * 1.0005]
        r1 = higher_highs[0] if higher_highs else (session_high if session_high > ref_spot * 1.0005 else round(ref_spot + (risk * 1.5), 2))
        r2 = higher_highs[1] if len(higher_highs) > 1 else (session_high if session_high > r1 else round(max(r1, ref_spot) + (risk * 1.2), 2))
        r3 = higher_highs[2] if len(higher_highs) > 2 else round(r2 + (risk * 1.5), 2)

        rr = round(abs(r2 - ref_spot) / max(risk, 0.1), 1)
        ahead_sr_pct = round((r1 - ref_spot) / ref_spot * 100.0, 2)
    else:
        entry_z = ob['entry_z'] if ob else ref_spot
        highs_above_spot = [p for p in p_highs if p > ref_spot * 1.0005]
        r1 = ob['stop_price'] if ob else (highs_above_spot[0] if highs_above_spot else round(ref_spot * 1.01, 2))
        risk = max(abs(r1 - ref_spot), ref_spot * 0.003, 0.5)

        higher_highs = [p for p in p_highs if p > r1]
        r2 = higher_highs[0] if higher_highs else round(r1 + (risk * 0.8), 2)
        r3 = session_high if session_high > r2 else round(r2 + (risk * 0.8), 2)

        lower_lows = sorted([p for p in p_lows if p < ref_spot * 0.9995], reverse=True)
        s1 = lower_lows[0] if lower_lows else (session_low if session_low < ref_spot * 0.9995 else round(ref_spot - (risk * 1.5), 2))
        s2 = lower_lows[1] if len(lower_lows) > 1 else (session_low if session_low < s1 else round(min(s1, ref_spot) - (risk * 1.2), 2))
        s3 = lower_lows[2] if len(lower_lows) > 2 else round(s2 - (risk * 1.5), 2)

        rr = round(abs(ref_spot - s2) / max(risk, 0.1), 1)
        ahead_sr_pct = round((ref_spot - s1) / ref_spot * 100.0, 2)

    return {
        'z': round(entry_z, 2),
        'anchor_spot': round(ref_spot, 2),
        's1': round(s1, 2),
        's2': round(s2, 2),
        's3': round(s3, 2),
        'r1': round(r1, 2),
        'r2': round(r2, 2),
        'r3': round(r3, 2),
        'risk': round(risk, 2),
        'ahead_sr_pct': ahead_sr_pct,
        'rr_ratio': max(1.5, rr)
    }


def evaluate_institutional_money_flow(candles, opt_type='CE', period=20):
    """
    Measure institutional accumulation/distribution pressure from closed OHLCV bars:
    - Chaikin Money Flow (CMF-20 and CMF-10) weighted toward closing position inside bar range
    - Last closed bar RVOL vs prior 10-bar mean volume
    - Directional vs opposing candle volume balance over last 10 bars
    """
    if not candles or len(candles) < 5:
        return {'available': False, 'cmf_20': 0.0, 'dir_cmf': 0.0, 'rvol_mean': 0.0, 'dir_vol_ratio': 1.0, 'flow_score': 0.0, 'institutional_aligned': False}

    sign = 1.0 if opt_type == 'CE' else -1.0

    def _cmf(window):
        mfv_sum, vol_sum = 0.0, 0.0
        for b in window:
            hi, lo, cl, vo = float(b['high']), float(b['low']), float(b['close']), max(0.0, float(b.get('volume', 0) or 0))
            if hi > lo and vo > 0:
                mfm = ((cl - lo) - (hi - cl)) / (hi - lo)
                mfv_sum += mfm * vo
            vol_sum += vo
        return (mfv_sum / vol_sum) if vol_sum > 0 else 0.0, vol_sum

    win20 = candles[-min(period, len(candles)):]
    cmf20, vol20 = _cmf(win20)
    cmf10, _ = _cmf(candles[-min(10, len(candles)):])
    if vol20 <= 0:
        return {'available': False, 'cmf_20': 0.0, 'dir_cmf': 0.0, 'rvol_mean': 0.0, 'dir_vol_ratio': 1.0, 'flow_score': 0.0, 'institutional_aligned': True}

    dir_cmf = sign * cmf20
    dir_cmf10 = sign * cmf10

    prior_vols = [float(b.get('volume', 0) or 0) for b in candles[-11:-1] if float(b.get('volume', 0) or 0) > 0]
    last_vol = float(candles[-1].get('volume', 0) or 0)
    rvol_mean = (last_vol / (sum(prior_vols) / len(prior_vols))) if prior_vols and sum(prior_vols) > 0 else 0.0

    dir_v, opp_v = 0.0, 0.0
    for b in candles[-min(10, len(candles)):]:
        vo = max(0.0, float(b.get('volume', 0) or 0))
        move = float(b['close']) - float(b['open'])
        if sign * move > 0:
            dir_v += vo
        elif sign * move < 0:
            opp_v += vo
    dir_vol_ratio = (dir_v / opp_v) if opp_v > 0 else (2.0 if dir_v > 0 else 1.0)

    cmf_pts = max(0.0, min(45.0, (dir_cmf / 0.35) * 45.0))
    rvol_pts = max(0.0, min(25.0, (rvol_mean / 2.5) * 25.0))
    dvr_pts = max(0.0, min(30.0, (dir_vol_ratio / 2.5) * 30.0))
    flow_score = round(cmf_pts + rvol_pts + dvr_pts, 1)

    return {
        'available': True,
        'cmf_20': round(cmf20, 4),
        'cmf_10': round(cmf10, 4),
        'dir_cmf': round(dir_cmf, 4),
        'dir_cmf_10': round(dir_cmf10, 4),
        'rvol_mean': round(rvol_mean, 2),
        'dir_vol_ratio': round(min(9.99, dir_vol_ratio), 2),
        'flow_score': flow_score,
        'institutional_aligned': bool(dir_cmf >= 0.08),
    }


def evaluate_post_orb_pullback_reversal(candles, opt_type='CE', max_bar_atr=1.65):
    """
    Validate post-ORB pullback-and-reversal price action symmetrically for CE and PE:
    - CE: Red pullback candle(s) followed by confirming Green reclaim/breakout candle
    - PE: Green pullback candle(s) followed by confirming Red breakdown candle
    - Rejects single-bar exhaustion climax candles exceeding `max_bar_atr` * ATR-14
    """
    if not candles or len(candles) < 5:
        return {'passed': False, 'pattern': 'INSUFFICIENT_BARS', 'reason': 'ORB_PULLBACK_INSUFFICIENT_BARS'}

    atr = calculate_atr(candles, 14)
    latest = candles[-1]
    ltp = float(latest['close'])
    if atr <= 0 or not math.isfinite(atr):
        atr = max(ltp * 0.005, 0.5)

    bar_range = max(0.0, float(latest['high']) - float(latest['low']))
    bar_atr = bar_range / atr
    if bar_atr > max_bar_atr:
        return {
            'passed': False,
            'pattern': 'CLIMAX_EXHAUSTION_BAR',
            'bar_atr': round(bar_atr, 2),
            'reason': f'ORB_CLIMAX_BAR_OVEREXTENDED ({bar_atr:.2f} ATR > {max_bar_atr:.2f})',
        }

    sign = 1.0 if opt_type == 'CE' else -1.0
    body = sign * (ltp - float(latest['open']))
    if body <= 0 or (bar_range > 0 and body / bar_range < 0.25):
        return {
            'passed': False,
            'pattern': 'NOT_DIRECTIONAL_REVERSAL',
            'bar_atr': round(bar_atr, 2),
            'reason': f'ORB_WAIT_FOR_CONFIRMING_{"GREEN" if opt_type == "CE" else "RED"}_CANDLE',
        }

    prev = candles[-2]
    close_pos = ((ltp - float(latest['low'])) if sign == 1 else (float(latest['high']) - ltp)) / bar_range if bar_range > 0 else 0.0
    # Pattern 1: Immediate Red -> Green (CE) or Green -> Red (PE) engulfing/reclaim of open or >=55% body recovery
    if sign * (float(prev['close']) - float(prev['open'])) < 0:
        prev_mid = (float(prev['open']) + float(prev['close'])) / 2.0
        if sign * (ltp - float(prev['open'])) > 0 or (sign * (ltp - prev_mid) > 0 and close_pos >= 0.65 and body / max(bar_range, 1e-6) >= 0.45):
            return {
                'passed': True,
                'pattern': 'RED_TO_GREEN_REVERSAL' if opt_type == 'CE' else 'GREEN_TO_RED_REVERSAL',
                'bar_atr': round(bar_atr, 2),
                'reason': 'OK',
            }

    # Pattern 2: 2-to-3 bar pullback coil whose pullback edge holds until latest closes cleanly beyond it
    for lag in (2, 3):
        pb_idx = -1 - lag
        if abs(pb_idx) <= len(candles):
            pb_bar = candles[pb_idx]
            if sign * (float(pb_bar['close']) - float(pb_bar['open'])) < 0:
                edge = float(pb_bar['high'] if sign == 1 else pb_bar['low'])
                coiled = all(sign * (float(candles[k]['close']) - edge) <= 0 for k in range(pb_idx + 1, -1))
                if coiled and sign * (ltp - edge) > 0:
                    return {
                        'passed': True,
                        'pattern': f'PULLBACK_COIL_{lag}BAR_BREAK',
                        'bar_atr': round(bar_atr, 2),
                        'reason': 'OK',
                    }

    return {
        'passed': False,
        'pattern': 'NO_PULLBACK_REVERSAL',
        'bar_atr': round(bar_atr, 2),
        'reason': f'ORB_NO_POST_PULLBACK_{"GREEN" if opt_type == "CE" else "RED"}_REVERSAL',
    }


def detect_pullback_structure_exit(candles, opt_type='CE'):
    """
    Detect Circle-2 structural exit when trend momentum breaks the recent horizontal pullback pivot:
    - CE: Red closed candle finishing strictly below the recent pullback support low
    - PE: Green closed candle finishing strictly above the recent pullback resistance high
    """
    if not candles or len(candles) < 4:
        return {'broken': False, 'reason': 'INSUFFICIENT_BARS'}
    latest = candles[-1]
    sign = 1.0 if opt_type == 'CE' else -1.0
    ltp = float(latest['close'])
    if sign * (ltp - float(latest['open'])) >= 0:
        return {'broken': False, 'reason': 'NO_COUNTER_TREND_CLOSE'}
    window = candles[max(0, len(candles) - 6):-1]
    opp_bars = [b for b in window if sign * (float(b['close']) - float(b['open'])) < 0]
    ref_bars = opp_bars if opp_bars else window[-3:]
    if not ref_bars:
        return {'broken': False, 'reason': 'NO_PULLBACK_REFERENCE'}
    line = min(float(b['low']) for b in ref_bars) if sign == 1 else max(float(b['high']) for b in ref_bars)
    broken = (ltp < line) if sign == 1 else (ltp > line)
    return {
        'broken': bool(broken),
        'support_line': round(line, 2),
        'close': round(ltp, 2),
        'reason': f'PULLBACK_STRUCTURE_BREAK(close={ltp:.2f},line={line:.2f})' if broken else 'STRUCTURE_INTACT',
    }


_flow_event_timestamps = {}


def get_stable_event_time(event_key: str, default_time: str) -> str:
    global _flow_event_timestamps
    if len(_flow_event_timestamps) > 1000:
        _flow_event_timestamps.clear()
    if event_key not in _flow_event_timestamps:
        _flow_event_timestamps[event_key] = default_time
    return _flow_event_timestamps[event_key]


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
    breadth_text = f'Institutional Breadth at {ratio}x Bullish Dominance · {bull_c} Advancing vs {bear_c} Declining'
    events.append({
        'id': 'flow-breadth',
        'time': get_stable_event_time(f'breadth:{ratio}:{bull_c}:{bear_c}', now_str),
        'symbol': 'NIFTY F&O',
        'type': 'BREADTH',
        'title': 'Market Breadth Dominance',
        'text': breadth_text,
        'tone': 'bull' if ratio >= 1.0 else 'bear',
        'price': None,
        'change_pct': None
    })

    # Sector flow event
    leading = breadth.get('leading_sectors', [])
    if leading:
        top_sec = leading[0]
        sec_name = top_sec.get('name', 'SECTOR')
        sec_chg = top_sec.get('change', 0)
        sec_cnt = top_sec.get('count', 0)
        sec_text = f'{sec_name} Sector Leading Flow (+{sec_chg}%) · {sec_cnt} constituents surging'
        events.append({
            'id': f'flow-sec-{sec_name}',
            'time': get_stable_event_time(f'sec:{sec_name}:{sec_chg}', now_str),
            'symbol': f'{sec_name} SECTOR',
            'type': 'SECTOR_FLOW',
            'title': f'{sec_name} Flow Expansion',
            'text': sec_text,
            'tone': 'bull' if sec_chg >= 0 else 'bear',
            'price': None,
            'change_pct': sec_chg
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
            retest_text = f'{sym} testing {"Demand" if is_b else "Supply"} Zone Z: ₹{ob["entry_z"]} · Stop: ₹{ob["stop_price"]} · Target: ₹{ob["target_price"]}'
            events.append({
                'id': f'flow-retest-{sym}',
                'time': get_stable_event_time(f'retest:{sym}:{ob.get("entry_z")}', now_str),
                'symbol': sym,
                'type': 'RETEST',
                'title': 'Demand Retest' if is_b else 'Supply Retest',
                'text': retest_text,
                'tone': 'bull' if is_b else 'bear',
                'price': ltp,
                'change_pct': chg
            })
        elif s.get('bull_score', 0) >= 3 and chg >= 2.0:
            bos_text = f'{sym} confirmed 5m BOS Breakout (+{chg}%) · S1: ₹{bl.get("s1")} · R1: ₹{bl.get("r1")} · R2: ₹{bl.get("r2")}'
            events.append({
                'id': f'flow-bos-{sym}',
                'time': get_stable_event_time(f'bos:{sym}:bull:{bl.get("r1")}', now_str),
                'symbol': sym,
                'type': 'BOS',
                'title': 'Bullish BOS Expansion',
                'text': bos_text,
                'tone': 'bull',
                'price': ltp,
                'change_pct': chg
            })
        elif s.get('bear_score', 0) >= 3 and chg <= -1.5:
            bos_text = f'{sym} confirmed 5m Supply Breakdown ({chg}%) · R1: ₹{br.get("r1")} · S1: ₹{br.get("s1")} · S2: ₹{br.get("s2")}'
            events.append({
                'id': f'flow-bos-{sym}',
                'time': get_stable_event_time(f'bos:{sym}:bear:{br.get("s1")}', now_str),
                'symbol': sym,
                'type': 'BOS',
                'title': 'Bearish BOS Breakdown',
                'text': bos_text,
                'tone': 'bear',
                'price': ltp,
                'change_pct': chg
            })

    # Add Target Reached events only when LTP genuinely reached the mapped target
    for s in evaluated:
        bl = s.get('bull_levels', {})
        ob_bull = s.get('active_bull')
        bull_target = ob_bull['target_price'] if ob_bull else bl.get('r1')
        if bull_target and s['ltp'] >= bull_target and s['change_pct'] > 0:
            tgt_text = f'{s["symbol"]} achieved Target ₹{bull_target} (LTP ₹{s["ltp"]}) · Next R2: ₹{bl.get("r2")}'
            events.append({
                'id': f'flow-target-{s["symbol"]}',
                'time': get_stable_event_time(f'target:{s["symbol"]}:{bull_target}', now_str),
                'symbol': s['symbol'],
                'type': 'TARGET_HIT',
                'title': 'Liquidity Target Hit',
                'text': tgt_text,
                'tone': 'bull',
                'price': s['ltp'],
                'change_pct': s['change_pct']
            })

    return events[:count]


def _latest_session_candles(candles):
    if not candles:
        return [], None
    last_ts = candles[-1].get('timestamp')
    if not last_ts:
        return candles, None
    try:
        last_day = datetime.fromtimestamp(float(last_ts), IST).date()
    except (TypeError, ValueError, OSError):
        return candles, None
    today_bars = []
    prev_close = None
    for c in candles:
        ts = c.get('timestamp')
        if not ts:
            continue
        bar_day = datetime.fromtimestamp(float(ts), IST).date()
        if bar_day < last_day:
            prev_close = float(c['close'])
        elif bar_day == last_day:
            today_bars.append(c)
    return (today_bars or candles), prev_close


def evaluate_symbol(symbol, data):
    """Evaluates a single instrument from snapshot telemetry."""
    candles = data.get('candles', [])
    if not candles or len(candles) < 5:
        return None

    session_candles, prev_day_close = _latest_session_candles(candles)
    ltp = float(candles[-1]['close'])
    analysis = data.get('analysis') or {}
    membership = analysis.get('scanner_membership') or {}
    ref_price = membership.get('previous_close') or prev_day_close or session_candles[0]['open']
    ref_price = float(ref_price) if ref_price else 0.0
    chg_pct = round(((ltp - ref_price) / ref_price) * 100.0, 2) if ref_price > 0 else 0.0

    # Current-session volume vs previous session
    session_vol = sum(c.get('volume', 0) for c in session_candles)
    prev_vol = membership.get('previous_session_volume') or (session_vol * 0.8)
    vol_ratio = (session_vol / prev_vol) if prev_vol > 0 else 1.0

    vwap = calculate_session_vwap(session_candles)
    vwap_diff_pct = round(((ltp - vwap) / vwap) * 100.0, 2) if vwap > 0 else 0.0

    # Detect Order Blocks over full candle history
    order_blocks = detect_order_blocks(candles)

    # Find most relevant active Bullish and Bearish OB
    bull_obs = [o for o in order_blocks if o['is_bullish']]
    bear_obs = [o for o in order_blocks if not o['is_bullish']]

    active_bull = bull_obs[-1] if bull_obs else None
    active_bear = bear_obs[-1] if bear_obs else None

    # Multi-tier S&R levels
    bull_levels = extract_structural_levels(candles, active_bull, is_bullish=True)
    bear_levels = extract_structural_levels(candles, active_bear, is_bullish=False)

    # Use authoritative multi-timeframe levels strictly ordered around LTP (supports < LTP < resistances)
    auth_levels = data.get('levels')
    if auth_levels:
        s_levels = sorted({
            float(l['price']) for l in auth_levels
            if l.get('price') is not None and float(l['price']) < ltp
            and (l.get('role') == 'DEMAND' or l.get('kind') in ('SUPPORT', 'SUPPORT_RESISTANCE'))
        }, reverse=True)
        r_levels = sorted({
            float(l['price']) for l in auth_levels
            if l.get('price') is not None and float(l['price']) > ltp
            and (l.get('role') == 'SUPPLY' or l.get('kind') in ('RESISTANCE', 'SUPPORT_RESISTANCE'))
        })
        ob_lvl = next((l for l in auth_levels if 'ORDER_BLOCK' in str(l.get('kind', ''))), None)
        if s_levels:
            bull_levels['s1'] = round(s_levels[0], 2)
            bull_levels['s2'] = round(s_levels[1], 2) if len(s_levels) > 1 else round(s_levels[0] * 0.99, 2)
            bull_levels['s3'] = round(s_levels[-1], 2)
            bear_levels['s1'] = round(s_levels[0], 2)
            bear_levels['s2'] = round(s_levels[1], 2) if len(s_levels) > 1 else round(s_levels[0] * 0.99, 2)
            bear_levels['s3'] = round(s_levels[-1], 2)
            if chg_pct >= 0:
                ob_z = float(ob_lvl['lower']) if (ob_lvl and ob_lvl.get('lower') is not None) else s_levels[0]
                bull_levels['z'] = round(ob_z if ob_z <= ltp else s_levels[0], 2)
        if r_levels:
            bull_levels['r1'] = round(r_levels[0], 2)
            bull_levels['r2'] = round(r_levels[1], 2) if len(r_levels) > 1 else round(r_levels[0] * 1.015, 2)
            bull_levels['r3'] = round(r_levels[-1], 2) if len(r_levels) > 2 else round(bull_levels['r2'] * 1.015, 2)
            bear_levels['r1'] = round(r_levels[0], 2)
            bear_levels['r2'] = round(r_levels[1], 2) if len(r_levels) > 1 else round(r_levels[0] * 1.015, 2)
            bear_levels['r3'] = round(r_levels[-1], 2) if len(r_levels) > 2 else round(bear_levels['r2'] * 1.015, 2)
            if chg_pct < 0:
                ob_z = float(ob_lvl['upper']) if (ob_lvl and ob_lvl.get('upper') is not None) else r_levels[0]
                bear_levels['z'] = round(ob_z if ob_z >= ltp else r_levels[0], 2)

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
    telemetry_path = root / 'stock_desk_telemetry.json'

    raw_symbols = {}
    snap_session = ''
    if snapshot_path.exists():
        try:
            data = json.loads(snapshot_path.read_text(encoding='utf-8'))
            snap_session = str(data.get('session') or '')
            raw_symbols = data.get('symbols', {})
        except Exception:
            raw_symbols = {}

    if telemetry_path.exists():
        try:
            telem = json.loads(telemetry_path.read_text(encoding='utf-8'))
            telem_session = str(telem.get('session') or '')
            telem_syms = telem.get('symbols') or {}
            if telem_syms and (not raw_symbols or telem_session > snap_session):
                raw_symbols = telem_syms
        except Exception:
            pass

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
            'candles': s['candles'][-150:],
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
