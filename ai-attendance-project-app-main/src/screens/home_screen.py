import streamlit as st

from src.components.footer import footer_home
from src.ui.base_layout import style_base_layout, style_background_home
from src.ui.theme import apply_theme


def home_screen():
    style_background_home()
    style_base_layout()
    apply_theme()

    st.markdown(
        """
<div class="an-nav">
  <div class="an-brand">AttendNova</div>
  <div class="an-pills">
    <span class="an-pill">🔒 Secure</span>
    <span class="an-pill">⚡ Fast</span>
    <span class="an-pill">🎤 Voice</span>
    <span class="an-pill">📷 Face</span>
  </div>
</div>
<div class="an-hero">
  <h1>AttendNova</h1>
  <p>Face Recognition • Voice Authentication • Smart Attendance</p>
  <p class="an-sub">Trusted by Modern Classrooms</p>
</div>
""",
        unsafe_allow_html=True,
    )

    with st.container(key="portalgrid"):
        col1, col2, col3 = st.columns(3, gap="large")

    with col1:
        with st.container(key="portal_student"):
            st.markdown(
                """
<div class="an-portal-body">
<img class="an-portal-img" src="https://i.ibb.co/844D9Lrt/mascot-student.png" alt="Student">
<div class="an-portal-title">Student Portal</div>
<div class="an-portal-desc">Quick Face Login<br>Attendance History<br>QR Enrollment</div>
</div>
""",
                unsafe_allow_html=True,
            )
            if st.button("🎓 Launch Student Portal", type="primary", width="stretch", key="student_btn"):
                st.session_state["login_type"] = "student"
                st.rerun()

    with col2:
        with st.container(key="portal_teacher"):
            st.markdown(
                """
<div class="an-portal-body">
<img class="an-portal-img" src="https://i.ibb.co/CsmQQV6X/mascot-prof.png" alt="Teacher">
<div class="an-portal-title">Teacher Portal</div>
<div class="an-portal-desc">AI Attendance<br>Analytics Dashboard<br>Class Management</div>
</div>
""",
                unsafe_allow_html=True,
            )
            if st.button("👨‍🏫 Launch Teacher Portal", type="primary", width="stretch", key="teacher_btn"):
                st.session_state["login_type"] = "teacher"
                st.rerun()

    with col3:
        with st.container(key="portal_admin"):
            st.markdown(
                """
<div class="an-portal-body">
<div class="an-portal-emoji">🏛️</div>
<div class="an-portal-title">Admin Portal</div>
<div class="an-portal-desc">Student Registration<br>Teachers &amp; Subjects<br>Reports &amp; Alerts</div>
</div>
""",
                unsafe_allow_html=True,
            )
            if st.button("🏛️ Launch Admin Portal", type="primary", width="stretch", key="admin_btn"):
                st.session_state["login_type"] = "admin"
                st.rerun()

    st.markdown(
        """
<div class="an-metrics">
  <div class="an-metric"><div class="an-metric-value">3</div><div class="an-metric-label">Portals: Student, Teacher, Admin</div></div>
  <div class="an-metric"><div class="an-metric-value">&lt;1s</div><div class="an-metric-label">Verification Time</div></div>
  <div class="an-metric"><div class="an-metric-value">24/7</div><div class="an-metric-label">Availability</div></div>
</div>

<h2 class="an-section-title">Why AttendNova?</h2>
<div class="an-grid">
  <div class="an-feature"><div class="an-emoji">🎯</div><h3>Face ID</h3><p>Advanced AI identity verification</p></div>
  <div class="an-feature"><div class="an-emoji">🎤</div><h3>Voice ID</h3><p>Hands-free attendance</p></div>
  <div class="an-feature"><div class="an-emoji">📊</div><h3>Smart Analytics</h3><p>Real-time attendance insights</p></div>
</div>
""",
        unsafe_allow_html=True,
    )

    footer_home()
