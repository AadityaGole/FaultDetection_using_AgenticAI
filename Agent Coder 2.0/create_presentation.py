"""Script to generate the presentation for Fault Detection using Agentic AI."""

from __future__ import annotations
import os
from pathlib import Path
import pptx
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.enum.shapes import MSO_SHAPE

# Paths
IMAGE_PATH = r"C:/Users/aadit/.gemini/antigravity/brain/d52a60d3-72e5-4005-adb6-088e369eade3/.user_uploaded/media_1794810374873_7b713342.png"
OUTPUT_PATH = r"Fault_Detection_Agentic_AI_Presentation.pptx"

# Modern Color Palette
DARK_NAVY = RGBColor(15, 23, 42)      # #0F172A
SLATE_DARK = RGBColor(30, 41, 59)     # #1E293B
SLATE_TEXT = RGBColor(71, 85, 105)    # #475569
MUTED_TEXT = RGBColor(148, 163, 184)  # #94A3B8
PRIMARY_BLUE = RGBColor(37, 99, 235)  # #2563EB
ACCENT_CYAN = RGBColor(2, 132, 199)   # #0284C7
EMERALD_GREEN = RGBColor(16, 185, 129)# #10B981
CORAL_RED = RGBColor(239, 68, 68)     # #EF4444
AMBER_GOLD = RGBColor(245, 158, 11)   # #F59E0B
BG_LIGHT = RGBColor(248, 250, 252)    # #F8FAFC
CARD_BG = RGBColor(255, 255, 255)     # #FFFFFF
CARD_BORDER = RGBColor(226, 232, 240) # #E2E8F0
CARD_MUTED_BG = RGBColor(241, 245, 249) # #F1F5F9

def create_deck():
    prs = pptx.Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank_layout = prs.slide_layouts[6]

    def set_slide_background(slide, color):
        bg = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, Inches(13.333), Inches(7.5))
        bg.fill.solid()
        bg.fill.fore_color.rgb = color
        bg.line.fill.background()
        return bg

    def add_header(slide, title_text, category_tag="PROJECT PROGRESS & EVALUATION"):
        # Category Tag Badge
        tag_box = slide.shapes.add_textbox(Inches(0.8), Inches(0.45), Inches(8.0), Inches(0.35))
        tf_tag = tag_box.text_frame
        tf_tag.word_wrap = True
        tf_tag.margin_left = tf_tag.margin_top = tf_tag.margin_right = tf_tag.margin_bottom = 0
        p_tag = tf_tag.paragraphs[0]
        p_tag.text = category_tag.upper()
        p_tag.font.size = Pt(10)
        p_tag.font.bold = True
        p_tag.font.color.rgb = PRIMARY_BLUE
        p_tag.font.name = "Calibri"

        # Main Title
        title_box = slide.shapes.add_textbox(Inches(0.8), Inches(0.75), Inches(11.5), Inches(0.65))
        tf_title = title_box.text_frame
        tf_title.word_wrap = True
        tf_title.margin_left = tf_title.margin_top = tf_title.margin_right = tf_title.margin_bottom = 0
        p_title = tf_title.paragraphs[0]
        p_title.text = title_text
        p_title.font.size = Pt(22)
        p_title.font.bold = True
        p_title.font.color.rgb = DARK_NAVY
        p_title.font.name = "Calibri"

        # Subtle separator line
        sep = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.8), Inches(1.45), Inches(11.733), Inches(0.02))
        sep.fill.solid()
        sep.fill.fore_color.rgb = CARD_BORDER
        sep.line.fill.background()

    def add_card(slide, left, top, width, height, bg_color=CARD_BG, border_color=CARD_BORDER):
        card = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, left, top, width, height)
        card.fill.solid()
        card.fill.fore_color.rgb = bg_color
        if border_color:
            card.line.color.rgb = border_color
            card.line.width = Pt(1)
        else:
            card.line.fill.background()
        return card

    # ==========================================
    # SLIDE 1: Title Slide (Dark Executive Theme)
    # ==========================================
    s1 = prs.slides.add_slide(blank_layout)
    set_slide_background(s1, DARK_NAVY)

    # Accent decorative bar
    bar = s1.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(1.2), Inches(1.6), Inches(0.8), Inches(0.08))
    bar.fill.solid()
    bar.fill.fore_color.rgb = PRIMARY_BLUE
    bar.line.fill.background()

    tbox1 = s1.shapes.add_textbox(Inches(1.2), Inches(1.8), Inches(11.0), Inches(2.2))
    tf1 = tbox1.text_frame
    tf1.word_wrap = True
    p1 = tf1.paragraphs[0]
    p1.text = "Fault Detection in Agentic AI"
    p1.font.size = Pt(38)
    p1.font.bold = True
    p1.font.color.rgb = RGBColor(255, 255, 255)
    p1.font.name = "Calibri"

    p2 = tf1.add_paragraph()
    p2.text = "Dual-Engine Testing Architecture & Comparative Prompt Evaluation on BFCL"
    p2.font.size = Pt(20)
    p2.font.color.rgb = RGBColor(191, 219, 254) # Light Blue
    p2.space_before = Pt(12)

    # Subtitle card / info
    infocard = add_card(s1, Inches(1.2), Inches(4.3), Inches(10.9), Inches(2.2), bg_color=SLATE_DARK, border_color=PRIMARY_BLUE)
    infotbox = s1.shapes.add_textbox(Inches(1.5), Inches(4.5), Inches(10.3), Inches(1.8))
    itf = infotbox.text_frame
    itf.word_wrap = True

    ip1 = itf.paragraphs[0]
    ip1.text = "Project Scope & Presentation Outline:"
    ip1.font.size = Pt(14)
    ip1.font.bold = True
    ip1.font.color.rgb = RGBColor(255, 255, 255)

    bullets = [
        ("Architecture & Flowchart: ", "Dual testing pathways combining functional unit tests with formal spec property tests."),
        ("What We Have Done: ", "End-to-end multi-turn benchmark execution on Berkeley Function-Calling Leaderboard (80 tasks)."),
        ("Comparative Prompt Evaluation: ", "In-depth comparison of Monolithic (v2) vs. Atomic (v3) prompting methods."),
        ("Empirical Findings: ", "Analysis of why neither prompt is strictly better—examining fault sensitivity vs. workflow tolerance.")
    ]
    for b_title, b_desc in bullets:
        p = itf.add_paragraph()
        p.space_before = Pt(6)
        r1 = p.add_run()
        r1.text = "• " + b_title
        r1.font.bold = True
        r1.font.size = Pt(12)
        r1.font.color.rgb = RGBColor(147, 197, 253)
        r2 = p.add_run()
        r2.text = b_desc
        r2.font.size = Pt(12)
        r2.font.color.rgb = RGBColor(226, 232, 240)

    # ==========================================
    # SLIDE 2: Flowchart & Dual-Engine Architecture
    # ==========================================
    s2 = prs.slides.add_slide(blank_layout)
    set_slide_background(s2, BG_LIGHT)
    add_header(s2, "System Architecture: Dual-Engine Verification Flowchart", "SYSTEM DESIGN & FLOWCHART")

    # Left Container Card for Image
    img_card = add_card(s2, Inches(0.8), Inches(1.65), Inches(5.3), Inches(5.4), bg_color=CARD_BG, border_color=CARD_BORDER)
    if os.path.exists(IMAGE_PATH):
        # Insert image nicely inside the card
        s2.shapes.add_picture(IMAGE_PATH, Inches(0.95), Inches(1.8), width=Inches(5.0))
    else:
        # Placeholder text frame if image missing
        pbox = s2.shapes.add_textbox(Inches(1.0), Inches(3.5), Inches(4.9), Inches(1.5))
        pbox.text_frame.text = "[ Flowchart Image Placeholder ]"

    # Right Container Card for Flowchart Explanation
    exp_card = add_card(s2, Inches(6.3), Inches(1.65), Inches(6.233), Inches(5.4), bg_color=CARD_BG, border_color=CARD_BORDER)
    exp_tbox = s2.shapes.add_textbox(Inches(6.55), Inches(1.85), Inches(5.75), Inches(5.0))
    etf = exp_tbox.text_frame
    etf.word_wrap = True

    ep1 = etf.paragraphs[0]
    ep1.text = "Architecture Walkthrough & Component Mapping"
    ep1.font.size = Pt(16)
    ep1.font.bold = True
    ep1.font.color.rgb = DARK_NAVY

    flow_points = [
        ("1. Dataset (Root)", "Source task definitions, user turns, and tool schemas (e.g. BFCL multi-turn benchmark scenarios)."),
        ("2. Center Path (Prompt → Code Generation)", "The agent executes multi-turn tool calling, producing a recorded execution trajectory of API invocations and arguments."),
        ("3. Left Path (Test Case Gen → Test Execution 1)", "Traditional functional testing engine: generates and executes concrete unit test cases against model responses to verify basic input/output behavior."),
        ("4. Right Path (Formal Spec + Property Tests → Test Execution 2)", "Formal verification engine: synthesizes state-transition specifications (pre/post-conditions, invariants) and generates property-based pytest checks."),
        ("5. Dual Convergence (Results)", "Both execution pathways independently validate the generated trajectory, producing a cross-checked, high-assurance fault detection report.")
    ]

    for fp_title, fp_desc in flow_points:
        p = etf.add_paragraph()
        p.space_before = Pt(8)
        r1 = p.add_run()
        r1.text = fp_title + "\n"
        r1.font.bold = True
        r1.font.size = Pt(11.5)
        r1.font.color.rgb = PRIMARY_BLUE
        r2 = p.add_run()
        r2.text = fp_desc
        r2.font.size = Pt(11)
        r2.font.color.rgb = SLATE_TEXT

    # ==========================================
    # SLIDE 3: Flowchart Deep Dive: Why Dual Execution?
    # ==========================================
    s3 = prs.slides.add_slide(blank_layout)
    set_slide_background(s3, BG_LIGHT)
    add_header(s3, "Flowchart Deep Dive: Unit Testing vs. Property-Based Testing", "THEORETICAL FOUNDATION")

    # Column 1: Test Execution 1
    c1 = add_card(s3, Inches(0.8), Inches(1.65), Inches(5.7), Inches(5.4), bg_color=CARD_BG, border_color=CARD_BORDER)
    tb1 = s3.shapes.add_textbox(Inches(1.05), Inches(1.9), Inches(5.2), Inches(4.9))
    tf1 = tb1.text_frame
    tf1.word_wrap = True

    p = tf1.paragraphs[0]
    p.text = "Branch A: Test Execution 1 (Unit Testing)"
    p.font.size = Pt(16)
    p.font.bold = True
    p.font.color.rgb = PRIMARY_BLUE

    points_1 = [
        ("Paradigm: ", "Example-based verification using specific concrete inputs and expected outputs."),
        ("Strengths: ", "Fast execution, simple assertion structures, and effective at checking direct return values on fixed test vectors."),
        ("Core Limitation: ", "Brittle to multi-step reasoning variations. If the agent changes the order of equivalent steps or uses valid alternative parameters, unit tests produce false rejections."),
        ("Oracle Nature: ", "Syntactic and localized—checks whether the output matches an exact pre-recorded mock string."),
        ("Role in Flowchart: ", "Acts as the baseline sanity gate for obvious syntax and schema errors.")
    ]
    for pt_name, pt_val in points_1:
        p = tf1.add_paragraph()
        p.space_before = Pt(8)
        r1 = p.add_run()
        r1.text = pt_name
        r1.font.bold = True
        r1.font.size = Pt(11.5)
        r1.font.color.rgb = DARK_NAVY
        r2 = p.add_run()
        r2.text = pt_val
        r2.font.size = Pt(11)
        r2.font.color.rgb = SLATE_TEXT

    # Column 2: Test Execution 2
    c2 = add_card(s3, Inches(6.8), Inches(1.65), Inches(5.733), Inches(5.4), bg_color=CARD_BG, border_color=PRIMARY_BLUE)
    tb2 = s3.shapes.add_textbox(Inches(7.05), Inches(1.9), Inches(5.2), Inches(4.9))
    tf2 = tb2.text_frame
    tf2.word_wrap = True

    p = tf2.paragraphs[0]
    p.text = "Branch B: Test Execution 2 (Property & Formal Spec)"
    p.font.size = Pt(16)
    p.font.bold = True
    p.font.color.rgb = ACCENT_CYAN

    points_2 = [
        ("Paradigm: ", "Invariant-based verification grounded in formal State Transition Systems (STS)."),
        ("Strengths: ", "Verifies universal properties: ∀ x ∈ X: P(x, f(x)). Checks causal invariants (e.g. navigation before mutation) and parameter integrity."),
        ("Core Advantage: ", "Invariant preservation without brittle overfitting. Allows the agent flexibility in multi-turn reasoning while strictly catching hallucinations."),
        ("Oracle Nature: ", "Semantic and contract-driven—checks preconditions, postconditions, and schema bounds."),
        ("Role in Flowchart: ", "Acts as the advanced safety and soundness filter, catching subtle multi-turn hallucinations that unit tests overlook.")
    ]
    for pt_name, pt_val in points_2:
        p = tf2.add_paragraph()
        p.space_before = Pt(8)
        r1 = p.add_run()
        r1.text = pt_name
        r1.font.bold = True
        r1.font.size = Pt(11.5)
        r1.font.color.rgb = DARK_NAVY
        r2 = p.add_run()
        r2.text = pt_val
        r2.font.size = Pt(11)
        r2.font.color.rgb = SLATE_TEXT

    # ==========================================
    # SLIDE 4: Everything We Have Done
    # ==========================================
    s4 = prs.slides.add_slide(blank_layout)
    set_slide_background(s4, BG_LIGHT)
    add_header(s4, "Project Execution: Everything We Have Built & Completed", "IMPLEMENTATION MILESTONES")

    cards_data = [
        ("1. Multi-Turn BFCL Trajectory Runner", 
         "• Implemented end-to-end multi-turn benchmark runner for BFCL.\n• Tested across 4 mock-backed categories: Base, Miss-Func, Miss-Param, and Long-Context (80 tasks total).\n• Built persistent checkpointing with --resume and automated 429/503 retry backoff.", 
         Inches(0.8), Inches(1.65)),
        ("2. 3-Stage Formal Specification System", 
         "• Developed the STS pipeline: Annotation → Lifting → Translation → Schema Validation.\n• Generated contract operations, actionable user sentences, and state invariants.\n• Achieved 100.0% validation rate across all 80 benchmark tasks.", 
         Inches(6.8), Inches(1.65)),
        ("3. Dynamic Sandboxed Property Context", 
         "• Built runtime bfcl_property_context exposing CALLS, TOOL_SCHEMAS, and FORMAL_SPEC.\n• Enabled deterministic pytest execution without test leakage or access to ground truth.\n• Zero benchmark artifacts exposed to the test generator.", 
         Inches(0.8), Inches(4.35)),
        ("4. Dual Environment & Official Oracle", 
         "• Integrated dual-Python environment: Python 3.14 (main pipeline) + Python 3.12 (.venv-bfcl).\n• Connected Berkeley's official ground-truth checker for joint agreement analysis.\n• Eliminated serializer crashes by handling Python sets and complex objects.", 
         Inches(6.8), Inches(4.35))
    ]

    for title, text, left, top in cards_data:
        add_card(s4, left, top, Inches(5.7), Inches(2.6), bg_color=CARD_BG, border_color=CARD_BORDER)
        tb = s4.shapes.add_textbox(left + Inches(0.2), top + Inches(0.18), Inches(5.3), Inches(2.2))
        tf = tb.text_frame
        tf.word_wrap = True
        pt = tf.paragraphs[0]
        pt.text = title
        pt.font.size = Pt(14)
        pt.font.bold = True
        pt.font.color.rgb = DARK_NAVY

        for line in text.split("\n"):
            p = tf.add_paragraph()
            p.text = line
            p.font.size = Pt(11)
            p.font.color.rgb = SLATE_TEXT
            p.space_before = Pt(3)

    # ==========================================
    # SLIDE 5: Comparing Two Prompting Paradigms
    # ==========================================
    s5 = prs.slides.add_slide(blank_layout)
    set_slide_background(s5, BG_LIGHT)
    add_header(s5, "Comparative Prompt Study: Setup & Methodology", "PROMPT COMPARISON")

    # Card Left: Prompt A (Method v2)
    ca = add_card(s5, Inches(0.8), Inches(1.65), Inches(5.7), Inches(5.4), bg_color=CARD_BG, border_color=CARD_BORDER)
    tba = s5.shapes.add_textbox(Inches(1.05), Inches(1.85), Inches(5.2), Inches(5.0))
    tfa = tba.text_frame
    tfa.word_wrap = True

    pa = tfa.paragraphs[0]
    pa.text = "Prompt A: Grounded Monolithic (v2)"
    pa.font.size = Pt(16)
    pa.font.bold = True
    pa.font.color.rgb = DARK_NAVY

    pa_desc = [
        ("Core Structure: ", "Generates unified, multi-assertion test functions combining schema validity, task completion, and invariant checks."),
        ("Verification Focus: ", "Checks general trajectory structure, ensures tools exist in schemas, and enforces formal spec operations."),
        ("Fault Tolerance: ", "Moderately forgiving of partial argument variations as long as the overall task goal is achieved."),
        ("Limitation: ", "Test Masking: If an early assertion in a monolithic function fails, subsequent assertions never execute, obscuring which sub-properties actually passed."),
        ("Execution Style: ", "Single-stage holistic pytest synthesis.")
    ]
    for k, v in pa_desc:
        p = tfa.add_paragraph()
        p.space_before = Pt(8)
        r1 = p.add_run()
        r1.text = k
        r1.font.bold = True
        r1.font.size = Pt(11.5)
        r1.font.color.rgb = PRIMARY_BLUE
        r2 = p.add_run()
        r2.text = v
        r2.font.size = Pt(11)
        r2.font.color.rgb = SLATE_TEXT

    # Card Right: Prompt B (Method v3)
    cb = add_card(s5, Inches(6.8), Inches(1.65), Inches(5.733), Inches(5.4), bg_color=CARD_BG, border_color=PRIMARY_BLUE)
    tbb = s5.shapes.add_textbox(Inches(7.05), Inches(1.85), Inches(5.2), Inches(5.0))
    tfb = tbb.text_frame
    tfb.word_wrap = True

    pb = tfb.paragraphs[0]
    pb.text = "Prompt B: Atomic Decomposition (v3)"
    pb.font.size = Pt(16)
    pb.font.bold = True
    pb.font.color.rgb = PRIMARY_BLUE

    pb_desc = [
        ("Core Structure: ", "Decomposes testing into isolated single-property functions (1 property = 1 test function), grounded in CMU/UBC PBT literature."),
        ("Verification Focus: ", "Strict schema type checks (int, string, bool), exact mathematical parameter matches (e.g. lines == 20), and boundary extremes."),
        ("Fault Tolerance: ", "Strict and discriminative. Explicitly flags subtle parameter deviations and missing arguments."),
        ("Key Advantage: ", "Zero Test Masking: Pytest executes every property independently. A failure in parameter checks does not mask schema compliance."),
        ("Execution Style: ", "Multi-function atomic suite with defensive dictionary lookups.")
    ]
    for k, v in pb_desc:
        p = tfb.add_paragraph()
        p.space_before = Pt(8)
        r1 = p.add_run()
        r1.text = k
        r1.font.bold = True
        r1.font.size = Pt(11.5)
        r1.font.color.rgb = ACCENT_CYAN
        r2 = p.add_run()
        r2.text = v
        r2.font.size = Pt(11)
        r2.font.color.rgb = SLATE_TEXT

    # ==========================================
    # SLIDE 6: Quantitative Comparison Table (80 Tasks)
    # ==========================================
    s6 = prs.slides.add_slide(blank_layout)
    set_slide_background(s6, BG_LIGHT)
    add_header(s6, "Benchmark Results: Quantitative Comparison Across 80 Tasks", "EMPIRICAL EVALUATION")

    # Table Card
    add_card(s6, Inches(0.8), Inches(1.65), Inches(11.733), Inches(5.4), bg_color=CARD_BG, border_color=CARD_BORDER)

    # Insert Table
    rows = 6
    cols = 6
    table_shape = s6.shapes.add_table(rows, cols, Inches(1.0), Inches(1.85), Inches(11.333), Inches(3.6))
    table = table_shape.table

    col_widths = [Inches(2.6), Inches(1.2), Inches(1.9), Inches(1.9), Inches(1.6), Inches(2.133)]
    for i, w in enumerate(col_widths):
        table.columns[i].width = w

    headers = ["BFCL Category", "Tasks", "Prompt A (v2)", "Prompt B (v3)", "BFCL Oracle", "Empirical Behavior"]
    for i, h in enumerate(headers):
        cell = table.cell(0, i)
        cell.fill.solid()
        cell.fill.fore_color.rgb = DARK_NAVY
        p = cell.text_frame.paragraphs[0]
        p.text = h
        p.font.bold = True
        p.font.size = Pt(12)
        p.font.color.rgb = RGBColor(255, 255, 255)
        p.alignment = PP_ALIGN.CENTER if i in [1, 2, 3, 4] else PP_ALIGN.LEFT

    table_data = [
        ("multi_turn_base", "20", "16 / 20 (80.0%)", "18 / 20 (90.0%)", "9 / 20 (45.0%)", "v3 +10% (Eliminated brittle sequencing)"),
        ("multi_turn_miss_func", "20", "4 / 20 (20.0%)", "3 / 20 (15.0%)", "5 / 20 (25.0%)", "Both reject 80-85% hallucinated tools"),
        ("multi_turn_miss_param", "20", "15 / 20 (75.0%)", "11 / 20 (55.0%)", "4 / 20 (20.0%)", "v3 caught subtle parameter bugs (lines=10)"),
        ("multi_turn_long_context", "20", "14 / 20 (70.0%)", "15 / 20 (75.0%)", "8 / 20 (40.0%)", "v3 +5% (Robust multi-turn invariants)"),
        ("TOTAL / BENCHMARK", "80", "49 / 80 (61.3%)", "47 / 80 (58.8%)", "26 / 80 (32.5%)", "Net difference: -2.5% (~60% parity)")
    ]

    for row_idx, row_vals in enumerate(table_data, start=1):
        for col_idx, val in enumerate(row_vals):
            cell = table.cell(row_idx, col_idx)
            cell.fill.solid()
            if row_idx == 5:
                cell.fill.fore_color.rgb = CARD_MUTED_BG
            else:
                cell.fill.fore_color.rgb = CARD_BG
            p = cell.text_frame.paragraphs[0]
            p.text = val
            p.font.size = Pt(11)
            p.font.color.rgb = DARK_NAVY
            if row_idx == 5:
                p.font.bold = True
            if col_idx in [1, 2, 3, 4]:
                p.alignment = PP_ALIGN.CENTER
                if col_idx in [2, 3] and "90.0%" in val:
                    p.font.color.rgb = EMERALD_GREEN
                    p.font.bold = True

    # Note below table
    note_box = s6.shapes.add_textbox(Inches(1.0), Inches(5.7), Inches(11.333), Inches(1.1))
    ntf = note_box.text_frame
    ntf.word_wrap = True
    np1 = ntf.paragraphs[0]
    np1.text = "Key Takeaway from Table:"
    np1.font.bold = True
    np1.font.size = Pt(12)
    np1.font.color.rgb = DARK_NAVY
    np2 = ntf.add_paragraph()
    np2.text = "Across 80 tasks, both prompts achieve virtually identical overall pass rates (~60%). However, their distributions reveal critical trade-offs: Prompt B achieved higher validity on standard tasks (90% vs 80%) while demonstrating much stricter fault sensitivity on parameter-defect tasks."
    np2.font.size = Pt(11)
    np2.font.color.rgb = SLATE_TEXT
    np2.space_before = Pt(3)

    # ==========================================
    # SLIDE 7: Why Neither Prompt is Strictly Better
    # ==========================================
    s7 = prs.slides.add_slide(blank_layout)
    set_slide_background(s7, BG_LIGHT)
    add_header(s7, "In-Depth Analysis: Why Neither Prompt is Strictly 'Better'", "TRADE-OFF ANALYSIS")

    # 3 Horizontal Trade-off Cards
    t_cards = [
        ("Trade-Off 1: High Fault Sensitivity vs. Workflow Tolerance",
         "• Prompt B (v3) specifically caught real parameter bugs that Prompt A (v2) tolerated:\n"
         "  - Task miss_param_1: Caught model calling tail with lines=10 instead of requested lines=20.\n"
         "  - Task miss_param_3: Caught model creating folder 'gathered_files' instead of 'backup_tests'.\n"
         "• While this lowered v3's raw pass rate in miss_param (55% vs 75%), it proved v3 is a more sensitive fault detector.",
         PRIMARY_BLUE),
        ("Trade-Off 2: Granular Localization vs. All-or-Nothing Pass/Fail",
         "• Monolithic Prompt A fails the entire function if one assertion triggers, masking whether other tools passed.\n"
         "• Atomic Prompt B runs independent tests per property. In failed tasks, pytest reported '3 passed, 1 failed',\n"
         "  providing transparent diagnostics on exactly which constraint failed without masking successful sub-actions.",
         ACCENT_CYAN),
        ("Trade-Off 3: Engineering Context Dictates the Preferred Method",
         "• Neither prompt is universally superior; each satisfies a distinct engineering goal:\n"
         "  - Prompt A (Monolithic) is ideal for Acceptance Testing: forgiving of non-critical parameter nuances.\n"
         "  - Prompt B (Atomic) is ideal for Safety-Critical Defect Discovery: strictly flags subtle argument drifts.",
         EMERALD_GREEN)
    ]

    for idx, (title, content, bar_color) in enumerate(t_cards):
        top_pos = Inches(1.65 + idx * 1.8)
        card = add_card(s7, Inches(0.8), top_pos, Inches(11.733), Inches(1.6), bg_color=CARD_BG, border_color=CARD_BORDER)
        
        # Color indicator tag on left of card
        itag = s7.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.8), top_pos, Inches(0.12), Inches(1.6))
        itag.fill.solid()
        itag.fill.fore_color.rgb = bar_color
        itag.line.fill.background()

        tb = s7.shapes.add_textbox(Inches(1.15), top_pos + Inches(0.1), Inches(11.2), Inches(1.4))
        tf = tb.text_frame
        tf.word_wrap = True
        pt = tf.paragraphs[0]
        pt.text = title
        pt.font.size = Pt(13)
        pt.font.bold = True
        pt.font.color.rgb = DARK_NAVY

        for line in content.split("\n"):
            p = tf.add_paragraph()
            p.text = line
            p.font.size = Pt(10.5)
            p.font.color.rgb = SLATE_TEXT
            p.space_before = Pt(2)

    # ==========================================
    # SLIDE 8: Joint Oracle Consensus: BFCL vs Pytest
    # ==========================================
    s8 = prs.slides.add_slide(blank_layout)
    set_slide_background(s8, BG_LIGHT)
    add_header(s8, "Joint Oracle Analysis: Official BFCL vs. Generated Pytest", "DUAL VERIFICATION")

    # Left Card: 2x2 Matrix
    c_mat = add_card(s8, Inches(0.8), Inches(1.65), Inches(5.7), Inches(5.4), bg_color=CARD_BG, border_color=CARD_BORDER)
    tb_mat = s8.shapes.add_textbox(Inches(1.05), Inches(1.9), Inches(5.2), Inches(4.9))
    tf_mat = tb_mat.text_frame
    tf_mat.word_wrap = True

    p = tf_mat.paragraphs[0]
    p.text = "Joint Verification Distribution (80 Tasks)"
    p.font.size = Pt(16)
    p.font.bold = True
    p.font.color.rgb = DARK_NAVY

    mat_items = [
        ("Both Passed (Joint Agreement): 16 / 80 (20.0%)", 
         "Highest confidence: Trajectory satisfies both internal benchmark mock state and formal property invariants.", EMERALD_GREEN),
        ("Both Failed (Fault Concordance): 23 / 80 (28.7%)", 
         "Confirmed defect: Property tests successfully rejected flawed trajectories also failed by the official evaluator.", CORAL_RED),
        ("Pytest Passed, BFCL Failed: 31 / 80 (38.8%)", 
         "Trajectory satisfied all observable user requirements and tool schemas, but diverged on hidden internal mock state.", PRIMARY_BLUE),
        ("BFCL Passed, Pytest Failed: 10 / 80 (12.5%)", 
         "Trajectory passed mock state, but property tests enforced stricter schema or parameter invariants.", AMBER_GOLD)
    ]

    for title, desc, col in mat_items:
        p = tf_mat.add_paragraph()
        p.space_before = Pt(8)
        r1 = p.add_run()
        r1.text = "• " + title + "\n"
        r1.font.bold = True
        r1.font.size = Pt(11.5)
        r1.font.color.rgb = col
        r2 = p.add_run()
        r2.text = desc
        r2.font.size = Pt(10.5)
        r2.font.color.rgb = SLATE_TEXT

    # Right Card: Theoretical Insights
    c_ins = add_card(s8, Inches(6.8), Inches(1.65), Inches(5.733), Inches(5.4), bg_color=CARD_BG, border_color=CARD_BORDER)
    tb_ins = s8.shapes.add_textbox(Inches(7.05), Inches(1.9), Inches(5.2), Inches(4.9))
    tf_ins = tb_ins.text_frame
    tf_ins.word_wrap = True

    p = tf_ins.paragraphs[0]
    p.text = "Why Dual Verification Matters"
    p.font.size = Pt(16)
    p.font.bold = True
    p.font.color.rgb = PRIMARY_BLUE

    insights = [
        ("Orthogonal Safety Layer: ", "Standard benchmark checkers rely on exact mock state comparisons, which are often brittle or uninformative. Property testing provides semantic validation directly against task requirements."),
        ("Detecting Unhandled Hallucinations: ", "In miss_func, official checkers often pass trajectories if the mock doesn't crash. Property tests caught non-existent tool calls (sort, diff) and failed 85% of them."),
        ("Observable Fact Grounding: ", "Property tests only inspect facts verifiable from the conversation and tool schemas, avoiding dependencies on hidden reference implementations."),
        ("Publication-Ready Metric: ", "Demonstrates an agreement rate of 48.8% between independent formal property checks and benchmark oracles, establishing a dual-layer verification protocol.")
    ]

    for k, v in insights:
        p = tf_ins.add_paragraph()
        p.space_before = Pt(8)
        r1 = p.add_run()
        r1.text = k
        r1.font.bold = True
        r1.font.size = Pt(11.5)
        r1.font.color.rgb = DARK_NAVY
        r2 = p.add_run()
        r2.text = v
        r2.font.size = Pt(11)
        r2.font.color.rgb = SLATE_TEXT

    # ==========================================
    # SLIDE 9: Project Conclusions & Academic Takeaways
    # ==========================================
    s9 = prs.slides.add_slide(blank_layout)
    set_slide_background(s9, BG_LIGHT)
    add_header(s9, "Summary & Academic Contributions (20-Credit Project)", "PROJECT CONCLUSION")

    concl_data = [
        ("1. End-to-End Multi-Turn Verification Framework",
         "Successfully integrated formal specification extraction and property-based test synthesis into AgentCoder 2.0 for multi-turn function calling on the BFCL leaderboard."),
        ("2. Empirical Resolution of Brittle Ordering",
         "Evolved the test generator prompt from an overly rigid pilot (20% pass rate) to robust grounded/atomic methods (60-90% pass rate) without sacrificing defect detection."),
        ("3. Systematic Prompt Comparison & Trade-off Characterization",
         "Demonstrated that Monolithic and Atomic prompts achieve parity in overall accuracy (~60%), but offer distinct operational trade-offs between broad tolerance and acute fault localization."),
        ("4. Strong Theoretical Literature Grounding",
         "Aligned the testing methodology with cutting-edge PBT literature (CMU/UBC ICSE 2024), adopting the formal evaluation triad: Validity, Soundness, and Fault Sensitivity.")
    ]

    for idx, (title, desc) in enumerate(concl_data):
        row = idx // 2
        col = idx % 2
        left = Inches(0.8 + col * 6.0)
        top = Inches(1.65 + row * 2.7)

        add_card(s9, left, top, Inches(5.7), Inches(2.45), bg_color=CARD_BG, border_color=PRIMARY_BLUE if idx==0 else CARD_BORDER)
        tb = s9.shapes.add_textbox(left + Inches(0.25), top + Inches(0.2), Inches(5.2), Inches(2.0))
        tf = tb.text_frame
        tf.word_wrap = True

        pt = tf.paragraphs[0]
        pt.text = title
        pt.font.size = Pt(14)
        pt.font.bold = True
        pt.font.color.rgb = DARK_NAVY

        p = tf.add_paragraph()
        p.text = desc
        p.font.size = Pt(11.5)
        p.font.color.rgb = SLATE_TEXT
        p.space_before = Pt(8)

    # Save presentation
    prs.save(OUTPUT_PATH)
    print(f"Presentation successfully created and saved to: {OUTPUT_PATH}")

if __name__ == "__main__":
    create_deck()
