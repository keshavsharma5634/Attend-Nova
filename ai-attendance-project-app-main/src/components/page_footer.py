"""One credit line, shown once at the very bottom of every portal page."""
import streamlit as st


def footer_dashboard():
    st.markdown(
        '<div class="an-footer">Created with <span class="an-footer-heart">&#10084;</span> by <b>KESHAV SHARMA</b></div>',
        unsafe_allow_html=True,
    )
