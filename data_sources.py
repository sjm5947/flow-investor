from datetime import datetime, timedelta
from functools import lru_cache
import pandas as pd
import yfinance as yf
import feedparser

DATA_NOTES = [
    "한국 주가·수급: pykrx를 통한 KRX 공개 데이터 조회. 네트워크/거래소 정책에 따라 조회 실패 또는 지연될 수 있습니다.",
    "한국 섹터 수급: 대표 종목 바스켓 합산 방식이며 공식 KRX 섹터별 순매수 통계가 아닙니다.",
    "미국 섹터: 대표 ETF(SPY, XLK 등) 가격·거래량 기반 참고 지표입니다. ETF 자금 순유입액 및 투자자별 매매 데이터가 아닙니다.",
    "뉴스: Google News RSS 검색 결과. 기사 원문과 발행 시각은 각 매체에서 확인해야 합니다.",
    "재무 스크리닝: Yahoo Finance 공개 필드에 의존하며 종목별 결측·정의 차이가 있을 수 있습니다."
]

KR_SECTORS = {
    "반도체": ["000660", "000990", "005930", "042700"],
    "방산": ["012450", "079550", "047810", "272210"],
    "조선": ["010140", "009 reconstruct", "042660", "329180"],
    "2차전지": ["373220", "006400", "051910", "003670"],
    "바이오": ["207940", "068270", "000100", "196170"],
    "자동차": ["005380", "000270", "012330", " 현대"],
    "금융": ["105560", "055550", "086790", "000810"],
}
# Clean starter tickers (KRX common shares)
KR_SECTORS = {
    "반도체": ["000660", "000990", "005930", "042700"],
    "방산": ["012450", "079550", "047810", "272210"],
    "조선": ["010140", "042660", "329180", "010620"],
    "2차전지": ["373220", "006400", "051910", "003670"],
    "바이오": ["207940", "068270", "000100", "196170"],
    "자동차": ["005380", "000270", "012330", "000270"],
    "금융": ["105560", "055550", "086790", "000810"],
}
KR_SECTORS["자동차"] = ["005380", "000270", "012330", "000270"]

US_ETFS = {
    "기술": "XLK", "반도체": "SOXX", "방산·항공우주": "ITA",
    "금융": "XLF", "에너지": "XLE", "헬스케어": "XLV",
    "산업재": "XLI", "소비재": "XLY", "필수소비재": "XLP",
    "부동산": "XLRE", "소재": "XLB", "유틸리티": "XLU"
}
US_CANDIDATES = ["RKLB", "RDW", "ASTS", "PL", "IONQ", "CRDO", "HIMS", "SOFI", "NU", "JOBY"]
KR_CANDIDATES = ["042700.KS", "012450.KS", "000660.KS", "196170.KQ", "373220.KS", "010140.KS", "005380.KS"]

def _last_business_dates():
    end = datetime.now().date()
    start = end - timedelta(days=12)
    return start.strftime("%Y%m%d"), end.strftime("%Y%m%d")

def get_kr_sector_flows():
    import requests
    from io import StringIO
    from concurrent.futures import ThreadPoolExecutor
    def fetch(ticker):
        try:
            r = requests.get('https://finance.naver.com/item/frgn.naver', params={'code':ticker,'page':1}, headers={'User-Agent':'Mozilla/5.0'}, timeout=10)
            r.raise_for_status()
            for t in pd.read_html(StringIO(r.content.decode('euc-kr', errors='replace'))):
                if t.shape[1] != 9: continue
                t.columns=['date','close','change','pct','volume','institution','foreign','holding','ratio']
                t['date']=pd.to_datetime(t['date'],format='%Y.%m.%d',errors='coerce')
                for c in ['close','institution','foreign']:
                    t[c]=pd.to_numeric(t[c].astype(str).str.replace(',','',regex=False),errors='coerce')
                t=t.dropna(subset=['date','close','institution','foreign']).drop_duplicates('date').sort_values('date')
                if not t.empty: return ticker,t,None
            raise ValueError('수급 표 없음')
        except Exception as e: return ticker,None,str(e)
    tickers=sorted({t for ts in KR_SECTORS.values() for t in ts})
    with ThreadPoolExecutor(max_workers=3) as pool: results=list(pool.map(fetch,tickers))
    data={k:t for k,t,e in results if t is not None}
    errors={k:e for k,t,e in results if e}
    rows=[]
    if data:
        day=max(t.date.max() for t in data.values())
        for sector,ts in KR_SECTORS.items():
            ts=set(ts); valid=[data[k].set_index('date') for k in ts if k in data and day in set(data[k].date)]
            if not valid: continue
            row={'섹터':sector,'기준일':str(day.date()),'조회 종목':f'{len(valid)}/{len(ts)}'}
            for label,col in [('외국인','foreign'),('기관합계','institution')]:
                row[label]=sum(t.loc[day,col]*t.loc[day,'close'] for t in valid)/1e8
                common=set.intersection(*(set(t.index) for t in valid))
                dates=sorted(d for d in common if d<=day)[-5:]
                row[label+' 5일']=sum((t.loc[dates,col]*t.loc[dates,'close']).sum() for t in valid)/1e8 if len(dates)==5 else None
            rows.append(row)
    out=pd.DataFrame(rows); out.attrs['errors']=errors; return out

def get_kr_market_flow():
    return get_kr_sector_flows()

def get_us_sector_proxy():
    rows = []
    for sector, ticker in US_ETFS.items():
        h = get_price_history(ticker, "3mo")
        if h is None or len(h) < 6:
            continue
        close = h["Close"].dropna()
        vol = h["Volume"].dropna()
        if len(close) < 6 or len(vol) < 20:
            continue
        vol5, vol20 = float(vol.tail(5).mean()), float(vol.tail(20).mean())
        rows.append({"섹터": sector, "ETF": ticker,
                     "기준일": str(close.index[-1].date()),
                     "1일 수익률(%)": round(float(close.iloc[-1]/close.iloc[-2]-1)*100,2),
                     "5일 수익률(%)": round(float(close.iloc[-1]/close.iloc[-6]-1)*100,2),
                     "최근 5일 평균 거래량": int(vol5),
                     "20일 평균 대비 거래량": round(vol5/vol20,2) if vol20 else None})
    return pd.DataFrame(rows)

def get_price_history(ticker, period="6mo"):
    try:
        h = yf.download(ticker, period=period, interval="1d", progress=False, auto_adjust=True)
        if h is None or h.empty:
            return None
        if isinstance(h.columns, pd.MultiIndex):
            h.columns = h.columns.get_level_values(0)
        return h.dropna(subset=["Close"])
    except Exception:
        return None

def get_news(query):
    try:
        import urllib.parse
        q = urllib.parse.quote(query + " stock")
        url = f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"
        feed = feedparser.parse(url)
        items = []
        for entry in feed.entries[:15]:
            items.append({"title":entry.get("title",""), "link":entry.get("link","#"),
                          "published":entry.get("published","")})
        return items
    except Exception:
        return []

def get_candidate_snapshot(universe):
    tickers = US_CANDIDATES if universe == "미국 성장주 샘플" else KR_CANDIDATES
    rows = []
    for ticker in tickers:
        try:
            t = yf.Ticker(ticker)
            info = t.get_info()
            rows.append({
                "티커":ticker,
                "기업명":info.get("shortName", ticker),
                "시가총액":info.get("marketCap"),
                "매출 성장률(%)":round(info.get("revenueGrowth",0)*100,1) if info.get("revenueGrowth") is not None else None,
                "영업이익률(%)":round(info.get("operatingMargins",0)*100,1) if info.get("operatingMargins") is not None else None,
                "영업현금흐름":info.get("operatingCashflow"),
                "현금":info.get("totalCash"),
                "부채":info.get("totalDebt"),
                "데이터 기준": "Yahoo Finance"
            })
        except Exception:
            continue
    return pd.DataFrame(rows)
