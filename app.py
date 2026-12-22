import io
import os
import streamlit as st
from src.pdf_parser import SUPPORTED_EXTENSIONS, extract_text_from_any_file
from src.pdf_exporter import markdown_to_pdf_bytes
from src.ai_analyzer import (
    extract_syllabus_units_ai,
    is_study_or_syllabus_document,
    stream_ai_study_pack,
    stream_custom_doubt_answer,
)
from src.voice_teacher import (
    DEFAULT_ELEVENLABS_VOICE_ID,
    generate_voice_demo,
)
from src.video_teacher import generate_animated_lecture_video
from src.ui_theme import (
    inject_custom_css,
    render_hero_header,
    render_section_banner,
    render_sidebar_brand,
)

st.set_page_config(
    page_title="Smart Syllabus & Exam Prep Assistant",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="expanded",
)

inject_custom_css()


@st.cache_data(show_spinner=False)
def get_cached_file_text(
    file_name: str,
    file_size: int,
    file_bytes: bytes,
    api_key: str,
) -> tuple[str, int]:
    """Caches extraction & OCR across all file types so reruns stay instant."""
    buf = io.BytesIO(file_bytes)
    buf.name = file_name
    return extract_text_from_any_file(buf, api_key=api_key)


@st.cache_data(show_spinner=False)
def get_cached_study_check(
    file_name: str,
    file_size: int,
    extracted_text: str,
    api_key: str,
) -> bool:
    """Caches study/syllabus document classification per uploaded file."""
    return is_study_or_syllabus_document(extracted_text, api_key)


@st.cache_data(show_spinner=False)
def get_cached_units(combined_text: str, api_key: str) -> list[str]:
    return extract_syllabus_units_ai(combined_text, api_key)


@st.cache_data(show_spinner=False)
def get_cached_pdf_export(markdown_text: str, title: str) -> bytes:
    """Caches generated PDF bytes so download buttons respond immediately."""
    return markdown_to_pdf_bytes(markdown_text, title=title)


# --- SIDEBAR NAVIGATION & STUDY CONTROLS ---
with st.sidebar:
    render_sidebar_brand()
    st.divider()

    menu_choice = st.radio(
        "🧭 NAVIGATION",
        [
            "📖 Unit Study Notes & Diagrams",
            "💬 Ask Doubt / Solve Problem",
            "⚡ All-in-One Workspace",
        ],
        index=2,
    )

    st.divider()
    st.markdown("**🎛️ STUDY PREFERENCES**")
    exam_focus = st.selectbox(
        "Exam Style",
        [
            "University Theory Exam (2M / 5M / 10M)",
            "Viva & Practical Oral Prep",
            "Last-Minute Revision Sheet",
        ],
    )
    output_lang = st.selectbox(
        "Explanation Language",
        [
            "English",
            "Hindi (हिंदी)",
        ],
    )
    lecture_length_choice = st.selectbox(
        "🎬 Video Lecture Depth",
        [
            "Full Masterclass (Minimum 30+ Mins — All Concepts & Diagrams)",
            "Quick Summary (3–5 Mins)",
        ],
        index=0,
    )
    target_video_minutes = 30 if "30+" in lecture_length_choice else 4

    enable_video_teacher = st.toggle(
        "🎬 Enable Video Teacher",
        value=True,
    )

    if enable_video_teacher:
        if st.button("🎧 Test Voice Demo (5 sec)", use_container_width=True):
            with st.spinner("Generating AI Teacher voice sample..."):
                try:
                    demo_audio = generate_voice_demo(
                        output_lang=output_lang,
                        elevenlabs_api_key=st.session_state.get("elevenlabs_key", ""),
                        voice_id=st.session_state.get("elevenlabs_voice_id", DEFAULT_ELEVENLABS_VOICE_ID),
                    )
                    st.session_state["voice_demo_audio"] = demo_audio
                except Exception as e:
                    st.error(f"Demo Error: {e}")

        if "voice_demo_audio" in st.session_state:
            st.audio(st.session_state["voice_demo_audio"], format="audio/mp3")

    st.divider()
    with st.expander("⚙️ API Key Configuration", expanded=False):
        try:
            default_key = st.secrets.get("GEMINI_API_KEY", "")
        except Exception:
            default_key = ""

        if default_key:
            api_key = default_key
            st.success("✅ Gemini API Key active")
        else:
            api_key = st.text_input(
                "Enter Gemini API Key",
                type="password",
                help="Get a free API key from Google AI Studio (aistudio.google.com)",
            )

        try:
            default_eleven = st.secrets.get("ELEVENLABS_API_KEY", "")
        except Exception:
            default_eleven = ""

        if default_eleven:
            st.session_state["elevenlabs_key"] = default_eleven
            st.success("✅ ElevenLabs AI Teacher Voice active")
        else:
            st.session_state["elevenlabs_key"] = st.text_input(
                "ElevenLabs API Key (Optional - Custom AI Teacher Voice)",
                type="password",
                help="Leave empty to use the free built-in Indian Female Teacher voice.",
            )

        st.session_state["elevenlabs_voice_id"] = st.text_input(
            "ElevenLabs Voice ID",
            value=DEFAULT_ELEVENLABS_VOICE_ID,
            help="ElevenLabs Voice ID used when an ElevenLabs API key is provided.",
        )

# --- MAIN WORKSPACE HERO HEADER ---
render_hero_header()

# --- UNIFIED MULTI-FORMAT UPLOADER ---
render_section_banner(
    "📂 Upload Syllabus, Notes, Word Docs, or Images",
    "Drop one or multiple study files: PDF (text or scanned), Word (.docx), PowerPoint (.pptx), Images (.png, .jpg, .jpeg, .webp, .bmp, .tiff), or Text (.txt, .md, .csv).",
)
uploaded_files = st.file_uploader(
    "Upload study material",
    type=SUPPORTED_EXTENSIONS,
    accept_multiple_files=True,
    key="unified_uploader",
    label_visibility="collapsed",
)

combined_text_parts = []
total_pages = 0
valid_files_count = 0

if uploaded_files:
    with st.spinner(f"Scanning {len(uploaded_files)} uploaded file(s)..."):
        for f in uploaded_files:
            extracted, page_cnt = get_cached_file_text(
                f.name,
                f.size,
                f.getvalue(),
                api_key,
            )
            if not extracted.strip():
                continue

            if not get_cached_study_check(f.name, f.size, extracted, api_key):
                st.warning(
                    f"**{f.name}**: I help only in syllabus or in study. "
                    "I am for only study purposes, sorry about this document."
                )
                continue

            valid_files_count += 1
            total_pages += page_cnt
            combined_text_parts.append(f"=== FILE: {f.name} ===\n{extracted}")

combined_study_text = "\n\n".join(combined_text_parts)

topics = []
if combined_study_text.strip():
    with st.spinner("Detecting syllabus units & topics..."):
        topics = get_cached_units(combined_study_text, api_key)

    with st.sidebar:
        st.divider()
        st.markdown("**📊 LOADED MATERIAL**")
        stat1, stat2, stat3 = st.columns(3)
        stat1.metric("Files", valid_files_count)
        stat2.metric("Pages", total_pages)
        stat3.metric("Units", len(topics))

# --- SECTION A: Unit-Wise Study Notes Generator ---
if menu_choice in ("📖 Unit Study Notes & Diagrams", "⚡ All-in-One Workspace"):
    if combined_study_text.strip():
        st.divider()
        render_section_banner(
            "📖 Unit-Wise Study Notes, Formulas & Worked Examples",
            "Choose any extracted unit and generate exam-ready notes, step-by-step math numericals, or 30+ minute HD explainer videos.",
        )

        opt_col1, opt_col2 = st.columns([2, 1])
        with opt_col1:
            focus_options = (
                topics + ["All Units (Full Overview)"]
                if topics
                else ["All Units (Full Overview)"]
            )
            selected_unit = st.selectbox(
                "🎯 Select any Unit to generate full notes:",
                focus_options,
            )
        with opt_col2:
            depth_mode = st.selectbox(
                "📊 Explanation Depth",
                [
                    "Deep Dive (Every Point + Diagrams)",
                    "Quick Revision Summary",
                ],
            )

        generate_notes_clicked = st.button(
            "🚀 Generate In-Depth Notes & Examples",
            type="primary",
        )

        if generate_notes_clicked:
            if not combined_study_text.strip():
                st.error(
                    "Could not extract study text from the uploaded files. If you uploaded scanned images or PDFs, make sure your Gemini API Key is entered in the sidebar."
                )
            elif not api_key:
                st.warning(
                    "Please open '⚙️ API Key Configuration' in the sidebar and enter your Gemini API Key."
                )
            else:
                enriched_focus = (
                    f"{selected_unit} | Exam Style: {exam_focus} | Language: {output_lang}"
                )
                st.success(
                    f"Generating {depth_mode} for '{selected_unit}'... ({valid_files_count} study file(s), {total_pages} page(s) scanned)"
                )
                try:
                    study_guide = st.write_stream(
                        stream_ai_study_pack(
                            syllabus_text=combined_study_text,
                            notes_text="",
                            api_key=api_key,
                            selected_unit=enriched_focus,
                            depth_mode=depth_mode,
                        )
                    )
                    if study_guide:
                        safe_filename = "".join(
                            c if c.isalnum() or c in ("_", "-") else "_"
                            for c in selected_unit[:35]
                        ).strip("_")
                        st.session_state["latest_study_guide"] = study_guide
                        st.session_state["latest_unit_name"] = safe_filename or "AI_Unit_Notes"
                        st.session_state["latest_unit_title"] = selected_unit
                        old_vid = st.session_state.pop("notes_video_path", None)
                        if old_vid and os.path.exists(old_vid):
                            try:
                                os.remove(old_vid)
                            except OSError:
                                pass
                except Exception as e:
                    st.error(f"AI Generation Error: {e}")

        elif "latest_study_guide" in st.session_state:
            st.markdown(st.session_state["latest_study_guide"])

        if "latest_study_guide" in st.session_state:
            st.divider()
            pdf_col, video_col = st.columns([1, 1])

            with pdf_col:
                notes_pdf_bytes = get_cached_pdf_export(
                    st.session_state["latest_study_guide"],
                    st.session_state.get("latest_unit_title", "Unit Study Notes"),
                )
                st.download_button(
                    label="📄 Download Notes (.pdf)",
                    data=notes_pdf_bytes,
                    file_name=f"{st.session_state['latest_unit_name']}.pdf",
                    mime="application/pdf",
                    use_container_width=True,
                )

            with video_col:
                if enable_video_teacher and st.button(
                    f"🎬 Animated Video Lecture ({target_video_minutes}+ Mins)",
                    key="video_notes",
                    use_container_width=True,
                ):
                    if not api_key:
                        st.warning("Please configure your Gemini API Key in the sidebar first.")
                    else:
                        status_box = st.empty()
                        try:
                            full_lecture_source = (
                                f"UPLOADED STUDY MATERIAL:\n{combined_study_text[:12000]}\n\n"
                                f"GENERATED UNIT STUDY NOTES:\n{st.session_state['latest_study_guide']}"
                            )
                            mp4_path = generate_animated_lecture_video(
                                study_text=full_lecture_source,
                                output_lang=output_lang,
                                api_key=api_key,
                                status_callback=lambda msg: status_box.info(msg),
                                elevenlabs_api_key=st.session_state.get("elevenlabs_key", ""),
                                voice_id=st.session_state.get(
                                    "elevenlabs_voice_id", DEFAULT_ELEVENLABS_VOICE_ID
                                ),
                                min_minutes=target_video_minutes,
                            )
                            status_box.empty()
                            old_vid = st.session_state.get("notes_video_path")
                            if old_vid and os.path.exists(old_vid):
                                try:
                                    os.remove(old_vid)
                                except OSError:
                                    pass
                            st.session_state["notes_video_path"] = mp4_path
                        except Exception as e:
                            status_box.empty()
                            st.error(f"Video Teacher Error: {e}")

            vid_path = st.session_state.get("notes_video_path")
            if vid_path and os.path.exists(vid_path):
                st.markdown("#### 🎬 Animated Video Lecture")
                st.video(vid_path, format="video/mp4")
                with open(vid_path, "rb") as vf:
                    st.download_button(
                        label="📥 Download Video Lecture (.mp4)",
                        data=vf.read(),
                        file_name=f"{st.session_state['latest_unit_name']}_Lecture.mp4",
                        mime="video/mp4",
                    )

    elif menu_choice == "📖 Unit Study Notes & Diagrams":
        st.info("👆 Upload your Syllabus, Notes, Word Docs, or Images above to generate unit-wise notes and video lectures.")

# --- SECTION B: Ask a Specific Question / Fix a Problem ---
if menu_choice in ("💬 Ask Doubt / Solve Problem", "⚡ All-in-One Workspace"):
    st.divider()
    render_section_banner(
        "💬 Ask a Specific Question or Solve a Numerical Problem",
        "Paste any exam question, math equation, derivation, or code/SQL snippet for a complete step-by-step solution.",
    )
    student_question = st.text_area(
        "Type or paste your doubt, exam question, numerical problem, or code/query to fix:",
        placeholder="Example: Solve L{t^2 e^(3t)} step by step, or explain 3NF vs BCNF with an example...",
        height=130,
    )

    solve_clicked = st.button(
        "💡 Solve My Question",
        type="primary" if menu_choice == "💬 Ask Doubt / Solve Problem" else "secondary",
    )

    if solve_clicked:
        if not student_question.strip():
            st.warning("Please type a question or paste a problem in the textbox above.")
        elif not api_key:
            st.warning(
                "Please open '⚙️ API Key Configuration' in the sidebar and enter your Gemini API Key."
            )
        else:
            styled_question = (
                f"{student_question}\n\n[Preferred Language: {output_lang} | Target Prep: {exam_focus}]"
            )
            context_note = (
                "Answering in depth using your uploaded study files..."
                if combined_study_text.strip()
                else "Answering in depth using general subject knowledge..."
            )
            st.info(context_note)
            try:
                answer = st.write_stream(
                    stream_custom_doubt_answer(
                        student_question=styled_question,
                        syllabus_text=combined_study_text,
                        notes_text="",
                        api_key=api_key,
                    )
                )
                if answer:
                    st.session_state["latest_doubt_answer"] = answer
                    old_dvid = st.session_state.pop("doubt_video_path", None)
                    if old_dvid and os.path.exists(old_dvid):
                        try:
                            os.remove(old_dvid)
                        except OSError:
                            pass
            except Exception as e:
                st.error(f"AI Generation Error: {e}")

    elif "latest_doubt_answer" in st.session_state:
        st.markdown(st.session_state["latest_doubt_answer"])

    if "latest_doubt_answer" in st.session_state:
        st.divider()
        pdf_col2, video_col2 = st.columns([1, 1])

        with pdf_col2:
            doubt_pdf_bytes = get_cached_pdf_export(
                st.session_state["latest_doubt_answer"],
                "AI Doubt & Problem Solution",
            )
            st.download_button(
                label="📄 Download Solution (.pdf)",
                data=doubt_pdf_bytes,
                file_name="AI_Doubt_Solution.pdf",
                mime="application/pdf",
                use_container_width=True,
            )

        with video_col2:
            if enable_video_teacher and st.button(
                "🎬 Video Explanation",
                key="video_doubt",
                use_container_width=True,
            ):
                if not api_key:
                    st.warning("Please configure your Gemini API Key in the sidebar first.")
                else:
                    status_box2 = st.empty()
                    try:
                        mp4_path = generate_animated_lecture_video(
                            study_text=st.session_state["latest_doubt_answer"],
                            output_lang=output_lang,
                            api_key=api_key,
                            status_callback=lambda msg: status_box2.info(msg),
                            elevenlabs_api_key=st.session_state.get("elevenlabs_key", ""),
                            voice_id=st.session_state.get(
                                "elevenlabs_voice_id", DEFAULT_ELEVENLABS_VOICE_ID
                            ),
                            min_minutes=4,
                        )
                        status_box2.empty()
                        old_dvid = st.session_state.get("doubt_video_path")
                        if old_dvid and os.path.exists(old_dvid):
                            try:
                                os.remove(old_dvid)
                            except OSError:
                                pass
                        st.session_state["doubt_video_path"] = mp4_path
                    except Exception as e:
                        status_box2.empty()
                        st.error(f"Video Teacher Error: {e}")

        dvid_path = st.session_state.get("doubt_video_path")
        if dvid_path and os.path.exists(dvid_path):
            st.video(dvid_path, format="video/mp4")
            with open(dvid_path, "rb") as vf:
                st.download_button(
                    label="📥 Download Video Explanation (.mp4)",
                    data=vf.read(),
                    file_name="AI_Doubt_Explanation.mp4",
                    mime="video/mp4",
                )