import streamlit as st
import pandas as pd
import numpy as np
import yfinance as yf
import requests
import plotly.graph_objects as go
from plotly.subplots import make_subplots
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

@st.cache_data(ttl=1800,show_spinner=False)
def chart_history(symbol,period,interval):
    return yf.Ticker(symbol).history(period=period,interval=interval,auto_adjust=True,prepost=False)

def trading_chart(symbol):
    st.subheader(f'{symbol} | Trading terminal')
    tf=st.radio('Chart range',['1D','5D','1M','3M','6M','1Y'],horizontal=True,key='chart_tf')
    period,interval={'1D':('5d','5m'),'5D':('5d','15m'),'1M':('1mo','1h'),'3M':('1y','1d'),'6M':('2y','1d'),'1Y':('2y','1d')}[tf]
    overlays=st.multiselect('Overlays',['EMA 9','EMA 21','SMA 50','SMA 200','VWAP'],default=['EMA 9','EMA 21','VWAP'] if interval!='1d' else ['SMA 50','SMA 200'],key='overlays')
    style=st.radio('Price style',['Candles','Line'],horizontal=True)
    try:
        h=chart_history(symbol,period,interval).dropna(subset=['Close']).copy()
        if len(h)<22: raise ValueError('Insufficient bars')
        if h.index.tz is not None: h.index=h.index.tz_convert(CT)
        c=h.Close
        for n in [9,21]: h[f'EMA {n}']=c.ewm(span=n,adjust=False).mean()
        for n in [50,200]: h[f'SMA {n}']=c.rolling(n).mean()
        if interval!='1d':
            day=h.index.date; h['VWAP']=(((h.High+h.Low+c)/3*h.Volume).groupby(day).cumsum()/h.Volume.groupby(day).cumsum().replace(0,np.nan))
        d=c.diff(); u=d.clip(lower=0).ewm(alpha=1/14,adjust=False,min_periods=14).mean(); v=(-d.clip(upper=0)).ewm(alpha=1/14,adjust=False,min_periods=14).mean(); h['RSI']=100-100/(1+u/v)
        h['MACD']=c.ewm(span=12,adjust=False).mean()-c.ewm(span=26,adjust=False).mean(); h['Signal']=h.MACD.ewm(span=9,adjust=False).mean()
        if tf=='1D': h=h[h.index.date==h.index[-1].date()]
        elif interval=='1d': h=h.tail({'3M':63,'6M':126,'1Y':252}[tf])
        fig=make_subplots(rows=4,cols=1,shared_xaxes=True,vertical_spacing=.035,row_heights=[.58,.14,.14,.14])
        x=h.index.strftime('%Y-%m-%d %H:%M' if interval!='1d' else '%Y-%m-%d')
        if style=='Candles': fig.add_trace(go.Candlestick(x=x,open=h.Open,high=h.High,low=h.Low,close=h.Close,name='Price'),row=1,col=1)
        else: fig.add_trace(go.Scatter(x=x,y=h.Close,name='Price'),row=1,col=1)
        for name in overlays:
            if name in h: fig.add_trace(go.Scatter(x=x,y=h[name],name=name,mode='lines'),row=1,col=1)
        fig.add_trace(go.Bar(x=x,y=h.Volume,name='Volume',marker_color=np.where(h.Close>=h.Open,'#22c55e','#ef4444')),row=2,col=1)
        fig.add_trace(go.Scatter(x=x,y=h.RSI,name='RSI 14'),row=3,col=1); fig.add_hline(y=70,row=3,col=1,line_dash='dot'); fig.add_hline(y=30,row=3,col=1,line_dash='dot')
        fig.add_trace(go.Scatter(x=x,y=h.MACD,name='MACD'),row=4,col=1); fig.add_trace(go.Scatter(x=x,y=h.Signal,name='Signal'),row=4,col=1)
        fig.update_xaxes(type='category',nticks=8,showspikes=True,spikemode='across'); fig.update_layout(height=800,template='plotly_dark',xaxis_rangeslider_visible=False,hovermode='x unified',margin=dict(l=10,r=10,t=20,b=10),legend=dict(orientation='h'))
        st.plotly_chart(fig,use_container_width=True,key='main_chart'); st.caption(f'Latest displayed bar: {h.index[-1]} CT; may be incomplete or delayed. Moving averages are in chart bars, not days unless daily. VWAP resets each CT date.')
    except Exception as e: st.warning(f'Chart unavailable: {e}')

def directional(symbol,rows,budget,now):
    st.subheader('Call / put contract research')
    if symbol.endswith('-USD') or symbol not in rows: st.info('Equity options or underlying data unavailable.'); return
    r=rows[symbol]; spot=r['Price']; bull=spot>r['50 DMA'] and r['RSI']>50; bear=spot<r['50 DMA'] and r['RSI']<50
    st.write('Daily bias: '+('Bullish' if bull else 'Bearish' if bear else 'Mixed / wait'))
    st.caption('Daily bias is a heuristic, not a forecast. Confirm with current session VWAP and opening range; do not enter solely on this signal.')
    st.write(f"Call trigger: break and hold above prior high ${r['Prior high']:.2f} and session VWAP. Put trigger: break and hold below prior low ${r['Prior low']:.2f} and session VWAP.")
    try:
        ex=[e for e in expiries(symbol) if 0<=(pd.Timestamp(e).date()-now.date()).days<=14]
        if not ex: st.info('No expirations returned'); return
        ex.sort(key=lambda e:(not 3<=(pd.Timestamp(e).date()-now.date()).days<=14,e))
        exp=st.selectbox('Directional expiration',ex,key='direction_exp'); dte=(pd.Timestamp(exp).date()-now.date()).days
        if dte<3: st.warning('Short expiration: elevated gamma and time-decay risk.')
        calls,puts=chain(symbol,exp)
        for side,frame in [('Call',calls),('Put',puts)]:
            st.markdown(f'**{side} candidates — {exp}**')
            f=frame.copy(); f['Cost $']=f.ask*100; f['Spread %']=100*(f.ask-f.bid)/((f.ask+f.bid)/2).replace(0,np.nan); f['Distance %']=100*(f.strike/spot-1).abs(); f['Break-even']=f.strike+(f.ask if side=='Call' else -f.ask); f['Move to BE %']=100*(f['Break-even']/spot-1); f['IV %']=100*f.impliedVolatility
            f=f[(f.bid>0)&(f.ask>=f.bid)&(f['Cost $']<=budget)&(f['Distance %']<=3)&(f['Spread %']<=10)&(f.openInterest.fillna(0)>=100)].copy()
            f['Rank score']=f['Distance %']+f['Spread %']/2
            f=f.sort_values(['Rank score','openInterest'],ascending=[True,False]).head(5)
            if f.empty: st.info('No contract passes budget, near-ATM and liquidity screens.'); continue
            st.dataframe(f[['strike','bid','ask','Cost $','Break-even','Move to BE %','IV %','Spread %','openInterest','volume','lastTradeDate']].round(2),hide_index=True)
        st.caption('Ranking favors near-ATM strikes and tight spreads, not probability of profit. One contract; ask-based costs exclude fees. Quotes have no reliable timestamp. Verify in Robinhood. Full premium at risk.')
    except Exception as e: st.warning(f'Directional chain unavailable: {e}')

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
        trading_chart(symbol)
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
        directional(symbol,rows,budget,now)
        st.divider()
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
