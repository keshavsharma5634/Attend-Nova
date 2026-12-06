import os

os.chdir(os.path.dirname(os.path.abspath(__file__)))

import streamlit as st

import src.utils.net_fix  # noqa: F401  (must be imported before anything connects to the network)

from src.screens.admin_screen import admin_screen
from src.screens.home_screen import home_screen
from src.screens.student_screen import student_screen
from src.screens.teacher_screen import teacher_screen
from src.utils import perf
from src.utils.session_persist import sync as sync_login


def main():
    perf.begin()
    st.set_page_config(
        page_title='Attend Nova - Making Attendance faster using AI',
        page_icon="./src/images/logo.png",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    if 'login_type' not in st.session_state:
        st.session_state['login_type'] = None

    sync_login()

    # Old enrollment links are no longer supported: enrollment happens only by scanning the QR code inside the app.
    if st.query_params.get('join-code'):
        st.query_params.clear()

    match st.session_state['login_type']:
        case 'teacher':
            teacher_screen()

        case 'student':
            student_screen()

        case 'admin':
            admin_screen()

        case None:
            home_screen()

    perf.report()


main()
