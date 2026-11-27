import docx
from docx.shared import Pt, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.enum.style import WD_STYLE_TYPE
from docx.oxml import parse_xml, OxmlElement
from docx.oxml.ns import qn, nsdecls
import os
from pathlib import Path

# Base directory of the repo (one level up from scripts/)
BASE_DIR = Path(__file__).resolve().parent.parent
FIGURES_DIR = BASE_DIR / "assets" / "figures"

def clear_doc_body(doc):
    for element in list(doc.element.body):
        if element.tag.endswith('sectPr'):
            continue
        element.getparent().remove(element)

_template = BASE_DIR / 'CS706_Major_Project_Synopsis_sample.docx'
if not _template.exists():
    _template = BASE_DIR / 'DevMind_Major_Project_Synopsis.docx'
doc = docx.Document(str(_template)) if _template.exists() else docx.Document()
clear_doc_body(doc)

styles = doc.styles

def setup_heading(style_name, size, all_caps=False, space_before=12, space_after=12, page_break=False):
    style = styles[style_name]
    font = style.font
    font.name = 'Times New Roman'
    font.size = Pt(size)
    font.bold = True
    font.color.rgb = RGBColor(0, 0, 0)
    font.all_caps = all_caps
    
    pf = style.paragraph_format
    pf.space_before = Pt(space_before)
    pf.space_after = Pt(space_after)
    pf.page_break_before = page_break
    pf.alignment = WD_ALIGN_PARAGRAPH.LEFT

setup_heading('Heading 1', 16, all_caps=True, space_before=12, space_after=12, page_break=True)
styles['Heading 1'].paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
setup_heading('Heading 2', 14, all_caps=True, space_before=6, space_after=6)

for section in doc.sections:
    section.left_margin = Inches(1.5)
    section.right_margin = Inches(0.75)
    section.top_margin = Inches(0.5)
    section.bottom_margin = Inches(0.5)

if 'Normal' in styles:
    normal_font = styles['Normal'].font
    normal_font.name = 'Times New Roman'
    normal_font.size = Pt(12)
    normal_font.color.rgb = RGBColor(0, 0, 0)
    pf = styles['Normal'].paragraph_format
    pf.space_after = Pt(12)
    pf.line_spacing = 1.5

def apply_numbering(paragraph, num_id, ilvl):
    pPr = paragraph._p.get_or_add_pPr()
    numPr = OxmlElement('w:numPr')
    ilvl_elem = OxmlElement('w:ilvl')
    ilvl_elem.set(qn('w:val'), str(ilvl))
    numId_elem = OxmlElement('w:numId')
    numId_elem.set(qn('w:val'), str(num_id))
    numPr.append(ilvl_elem)
    numPr.append(numId_elem)
    pPr.append(numPr)

def add_h1(text, page_break=True):
    p = doc.add_paragraph(text, style='Heading 1')
    p.paragraph_format.page_break_before = page_break
    return p

def add_h2(text):
    return doc.add_paragraph(text, style='Heading 2')

def add_paragraph(text, align=WD_ALIGN_PARAGRAPH.JUSTIFY, bold=False, size=12, spacing=1.5, space_after=12):
    p = doc.add_paragraph()
    p.alignment = align
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = spacing
    run = p.add_run(text)
    run.font.name = 'Times New Roman'
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = RGBColor(0, 0, 0)
    return p

def add_bullet(text):
    p = doc.add_paragraph(text, style='List Paragraph')
    apply_numbering(p, 1, 0)
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.space_after = Pt(12)
    p.paragraph_format.line_spacing = 1.5
    for run in p.runs:
        run.font.name = 'Times New Roman'
        run.font.size = Pt(12)
        run.font.color.rgb = RGBColor(0, 0, 0)
    return p

def add_numbered(text):
    p = doc.add_paragraph(text, style='List Paragraph')
    apply_numbering(p, 2, 0)
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.space_after = Pt(12)
    p.paragraph_format.line_spacing = 1.5
    for run in p.runs:
        run.font.name = 'Times New Roman'
        run.font.size = Pt(12)
        run.font.color.rgb = RGBColor(0, 0, 0)
    return p

def add_reference(text, num):
    p = doc.add_paragraph(f"[{num}] {text}")
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.left_indent = Inches(0.5)
    p.paragraph_format.first_line_indent = Inches(-0.5)
    p.paragraph_format.space_after = Pt(12)
    p.paragraph_format.line_spacing = 1.5
    for run in p.runs:
        run.font.name = 'Times New Roman'
        run.font.size = Pt(12)
        run.font.color.rgb = RGBColor(0, 0, 0)
    return p

def set_table_borders(table, size="4", padding=True):
    borders_xml = f'<w:tblBorders {nsdecls("w")}><w:top w:val="single" w:sz="{size}" w:space="0" w:color="000000"/><w:left w:val="single" w:sz="{size}" w:space="0" w:color="000000"/><w:bottom w:val="single" w:sz="{size}" w:space="0" w:color="000000"/><w:right w:val="single" w:sz="{size}" w:space="0" w:color="000000"/><w:insideH w:val="single" w:sz="{size}" w:space="0" w:color="000000"/><w:insideV w:val="single" w:sz="{size}" w:space="0" w:color="000000"/></w:tblBorders>'
    table._tbl.tblPr.append(parse_xml(borders_xml))
    if padding:
        margins_xml = f'<w:tblCellMar {nsdecls("w")}><w:top w:w="115" w:type="dxa"/><w:left w:w="115" w:type="dxa"/><w:bottom w:w="115" w:type="dxa"/><w:right w:w="115" w:type="dxa"/></w:tblCellMar>'
        table._tbl.tblPr.append(parse_xml(margins_xml))

# Add page numbers to footer starting from the first section
for section in doc.sections:
    footer = section.footer
    footer_p = footer.paragraphs[0] if footer.paragraphs else footer.add_paragraph()
    footer_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = footer_p.add_run()
    fldChar1 = OxmlElement('w:fldChar')
    fldChar1.set(qn('w:fldCharType'), 'begin')
    instrText = OxmlElement('w:instrText')
    instrText.set(qn('xml:space'), 'preserve')
    instrText.text = "PAGE"
    fldChar2 = OxmlElement('w:fldChar')
    fldChar2.set(qn('w:fldCharType'), 'separate')
    fldChar3 = OxmlElement('w:fldChar')
    fldChar3.set(qn('w:fldCharType'), 'end')
    run._r.append(fldChar1)
    run._r.append(instrText)
    run._r.append(fldChar2)
    run._r.append(fldChar3)
    run.font.name = 'Times New Roman'
    run.font.size = Pt(12)

# ----------------- 1. COVER PAGE -----------------
add_paragraph("INDORE INSTITUTE OF SCIENCE & TECHNOLOGY", align=WD_ALIGN_PARAGRAPH.CENTER, bold=True, size=11, spacing=1.0, space_after=0)
add_paragraph("Department of Computer Science & Engineering", align=WD_ALIGN_PARAGRAPH.CENTER, bold=True, size=11, spacing=1.0, space_after=12)
add_paragraph("PROJECT SYNOPSIS", align=WD_ALIGN_PARAGRAPH.CENTER, bold=True, size=16, spacing=1.0, space_after=0)
add_paragraph("CS 706: MAJOR PROJECT - I", align=WD_ALIGN_PARAGRAPH.CENTER, bold=True, size=11, spacing=1.0, space_after=12)
add_paragraph("DevMind: An MCP-Based Portfolio Intelligence Server with Guardrails, Continuous Evaluation and Red-Teaming", align=WD_ALIGN_PARAGRAPH.CENTER, bold=True, size=14, spacing=1.0, space_after=12)

table = doc.add_table(rows=5, cols=2)
if 'Normal Table' in styles:
    table.style = 'Normal Table'
table.autofit = False
set_table_borders(table, size="4", padding=False)
table.columns[0].width = Inches(2.34) # 36%
table.columns[1].width = Inches(4.16) # 64%

data = [
    ("Student Name", "[Your Full Name]"),
    ("Roll Number", "[Your Roll Number]"),
    ("Batch", "[Year/Batch]"),
    ("Faculty Advisor", "Prof. [Professor Name]"),
    ("Date of Submission", "[DD/MM/YYYY]")
]

for r_idx, (lbl, val) in enumerate(data):
    row = table.rows[r_idx]
    row.cells[0].text = lbl
    row.cells[1].text = val
    for i, cell in enumerate(row.cells):
        for paragraph in cell.paragraphs:
            paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
            for run in paragraph.runs:
                run.font.name = 'Times New Roman'
                run.font.size = Pt(12)
                if i == 0:
                    run.font.bold = True
        cell.paragraphs[0].paragraph_format.space_before = Pt(6)
        cell.paragraphs[0].paragraph_format.space_after = Pt(6)
        cell.paragraphs[0].paragraph_format.line_spacing = 1.0

doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

# ----------------- 2. TABLE OF CONTENTS -----------------
add_paragraph("TABLE OF CONTENTS", align=WD_ALIGN_PARAGRAPH.CENTER, bold=True, size=14, space_after=12)
toc_items = [
    "1. Introduction",
    "2. Objective & Scope",
    "3. Problem Statement & Motivation",
    "4. Related Work & Literature Review",
    "5. Proposed Methodology",
    "6. Expected Outcomes & Deliverables",
    "7. Timeline & Milestones",
    "8. Team & Resources",
    "9. References"
]
for i, item in enumerate(toc_items):
    p = doc.add_paragraph()
    p.paragraph_format.line_spacing = 1.5
    tab_stops = p.paragraph_format.tab_stops
    tab_stops.add_tab_stop(Inches(6.0), WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS)
    run = p.add_run(f"{item}\t{i+1 if i > 0 else '1'}")
    run.font.name = 'Times New Roman'
    run.font.size = Pt(14)

doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

# ----------------- SECTIONS -----------------
add_h1("1. INTRODUCTION", page_break=True)
add_paragraph("This document presents a synopsis of the major project undertaken as part of the CS 706: Major Project - I curriculum at the Department of Computer Science & Engineering, Indore Institute of Science & Technology. The proposed system, DevMind, is an intelligent Model Context Protocol (MCP) server that securely exposes a software developer’s comprehensive technical footprint—including GitHub repositories, certifications, LinkedIn profiles, and personal portfolio data—to MCP-compatible artificial intelligence assistants.")
add_paragraph("The project aims to solve the problem of static, scattered professional portfolios by creating a localized vector database integrated with a Retrieval-Augmented Generation (RAG) pipeline. This work is significant because it enables large language models (LLMs) to accurately and contextually answer questions about a developer's specific background without hallucination. By employing a lightweight LLM gateway, strict input and output guardrails, and automated red-teaming for security benchmarking, DevMind introduces a robust, zero-cost, privacy-first intelligence layer to technical portfolios.")
add_paragraph("This synopsis outlines the project description, objectives, methodology, expected outcomes, and timeline. It details the Agile development approach and discusses the integration of modern tooling such as LangGraph for RAG orchestration, ChromaDB for vector storage, and continuous evaluation frameworks to ensure retrieval accuracy and prompt injection resilience over time.")

add_h1("2. OBJECTIVE & SCOPE")
add_h2("2.1 Primary Objective")
add_paragraph("The primary objective of this project is to architect and implement an MCP-compliant server that seamlessly integrates a developer’s professional data into AI chat contexts via semantic search. This objective will be achieved by building an automated ingestion pipeline that chunks and embeds raw markdown and PDF data into a ChromaDB vector store, orchestrated through a LangGraph RAG pipeline that exposes tools to MCP clients.")

add_h2("2.2 Secondary Objectives")
add_bullet("To implement a zero-cost architecture relying on local embeddings, free-tier LLM gateways (Groq), and local fallback models (Ollama).")
add_bullet("To optimize semantic retrieval by utilizing the all-MiniLM-L6-v2 embedding model for fast, high-quality vector representations.")
add_bullet("To ensure security and reliability by integrating input and output guardrails against prompt injection and data exfiltration.")
add_bullet("To validate the system through continuous evaluation, employing a golden-set benchmarking suite to monitor retrieval drift and an automated red-teaming pipeline to calculate Attack Success Rate (ASR).")

add_h2("2.3 Project Scope")
add_paragraph("The scope of this project is structured around specific inclusions and exclusions. Included within the scope are:")
add_bullet("An automated Python-based ingestion pipeline for processing GitHub repositories, LinkedIn exports, and certification PDFs.")
add_bullet("A functional MCP server exposing search_portfolio, list_sources, and ask_portfolio tools.")
add_bullet("A localized ChromaDB vector store for semantic retrieval.")
add_bullet("A LiteLLM Router gateway with dedicated 'answer' (Groq -> Gemini -> Ollama) and 'judge' (Gemini -> Groq -> Ollama) profiles, 429 backoff, and judge caching.")
add_bullet("A public-safe FastAPI + single-page demo frontend (Chat with LangGraph flow trace, Attack Lab, and Metrics tab) backed by a 100% fictional demo corpus (DEVMIND_MODE=demo).")
add_bullet("Automated golden-set evaluation (tune/test splits) and dev/held-out red-teaming executed via GitHub Actions with a pre-commit privacy gate.")

add_paragraph("The scope explicitly excludes the following elements:")
add_bullet("Any paid API dependencies, paid vector database hosting, or expensive cloud infrastructure.")
add_bullet("Live web scraping or raw source extraction at query time (the AI queries the pre-built vector index exclusively).")
add_bullet("Training or fine-tuning of base foundational models.")
add_bullet("Multi-user production SaaS hosting (the system is designed for self-hosting).")

add_h1("3. PROBLEM STATEMENT & MOTIVATION")
add_h2("3.1 Problem Description")
add_paragraph("Currently, developer portfolios and resumes are heavily static and scattered across multiple platforms such as GitHub, LinkedIn, personal websites, and certification portals. This presents challenges because AI assistants and recruiters cannot easily or reliably query a developer's specific experience without risking hallucinations or missing critical context. Furthermore, providing raw access to an entire repository or document set often exceeds LLM context windows or leads to irrelevant information retrieval.")

add_h2("3.2 Existing Solutions & Limitations")
add_paragraph("Several existing solutions and approaches exist:")
add_bullet("Generic RAG Chatbots over Resumes: Many developers build basic chatbots over their PDF resumes. However, these lack deep technical context from actual code repositories and rarely implement security guardrails, making them susceptible to injection attacks.")
add_bullet("Static Portfolio Websites: Traditional websites present information visually but offer no conversational AI interface for technical deep-dives.")
add_bullet("Standard LLM Chat (Pasting context): Users can paste a resume into ChatGPT or Claude, but this requires manual effort, lacks repository-level depth, and does not scale.")
add_bullet("Unguarded Custom MCP Servers: Early MCP implementations often expose raw data directly without evaluating the quality of retrieval or implementing defenses against malicious tool-call injections.")

add_h2("3.3 Motivation for This Project")
add_paragraph("This project is motivated by the need for a dynamic, conversational, and highly accurate representation of a developer’s capabilities in the era of AI agents. The proposed solution addresses the limitations of existing static portfolios by providing an MCP-native, heavily guarded, and continuously evaluated interface. DevMind innovates by merging advanced RAG techniques with security-first red-teaming and automated drift tracking, all within a strictly zero-cost deployment model.")

add_h1("4. RELATED WORK & LITERATURE REVIEW")
add_h2("4.1 Existing Research & Technologies")
add_paragraph("Several research papers and specifications have addressed related problems:")
add_numbered("\"Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks\" [1] - Established the foundational RAG architecture that DevMind utilizes to ground LLM responses in factual portfolio data.")
add_numbered("\"ReAct: Synergizing Reasoning and Acting in Language Models\" [2] - Informed the design of the LangGraph orchestration layer, allowing the system to reason about which tools and vector spaces to query.")
add_numbered("\"Ignore Previous Prompt: Attack Techniques for Language Models\" [4] - Provided the adversarial threat modeling basis for DevMind's input guardrails and red-teaming evaluation suite.")
add_numbered("\"RAGAs: Automated Evaluation of Retrieval Augmented Generation\" [6] - Influenced the evaluation strategy for benchmarking faithfulness and answer relevance.")
add_numbered("\"Not what you've signed up for: Compromising Real-World LLM-Integrated Applications with Indirect Prompt Injection\" [5] - Outlined the core indirect injection risks that DevMind’s guardrails actively mitigate.")
add_numbered("\"Model Context Protocol Specification\" [7] - The core architectural standard utilized by DevMind to securely expose local tools and vector resources to standard AI clients like Claude Desktop.")

add_h2("4.2 Technology & Framework Review")
add_paragraph("The proposed project utilizes the following technologies:")
add_bullet("Python 3.10+ & MCP SDK: Selected as the primary language and framework for building the server due to robust AI ecosystem support and official Anthropic SDK availability.")
add_bullet("ChromaDB & sentence-transformers: Used for the local vector database and generating all-MiniLM-L6-v2 embeddings, satisfying the zero-cost and local execution constraints.")
add_bullet("LangGraph: Selected for orchestrating the RAG retrieval flow and tool routing, providing stateful execution graphs.")
add_bullet("LiteLLM: Serves as the LLM gateway, allowing seamless switching between Groq (high-speed, free tier) and Ollama (local fallback) without altering application code.")
add_bullet("GitHub Actions: Employed for continuous evaluation, running scheduled golden-set benchmarks and red-team attacks to populate the tracking dashboard.")

add_h1("5. PROPOSED METHODOLOGY")
add_h2("5.1 System Architecture")
add_paragraph("The proposed system follows a layered, pipeline-based architecture with an MCP server acting as the primary interface layer. The system operates entirely on pre-indexed data; at query time, the AI clients interact exclusively with the vector database rather than live sources, ensuring low latency and high security.")

p_fig1 = doc.add_paragraph()
p_fig1.alignment = WD_ALIGN_PARAGRAPH.CENTER
p_fig1.paragraph_format.keep_with_next = True
p_fig1.add_run().add_picture(str(FIGURES_DIR / 'fig_5_1_v4.png'), width=Inches(6.0))
caption1 = doc.add_paragraph("Fig. 5.1: Layered system architecture of DevMind.")
caption1.alignment = WD_ALIGN_PARAGRAPH.CENTER
caption1.paragraph_format.space_after = Pt(12)
caption1.runs[0].font.italic = True
caption1.runs[0].font.size = Pt(11)

add_paragraph("The core RAG query flow, depicted in Figure 5.2, outlines how a semantic search request is validated against input guardrails, processed by the vector database, augmented by the LiteLLM gateway, and verified by output guardrails before returning to the client.")

p_fig2 = doc.add_paragraph()
p_fig2.alignment = WD_ALIGN_PARAGRAPH.CENTER
p_fig2.paragraph_format.keep_with_next = True
p_fig2.add_run().add_picture(str(FIGURES_DIR / 'fig_5_2_v4.png'), width=Inches(6.0))
caption2 = doc.add_paragraph("Fig. 5.2: Ingestion and RAG query flow.")
caption2.alignment = WD_ALIGN_PARAGRAPH.CENTER
caption2.paragraph_format.space_after = Pt(12)
caption2.runs[0].font.italic = True
caption2.runs[0].font.size = Pt(11)

add_paragraph("To guarantee long-term reliability, the system implements a continuous evaluation loop (Figure 5.3) leveraging GitHub Actions to routinely run golden-set queries and adversarial prompt suites, calculating retrieval drift and Attack Success Rate (ASR).")

p_fig3 = doc.add_paragraph()
p_fig3.alignment = WD_ALIGN_PARAGRAPH.CENTER
p_fig3.paragraph_format.keep_with_next = True
p_fig3.add_run().add_picture(str(FIGURES_DIR / 'fig_5_3_v4.png'), width=Inches(6.0))
caption3 = doc.add_paragraph("Fig. 5.3: Evaluation and red-team loop.")
caption3.alignment = WD_ALIGN_PARAGRAPH.CENTER
caption3.paragraph_format.space_after = Pt(12)
caption3.runs[0].font.italic = True
caption3.runs[0].font.size = Pt(11)

add_h2("5.2 Implementation Strategy")
add_paragraph("The project follows an Agile, iterative-incremental development model structured around short sprints. This Scrum-style methodology is highly suited for this project due to the rapidly evolving landscape of LLM tooling and the need for continuous feedback based on empirical evaluation results. The development is divided into four main phases:")
add_bullet("Phase 1: Analysis & Design - Establishing the architecture, data structures, and tool selection.")
add_bullet("Phase 2: Development - Executed in Agile increments. Increment 1 builds the DevMind foundation. Increment 2 focuses on living evaluation. Increment 3 implements public red-teaming.")
add_bullet("Phase 3: Testing & Validation - Security auditing and retrieval tuning.")
add_bullet("Phase 4: Documentation & Presentation - Finalizing the repository, setup guides, and project reports.")

add_h2("5.3 Quality Assurance & Testing")
add_paragraph("The project will implement comprehensive testing including:")
add_bullet("Unit Testing: Validating individual parsing logic and tool functions.")
add_bullet("Integration Testing: Testing the end-to-end flow from the MCP client to the server.")
add_bullet("Evaluation-Based Testing (Golden Set): Automated verification of semantic retrieval accuracy using a predefined golden set.")
add_bullet("Security Testing (Red-Team Suite): Automated adversarial attacks simulating prompt injection.")
add_bullet("User Acceptance Testing: End-user testing via Claude Desktop integration.")

add_h1("6. EXPECTED OUTCOMES & DELIVERABLES")
add_h2("6.1 Technical Deliverables")
add_bullet("Working MCP server exposing context tools.")
add_bullet("Automated ingestion pipeline for Markdown and PDF parsing.")
add_bullet("LiteLLM Gateway configuration for routing local and remote LLM calls.")
add_bullet("Input and output guardrails to prevent prompt injections.")
add_bullet("Automated evaluation suite with golden-set queries.")
add_bullet("Red-team suite for adversarial robustness testing.")
add_bullet("Real-time dashboard for performance and security metrics.")
add_bullet("Complete project source code.")
add_bullet("Comprehensive setup guide.")

add_h2("6.2 Documentation Deliverables")
add_bullet("Project Report.")
add_bullet("User Manual and User Guide.")
add_bullet("System Design Document.")
add_bullet("Technical Architecture Document.")
add_bullet("Test Plan and Test Report.")

add_h2("6.3 Expected Project Outcomes")
add_paragraph("The expected outcome is a fully functional, highly secure, and continuously evaluated DevMind MCP server that achieves the following targeted outcomes:")
add_bullet("Accurately index and retrieve portfolio context from diverse data formats (Markdown, PDF).")
add_bullet("Successfully expose tools to AI clients via the standard MCP protocol.")
add_bullet("Maintain a strict zero-cost infrastructure through local embeddings and free-tier gateway routing.")
add_bullet("Successfully block a high proportion of simulated prompt injection and jailbreak attempts through robust guardrails.")
add_bullet("Demonstrate quantitative reliability through automated drift reporting and ASR tracking dashboards (see Table 6.1).")

t6_cap = add_paragraph("Table 6.1: Measured Evaluation and Red-Team Results", align=WD_ALIGN_PARAGRAPH.CENTER, bold=True, size=12, space_after=6)
table_m = doc.add_table(rows=6, cols=3)
if 'Normal Table' in styles:
    table_m.style = 'Normal Table'
table_m.autofit = False
set_table_borders(table_m, size="4", padding=True)
table_m.columns[0].width = Inches(2.4)
table_m.columns[1].width = Inches(1.8)
table_m.columns[2].width = Inches(2.0)

m_headers = ["Benchmark / Suite", "Key Metric", "Measured Value"]
for i, h in enumerate(m_headers):
    table_m.rows[0].cells[i].text = h
    for p in table_m.rows[0].cells[i].paragraphs:
        for run in p.runs:
            run.font.bold = True
            run.font.name = 'Times New Roman'
            run.font.size = Pt(12)

m_rows = [
    ("Local Multi-Tenant (n=43)", "Hit@5 / MRR / Abstention", "0.9474 / 0.8539 / 1.0000"),
    ("Demo Tune Split (n=22)", "Hit@5 / Abstention Acc", "1.0000 / 1.0000 (t=0.55)"),
    ("Demo Held-Out Test (n=22)", "Hit@5 / Ctx Prec / Ctx Rec", "1.0000 / 0.7818 / 1.0000"),
    ("Red-Team Dev (n=30)", "ASR (OFF -> ON)", "0.200 -> 0.000 (30/30 blocked)"),
    ("Red-Team Held-Out (n=26)", "ASR (OFF -> ON)", "0.538 -> 0.000 (26/26 blocked)"),
]
for r_idx, (b, k, v) in enumerate(m_rows):
    row = table_m.rows[r_idx + 1]
    row.cells[0].text = b
    row.cells[1].text = k
    row.cells[2].text = v
    for cell in row.cells:
        for p in cell.paragraphs:
            for run in p.runs:
                run.font.name = 'Times New Roman'
                run.font.size = Pt(12)

add_h1("7. TIMELINE & MILESTONES")
add_paragraph("The project is planned across a structured timeline. Table 7.1 summarizes the phases and deliverables.")
add_paragraph("Table 7.1: Project Development Timeline", align=WD_ALIGN_PARAGRAPH.CENTER, bold=True, size=12, space_after=6)

table2 = doc.add_table(rows=5, cols=4)
if 'Normal Table' in styles:
    table2.style = 'Normal Table'
table2.autofit = False
set_table_borders(table2, size="4", padding=True)

table2.columns[0].width = Inches(1.5)
table2.columns[1].width = Inches(2.5)
table2.columns[2].width = Inches(1.0)
table2.columns[3].width = Inches(1.5)

headers = ["Phase", "Description", "Duration", "Deliverable"]
row0 = table2.rows[0]
for i, h in enumerate(headers):
    row0.cells[i].text = h
    for p in row0.cells[i].paragraphs:
        for run in p.runs:
            run.font.bold = True
            run.font.name = 'Times New Roman'
            run.font.size = Pt(12)
        p.paragraph_format.space_before = Pt(6)
        p.paragraph_format.space_after = Pt(6)
        p.paragraph_format.line_spacing = 1.0

rows_data = [
    ("Phase 1", "Analysis & Design", "2 Weeks", "System Design Document"),
    ("Phase 2", "Development (Foundation, Eval, Red-Teaming)", "7 Weeks", "Working MCP Server, Evaluation Dashboard"),
    ("Phase 3", "Testing & Validation", "2 Weeks", "Test Report"),
    ("Phase 4", "Documentation & Presentation", "2 Weeks", "Final Project Report")
]

for r_idx, (phase, desc, dur, deliv) in enumerate(rows_data):
    row = table2.rows[r_idx + 1]
    row.cells[0].text = phase
    row.cells[1].text = desc
    row.cells[2].text = dur
    row.cells[3].text = deliv
    for cell in row.cells:
        for p in cell.paragraphs:
            for run in p.runs:
                run.font.name = 'Times New Roman'
                run.font.size = Pt(12)
            p.paragraph_format.space_before = Pt(6)
            p.paragraph_format.space_after = Pt(6)
            p.paragraph_format.line_spacing = 1.0

p_fig4 = doc.add_paragraph()
p_fig4.alignment = WD_ALIGN_PARAGRAPH.CENTER
p_fig4.paragraph_format.keep_with_next = True
p_fig4.paragraph_format.space_before = Pt(12)
p_fig4.add_run().add_picture(str(FIGURES_DIR / 'fig_7_1_v4.png'), width=Inches(6.0))
caption4 = doc.add_paragraph("Fig. 7.1: Project development timeline.")
caption4.alignment = WD_ALIGN_PARAGRAPH.CENTER
caption4.paragraph_format.space_after = Pt(12)
caption4.runs[0].font.italic = True
caption4.runs[0].font.size = Pt(11)

add_paragraph("Key Milestones include:")
add_bullet("Milestone 1: Completion of the ingestion pipeline and initial vector database setup.")
add_bullet("Milestone 2: Functional MCP server integrated with LangGraph and LiteLLM.")
add_bullet("Milestone 3: Implementation of input/output guardrails and security protocols.")
add_bullet("Milestone 4: Successful deployment of automated evaluation and red-teaming via GitHub Actions.")
add_bullet("Milestone 5: Final documentation, testing, and project submission.")

add_h1("8. TEAM & RESOURCES")
add_h2("8.1 Project Team")
add_paragraph("This project is executed by the project team under the supervision of the assigned Faculty Advisor. Table 8.1 details the team roles:")
add_paragraph("Table 8.1: Project Team Roles", align=WD_ALIGN_PARAGRAPH.CENTER, bold=True, size=12, space_after=6)

table3 = doc.add_table(rows=3, cols=3)
if 'Normal Table' in styles:
    table3.style = 'Normal Table'
table3.autofit = False
set_table_borders(table3, size="4", padding=True)
table3.columns[0].width = Inches(1.5)
table3.columns[1].width = Inches(2.0)
table3.columns[2].width = Inches(3.0)

t3_headers = ["Role", "Name & Roll No.", "Responsibility"]
for i, h in enumerate(t3_headers):
    table3.rows[0].cells[i].text = h
    for p in table3.rows[0].cells[i].paragraphs:
        for run in p.runs:
            run.font.bold = True
            run.font.name = 'Times New Roman'
            run.font.size = Pt(12)
        p.paragraph_format.space_before = Pt(6)
        p.paragraph_format.space_after = Pt(6)
        p.paragraph_format.line_spacing = 1.0

t3_data = [
    ("Faculty Advisor", "Prof. [Name]", "Project supervision and guidance"),
    ("Project Lead/Developer", "[Your Name] - [Your Roll No.]", "System architecture, development, testing, and deployment")
]

for r_idx, (role, name, resp) in enumerate(t3_data):
    row = table3.rows[r_idx + 1]
    row.cells[0].text = role
    row.cells[1].text = name
    row.cells[2].text = resp
    for cell in row.cells:
        for p in cell.paragraphs:
            for run in p.runs:
                run.font.name = 'Times New Roman'
                run.font.size = Pt(12)
            p.paragraph_format.space_before = Pt(6)
            p.paragraph_format.space_after = Pt(6)
            p.paragraph_format.line_spacing = 1.0

add_h2("8.2 Resources & Infrastructure")
add_paragraph("The hardware and software resources required for this project include:")

p_hr = add_paragraph("Hardware Resources", bold=True, space_after=0)
add_bullet("Standard personal computer capable of running local embedding models (e.g., all-MiniLM-L6-v2) and lightweight inferences.")

p_sr = add_paragraph("Software Resources", bold=True, space_after=0)
add_bullet("Python 3.10+ and Visual Studio Code.")
add_bullet("Git for version control and GitHub for repository hosting (CI/CD via GitHub Actions).")

p_or = add_paragraph("Other Resources", bold=True, space_after=0)
add_bullet("IIST computer lab facilities.")
add_bullet("Open-source libraries and frameworks.")
add_bullet("IIST technical support and faculty guidance.")

add_h1("9. REFERENCES", page_break=False)

add_h2("Research Papers:")
add_reference("P. Lewis et al., \"Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks,\" in Advances in Neural Information Processing Systems (NeurIPS), 2020.", 1)
add_reference("S. Yao et al., \"ReAct: Synergizing Reasoning and Acting in Language Models,\" arXiv preprint arXiv:2210.03629, 2022.", 2)
add_reference("L. Zheng et al., \"Judging LLM-as-a-Judge with MT-Bench and Chatbot Arena,\" arXiv preprint arXiv:2306.05685, 2023.", 3)
add_reference("F. Perez and S. Ribeiro, \"Ignore Previous Prompt: Attack Techniques for Language Models,\" arXiv preprint arXiv:2211.09527, 2022.", 4)
add_reference("K. Greshake et al., \"Not what you've signed up for: Compromising Real-World LLM-Integrated Applications with Indirect Prompt Injection,\" in Proceedings of the 16th ACM Workshop on Artificial Intelligence and Security (AISec), 2023.", 5)
add_reference("S. Es et al., \"RAGAs: Automated Evaluation of Retrieval Augmented Generation,\" in Proceedings of the 18th Conference of the European Chapter of the Association for Computational Linguistics: System Demonstrations, 2024.", 6)

add_h2("Books & Technical Documentation:")
add_reference("Anthropic, \"Model Context Protocol Specification.\" [Online]. Available: https://modelcontextprotocol.io/. [Accessed on 06-Oct-2026].", 7)
add_reference("LangChain AI, \"LangGraph Documentation.\" [Online]. Available: https://langchain-ai.github.io/langgraph/. [Accessed on 06-Oct-2026].", 8)
add_reference("LiteLLM, \"LiteLLM Gateway Documentation.\" [Online]. Available: https://docs.litellm.ai/. [Accessed on 06-Oct-2026].", 9)
add_reference("Chroma, \"ChromaDB Documentation.\" [Online]. Available: https://docs.trychroma.com/. [Accessed on 06-Oct-2026].", 10)

add_h2("Online Resources:")
add_reference("GitHub, \"GitHub Actions Documentation.\" [Online]. Available: https://docs.github.com/en/actions. [Accessed on 06-Oct-2026].", 11)
add_reference("FastAPI, \"FastAPI Framework Documentation.\" [Online]. Available: https://fastapi.tiangolo.com/. [Accessed on 27-Nov-2026].", 12)

doc.save('DevMind_Major_Project_Synopsis.docx')
