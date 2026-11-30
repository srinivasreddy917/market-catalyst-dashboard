import streamlit as st
import pandas as pd
import numpy as np
import yfinance as yf
import requests
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from concurrent.futures import ThreadPoolExecutor

st.set_page_config(page_title='Market Catalyst Dashboard',layout='wide')
CT=ZoneInfo('America/Chicago')
SYMBOLS='QQQ SPY SMH AMD NVDA AVGO MU TSM INTC META MSFT AAPL AMZN GOOGL TSLA MSTR COIN BTC-USD ETH-USD'.split()
@st.cache_data(ttl=1800,show_spinner=False)
def prices():
    return yf.download(SYMBOLS,period='1y',auto_adjust=True,group_by='ticker',threads=True,progress=False)
@st.cache_data(ttl=1800,show_spinner=False)
def intraday(symbol):
    return yf.Ticker(symbol).history(period='5d',interval='5m',prepost=False)
@st.cache_data(ttl=1800,show_spinner=False)
def chain(symbol,expiry):
    c=yf.Ticker(symbol).option_chain(expiry)
    return c.calls,c.puts
@st.cache_data(ttl=1800,show_spinner=False)
def expiries(symbol): return yf.Ticker(symbol).options
@st.cache_data(ttl=1800,show_spinner=False)
def company(symbol):
    t=yf.Ticker(symbol)
    try: cal=t.calendar
    except Exception: cal={}
    try: news=t.news
    except Exception: news=[]
    return cal,news
@st.cache_data(ttl=1800,show_spinner=False)
def economic():
    # Public weekly calendar feed; third-party availability and coverage vary.
    r=requests.get('https://nfs.faireconomy.media/ff_calendar_thisweek.json',timeout=15); r.raise_for_status()
    d=pd.DataFrame(r.json()); d=d[d.country.eq('USD')].copy()
    d['CT']=pd.to_datetime(d.date,utc=True,errors='coerce').dt.tz_convert(CT)
    return d[['CT','title','impact','forecast','previous']].sort_values('CT')

def metrics(h):
    h=h.dropna(subset=['Close']); c=h.Close; delta=c.diff(); up=delta.clip(lower=0).ewm(alpha=1/14,adjust=False,min_periods=14).mean(); down=(-delta.clip(upper=0)).ewm(alpha=1/14,adjust=False,min_periods=14).mean(); rsi=100-100/(1+up/down)
    tr=pd.concat([h.High-h.Low,(h.High-c.shift()).abs(),(h.Low-c.shift()).abs()],axis=1).max(axis=1)
    sma=c.rolling(200).mean().iloc[-1]
    return {'Price':c.iloc[-1],'Change %':c.pct_change().iloc[-1]*100,'50 DMA':c.rolling(50).mean().iloc[-1],'200 DMA':sma,'Distance %':(c.iloc[-1]/sma-1)*100,'RSI':rsi.iloc[-1],'ATR':tr.ewm(alpha=1/14,adjust=False,min_periods=14).mean().iloc[-1],'20d realized vol %':c.pct_change().rolling(20).std().iloc[-1]*np.sqrt(252)*100,'Prior high':h.High.iloc[-2],'Prior low':h.Low.iloc[-2],'Bar date':str(h.index[-1].date())}

st.title('Market Catalyst Dashboard')
st.caption('Robinhood • Moderate risk • 0–14 DTE • Central Time • Research only')
budget=st.sidebar.slider('Maximum total premium ($)',500,1000,1000,50)
symbol=st.sidebar.selectbox('Focus ticker',SYMBOLS)
if st.sidebar.button('Refresh now'): st.cache_data.clear(); st.rerun()
st.sidebar.caption('Automatic refresh every 30 minutes while connected. Quotes may be delayed. No Robinhood connection or order execution.')
@st.fragment(run_every='30m')
def dashboard():
    now=datetime.now(CT); st.caption('Dashboard rendered '+now.strftime('%Y-%m-%d %H:%M:%S %Z')+' | Data cache: 30 minutes; source timestamps may differ.')
    rows={}
    try:
        data=prices()
        for s in SYMBOLS:
            try: rows[s]=metrics(data[s])
            except Exception: pass
    except Exception as e: st.error(f'Price feed unavailable: {e}')
    tabs=st.tabs(['Overview','Events & earnings','Technicals & day trading','Options','Crypto','News','Calculator'])
    df=pd.DataFrame.from_dict(rows,orient='index').round(2)
    with tabs[0]:
        if not df.empty:
            cols=st.columns(4)
            for col,s in zip(cols,['QQQ','AMD','TSLA','META']):
                if s in rows: col.metric(s,f"${rows[s]['Price']:.2f}",f"{rows[s]['Change %']:.2f}%")
            st.dataframe(df,use_container_width=True)
        st.caption('Yahoo Finance daily adjusted bars; latest bar may be incomplete during trading. Missing symbols: '+', '.join(set(SYMBOLS)-set(rows)))
    with tabs[1]:
        st.subheader('Economic catalysts')
        horizon=st.radio('Lookahead',[7,30],horizontal=True)
        try:
            ev=economic(); st.dataframe(ev[(ev.CT>=now)&(ev.CT<=now+timedelta(days=horizon))],hide_index=True)
            st.warning('Free feed covers this week only; later dates are not automatically covered. Empty results do not mean no events.')
        except Exception as e: st.warning(f'Calendar feed unavailable: {e}')
        st.markdown('[Federal Reserve calendar](https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm) · [BLS release calendar](https://www.bls.gov/schedule/) · [BEA release schedule](https://www.bea.gov/news/schedule)')
        st.subheader('Earnings dates — provider estimates, verify with issuer')
        def get_cal(s):
            try:
                cal,_=company(s); return [(s,str(d)) for d in (cal.get('Earnings Date',[]) if isinstance(cal,dict) else []) if now.date()<=pd.Timestamp(d).date()<=now.date()+timedelta(days=horizon)]
            except Exception: return []
        with ThreadPoolExecutor(max_workers=4) as pool: dates=[r for group in pool.map(get_cal,[s for s in SYMBOLS if s not in ['QQQ','SPY','SMH','BTC-USD','ETH-USD']]) for r in group]
        st.dataframe(pd.DataFrame(dates,columns=['Ticker','Estimated date']),hide_index=True)
        st.caption('Missing dates are unknown, not evidence of no earnings. Session timing is not verified.')
    with tabs[2]:
        st.dataframe(df,use_container_width=True)
        try:
            h=intraday(symbol).dropna(); h.index=h.index.tz_convert(CT); day=h[h.index.date==h.index[-1].date()].copy()
            if symbol not in ['BTC-USD','ETH-USD']: day=day.between_time('08:30','14:59')
            if day.empty: raise ValueError('No session bars')
            day['VWAP']=((day.High+day.Low+day.Close)/3*day.Volume).cumsum()/day.Volume.cumsum().replace(0,np.nan)
            st.line_chart(day[['Close','VWAP']]); st.caption(f'Latest 5-minute bar: {day.index[-1]} (may be delayed or incomplete)')
            if symbol not in ['BTC-USD','ETH-USD'] and len(day)>=4 and day.index[0].strftime('%H:%M')=='08:30':
                hi=day.High.iloc[:3].max(); lo=day.Low.iloc[:3].min(); st.write(f'15-minute opening range: ${lo:.2f} – ${hi:.2f}')
                st.write('Call research: confirmed break above range and VWAP with volume. Put research: confirmed break below range and VWAP. Otherwise wait.')
            else: st.info('Equity opening range unavailable or not applicable.')
        except Exception as e: st.warning(f'Intraday data unavailable: {e}')
    with tabs[3]:
        st.subheader('Near-ATM long straddle screener')
        st.caption('Select a catalyst date; contracts must expire on or after it. Verify exact event time, especially after-close releases.')
        catalyst=st.date_input('Catalyst date',now.date(),key='catalyst'); after=st.checkbox('Catalyst occurs after market close')
        if symbol.endswith('-USD'): st.info('Equity options chain not applicable.')
        elif symbol not in rows: st.warning('Underlying quote unavailable.')
        else:
            try:
                ex=[e for e in expiries(symbol) if 0<=(pd.Timestamp(e).date()-now.date()).days<=14 and (pd.Timestamp(e).date()>catalyst if after else pd.Timestamp(e).date()>=catalyst)]
                if not ex: st.info('No matching expirations returned.')
                else:
                    exp=st.selectbox('Expiration',ex); calls,puts=chain(symbol,exp); m=calls.merge(puts,on='strike',suffixes=('_call','_put')); spot=rows[symbol]['Price']; m=m.assign(distance=(m.strike/spot-1).abs()).sort_values('distance').head(3)
                    m['Debit $']=100*(m.ask_call+m.ask_put); m['Lower BE']=m.strike-m['Debit $']/100; m['Upper BE']=m.strike+m['Debit $']/100; m['Required move %']=m['Debit $']/m.strike
                    for leg in ['call','put']:
                        mid=(m[f'ask_{leg}']+m[f'bid_{leg}'])/2; m[f'Spread % {leg}']=100*(m[f'ask_{leg}']-m[f'bid_{leg}'])/mid.replace(0,np.nan)
                    valid=(m.ask_call>0)&(m.ask_put>0)&(m.bid_call>0)&(m.bid_put>0)&(m.ask_call>=m.bid_call)&(m.ask_put>=m.bid_put)&(m['Debit $']<=budget)&(m.distance<=.02)
                    m['Screen']=np.where(valid,'Budget candidate — verify','Skip / incomplete')
                    fields=['strike','bid_call','ask_call','bid_put','ask_put','Debit $','Lower BE','Upper BE','Required move %','impliedVolatility_call','impliedVolatility_put','openInterest_call','openInterest_put','volume_call','volume_put','Spread % call','Spread % put','lastTradeDate_call','lastTradeDate_put','Screen']
                    st.dataframe(m[fields].round(3),hide_index=True); st.warning('Ask-based estimate excludes fees. Quote timestamps unavailable; last trade timestamps are not quote timestamps. IV is decimal. Prefer spreads below 5% and active open interest. 0DTE is extreme risk. Full debit can be lost; IV crush and theta can hurt even after a price move.')
            except Exception as e: st.warning(f'Options feed unavailable: {e}')
    with tabs[4]: st.dataframe(df.reindex(['BTC-USD','ETH-USD','MSTR','COIN']),use_container_width=True)
    with tabs[5]:
        st.subheader(f'Latest available headlines: {symbol}')
        try:
            _,news=company(symbol)
            for item in news[:15]:
                c=item.get('content',item); title=c.get('title','Untitled'); url=(c.get('canonicalUrl') or {}).get('url') or c.get('link'); st.write(title); st.caption(str(c.get('pubDate',c.get('providerPublishTime','Time unavailable'))));
                if url and url.startswith(('https://','http://')): st.markdown(f'[Read source]({url})')
            if not news: st.info('No headlines returned.')
        except Exception as e: st.warning(f'News unavailable: {e}')
        st.caption('Headlines are not independently verified or classified as material alerts.')
    with tabs[6]:
        k=st.number_input('Strike',min_value=0.01,value=200.0); c=st.number_input('Call premium per share',min_value=0.0,value=4.25); p=st.number_input('Put premium per share',min_value=0.0,value=3.75); debit=(c+p)*100
        st.metric('Maximum loss / debit',f'${debit:,.2f}'); st.write(f'Expiration break-evens: ${k-c-p:.2f} / ${k+c+p:.2f} (lower unreachable if negative)'); st.write('Within budget' if debit<=budget else 'Over budget'); x=np.linspace(max(0,k*.8),k*1.2,101); st.line_chart(pd.DataFrame({'P/L at expiration':(abs(x-k)-c-p)*100},index=x)); st.caption('One standard 100-share straddle, excluding fees. Not a pre-expiration P/L estimate.')
dashboard()
