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


def time_context(question, *, now=None, periods=None, previous=None):
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None: raise ValueError('trusted clock must be timezone-aware')
    local = now.astimezone(BUSINESS_ZONE)
    today = local.date();start=end=None;text='';period=next((p for p in PERIODS if p in question),None)
    explicit=re.search(r'(?<!\d)(\d{4})[-/年](\d{1,2})[-/月](\d{1,2})日?',question)
    if explicit:
        try: start=datetime(*map(int,explicit.groups()),tzinfo=BUSINESS_ZONE).date();text=explicit[0]
        except ValueError: pass
    if start is None:
        relative=next(((word,days) for word,days in [('後天',2),('明天',1),('昨天',-1),('今天',0),('tomorrow',1),('yesterday',-1),('today',0)] if word in question.casefold()),None)
        if relative: text=relative[0];start=today+timedelta(days=relative[1])
    if start is not None: end=start+timedelta(days=1)
    else:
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
    bounds=(business_periods() if periods is None else periods).get(period) if period else None
    lo=hi=None
    if start and (not period or bounds):
        lo=datetime.combine(start,time.fromisoformat(bounds[0]) if bounds else time.min,BUSINESS_ZONE)
        hi=datetime.combine(start,time.fromisoformat(bounds[1]),BUSINESS_ZONE) if bounds else datetime.combine(end,time.min,BUSINESS_ZONE)
        # A repeated period over several days needs explicit dates before an API can use one contiguous range.
        if period and (end-start).days>1:lo=hi=None
    return {'timezone':'Asia/Taipei','now':local.isoformat(),'query_started_at':now.astimezone(timezone.utc).isoformat(),
            'query_finished_at':None,'relative_text':text,'period':period,'date_start':start.isoformat() if start else None,
            'date_end_exclusive':end.isoformat() if end else None,'query_start_utc':lo.astimezone(timezone.utc).isoformat() if lo else None,
            'query_end_utc':hi.astimezone(timezone.utc).isoformat() if hi else None,
            'period_resolved':not period or bool(lo),'inherited_from_previous':inherited}


def finish_context(value, now=None):
    return {**value,'query_finished_at':(now or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat()}
