import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st
import plotly.express as px
import yfinance as yf

from data_sources import (
    get_kr_market_flow, get_kr_sector_flows, get_us_sector_proxy,
    get_price_history, get_news, get_candidate_snapshot, DATA_NOTES
)
from analysis import technical_summary, flow_interpretation, score_growth_candidates

st.set_page_config(page_title="FLOW INVESTOR", page_icon="📈", layout="wide")

KST = ZoneInfo("Asia/Seoul")
now = datetime.now(KST)

st.markdown("""
<style>
.block-container {padding-top: 1.3rem; padding-bottom: 2rem;}
[data-testid="stMetric"] {background: rgba(128,128,128,.08); padding: 12px; border-radius: 10px;}
.small-muted {font-size: .82rem; opacity: .7;}
</style>
""", unsafe_allow_html=True)

st.title("📈 FLOW INVESTOR")
st.caption(f"AI 주식 리서치 터미널 · 화면 기준시각 {now:%Y-%m-%d %H:%M} KST")

with st.sidebar:
    st.header("분석 설정")
    market = st.selectbox("시장", ["한국", "미국"])
    section = st.radio("메뉴", ["시장 자금 흐름", "관심 종목 분석", "성장주 발굴", "데이터 상태"])
    st.divider()
    st.caption("무료 데이터 기반 MVP · 실시간/체결 데이터 아님")
    st.caption("한국 수급: KRX 종목별 투자자 순매수 합산")
    st.caption("미국 수급: 섹터 ETF 가격·거래량 대리지표")

if section == "시장 자금 흐름":
    st.header("시장 자금 흐름")
    if market == "한국":
        st.info("한국 섹터 수급은 시작용 대표 종목 바스켓을 합산합니다. 시장 전체 섹터 구성 종목을 완전하게 대표하지는 않습니다.")
        flow = get_kr_sector_flows()
        if flow is None or flow.empty:
            st.warning("KRX 수급 데이터를 가져오지 못했습니다. 네트워크/거래일/데이터 제공처 상태를 확인하세요.")
        else:
            col1, col2, col3 = st.columns(3)
            col1.metric("외국인 순매수 합계", f"{flow['외국인'].sum()/1e8:,.0f} 억원")
            col2.metric("기관 순매수 합계", f"{flow['기관합계'].sum()/1e8:,.0f} 억원")
            col3.metric("개인 순매수 합계", f"{flow['개인'].sum()/1e8:,.0f} 억원")
            investor = st.selectbox("투자자", ["외국인", "기관합계", "개인"])
            plot = flow.sort_values(investor)
            fig = px.bar(plot, x=investor, y="섹터", orientation="h", color=investor,
                         color_continuous_scale="RdYlGn", title=f"한국 섹터별 {investor} 순매수")
            st.plotly_chart(fig, use_container_width=True)
            st.dataframe(flow.style.format({c:"{:,.0f}" for c in ["외국인","기관합계","개인"]}), use_container_width=True)
            st.markdown("#### AI 해석")
            st.write(flow_interpretation(flow, investor))
            st.caption("단위: 원. 섹터 바스켓 구성 종목의 투자자별 순매수 합계. 구성 종목 중복·누락 가능.")
    else:
        st.info("미국 시장은 한국처럼 거래소가 섹터별 외국인·기관 순매수를 일괄 공개하지 않습니다. 아래는 대표 섹터 ETF의 가격·거래량 변화로 자금 흐름을 추정하는 참고 지표입니다.")
        us = get_us_sector_proxy()
        if us is not None and not us.empty:
            fig = px.bar(us.sort_values("5일 수익률(%)"), x="5일 수익률(%)", y="섹터", orientation="h",
                         color="5일 수익률(%)", color_continuous_scale="RdYlGn", title="미국 섹터 ETF 5일 수익률")
            st.plotly_chart(fig, use_container_width=True)
            st.dataframe(us, use_container_width=True, hide_index=True)
            st.caption("ETF 가격·거래량 기반 프록시이며 실제 펀드 순유입액 또는 투자자별 순매수와 동일하지 않습니다.")
        else:
            st.warning("미국 섹터 ETF 데이터를 가져오지 못했습니다. 잠시 후 다시 시도하세요.")

elif section == "관심 종목 분석":
    st.header("관심 종목 분석")
    default = "000660.KS" if market == "한국" else "RDW"
    ticker = st.text_input("티커 입력 (예: 000660.KS, 012450.KS, RDW, RKLB)", default)
    period = st.selectbox("차트 기간", ["3개월", "6개월", "1년", "2년"], index=1)
    period_map = {"3개월":"3mo","6개월":"6mo","1년":"1y","2년":"2y"}
    hist = get_price_history(ticker.strip(), period_map[period])
    if hist is None or hist.empty:
        st.error("가격 데이터를 가져오지 못했습니다. 티커 형식과 데이터 제공처를 확인하세요.")
    else:
        close = hist["Close"].dropna()
        latest = float(close.iloc[-1])
        prev = float(close.iloc[-2]) if len(close) > 1 else latest
        chg = (latest/prev-1)*100 if prev else 0
        a,b,c = st.columns(3)
        a.metric("최근 종가", f"{latest:,.2f}", f"{chg:+.2f}%")
        b.metric("기간 수익률", f"{(latest/close.iloc[0]-1)*100:+.2f}%")
        c.metric("최근 거래량", f"{int(hist['Volume'].iloc[-1]):,}")
        chart = hist.reset_index()
        date_col = chart.columns[0]
        fig = px.line(chart, x=date_col, y="Close", title=f"{ticker} 주가")
        st.plotly_chart(fig, use_container_width=True)
        st.markdown("#### 기술적 지표")
        st.write(technical_summary(hist))
        st.markdown("#### 주요 뉴스")
        news = get_news(ticker.strip())
        if news:
            for item in news[:12]:
                st.markdown(f"- [{item['title']}]({item['link']})  \n  <span class='small-muted'>{item['published']}</span>", unsafe_allow_html=True)
        else:
            st.caption("뉴스 피드를 찾지 못했습니다.")
        st.caption("차트는 조정주가 기반 제공처 데이터를 사용하며, 투자 판단 전 거래소·증권사 데이터와 대조하세요.")

elif section == "성장주 발굴":
    st.header("성장주·텐베거 후보 발굴")
    st.warning("아래 유니버스는 탐색용 대표 종목 목록입니다. 자동 발굴 결과가 시장 전체의 모든 종목을 포함하지 않습니다.")
    universe = st.selectbox("탐색 유니버스", ["미국 성장주 샘플", "한국 성장주 샘플"])
    candidates = get_candidate_snapshot(universe)
    if candidates is not None and not candidates.empty:
        ranked = score_growth_candidates(candidates)
        st.dataframe(ranked, use_container_width=True, hide_index=True)
        st.markdown("#### 점수 해석")
        st.write("성장률·수익성·현금흐름·규모 관련 공개 필드를 이용한 1차 스크리닝 점수입니다. 결측치는 낮은 확신도로 처리하며, 텐베거 확률이나 목표수익률을 의미하지 않습니다.")
    else:
        st.error("후보 데이터를 가져오지 못했습니다.")

else:
    st.header("데이터 상태 및 한계")
    st.write("이 프로그램은 무료 공개/비공식 데이터 제공처를 이용하는 초기 버전입니다.")
    for note in DATA_NOTES:
        st.markdown(f"- {note}")
    st.markdown("""
**권장 운영 방식**
1. 장 시작 전: 전일 미국 시장, 선물/환율, 주요 뉴스, 관심 종목 이벤트 확인
2. 장 마감 후: 한국 KRX 수급 및 종가 기준 분석, 미국은 ETF 프록시와 종가 기준 업데이트
3. 투자 전: 원문 공시, 거래소 데이터, 증권사 HTS와 교차 검증

**추가 개발 단계**
- DART·SEC 공시 API 연결
- KRX 업종 분류 및 전 종목 수급 바스켓 자동 갱신
- 미국 ETF 실제 설정·환매 데이터 공급자 연결
- 알림(이메일/텔레그램)과 데이터베이스 기반 이력 저장
- 백테스트 및 분석 근거 로그
""")

st.divider()
st.caption("FLOW INVESTOR는 리서치 보조 도구이며 매매 주문을 실행하지 않습니다. 데이터 지연·오류·누락 가능성이 있습니다.")
