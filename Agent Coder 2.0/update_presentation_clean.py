"""Generate a clean, minimal, concise presentation for Fault Detection in Agentic AI."""

from __future__ import annotations
import os
import pptx
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.enum.shapes import MSO_SHAPE

IMAGE_PATH = r"C:/Users/aadit/.gemini/antigravity/brain/d52a60d3-72e5-4005-adb6-088e369eade3/.user_uploaded/media_1794812745966_c8a1b65c.jpg"
PRIMARY_OUTPUT = r"Fault_Detection_Agentic_AI_Updated.pptx"
FALLBACK_OUTPUT = r"Fault_Detection_Agentic_AI_Final.pptx"

# Simple, professional minimal palette
COLOR_BLACK = RGBColor(15, 23, 42)      # Main text / titles (#0f172a)
COLOR_DARK = RGBColor(51, 65, 85)       # Body text (#334155)
COLOR_MUTED = RGBColor(100, 116, 139)   # Subtitles / notes (#64748b)
COLOR_LINE = RGBColor(226, 232, 240)    # Clean divider lines (#e2e8f0)
COLOR_BG = RGBColor(255, 255, 255)      # Clean white background (#ffffff)
COLOR_HEADER_BG = RGBColor(241, 245, 249) # Light gray for table header (#f1f5f9)
COLOR_ROW_ALT = RGBColor(248, 250, 252)   # Table alternating row (#f8fafc)

COLOR_RED = RGBColor(220, 38, 38)       # Real bug / defect
COLOR_BLUE = RGBColor(2, 132, 199)      # Critic / test
COLOR_PURPLE = RGBColor(124, 58, 237)   # Repair / patch
COLOR_GREEN = RGBColor(22, 163, 74)     # Benchmark pass / success
COLOR_AMBER = RGBColor(217, 119, 6)     # Spec error / warning

def create_deck():
    prs = pptx.Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank_layout = prs.slide_layouts[6]

    def set_white_bg(slide):
        bg = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, Inches(13.333), Inches(7.5))
        bg.fill.solid()
        bg.fill.fore_color.rgb = COLOR_BG
        bg.line.fill.background()
        return bg

    def add_header(slide, title_text, subtitle_text=None):
        tb = slide.shapes.add_textbox(Inches(0.8), Inches(0.5), Inches(11.733), Inches(1.0))
        tf = tb.text_frame
        tf.word_wrap = True
        tf.margin_left = tf.margin_top = tf.margin_right = tf.margin_bottom = 0
        
        p = tf.paragraphs[0]
        p.text = title_text
        p.font.size = Pt(22)
        p.font.bold = True
        p.font.color.rgb = COLOR_BLACK
        p.font.name = "Arial"

        if subtitle_text:
            p2 = tf.add_paragraph()
            p2.text = subtitle_text
            p2.font.size = Pt(12)
            p2.font.color.rgb = COLOR_MUTED
            p2.font.name = "Arial"
            p2.space_before = Pt(3)

        # Subtle clean divider line
        line = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.8), Inches(1.4), Inches(11.733), Inches(0.015))
        line.fill.solid()
        line.fill.fore_color.rgb = COLOR_LINE
        line.line.fill.background()

    # ==========================================
    # SLIDE 1: Title Slide (Clean & Minimal)
    # ==========================================
    s1 = prs.slides.add_slide(blank_layout)
    set_white_bg(s1)

    tbox1 = s1.shapes.add_textbox(Inches(1.0), Inches(2.2), Inches(11.3), Inches(2.5))
    tf1 = tbox1.text_frame
    tf1.word_wrap = True
    
    p = tf1.paragraphs[0]
    p.text = "Fault Detection in Agentic AI"
    p.font.size = Pt(34)
    p.font.bold = True
    p.font.color.rgb = COLOR_BLACK
    p.font.name = "Arial"

    p2 = tf1.add_paragraph()
    p2.text = "System Architecture & Comparative Evaluation of Property-Testing Prompts on BFCL"
    p2.font.size = Pt(16)
    p2.font.color.rgb = COLOR_DARK
    p2.font.name = "Arial"
    p2.space_before = Pt(10)

    p3 = tf1.add_paragraph()
    p3.text = "20-Credit Project Presentation | Berkeley Function-Calling Leaderboard (BFCL)"
    p3.font.size = Pt(12)
    p3.font.color.rgb = COLOR_MUTED
    p3.font.name = "Arial"
    p3.space_before = Pt(20)

    # ==========================================
    # SLIDE 2: Flowchart & Architecture
    # ==========================================
    s2 = prs.slides.add_slide(blank_layout)
    set_white_bg(s2)
    add_header(s2, "System Architecture: Dual-Engine Verification", "Flowchart overview and component breakdown")

    # Left: Image container
    if os.path.exists(IMAGE_PATH):
        s2.shapes.add_picture(IMAGE_PATH, Inches(0.8), Inches(1.65), width=Inches(5.0))

    # Right: Clean concise text
    tb2 = s2.shapes.add_textbox(Inches(6.2), Inches(1.65), Inches(6.3), Inches(5.2))
    tf2 = tb2.text_frame
    tf2.word_wrap = True

    flow_items = [
        ("BFCL Dataset (Root)", "Supplies multi-turn conversation tasks, tool schemas, and benchmark ground-truth test cases."),
        ("Center Path: Code Generation", "Code Gen Prompt → Code Generated: The agent's multi-turn tool calling trajectory, evaluated by both test branches."),
        ("Left Path: Unit Test Execution", "Unit Test Cases (BFCL Dataset) → Executed via Berkeley's internal checker to test mock state compliance (32.5%)."),
        ("Right Path: Property Test Execution", "Formal Spec Prompt → Spec Gen → Property Test Prompt → Property Tests: Synthesizes invariant pytest checks (58.8%)."),
        ("Dual Verification", "Both execution engines independently evaluate the same code/trajectory to measure agreement and fault detection.")
    ]

    for idx, (title, desc) in enumerate(flow_items):
        p = tf2.paragraphs[0] if idx == 0 else tf2.add_paragraph()
        p.space_before = Pt(12) if idx > 0 else Pt(0)
        
        r1 = p.add_run()
        r1.text = "• " + title + ": "
        r1.font.bold = True
        r1.font.size = Pt(12.5)
        r1.font.color.rgb = COLOR_BLACK
        
        r2 = p.add_run()
        r2.text = desc
        r2.font.size = Pt(12)
        r2.font.color.rgb = COLOR_DARK

    # ==========================================
    # SLIDE 3: What We Have Done (Summary)
    # ==========================================
    s3 = prs.slides.add_slide(blank_layout)
    set_white_bg(s3)
    add_header(s3, "Work Completed: Pipeline Implementation & Benchmark", "End-to-end framework execution on 80 tasks")

    tb3 = s3.shapes.add_textbox(Inches(0.8), Inches(1.65), Inches(11.7), Inches(5.2))
    tf3 = tb3.text_frame
    tf3.word_wrap = True

    work_items = [
        ("Multi-Turn Benchmark Run", "Executed 80 tasks across 4 BFCL mock categories: Base, Miss-Func, Miss-Param, and Long-Context (20 tasks each)."),
        ("Formal Specification Pipeline", "Built a 3-stage STS (Annotation → Lift → Translate) that extracted formal operations and state invariants with 100% validity."),
        ("Property Test Execution", "Ran generated pytest property suites directly against saved model trajectories using a clean sandboxed context (bfcl_property_context)."),
        ("Dual Verification with BFCL Evaluator", "Evaluated trajectories against Berkeley's official ground-truth checker (multi_turn_checker) to measure agreement with our property tests."),
        ("Closed-Loop Repair Pipeline", "Built a sequential self-healing pipeline where property test failures trigger conservative surgical patches, verified against official BFCL unit tests.")
    ]

    for idx, (title, desc) in enumerate(work_items):
        p = tf3.paragraphs[0] if idx == 0 else tf3.add_paragraph()
        p.space_before = Pt(14) if idx > 0 else Pt(0)
        
        r1 = p.add_run()
        r1.text = "• " + title + "\n   "
        r1.font.bold = True
        r1.font.size = Pt(13)
        r1.font.color.rgb = COLOR_BLACK
        
        r2 = p.add_run()
        r2.text = desc
        r2.font.size = Pt(12)
        r2.font.color.rgb = COLOR_DARK

    # ==========================================
    # SLIDE 4: Comparing 2 Different Prompts
    # ==========================================
    s4 = prs.slides.add_slide(blank_layout)
    set_white_bg(s4)
    add_header(s4, "Prompt Comparison: Prompt 1 (Monolithic) vs. Prompt 2 (Atomic)", "Two different testing paradigms evaluated on the same 80 tasks")

    # Column Left: Prompt 1
    tb4a = s4.shapes.add_textbox(Inches(0.8), Inches(1.65), Inches(5.6), Inches(5.2))
    tf4a = tb4a.text_frame
    tf4a.word_wrap = True
    
    p = tf4a.paragraphs[0]
    p.text = "Prompt 1: Monolithic (v2)"
    p.font.bold = True
    p.font.size = Pt(15)
    p.font.color.rgb = COLOR_BLACK

    p1_points = [
        ("Approach", "Generates multi-assertion test functions that check several requirements together in one block."),
        ("Focus", "Validates overall trajectory structure, tool presence, and formal spec operations."),
        ("Tolerance", "More forgiving of minor argument variations as long as the general task is accomplished."),
        ("Limitation", "Test masking: If one check fails early, later checks in the same function do not run.")
    ]
    for k, v in p1_points:
        p = tf4a.add_paragraph()
        p.space_before = Pt(10)
        r1 = p.add_run()
        r1.text = "• " + k + ": "
        r1.font.bold = True
        r1.font.size = Pt(12)
        r1.font.color.rgb = COLOR_BLACK
        r2 = p.add_run()
        r2.text = v
        r2.font.size = Pt(11.5)
        r2.font.color.rgb = COLOR_DARK

    # Column Right: Prompt 2
    tb4b = s4.shapes.add_textbox(Inches(6.8), Inches(1.65), Inches(5.7), Inches(5.2))
    tf4b = tb4b.text_frame
    tf4b.word_wrap = True
    
    p = tf4b.paragraphs[0]
    p.text = "Prompt 2: Atomic Decomposition (v3)"
    p.font.bold = True
    p.font.size = Pt(15)
    p.font.color.rgb = COLOR_BLACK

    p2_points = [
        ("Approach", "Decomposes testing into isolated test functions (1 property = 1 test function)."),
        ("Focus", "Strict type checking, exact parameter matching (e.g. lines == 20), and boundary checks."),
        ("Tolerance", "Strict: flags subtle parameter deviations and missing arguments directly."),
        ("Advantage", "No masking: Each property runs independently. Pytest reports exact passes/fails (e.g. 3 passed, 1 failed).")
    ]
    for k, v in p2_points:
        p = tf4b.add_paragraph()
        p.space_before = Pt(10)
        r1 = p.add_run()
        r1.text = "• " + k + ": "
        r1.font.bold = True
        r1.font.size = Pt(12)
        r1.font.color.rgb = COLOR_BLACK
        r2 = p.add_run()
        r2.text = v
        r2.font.size = Pt(11.5)
        r2.font.color.rgb = COLOR_DARK

    # ==========================================
    # SLIDE 5: Quantitative Comparison Table
    # ==========================================
    s5 = prs.slides.add_slide(blank_layout)
    set_white_bg(s5)
    add_header(s5, "Benchmark Results Across All 80 Tasks", "Generated pytest pass rates vs. official BFCL internal checker")

    rows = 6
    cols = 5
    table_shape = s5.shapes.add_table(rows, cols, Inches(0.8), Inches(1.7), Inches(11.733), Inches(3.6))
    table = table_shape.table

    col_widths = [Inches(2.8), Inches(1.4), Inches(2.5), Inches(2.5), Inches(2.533)]
    for i, w in enumerate(col_widths):
        table.columns[i].width = w

    headers = ["Category", "Tasks", "Prompt 1 (Monolithic)", "Prompt 2 (Atomic)", "BFCL Internal Checker*"]
    for i, h in enumerate(headers):
        cell = table.cell(0, i)
        cell.fill.solid()
        cell.fill.fore_color.rgb = COLOR_HEADER_BG
        p = cell.text_frame.paragraphs[0]
        p.text = h
        p.font.bold = True
        p.font.size = Pt(12)
        p.font.color.rgb = COLOR_BLACK
        if i > 0:
            p.alignment = PP_ALIGN.CENTER

    t_data = [
        ("multi_turn_base", "20", "16 / 20 (80.0%)", "18 / 20 (90.0%)", "9 / 20 (45.0%)"),
        ("multi_turn_miss_func", "20", "4 / 20 (20.0%)", "3 / 20 (15.0%)", "5 / 20 (25.0%)"),
        ("multi_turn_miss_param", "20", "15 / 20 (75.0%)", "11 / 20 (55.0%)", "4 / 20 (20.0%)"),
        ("multi_turn_long_context", "20", "14 / 20 (70.0%)", "15 / 20 (75.0%)", "8 / 20 (40.0%)"),
        ("TOTAL / OVERALL", "80", "49 / 80 (61.3%)", "47 / 80 (58.8%)", "26 / 80 (32.5%)")
    ]

    for row_idx, row_vals in enumerate(t_data, start=1):
        for col_idx, val in enumerate(row_vals):
            cell = table.cell(row_idx, col_idx)
            cell.fill.solid()
            cell.fill.fore_color.rgb = COLOR_ROW_ALT if row_idx % 2 == 1 else COLOR_BG
            p = cell.text_frame.paragraphs[0]
            p.text = val
            p.font.size = Pt(11.5)
            p.font.color.rgb = COLOR_BLACK
            if row_idx == 5:
                p.font.bold = True
            if col_idx > 0:
                p.alignment = PP_ALIGN.CENTER

    ntb = s5.shapes.add_textbox(Inches(0.8), Inches(5.6), Inches(11.733), Inches(1.3))
    ntf = ntb.text_frame
    ntf.word_wrap = True
    np = ntf.paragraphs[0]
    np.text = "*Why is the BFCL Internal Checker score identical (26/80) for both prompts?"
    np.font.bold = True
    np.font.size = Pt(11)
    np.font.color.rgb = COLOR_BLACK

    np2 = ntf.add_paragraph()
    np2.text = "The BFCL internal checker evaluates the model's actual tool-calling trajectory. Both Prompt 1 and Prompt 2 evaluated the exact same saved model trajectories—only the prompt used to generate the property tests differed. Thus, the model's trajectory score remains a constant ground-truth baseline."
    np2.font.size = Pt(10.5)
    np2.font.color.rgb = COLOR_MUTED
    np2.space_before = Pt(2)

    # ==========================================
    # SLIDE 6: Why Neither Prompt is Better (Trade-offs)
    # ==========================================
    s6 = prs.slides.add_slide(blank_layout)
    set_white_bg(s6)
    add_header(s6, "Analysis: Why Neither Prompt is Strictly Better", "Evaluating the trade-offs between tolerance and fault sensitivity")

    tb6 = s6.shapes.add_textbox(Inches(0.8), Inches(1.65), Inches(11.7), Inches(5.2))
    tf6 = tb6.text_frame
    tf6.word_wrap = True

    tradeoff_items = [
        ("Overall Score Parity (~60%)", 
         "Both prompts achieved virtually identical total pass rates (61.3% vs. 58.8%), proving that both are stable and well-grounded."),
        ("Trade-Off 1: Fault Sensitivity vs. Tolerance", 
         "Prompt 2 (Atomic) caught real parameter defects that Prompt 1 overlooked (e.g. calling tail with lines=10 instead of 20, or creating the wrong folder name). This lowered Prompt 2's raw pass count in miss_param, but made it a more sensitive defect detector."),
        ("Trade-Off 2: Diagnostic Visibility vs. Simplicity", 
         "When a test fails under Prompt 1, the entire function aborts. Under Prompt 2, independent property functions run separately, pinpointing exactly which assertion failed (e.g., '3 passed, 1 failed')."),
        ("Trade-Off 3: Base Task Generalization", 
         "In multi_turn_base, Prompt 2 achieved a higher pass rate (90.0% vs. 80.0%) by avoiding unneeded sequential ordering constraints."),
        ("Conclusion", 
         "Neither prompt is universally better: Prompt 1 is suitable for broad acceptance testing; Prompt 2 is superior when strict parameter compliance and failure diagnostics are required.")
    ]

    for idx, (title, desc) in enumerate(tradeoff_items):
        p = tf6.paragraphs[0] if idx == 0 else tf6.add_paragraph()
        p.space_before = Pt(10) if idx > 0 else Pt(0)
        
        r1 = p.add_run()
        r1.text = "• " + title + ": "
        r1.font.bold = True
        r1.font.size = Pt(12)
        r1.font.color.rgb = COLOR_BLACK
        
        r2 = p.add_run()
        r2.text = desc
        r2.font.size = Pt(11.5)
        r2.font.color.rgb = COLOR_DARK

    # ==========================================
    # SLIDE 7: Evolution of Sequential Repair: 3 Generations
    # ==========================================
    s7 = prs.slides.add_slide(blank_layout)
    set_white_bg(s7)
    add_header(s7, "Evolution of the Feedback Pipeline: 3 Generations", "From isolated parallel branches to conservative in-place surgical repair")

    cols_gen = [
        {
            "tag": "GENERATION 1",
            "name": "Parallel Dual-Branch",
            "status": "Diagnostic Only (No Feedback)",
            "color": COLOR_MUTED,
            "desc": "• Architecture: Unit tests and Property tests ran independently as separate leaves.\n• Flaw: No feedback loop. Pytest failures were recorded in logs but never fed back to the code generator.\n• Miss-Param Score: 2 / 20 (10.0%)\n• Repaired Passing BFCL: 0 / 20"
        },
        {
            "tag": "GENERATION 2",
            "name": "Naive Regeneration",
            "status": "Catastrophic Collapse",
            "color": COLOR_RED,
            "desc": "• Architecture: Pytest failures fed into LLM asking for full trajectory rewrite.\n• Flaw: LLM collapsed 5-turn dialogs into 4 turns and deleted chat context.\n• Evaluator Result: 100% rejection (0/9 passed) due to 'turn length mismatch'.\n• Miss-Param Score: 2 / 20 (10.0%)"
        },
        {
            "tag": "GENERATION 3",
            "name": "In-Place Surgical Repair",
            "status": "Surgical Mutation Success",
            "color": COLOR_GREEN,
            "desc": "• Architecture: Indexed tool calls (#0..#N) + in-place AST argument replacement.\n• Innovation: Preserves 100% of turn counts, step order, and chat history.\n• Miss-Param Score: 4 / 20 (20.0%) — Doubled baseline!\n• Repaired Passing BFCL: 9 benchmark tasks"
        }
    ]

    gw = Inches(3.68)
    gh = Inches(5.35)
    gy = Inches(1.55)
    g_gap = Inches(0.34)
    g_start = Inches(0.8)

    for i, g in enumerate(cols_gen):
        gx = g_start + i * (gw + g_gap)
        gbox = s7.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, gx, gy, gw, gh)
        gbox.fill.solid()
        gbox.fill.fore_color.rgb = COLOR_ROW_ALT
        gbox.line.color.rgb = COLOR_LINE
        gbox.line.width = Pt(1)

        gtb = s7.shapes.add_textbox(gx + Inches(0.2), gy + Inches(0.2), gw - Inches(0.4), gh - Inches(0.4))
        gtf = gtb.text_frame
        gtf.word_wrap = True
        gtf.margin_left = gtf.margin_top = gtf.margin_right = gtf.margin_bottom = 0

        p1 = gtf.paragraphs[0]
        p1.text = g["tag"]
        p1.font.size = Pt(10)
        p1.font.bold = True
        p1.font.color.rgb = g["color"]

        p2 = gtf.add_paragraph()
        p2.text = g["name"]
        p2.font.size = Pt(14)
        p2.font.bold = True
        p2.font.color.rgb = COLOR_BLACK
        p2.space_before = Pt(2)

        p3 = gtf.add_paragraph()
        p3.text = g["status"]
        p3.font.size = Pt(10.5)
        p3.font.color.rgb = COLOR_MUTED
        p3.space_before = Pt(1)

        div = s7.shapes.add_shape(MSO_SHAPE.RECTANGLE, gx + Inches(0.2), gy + Inches(0.95), gw - Inches(0.4), Inches(0.01))
        div.fill.solid()
        div.fill.fore_color.rgb = COLOR_LINE
        div.line.fill.background()

        p4 = gtf.add_paragraph()
        p4.text = g["desc"]
        p4.font.size = Pt(11)
        p4.font.color.rgb = COLOR_DARK
        p4.space_before = Pt(16)

    # ==========================================
    # SLIDE 8: The Conservative Classified Repair Prompt
    # ==========================================
    s8 = prs.slides.add_slide(blank_layout)
    set_white_bg(s8)
    add_header(s8, "Conservative Failure Classification: Prompt Architecture", "Solving 'specification gaming' by establishing an explicit hierarchy of truth")

    # Left: The Source-of-Truth Hierarchy & Rules
    tb8a = s8.shapes.add_textbox(Inches(0.8), Inches(1.55), Inches(5.7), Inches(5.35))
    tf8a = tb8a.text_frame
    tf8a.word_wrap = True

    p = tf8a.paragraphs[0]
    p.text = "Strict Source-of-Truth Priority"
    p.font.bold = True
    p.font.size = Pt(14)
    p.font.color.rgb = COLOR_BLACK

    priorities = [
        ("1. User's Conversation (Highest)", "Explicit user requests, constraints, casing, paths, and values."),
        ("2. Tool Schemas", "Allowed tool names, required params, types, enums, allowed keys."),
        ("3. Prior Tool Outputs", "Real output states returned by earlier tools in the trajectory."),
        ("4. Formal Spec & Property Tests (Lowest)", "Synthesized by an LLM; explicitly treated as potentially flawed, over-strict, or wrong.")
    ]
    for k, v in priorities:
        p = tf8a.add_paragraph()
        p.space_before = Pt(6)
        r1 = p.add_run()
        r1.text = "• " + k + ":\n   "
        r1.font.bold = True
        r1.font.size = Pt(11)
        r1.font.color.rgb = COLOR_BLACK
        r2 = p.add_run()
        r2.text = v
        r2.font.size = Pt(10.5)
        r2.font.color.rgb = COLOR_DARK

    p_rule = tf8a.add_paragraph()
    p_rule.text = "\nConservative Patching Invariants:"
    p_rule.font.bold = True
    p_rule.font.size = Pt(12)
    p_rule.font.color.rgb = COLOR_BLACK

    rules = (
        "• Never invent unrequested parameters or defaults.\n"
        "• Do not touch calls unconcerned by a failure.\n"
        "• Returning no patches ([]) is a valid and preferred answer for SPEC_ERROR."
    )
    p_rule_desc = tf8a.add_paragraph()
    p_rule_desc.text = rules
    p_rule_desc.font.size = Pt(10.5)
    p_rule_desc.font.color.rgb = COLOR_MUTED
    p_rule_desc.space_before = Pt(2)

    # Right: Classification Verdicts & Empirical Distribution
    tb8b = s8.shapes.add_textbox(Inches(6.8), Inches(1.55), Inches(5.7), Inches(5.35))
    tf8b = tb8b.text_frame
    tf8b.word_wrap = True

    p = tf8b.paragraphs[0]
    p.text = "Empirical Classification Results (45 Test Failures)"
    p.font.bold = True
    p.font.size = Pt(14)
    p.font.color.rgb = COLOR_BLACK

    verdicts = [
        ("REAL_BUG (24 Instances - 53.3%)", 
         "The tool call directly contradicted the user request or schema. The repair agent generated surgical patches modifying arguments, flipping failing trajectories to passing official BFCL unit tests.",
         COLOR_RED),
        ("SPEC_ERROR (21 Instances - 46.7%)", 
         "The property test demanded something the user never requested or conflicted with the tool schema. The agent classified the test as flawed, emitted patches: [], and preserved working code intact!",
         COLOR_AMBER),
        ("UNCLEAR (0 Instances - 0.0%)", 
         "Ambiguous diagnostics where ground truth is indeterminable. Default rule: preserve code without patching.",
         COLOR_MUTED)
    ]

    for k, v, c in verdicts:
        p = tf8b.add_paragraph()
        p.space_before = Pt(10)
        r1 = p.add_run()
        r1.text = "• " + k + "\n   "
        r1.font.bold = True
        r1.font.size = Pt(11.5)
        r1.font.color.rgb = c
        r2 = p.add_run()
        r2.text = v
        r2.font.size = Pt(10.5)
        r2.font.color.rgb = COLOR_DARK

    p_impact = tf8b.add_paragraph()
    p_impact.text = "\nKey Breakthrough:"
    p_impact.font.bold = True
    p_impact.font.size = Pt(12)
    p_impact.font.color.rgb = COLOR_GREEN

    p_imp_desc = tf8b.add_paragraph()
    p_imp_desc.text = "Under previous prompts, the agent blindly mutated code to appease failing tests, corrupting valid trajectories. The conservative prompt protected 21 tasks from degradation while fixing 24 genuine defects!"
    p_imp_desc.font.size = Pt(10.5)
    p_imp_desc.font.color.rgb = COLOR_DARK
    p_imp_desc.space_before = Pt(2)

    # ==========================================
    # SLIDE 9: Concrete Example: Two Case Studies
    # ==========================================
    s9 = prs.slides.add_slide(blank_layout)
    set_white_bg(s9)
    add_header(s9, "Case Studies: Surgical Repair vs. Spec Error Rejection", "Empirical execution traces on multi_turn_miss_param")

    # Box Left: Case 1 (REAL_BUG)
    cb1 = s9.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.8), Inches(1.55), Inches(5.7), Inches(5.35))
    cb1.fill.solid()
    cb1.fill.fore_color.rgb = COLOR_ROW_ALT
    cb1.line.color.rgb = COLOR_LINE
    cb1.line.width = Pt(1)

    tb9a = s9.shapes.add_textbox(Inches(1.0), Inches(1.75), Inches(5.3), Inches(4.95))
    tf9a = tb9a.text_frame
    tf9a.word_wrap = True

    p = tf9a.paragraphs[0]
    p.text = "CASE 1: multi_turn_miss_param_1 (REAL_BUG)"
    p.font.bold = True
    p.font.size = Pt(12.5)
    p.font.color.rgb = COLOR_RED

    c1_text = (
        "1. Initial Flaw:\n"
        "   User requested last 20 lines of log.txt.\n"
        "   Model emitted Call #11: tail(file_name='log.txt', lines=10).\n\n"
        "2. Property Critic Diagnostic:\n"
        "   pytest failed: assert args['lines'] == 20 (Actual: 10).\n\n"
        "3. Conservative Agent Analysis:\n"
        "   Verdict: REAL_BUG\n"
        "   Evidence: \"User explicitly asked for 20 lines; Call #11 passed 10.\"\n"
        "   Surgical Patch: [{\"call_id\": 11, \"patched_arguments\": {\"lines\": 20}}]\n\n"
        "4. Official BFCL Unit Test Result:\n"
        "   Turn structure (5 turns) preserved intact.\n"
        "   bfcl_passed: True ✅ (Flipped from Fail to Pass!)"
    )
    p_c1 = tf9a.add_paragraph()
    p_c1.text = c1_text
    p_c1.font.size = Pt(10)
    p_c1.font.color.rgb = COLOR_DARK
    p_c1.space_before = Pt(8)

    # Box Right: Case 2 (SPEC_ERROR)
    cb2 = s9.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(6.8), Inches(1.55), Inches(5.7), Inches(5.35))
    cb2.fill.solid()
    cb2.fill.fore_color.rgb = COLOR_ROW_ALT
    cb2.line.color.rgb = COLOR_LINE
    cb2.line.width = Pt(1)

    tb9b = s9.shapes.add_textbox(Inches(7.0), Inches(1.75), Inches(5.3), Inches(4.95))
    tf9b = tb9b.text_frame
    tf9b.word_wrap = True

    p = tf9b.paragraphs[0]
    p.text = "CASE 2: multi_turn_miss_param_11 (SPEC_ERROR)"
    p.font.bold = True
    p.font.size = Pt(12.5)
    p.font.color.rgb = COLOR_AMBER

    c2_text = (
        "1. Initial Call & Test Failure:\n"
        "   User asked to tweet with hashtag '#fileshowcase'.\n"
        "   Model passed tags=['#fileshowcase'] using tool schema.\n"
        "   Flawed test asserted: assert '#fileshowcase' in args['content'].\n\n"
        "2. Conservative Agent Analysis:\n"
        "   Verdict: SPEC_ERROR\n"
        "   Evidence: \"The tool schema defines 'tags' for hashtags, and the call passed it correctly. The test assertion on 'content' is invalid.\"\n"
        "   Surgical Patch: [] (Preserves original code intact!)\n\n"
        "3. Official BFCL Unit Test Result:\n"
        "   Naive repair had corrupted the call to appease test and failed.\n"
        "   Conservative repair protected valid code.\n"
        "   bfcl_passed: True ✅ (Rescued valid trajectory!)"
    )
    p_c2 = tf9b.add_paragraph()
    p_c2.text = c2_text
    p_c2.font.size = Pt(10)
    p_c2.font.color.rgb = COLOR_DARK
    p_c2.space_before = Pt(8)

    # ==========================================
    # SLIDE 10: Root-Cause Analysis: Why Didn't the Score Jump Higher?
    # ==========================================
    s10 = prs.slides.add_slide(blank_layout)
    set_white_bg(s10)
    add_header(s10, "Root-Cause Analysis: Why Didn't the Score Jump Higher?", "Investigating the fundamental bottlenecks in sequential multi-turn repair")

    tb10 = s10.shapes.add_textbox(Inches(0.8), Inches(1.5), Inches(11.7), Inches(5.4))
    tf10 = tb10.text_frame
    tf10.word_wrap = True

    bottlenecks = [
        ("The 'Weak Critic' Bottleneck (False Passes)",
         "11 out of 20 tasks passed property tests initially. However, 8 of those 11 tasks actually failed official BFCL mock state execution. Because generated property tests only verified shallow tool presence rather than strict state invariants, broken trajectories were given a false pass—and repair was NEVER triggered for 40% of the benchmark."),
        ("Superficial Pytest Feedback vs Multi-Turn State Drift",
         "Pointwise pytest assertions (e.g. 'assert lines == 20') fix individual parameters, but fail to diagnose multi-turn state corruption. For example, in multi_turn_miss_param_3, the model hallucinated extra calls in Turn 0. Pointwise argument repair cannot undo cumulative mock environment corruption across turns."),
        ("Zero-Shot Baseline Model Capacity",
         "Initial trajectories were generated with gemini-2.5-flash zero-shot (only 10% baseline accuracy). When a trajectory suffers from fundamental multi-turn hallucination, single-shot parameter repair cannot reconstruct the entire dialog state without call-pruning mechanisms."),
        ("Recommended Actionable Next Steps",
         "1) Stricter Property Tests: Enforce turn-level call counts (asserting conversational turns have 0 tool calls) to eliminate false passes.\n2) Enriched Repair Context: Provide turn-by-turn user intent and call-pruning permissions to delete hallucinated tool calls.")
    ]

    for idx, (title, desc) in enumerate(bottlenecks):
        p = tf10.paragraphs[0] if idx == 0 else tf10.add_paragraph()
        p.space_before = Pt(8) if idx > 0 else Pt(0)
        
        r1 = p.add_run()
        r1.text = "• " + title + ":\n   "
        r1.font.bold = True
        r1.font.size = Pt(12)
        r1.font.color.rgb = COLOR_BLACK
        
        r2 = p.add_run()
        r2.text = desc
        r2.font.size = Pt(11)
        r2.font.color.rgb = COLOR_DARK

    # ==========================================
    # SLIDE 11: Summary & Conclusion
    # ==========================================
    s11 = prs.slides.add_slide(blank_layout)
    set_white_bg(s11)
    add_header(s11, "Conclusion & Key Takeaways", "Summary of findings for the 20-credit project")

    tb11 = s11.shapes.add_textbox(Inches(0.8), Inches(1.8), Inches(11.7), Inches(5.0))
    tf11 = tb11.text_frame
    tf11.word_wrap = True

    concl_items = [
        ("Dual & Sequential Verification Validated", "Demonstrated both parallel dual-branch fault detection and sequential self-healing loops using property tests as a diagnostic critic."),
        ("Surgical Patching Solves Structure Drift", "In-place argument patching preserves rigid multi-turn trajectory boundaries, doubling benchmark pass rate in miss_param (10% to 20%) and rescuing 9 tasks overall."),
        ("Conservative Hierarchy Stops Specification Gaming", "Enforcing User > Schemas > Tests enabled the repair agent to safely reject 21 flawed test assertions while repairing 24 genuine bugs."),
        ("Critic Rigor Dictates Repair Ceiling", "Repair effectiveness is strictly bounded by property test completeness: shallow property tests create false passes that starve the repair loop."),
        ("Actionable Roadmap Defined", "Turn-level call invariants and call pruning provide the direct path to maximizing self-healing tool-calling accuracy.")
    ]

    for idx, (title, desc) in enumerate(concl_items):
        p = tf11.paragraphs[0] if idx == 0 else tf11.add_paragraph()
        p.space_before = Pt(14) if idx > 0 else Pt(0)
        
        r1 = p.add_run()
        r1.text = "• " + title + "\n   "
        r1.font.bold = True
        r1.font.size = Pt(13)
        r1.font.color.rgb = COLOR_BLACK
        
        r2 = p.add_run()
        r2.text = desc
        r2.font.size = Pt(12)
        r2.font.color.rgb = COLOR_DARK

    # Save logic with fallback handling
    try:
        prs.save(PRIMARY_OUTPUT)
        print(f"Presentation saved successfully to {PRIMARY_OUTPUT}")
    except PermissionError:
        prs.save(FALLBACK_OUTPUT)
        print(f"Notice: '{PRIMARY_OUTPUT}' is currently open/locked in PowerPoint.")
        print(f"Saved successfully to fallback destination: {FALLBACK_OUTPUT}")

if __name__ == "__main__":
    create_deck()
