import pandas as pd

def technical_summary(hist):
    close = hist["Close"].dropna()
    if len(close) < 30:
        return "분석에 필요한 가격 데이터가 충분하지 않습니다."
    ma20 = close.rolling(20).mean().iloc[-1]
    ma50 = close.rolling(50).mean().iloc[-1] if len(close) >= 50 else None
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = -delta.clip(upper=0).rolling(14).mean()
    rs = gain / loss.replace(0, 1e-9)
    rsi = float((100 - 100/(1+rs)).iloc[-1])
    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    macd = ema12 - ema26
    signal = macd.ewm(span=9, adjust=False).mean()
    vol = hist["Volume"].dropna()
    vol_ratio = float(vol.iloc[-1] / vol.tail(20).mean()) if len(vol) >= 20 and vol.tail(20).mean() else None
    parts = []
    parts.append(f"- RSI(14): **{rsi:.1f}** — " + ("과매수 구간" if rsi >= 70 else "과매도 구간" if rsi <= 30 else "중립 범위"))
    parts.append(f"- 20일 이동평균: 종가가 {'상회' if close.iloc[-1] > ma20 else '하회'}")
    if ma50 is not None:
        parts.append(f"- 50일 이동평균: 종가가 {'상회' if close.iloc[-1] > ma50 else '하회'}")
    parts.append(f"- MACD: {'시그널 상회' if macd.iloc[-1] > signal.iloc[-1] else '시그널 하회'}")
    if vol_ratio is not None:
        parts.append(f"- 최근 거래량 / 20일 평균: **{vol_ratio:.2f}배**")
    return "\n".join(parts)

def flow_interpretation(flow, investor):
    if flow.empty or investor not in flow:
        return "해석할 수급 데이터가 없습니다."
    ranked = flow.sort_values(investor, ascending=False)
    top = ranked.iloc[0]
    bottom = ranked.iloc[-1]
    return (f"현재 표본 바스켓에서 {investor} 순매수 상위는 **{top['섹터']}**, "
            f"하위는 **{bottom['섹터']}**입니다. 이 결과는 당일 순매수 규모 비교이지, "
            "전일 대비 자금 이동을 확정하는 값은 아닙니다. 전일 스냅샷을 저장한 뒤 비교해야 "
            "자금 이동을 정확히 계산할 수 있습니다.")

def score_growth_candidates(df):
    if df is None or df.empty:
        return pd.DataFrame()
    out = df.copy()
    growth = pd.to_numeric(out.get("매출 성장률(%)"), errors="coerce").fillna(-100)
    margin = pd.to_numeric(out.get("영업이익률(%)"), errors="coerce").fillna(-100)
    cash = pd.to_numeric(out.get("영업현금흐름"), errors="coerce").fillna(0)
    total_cash = pd.to_numeric(out.get("현금"), errors="coerce").fillna(0)
    debt = pd.to_numeric(out.get("부채"), errors="coerce").fillna(0)
    # Transparent heuristic score, not a probability estimate.
    out["성장 스크리닝 점수"] = (
        growth.clip(-20, 100).add(20).div(120).mul(40)
        + margin.clip(-30, 40).add(30).div(70).mul(25)
        + (cash > 0).astype(int).mul(15)
        + (total_cash > debt).astype(int).mul(20)
    ).round(1)
    out["현금-부채"] = total_cash - debt
    return out.sort_values("성장 스크리닝 점수", ascending=False)
