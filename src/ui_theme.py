import streamlit as st


def inject_custom_css() -> None:
    """Injects a modern dark-glassmorphism academic studio theme into Streamlit."""
    st.markdown(
        """
        <style>
        /* Import clean geometric font */
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

        html, body, [class*="css"] {
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
        }

        /* Main app background with subtle radial indigo/cyan glow */
        .stApp {
            background: radial-gradient(circle at 15% 10%, rgba(56, 189, 248, 0.08), transparent 35%),
                        radial-gradient(circle at 85% 20%, rgba(139, 92, 246, 0.08), transparent 40%),
                        #0b1120;
            color: #f1f5f9;
        }

        /* Sidebar styling */
        section[data-testid="stSidebar"] {
            background: linear-gradient(180deg, #0f172a 0%, #090d16 100%);
            border-right: 1px solid rgba(148, 163, 184, 0.14);
        }

        /* Hero Header Banner */
        .hero-card {
            background: linear-gradient(135deg, rgba(30, 41, 59, 0.85) 0%, rgba(15, 23, 42, 0.92) 100%);
            border: 1px solid rgba(56, 189, 248, 0.28);
            border-radius: 18px;
            padding: 26px 30px;
            margin-bottom: 18px;
            box-shadow: 0 12px 32px rgba(2, 6, 23, 0.45);
            position: relative;
            overflow: hidden;
        }
        .hero-card::before {
            content: "";
            position: absolute;
            top: 0;
            left: 0;
            width: 100%;
            height: 4px;
            background: linear-gradient(90deg, #38bdf8, #818cf8, #34d399);
        }
        .hero-badge {
            display: inline-block;
            background: rgba(56, 189, 248, 0.14);
            color: #38bdf8;
            border: 1px solid rgba(56, 189, 248, 0.35);
            border-radius: 999px;
            padding: 4px 13px;
            font-size: 0.78rem;
            font-weight: 600;
            letter-spacing: 0.4px;
            margin-bottom: 10px;
        }
        .hero-title {
            font-size: 2.05rem;
            font-weight: 800;
            background: linear-gradient(90deg, #ffffff 0%, #bae6fd 60%, #c7d2fe 100%);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            margin: 0 0 8px 0;
            line-height: 1.2;
        }
        .hero-subtitle {
            color: #94a3b8;
            font-size: 0.98rem;
            margin: 0 0 14px 0;
            line-height: 1.55;
        }
        .feature-pills {
            display: flex;
            flex-wrap: wrap;
            gap: 8px;
        }
        .feature-pill {
            background: rgba(15, 23, 42, 0.75);
            border: 1px solid rgba(148, 163, 184, 0.2);
            color: #cbd5e1;
            border-radius: 8px;
            padding: 5px 11px;
            font-size: 0.8rem;
            font-weight: 500;
        }

        /* Chrome recommendation pill */
        .chrome-notice {
            display: inline-flex;
            align-items: center;
            gap: 8px;
            background: rgba(52, 211, 153, 0.1);
            border: 1px solid rgba(52, 211, 153, 0.3);
            color: #6ee7b7;
            border-radius: 10px;
            padding: 7px 14px;
            font-size: 0.85rem;
            font-weight: 500;
            margin-bottom: 16px;
        }

        /* Section headers */
        .section-card {
            background: rgba(15, 23, 42, 0.65);
            border: 1px solid rgba(148, 163, 184, 0.15);
            border-radius: 14px;
            padding: 16px 20px;
            margin: 10px 0 14px 0;
        }
        .section-heading {
            font-size: 1.18rem;
            font-weight: 700;
            color: #f8fafc;
            margin: 0 0 4px 0;
        }
        .section-desc {
            font-size: 0.88rem;
            color: #94a3b8;
            margin: 0;
        }

        /* File uploader dropzone enhancement */
        [data-testid="stFileUploader"] {
            background: rgba(15, 23, 42, 0.7);
            border: 1.5px dashed rgba(56, 189, 248, 0.42);
            border-radius: 14px;
            padding: 12px;
            transition: border-color 0.2s ease, background 0.2s ease;
        }
        [data-testid="stFileUploader"]:hover {
            border-color: #38bdf8;
            background: rgba(30, 41, 59, 0.65);
        }

        /* Primary & Secondary Buttons */
        .stButton > button[kind="primary"] {
            background: linear-gradient(135deg, #0284c7 0%, #4f46e5 100%);
            color: #ffffff;
            border: none;
            border-radius: 10px;
            padding: 0.55rem 1.25rem;
            font-weight: 600;
            letter-spacing: 0.2px;
            box-shadow: 0 6px 18px rgba(56, 189, 248, 0.25);
            transition: transform 0.15s ease, box-shadow 0.15s ease;
        }
        .stButton > button[kind="primary"]:hover {
            transform: translateY(-1px);
            box-shadow: 0 8px 22px rgba(79, 70, 229, 0.4);
        }

        .stButton > button[kind="secondary"],
        .stDownloadButton > button {
            background: rgba(30, 41, 59, 0.85);
            color: #e2e8f0;
            border: 1px solid rgba(148, 163, 184, 0.25);
            border-radius: 10px;
            font-weight: 600;
            transition: all 0.15s ease;
        }
        .stButton > button[kind="secondary"]:hover,
        .stDownloadButton > button:hover {
            border-color: #38bdf8;
            color: #ffffff;
            background: rgba(56, 189, 248, 0.15);
        }

        /* Metric cards in sidebar */
        [data-testid="stMetric"] {
            background: rgba(30, 41, 59, 0.65);
            border: 1px solid rgba(148, 163, 184, 0.16);
            border-radius: 10px;
            padding: 8px 10px;
            text-align: center;
        }
        [data-testid="stMetricValue"] {
            font-size: 1.25rem !important;
            color: #38bdf8 !important;
            font-weight: 700 !important;
        }

        /* Text area & inputs */
        .stTextArea textarea, .stTextInput input {
            background-color: rgba(15, 23, 42, 0.85) !important;
            border: 1px solid rgba(148, 163, 184, 0.24) !important;
            border-radius: 10px !important;
            color: #f8fafc !important;
        }
        .stTextArea textarea:focus, .stTextInput input:focus {
            border-color: #38bdf8 !important;
            box-shadow: 0 0 0 1px #38bdf8 !important;
        }

        /* Video & Audio players */
        video, audio {
            border-radius: 12px;
            border: 1px solid rgba(56, 189, 248, 0.25);
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_sidebar_brand() -> None:
    """Renders the branded studio header at the top of the sidebar."""
    st.markdown(
        """
        <div style="padding: 6px 4px 10px 4px;">
            <div style="font-size: 1.35rem; font-weight: 800; color: #f8fafc; letter-spacing: -0.3px;">
                🎓 Syllabus AI Studio
            </div>
            <div style="font-size: 0.82rem; color: #94a3b8; margin-top: 2px;">
                Exam Notes • Worked Examples • AI Teacher
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_hero_header() -> None:
    """Renders the main glassmorphism hero banner and Chrome notice."""
    st.markdown(
        """
        <div class="hero-card">
            <div class="hero-badge">✨ AI-POWERED EXAM & SYLLABUS WORKSPACE</div>
            <h1 class="hero-title">Smart Syllabus & Exam Prep Assistant</h1>
            <p class="hero-subtitle">
                Upload your Syllabus, Lecture Notes, Word Docs, Slides, or Photos of Handwritten Pages —
                automatically extract units, solve step-by-step math numericals, and generate HD video & audio lectures.
            </p>
            <div class="feature-pills">
                <span class="feature-pill">📄 PDF • DOCX • PPTX • Images</span>
                <span class="feature-pill">🧮 Math Worked Examples</span>
                <span class="feature-pill">🎙️ English & Hindi AI Voice</span>
                <span class="feature-pill">🎬 720p HD Explainer Videos</span>
            </div>
        </div>
        <div class="chrome-notice">🌐 prefer chrome for better experience</div>
        """,
        unsafe_allow_html=True,
    )


def render_section_banner(title: str, subtitle: str) -> None:
    """Renders a styled glass section header card."""
    st.markdown(
        f"""
        <div class="section-card">
            <div class="section-heading">{title}</div>
            <p class="section-desc">{subtitle}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )