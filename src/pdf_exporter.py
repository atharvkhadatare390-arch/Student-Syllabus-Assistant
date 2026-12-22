import io
import os
import re
import tempfile
from fpdf import FPDF
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image


def _find_unicode_fonts() -> tuple[str | None, str | None]:
    """Finds a Unicode TTF font supporting English, Hindi (Devanagari), and math symbols."""
    regular_candidates = [
        "C:/Windows/Fonts/Nirmala.ttf",
        "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arial.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    bold_candidates = [
        "C:/Windows/Fonts/NirmalaB.ttf",
        "C:/Windows/Fonts/segoeuib.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    reg = next((p for p in regular_candidates if os.path.exists(p)), None)
    bold = next((p for p in bold_candidates if os.path.exists(p)), reg)
    return reg, bold


def _sanitize_latex_for_mathtext(latex_expr: str) -> str:
    """Normalizes LaTeX commands so matplotlib mathtext renders stacked fractions, script L, and integrals cleanly."""
    expr = latex_expr.strip().strip("$").strip()
    replacements = [
        (r"\\dfrac", r"\\frac"),
        (r"\\tfrac", r"\\frac"),
        (r"\\mathscr\{L\}", r"\\mathcal{L}"),
        (r"\\text\{([^}]*)\}", r"\\mathrm{\1}"),
        (r"\\operatorname\{([^}]*)\}", r"\\mathrm{\1}"),
        (r"\\implies", r"\\Rightarrow"),
        (r"\\iff", r"\\Leftrightarrow"),
        (r"\\to\b", r"\\rightarrow"),
        (r"\\le\b", r"\\leq"),
        (r"\\ge\b", r"\\geq"),
        (r"\\neq\b", r"\\neq"),
        (r"\\quad", r"\\;\\;"),
        (r"\\qquad", r"\\;\\;\\;"),
        (r"\\,", r"\\;"),
        (r"\\left\s*\.", ""),
        (r"\\right\s*\.", ""),
    ]
    for pat, rep in replacements:
        expr = re.sub(pat, rep, expr)
    return expr


def _render_latex_to_png(
    latex_expr: str,
    font_size: float = 10.5,
    text_color: str = "#0f172a",
    dpi: int = 300,
) -> tuple[str, float, float] | None:
    """
    Renders a LaTeX expression to a tightly cropped transparent PNG with generous vertical margin
    so stacked fractions never clip at top or bottom, and returns (png_path, width_mm, height_mm).
    """
    clean_tex = _sanitize_latex_for_mathtext(latex_expr)
    if not clean_tex:
        return None

    fig = plt.figure(figsize=(1.0, 0.5), dpi=dpi)
    fig.patch.set_alpha(0.0)
    try:
        txt = fig.text(
            0.5,
            0.5,
            f"${clean_tex}$",
            fontsize=font_size,
            color=text_color,
            ha="center",
            va="center",
            usetex=False,
            math_fontfamily="cm",
        )
        fig.canvas.draw()
        renderer = fig.canvas.get_renderer()
        bbox = txt.get_window_extent(renderer=renderer)
        if bbox.width <= 1 or bbox.height <= 1:
            return None

        pad_x = 12
        pad_y = 14
        w_in = (bbox.width + pad_x * 2) / dpi
        h_in = (bbox.height + pad_y * 2) / dpi
        fig.set_size_inches(w_in, h_in)

        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=dpi, transparent=True)
        buf.seek(0)

        im = Image.open(buf)
        alpha = im.getchannel("A")
        crop_box = alpha.getbbox()
        if crop_box:
            left = max(0, crop_box[0] - 4)
            top = max(0, crop_box[1] - 4)
            right = min(im.width, crop_box[2] + 4)
            bottom = min(im.height, crop_box[3] + 4)
            im = im.crop((left, top, right, bottom))

        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".png")
        im.save(tmp.name, format="PNG")
        tmp.close()

        # True physical millimeter dimensions at 300 DPI (natural textbook size)
        w_mm = (im.width / dpi) * 25.4
        h_mm = (im.height / dpi) * 25.4
        return tmp.name, w_mm, h_mm
    except Exception:
        return None
    finally:
        plt.close(fig)


def _fallback_unicode_math(text: str) -> str:
    """Converts inline $...$ variables mixed with prose into crisp Unicode typography."""
    sup_map = str.maketrans("0123456789+-=()abcdefghijklmnoprstuvwxyz", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ᵃᵇᶜᵈᵉᶠᵍʰⁱʲᵏˡᵐⁿᵒᵖʳˢᵗᵘᵛʷˣʸᶻ")
    sub_map = str.maketrans("0123456789+-=()aehijklmnoprstuvx", "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₕᵢⱼₖₗₘₙₒₚᵣₛₜᵤᵥₓ")

    def _conv_inline(match: re.Match) -> str:
        s = match.group(1)
        s = s.replace(r"\{", "{").replace(r"\}", "}")
        s = re.sub(r"\\(?:mathcal|mathscr)\{L\}\s*\^\{?-1\}?", "L⁻¹", s)
        s = re.sub(r"\\(?:mathcal|mathscr)\{L\}", "L", s)
        s = re.sub(r"\\[dt]?frac\{([^{}]+)\}\{([^{}]+)\}", r"(\1)/(\2)", s)
        for cmd, sym in [
            (r"\\int", "∫"), (r"\\infty", "∞"), (r"\\sum", "Σ"), (r"\\Gamma", "Γ"),
            (r"\\sinh", "sinh"), (r"\\cosh", "cosh"), (r"\\sin", "sin"), (r"\\cos", "cos"),
            (r"\\tan", "tan"), (r"\\ln", "ln"), (r"\\log", "log"), (r"\\alpha", "α"),
            (r"\\beta", "β"), (r"\\gamma", "γ"), (r"\\theta", "θ"), (r"\\lambda", "λ"),
            (r"\\pi", "π"), (r"\\sigma", "σ"), (r"\\omega", "ω"), (r"\\delta", "δ"),
            (r"\\Delta", "Δ"), (r"\\le\b", "≤"), (r"\\ge\b", "≥"), (r"\\neq\b", "≠"),
            (r"\\approx\b", "≈"), (r"\\to\b", "→"), (r"\\rightarrow\b", "→"),
            (r"\\cdot\b", "·"), (r"\\times\b", "×"), (r"\\pm\b", "±"),
        ]:
            s = re.sub(cmd, sym, s)
        s = re.sub(r"\\text\{([^}]*)\}", r"\1", s)
        s = re.sub(r"\\mathrm\{([^}]*)\}", r"\1", s)
        s = re.sub(r"\^\{([^}]+)\}", lambda m: m.group(1).replace(" ", "").translate(sup_map), s)
        s = re.sub(r"\^([0-9a-zA-Z])", lambda m: m.group(1).translate(sup_map), s)
        s = re.sub(r"_\{([^}]+)\}", lambda m: m.group(1).replace(" ", "").translate(sub_map), s)
        s = re.sub(r"_([0-9a-zA-Z])", lambda m: m.group(1).translate(sub_map), s)
        s = re.sub(r"\\[a-zA-Z]+", "", s)
        return s.strip()

    return re.sub(r"\$([^$]+)\$", _conv_inline, text)


def _strip_emojis(text: str) -> str:
    return re.sub(r"[\U00010000-\U0010FFFF]", "", text)


def _split_markdown_table_row(raw_row: str) -> list[str]:
    """Splits a Markdown table row into cells without breaking on $...$ or |a|."""
    inner = raw_row.strip()
    if inner.startswith("|"):
        inner = inner[1:]
    if inner.endswith("|"):
        inner = inner[:-1]

    math_blocks: list[str] = []

    def _hold_math(m: re.Match) -> str:
        math_blocks.append(m.group(0))
        return f"@@MATH{len(math_blocks) - 1}@@"

    protected = re.sub(r"\$[^$]+\$", _hold_math, inner)
    protected = re.sub(r"\|([a-zA-Z0-9_+\-*/().\s]{1,12})\|", r"⟨\1⟩", protected)

    cells = []
    for raw_cell in protected.split("|"):
        cell = raw_cell.replace("⟨", "|").replace("⟩", "|").strip()
        for idx, m_str in enumerate(math_blocks):
            cell = cell.replace(f"@@MATH{idx}@@", m_str)
        cells.append(cell)
    return cells


class _StudyPDF(FPDF):
    def __init__(self, doc_title: str, font_family: str):
        super().__init__(orientation="P", unit="mm", format="A4")
        self.doc_title = doc_title
        self.active_font = font_family
        self.temp_images: list[str] = []

    def header(self):
        self.set_fill_color(15, 23, 42)
        self.rect(0, 0, 210, 14, style="F")
        self.set_xy(14, 3.5)
        self.set_font(self.active_font, "B", 9)
        self.set_text_color(125, 211, 252)
        self.cell(0, 7, f"Smart Syllabus & Exam Prep Assistant  |  {self.doc_title[:58]}", align="L")
        self.set_xy(self.l_margin, 18)

    def footer(self):
        self.set_y(-12)
        self.set_font(self.active_font, "", 8)
        self.set_text_color(120, 130, 145)
        self.cell(0, 8, f"Page {self.page_no()}/{{nb}}", align="C")

    def write_block(
        self,
        height: float,
        text: str,
        border=0,
        fill: bool = False,
        markdown: bool = False,
    ) -> None:
        self.set_x(self.l_margin)
        safe_txt = text if text.strip() else " "
        try:
            self.multi_cell(
                w=self.epw,
                h=height,
                text=safe_txt,
                border=border,
                fill=fill,
                markdown=markdown,
                wrapmode="WORD",
                new_x="LMARGIN",
                new_y="NEXT",
            )
        except Exception:
            self.set_x(self.l_margin)
            self.multi_cell(
                w=self.epw,
                h=height,
                text=safe_txt.replace("**", ""),
                border=border,
                fill=fill,
                markdown=False,
                wrapmode="CHAR",
                new_x="LMARGIN",
                new_y="NEXT",
            )

    def render_display_equation(self, latex_expr: str, highlight: bool = False) -> None:
        """Renders a centered KaTeX-style equation block with true stacked fractions & script L."""
        rendered = _render_latex_to_png(
            latex_expr,
            font_size=11.0,
            text_color="#0f172a",
            dpi=300,
        )
        if not rendered:
            fallback = _fallback_unicode_math(f"${latex_expr}$")
            self.write_block(6.5, fallback, markdown=True)
            return

        png_path, w_mm, h_mm = rendered
        self.temp_images.append(png_path)

        max_w = self.epw - 14
        if w_mm > max_w:
            scale = max_w / w_mm
            w_mm *= scale
            h_mm *= scale

        box_h = max(9.5, h_mm + 5.0)
        if self.get_y() + box_h > self.page_break_trigger:
            self.add_page()

        y_top = self.get_y()
        if highlight:
            self.set_fill_color(240, 249, 255)
            self.set_draw_color(56, 189, 248)
            self.rect(self.l_margin, y_top, self.epw, box_h, style="DF")

        x_img = self.l_margin + (5 if highlight else (self.epw - w_mm) / 2)
        y_img = y_top + (box_h - h_mm) / 2
        self.image(png_path, x=x_img, y=y_img, w=w_mm, h=h_mm)
        self.set_xy(self.l_margin, y_top + box_h + 2)

    def render_math_table(self, rows: list[list[str]], font_name: str) -> None:
        """
        Draws a bordered grid table where math formulas render at natural textbook scale
        with generous vertical padding so fractions (e^{-as}/s, n!/s^{n+1}) never stretch or clip.
        """
        if not rows:
            return
        num_cols = max(len(r) for r in rows)
        normalized_rows = [r + [""] * (num_cols - len(r)) for r in rows]

        col_w = self.epw / num_cols
        pad_x = 3.0
        pad_y = 3.2
        inner_col_w = col_w - pad_x * 2

        # Pre-render cell math images at compact textbook size (10.5pt)
        cell_images: dict[tuple[int, int], tuple[str, float, float]] = {}
        for r_idx, row_data in enumerate(normalized_rows):
            for c_idx, cell_val in enumerate(row_data):
                clean_cell = cell_val.replace("**", "").strip()
                m_only = re.fullmatch(r"\$([^$]+)\$", clean_cell)
                if m_only:
                    color_hex = "#ffffff" if r_idx == 0 else "#0f172a"
                    rendered = _render_latex_to_png(
                        m_only.group(1),
                        font_size=10.5,
                        text_color=color_hex,
                        dpi=300,
                    )
                    if rendered:
                        png_path, w_mm, h_mm = rendered
                        # Clamp only if wider than column; never upscale small formulas!
                        if w_mm > inner_col_w:
                            scale = inner_col_w / w_mm
                            w_mm *= scale
                            h_mm *= scale
                        self.temp_images.append(png_path)
                        cell_images[(r_idx, c_idx)] = (png_path, w_mm, h_mm)

        self.set_draw_color(148, 163, 184)
        self.set_line_width(0.28)

        for r_idx, row_data in enumerate(normalized_rows):
            is_header = r_idx == 0
            self.set_font(font_name, "B" if is_header else "", 9.5)

            # Calculate exact row height needed for text wrapping + math images
            max_content_h = 5.5
            for c_idx, cell_val in enumerate(row_data):
                if (r_idx, c_idx) in cell_images:
                    _, _, h_mm = cell_images[(r_idx, c_idx)]
                    max_content_h = max(max_content_h, h_mm)
                else:
                    disp = _fallback_unicode_math(cell_val).replace("**", "").strip()
                    if disp:
                        lines = self.multi_cell(
                            w=inner_col_w,
                            h=5.2,
                            text=disp,
                            dry_run=True,
                            output="LINES",
                        )
                        max_content_h = max(max_content_h, len(lines) * 5.2)

            row_h = max_content_h + pad_y * 2

            # Page break check before drawing row
            if self.get_y() + row_h > self.page_break_trigger:
                self.add_page()

            y_row = self.get_y()
            for c_idx, cell_val in enumerate(row_data):
                x_cell = self.l_margin + c_idx * col_w

                if is_header:
                    self.set_fill_color(15, 23, 42)
                    self.set_text_color(255, 255, 255)
                elif r_idx % 2 == 1:
                    self.set_fill_color(255, 255, 255)
                    self.set_text_color(15, 23, 42)
                else:
                    self.set_fill_color(248, 250, 252)
                    self.set_text_color(15, 23, 42)

                # Draw cell background & border
                self.rect(x_cell, y_row, col_w, row_h, style="DF")

                if (r_idx, c_idx) in cell_images:
                    png_path, w_mm, h_mm = cell_images[(r_idx, c_idx)]
                    img_x = x_cell + pad_x
                    img_y = y_row + (row_h - h_mm) / 2
                    self.image(png_path, x=img_x, y=img_y, w=w_mm, h=h_mm)
                else:
                    disp = _fallback_unicode_math(cell_val).replace("**", "").strip()
                    if disp:
                        self.set_xy(x_cell + pad_x, y_row + pad_y)
                        self.multi_cell(
                            w=inner_col_w,
                            h=5.2,
                            text=disp,
                            border=0,
                            align="L",
                        )

            self.set_xy(self.l_margin, y_row + row_h)

        self.ln(3.5)


def markdown_to_pdf_bytes(markdown_text: str, title: str = "Study Notes") -> bytes:
    """Converts Markdown notes/solutions with LaTeX into a clean A4 PDF with real stacked math."""
    reg_font, bold_font = _find_unicode_fonts()
    clean_title = _strip_emojis(title).strip() or "Study Notes"

    pdf = _StudyPDF(doc_title=clean_title, font_family="StudyFont" if reg_font else "Helvetica")
    pdf.set_margins(left=14, top=18, right=14)
    pdf.alias_nb_pages()
    pdf.set_auto_page_break(auto=True, margin=16)

    if reg_font:
        pdf.add_font("StudyFont", "", reg_font)
        pdf.add_font("StudyFont", "B", bold_font or reg_font)
        font_name = "StudyFont"
    else:
        font_name = "Helvetica"

    pdf.add_page()

    try:
        # Document Title Banner
        pdf.set_font(font_name, "B", 16)
        pdf.set_text_color(15, 23, 42)
        pdf.write_block(8, clean_title)
        pdf.set_draw_color(56, 189, 248)
        pdf.set_line_width(0.6)
        pdf.line(pdf.l_margin, pdf.get_y() + 1, 210 - pdf.r_margin, pdf.get_y() + 1)
        pdf.ln(5)

        in_code_block = False
        code_lines: list[str] = []
        pending_table_rows: list[list[str]] = []

        def _flush_table() -> None:
            nonlocal pending_table_rows
            if pending_table_rows:
                pdf.render_math_table(pending_table_rows, font_name)
                pending_table_rows = []

        for raw_line in markdown_text.splitlines():
            line = _strip_emojis(raw_line.rstrip())

            if line.strip().startswith("```"):
                _flush_table()
                if in_code_block:
                    if code_lines:
                        pdf.set_fill_color(241, 245, 249)
                        pdf.set_text_color(30, 41, 59)
                        pdf.set_font("Courier", "", 9)
                        pdf.write_block(4.8, "\n".join(code_lines), border=1, fill=True)
                        pdf.ln(2.5)
                    code_lines = []
                    in_code_block = False
                else:
                    in_code_block = True
                continue

            if in_code_block:
                code_lines.append(line)
                continue

            stripped = line.strip()
            if not stripped:
                _flush_table()
                pdf.ln(2.2)
                continue

            # Horizontal divider (---)
            if re.match(r"^-{3,}$", stripped):
                _flush_table()
                pdf.ln(2)
                pdf.set_draw_color(203, 213, 225)
                pdf.set_line_width(0.3)
                pdf.line(pdf.l_margin, pdf.get_y(), 210 - pdf.r_margin, pdf.get_y())
                pdf.ln(3)
                continue

            # Markdown Table Row
            if stripped.startswith("|") and stripped.endswith("|"):
                if re.match(r"^\|[\s:-]+(?:\|[\s:-]+)+\|$", stripped):
                    continue
                cells = _split_markdown_table_row(stripped.replace("`", ""))
                if cells:
                    pending_table_rows.append(cells)
                continue
            else:
                _flush_table()

            # Standalone Display Math Block: $$ ... $$
            display_match = re.fullmatch(r"\$\$(.+)\$\$", stripped)
            if display_match:
                pdf.render_display_equation(display_match.group(1), highlight=False)
                continue

            # Headings (#, ##, ###, ####, #####)
            if re.match(r"^#{4,6}\s+", stripped):
                pdf.ln(2.5)
                pdf.set_font(font_name, "B", 11.5)
                pdf.set_text_color(30, 41, 59)
                heading_txt = _fallback_unicode_math(re.sub(r"^#{4,6}\s+", "", stripped)).replace("**", "")
                pdf.write_block(6.4, heading_txt)
                pdf.ln(1)
                continue
            elif stripped.startswith("### "):
                pdf.ln(3)
                pdf.set_font(font_name, "B", 12.5)
                pdf.set_text_color(15, 23, 42)
                heading_txt = _fallback_unicode_math(stripped.lstrip("# ")).replace("**", "")
                pdf.write_block(6.8, heading_txt)
                pdf.ln(1.5)
                continue
            elif stripped.startswith("## "):
                pdf.ln(4)
                pdf.set_font(font_name, "B", 14)
                pdf.set_text_color(3, 105, 161)
                heading_txt = _fallback_unicode_math(stripped.lstrip("# ")).replace("**", "")
                pdf.write_block(7.5, heading_txt)
                pdf.ln(1.5)
                continue
            elif stripped.startswith("# "):
                pdf.ln(4)
                pdf.set_font(font_name, "B", 15.5)
                pdf.set_text_color(15, 23, 42)
                heading_txt = _fallback_unicode_math(stripped.lstrip("# ")).replace("**", "")
                pdf.write_block(8, heading_txt)
                pdf.ln(2)
                continue

            # Highlighted Final Answer Callout
            final_match = re.match(r"^(?:\*\*)?Final Answer\s*:?\s*(?:\*\*)?\s*(.*)$", stripped, flags=re.IGNORECASE)
            if final_match:
                pdf.ln(1.5)
                pdf.set_font(font_name, "B", 11)
                pdf.set_text_color(3, 105, 161)
                pdf.write_block(6.5, "Final Answer:")
                ans_body = final_match.group(1).strip()
                if ans_body:
                    tex_ans = re.fullmatch(r"\$\$?(.+?)\$\$?", ans_body)
                    if tex_ans:
                        pdf.render_display_equation(tex_ans.group(1), highlight=True)
                    else:
                        pdf.set_font(font_name, "", 10.8)
                        pdf.set_text_color(15, 23, 42)
                        pdf.set_fill_color(240, 249, 255)
                        pdf.set_draw_color(56, 189, 248)
                        pdf.write_block(6.8, f"  {_fallback_unicode_math(ans_body)}", border="L", fill=True, markdown=True)
                pdf.ln(2)
                continue

            # Bullet points & standard lines
            if re.match(r"^[-*•]\s+", stripped):
                body = re.sub(r"^[-*•]\s+", "", stripped).strip()
                clean_body = _fallback_unicode_math(body).replace("`", "")
                pdf.set_font(font_name, "", 10.5)
                pdf.set_text_color(30, 41, 59)
                pdf.write_block(6.2, f"  •  {clean_body}", markdown=True)
                pdf.ln(1)
            else:
                clean_body = _fallback_unicode_math(stripped).replace("`", "")
                pdf.set_font(font_name, "", 10.5)
                pdf.set_text_color(30, 41, 59)
                pdf.write_block(6.2, clean_body, markdown=True)
                pdf.ln(1)

        _flush_table()

        out_buf = io.BytesIO()
        pdf.output(out_buf)
        return out_buf.getvalue()
    finally:
        for img_path in pdf.temp_images:
            if os.path.exists(img_path):
                try:
                    os.remove(img_path)
                except OSError:
                    pass