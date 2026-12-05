
import streamlit as st
import requests

st.title("토스증권 API 연결 테스트")

if st.button("연결 테스트"):
    try:
        ip = requests.get(
            "https://api.ipify.org",
            timeout=10
        ).text

        st.write("Streamlit 서버 IP:", ip)

        response = requests.post(
            "https://openapi.tossinvest.com/oauth2/token",
            data={
                "grant_type": "client_credentials",
                "client_id": st.secrets["TOSS_CLIENT_ID"],
                "client_secret": st.secrets["TOSS_CLIENT_SECRET"]
            },
            timeout=15
        )

        st.write("인증 상태:", response.status_code)

        if response.status_code == 200:
            token = response.json()["access_token"]
            st.success("토스증권 인증 성공")

            result = requests.get(
                "https://openapi.tossinvest.com/api/v1/stocks/005930/investor-trading",
                headers={
                    "Authorization": f"Bearer {token}"
                },
                params={"count": 5},
                timeout=15
            )

            st.write("수급 조회 상태:", result.status_code)
            st.json(result.json())
        else:
            st.error("인증 실패")

    except Exception as e:
        st.error(str(e))
