# 🎓 Smart Syllabus & Exam Prep Assistant

An AI-powered educational assistant built with **Python**, **Streamlit**, and the **Google Gemini API**. It helps students scan and analyze syllabus documents to generate structured explanations, worked numerical examples, diagrams, downloadable PDF notes, and voice-narrated study videos.

## ✨ Key Features
- **Syllabus Document Parsing:** Upload syllabus PDFs or documents to automatically extract topics and modules.
- **AI-Powered Explanations:** Generates detailed, step-by-step explanations tailored for exam preparation.
- **PDF Note Export:** Export generated study notes and summaries directly as clean PDFs.
- **Voice & Video Teacher:** Converts study explanations into voice-narrated study videos for easier revision.
- **Custom UI Theme:** Clean and responsive Streamlit interface.

## 🛠️ Tech Stack
- **Frontend/Framework:** Streamlit
- **Backend/Language:** Python 3.11+
- **AI Model:** Google Gemini API
- **Modules:** `pdf_parser.py`, `ai_analyzer.py`, `pdf_exporter.py`, `voice_teacher.py`, `video_teacher.py`, `ui_theme.py`

## 📁 Project Structure
```text
Student-Syllabus-Assistant/
├── app.py                  # Main Streamlit application
├── requirements.txt        # Python dependencies
├── LICENSE                 # MIT License
├── .streamlit/
│   └── config.toml         # Streamlit theme configuration
└── src/
    ├── __init__.py
    ├── ai_analyzer.py      # Gemini API integration & analysis
    ├── pdf_parser.py       # Syllabus PDF text extraction
    ├── pdf_exporter.py     # Export study material to PDF
    ├── voice_teacher.py    # Text-to-speech narration
    ├── video_teacher.py    # Automated study video generation
    └── ui_theme.py         # Custom UI styling