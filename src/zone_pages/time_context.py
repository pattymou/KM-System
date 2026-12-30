"""Server-owned business time shared by navigation and every zone answer."""
from __future__ import annotations
import json
import os
import re
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

BUSINESS_ZONE = ZoneInfo('Asia/Taipei')
PERIODS = ('上午', '下午', '晚上', '早上', '中午')


def business_periods():
    value = json.loads(os.getenv('KM_BUSINESS_PERIODS_JSON') or '{}')
    if not isinstance(value, dict) or set(value) - set(PERIODS): raise ValueError('KM_BUSINESS_PERIOD_POLICY_INVALID')
    for bounds in value.values():
        if (not isinstance(bounds, list) or len(bounds) != 2 or
            any(not isinstance(v,str) or not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',v) for v in bounds) or bounds[0] >= bounds[1]):
            raise ValueError('KM_BUSINESS_PERIOD_POLICY_INVALID')
    return value


def _parse_clock(hour_s: str, min_s: str | None, meridiem: str | None = None) -> time | None:
    try:
        h = int(hour_s)
        m = int(min_s or '0')
    except ValueError:
        return None
    if meridiem in {'下午', '晚上', 'pm', 'PM'} and 1 <= h <= 11:
        h += 12
    elif meridiem in {'中午'} and 1 <= h <= 11:
        h += 12
    elif meridiem in {'上午', '早上', 'am', 'AM'} and h == 12:
        h = 0
    if not (0 <= h <= 23 and 0 <= m <= 59):
        return None
    return time(h, m)


def _parse_explicit_time_range(question: str):
    """Parse explicit Taipei clock ranges like 09:00-17:00, 13:00~18:00, 上午9點到12點, 下午1點至5點."""
    m = re.search(
        r'(上午|早上|中午|下午|晚上)?\s*(\d{1,2})(?::(\d{2})|點(?:(\d{1,2})分?|半)?)\s*(?:到|至|~|～|-|—|–)\s*(上午|早上|中午|下午|晚上)?\s*(\d{1,2})(?::(\d{2})|點(?:(\d{1,2})分?|半)?)',
        question,
    )
    if not m:
        return None
    mer1, h1, col_m1, cn_m1, mer2, h2, col_m2, cn_m2 = m.groups()
    raw = m.group(0)
    # Handle "半" (30 minutes)
    if col_m1 is None and cn_m1 is None and re.search(r'^\s*(?:上午|早上|中午|下午|晚上)?\s*\d{1,2}點半', raw):
        m1 = '30'
    else:
        m1 = col_m1 or cn_m1 or '0'
    if col_m2 is None and cn_m2 is None and raw.rstrip().endswith('點半'):
        m2 = '30'
    else:
        m2 = col_m2 or cn_m2 or '0'
    t1 = _parse_clock(h1, m1, mer1)
    t2 = _parse_clock(h2, m2, mer2 or mer1)
    if t1 is None or t2 is None or t2 <= t1:
        return None
    return (t1, t2)


def _parse_single_date(text: str, today):
    m = re.fullmatch(r'(\d{4})[-/年](\d{1,2})[-/月](\d{1,2})日?', text.strip())
    if m:
        try:
            return datetime(*map(int, m.groups()), tzinfo=BUSINESS_ZONE).date()
        except ValueError:
            return None
    m2 = re.fullmatch(r'(\d{1,2})[/月](\d{1,2})日?', text.strip())
    if m2:
        month, day = map(int, m2.groups())
        for yr in (today.year, today.year + 1):
            try:
                cand = datetime(yr, month, day, tzinfo=BUSINESS_ZONE).date()
            except ValueError:
                return None
            if (today - cand).days <= 180:
                return cand
        return None
    return None


def time_context(question, *, now=None, periods=None, previous=None):
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None: raise ValueError('trusted clock must be timezone-aware')
    local = now.astimezone(BUSINESS_ZONE)
    today = local.date();start=end=None;text='';period=next((p for p in PERIODS if p in question),None)
    # 1. Explicit date range: YYYY-MM-DD 到 YYYY-MM-DD or M/D ~ M/D
    date_pat = r'(?:\d{4}[-/年]\d{1,2}[-/月]\d{1,2}日?|\d{1,2}[/月]\d{1,2}日?)'
    range_m = re.search(rf'(?<!\d)({date_pat})\s*(?:到|至|~|～|—|–|(?<=\d)\s*-\s*(?=\d{{4}}[-/年]|\d{{1,2}}[/月]))\s*({date_pat})(?!\d)', question)
    if range_m:
        d1 = _parse_single_date(range_m.group(1), today)
        d2 = _parse_single_date(range_m.group(2), today)
        if d1 and d2 and d2 >= d1:
            start, end, text = d1, d2 + timedelta(days=1), range_m.group(0)
    # 2. Single explicit YYYY-MM-DD / YYYY/MM/DD / YYYY年M月D日
    if start is None:
        explicit=re.search(r'(?<!\d)(\d{4})[-/年](\d{1,2})[-/月](\d{1,2})日?',question)
        if explicit:
            try: start=datetime(*map(int,explicit.groups()),tzinfo=BUSINESS_ZONE).date();text=explicit[0]
            except ValueError: pass
    # 3. Single explicit M月D日 or M/D (avoid matching ratios/model strings)
    if start is None:
        md = re.search(r'(?<![A-Za-z0-9/])(\d{1,2})月(\d{1,2})日?(?!\d)', question) or re.search(r'(?<![A-Za-z0-9/.-])(\d{1,2})/(\d{1,2})(?![A-Za-z0-9/.-])', question)
        if md:
            cand = _parse_single_date(md.group(0), today)
            if cand is not None:
                start, text = cand, md.group(0)
    # 4. Specific Chinese weekday (本週一 / 下週三 / 這週五)
    if start is None:
        wd_map = {'一': 0, '二': 1, '三': 2, '四': 3, '五': 4, '六': 5, '日': 6, '天': 6}
        wd_m = re.search(r'(下週|下周|本週|本周|這週|這周|上週|上周)([一二三四五六日天])', question)
        if wd_m:
            wk_offset = 1 if wd_m.group(1) in {'下週', '下周'} else -1 if wd_m.group(1) in {'上週', '上周'} else 0
            week_mon = today - timedelta(days=today.weekday()) + timedelta(weeks=wk_offset)
            start = week_mon + timedelta(days=wd_map[wd_m.group(2)])
            text = wd_m.group(0)
    # 5. Relative single day
    if start is None:
        relative=next(((word,days) for word,days in [('後天',2),('明天',1),('昨天',-1),('今天',0),('tomorrow',1),('yesterday',-1),('today',0)] if word in question.casefold()),None)
        if relative: text=relative[0];start=today+timedelta(days=relative[1])
    if start is not None and end is None: end=start+timedelta(days=1)
    elif start is None:
        week=next(((w,n) for w,n in [('下週',1),('下周',1),('上週',-1),('上周',-1),('本週',0),('本周',0),('這週',0)] if w in question),None)
        if week:
            text=week[0];start=today-timedelta(days=today.weekday())+timedelta(weeks=week[1]);end=start+timedelta(days=7)
        elif re.search(r'下個月|下月',question):
            text='下個月';start=(today.replace(day=28)+timedelta(days=4)).replace(day=1);end=(start.replace(day=28)+timedelta(days=4)).replace(day=1)
    inherited=False
    if start is None and previous and previous.get('timezone')=='Asia/Taipei' and previous.get('date_start'):
        # Only the reauthorized, server-stored previous result may be supplied here.
        start=datetime.fromisoformat(previous['date_start']).date();end=datetime.fromisoformat(previous['date_end_exclusive']).date()
        text=previous.get('relative_text','');period=period or previous.get('period');inherited=True
    explicit_clock = _parse_explicit_time_range(question)
    if explicit_clock and start is None:
        start, end, text = today, today + timedelta(days=1), '今天'
    bounds=(business_periods() if periods is None else periods).get(period) if period else None
    lo=hi=None
    if start and explicit_clock:
        if (end - start).days == 1:
            lo = datetime.combine(start, explicit_clock[0], BUSINESS_ZONE)
            hi = datetime.combine(start, explicit_clock[1], BUSINESS_ZONE)
        else:
            lo = datetime.combine(start, explicit_clock[0], BUSINESS_ZONE)
            hi = datetime.combine(end - timedelta(days=1), explicit_clock[1], BUSINESS_ZONE)
    elif start and (not period or bounds):
        lo=datetime.combine(start,time.fromisoformat(bounds[0]) if bounds else time.min,BUSINESS_ZONE)
        hi=datetime.combine(start,time.fromisoformat(bounds[1]),BUSINESS_ZONE) if bounds else datetime.combine(end,time.min,BUSINESS_ZONE)
        # A repeated period over several days needs explicit dates before an API can use one contiguous range.
        if period and (end-start).days>1:lo=hi=None
    return {'timezone':'Asia/Taipei','now':local.isoformat(),'query_started_at':now.astimezone(timezone.utc).isoformat(),
            'query_finished_at':None,'relative_text':text,'period':period,'date_start':start.isoformat() if start else None,
            'date_end_exclusive':end.isoformat() if end else None,'query_start_utc':lo.astimezone(timezone.utc).isoformat() if lo else None,
            'query_end_utc':hi.astimezone(timezone.utc).isoformat() if hi else None,
            'period_resolved':(not period or bool(lo)) if not explicit_clock else bool(lo),'inherited_from_previous':inherited}


def finish_context(value, now=None):
    return {**value,'query_finished_at':(now or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat()}
