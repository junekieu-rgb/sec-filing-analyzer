import anthropic
import json
import os
import requests
from bs4 import BeautifulSoup
import sqlite3
import pandas as pd
from docx import Document


# ── Configuration ─────────────────────────────────────────────────────────────
# Set your Anthropic API key as an environment variable before running:
#   export ANTHROPIC_API_KEY="sk-ant-..."
# The client will pick it up automatically.

# ── Fetch 10-K text directly from SEC EDGAR ───────────────────────────────────
# Update these two lines to analyze a different company's 10-K filing.
url = "https://www.sec.gov/Archives/edgar/data/1065088/000106508826000027/ebay-20251231.htm"

company_name = "eBay"  # change to match the company in the URL above

headers = {"User-Agent": "June Student june@email.com"}

response = requests.get(url, headers=headers)
soup = BeautifulSoup(response.content, "html.parser")

# Remove XBRL/script/style tags that pollute the text
for tag in soup.find_all(["script", "style", "ix:header", "ix:hidden"]):
    tag.decompose()

full_text = soup.get_text(separator=" ", strip=True)

# Try multiple search strategies to find the MD&A section
search_terms = [
    "management's discussion and analysis of financial condition and results of operations",
    "management&#8217;s discussion and analysis",
    "item 7.",
    "item 7 .",
    "management's discussion"
]

item7_start = -1
for term in search_terms:
    pos = full_text.lower().find(term)
    if pos != -1:
        # Skip the table of contents occurrence by looking for a second occurrence
        second_pos = full_text.lower().find(term, pos + 1)
        if second_pos != -1:
            item7_start = second_pos
            break
        else:
            # Only one occurrence — use it
            item7_start = pos
            break

if item7_start == -1:
    print("Could not find MD&A section")
    exit()

# Find Item 8 to mark the end of the MD&A section
item8_terms = ["item 8.", "item 8 .", "financial statements and supplementary data"]
item8_start = -1
for term in item8_terms:
    pos = full_text.lower().find(term, item7_start + 500)
    if pos != -1:
        item8_start = pos
        break

if item8_start == -1:
    item8_start = item7_start + 80000

# Cap at 80,000 characters — the max Claude can process efficiently
mda_text = full_text[item7_start:item8_start]
mda_text = mda_text[:80000]

print(f"MD&A section extracted: {len(mda_text)} characters")

client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from environment

# ── Get financial data - API or saved file ──────────────────────────────────
USE_SAVED_DATA = False # change to True to skip API call and load from saved file

if USE_SAVED_DATA:
    with open(f"{company_name}_data.json", "r") as f:
        data = json.load(f)
    print("Loaded financial data from saved file - skipping extraction API call")

else:
    print("Sending to Claude API for financial extraction...")

    msg = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=2048,
        system="""You are a financial analyst reviewing a 10-K filing.
Focus ONLY on the Management Discussion and Analysis section (Item 7).
Extract key metrics and return ONLY valid JSON with exactly these fields:
- company: company name as string
- year: fiscal year as integer
- revenue_millions: total revenue in millions as number
- revenue_growth: revenue growth rate as decimal (e.g. 0.15 for 15%)
- operating_margin: operating margin as decimal
- net_income_millions: net income in millions as number
- capex_millions: capital expenditures in millions as number
- pending_acquisitions: list of pending acquisitions each as a string with name and deal value
- top_3_risks: list of exactly 3 risk strings
- key_growth_driver: one sentence string on main revenue driver
- management_guidance: one sentence string on forward looking guidance
Return ONLY the JSON object. No explanation. No markdown. Just the JSON.""",
        messages=[{
            "role": "user",
            "content": f"Extract financial metrics from this 10-K MD&A section:\n\n{mda_text}"
        }]
    )

    response_text = msg.content[0].text

    clean_response = response_text.strip()
    if clean_response.startswith("```"):
        clean_response = clean_response.split("\n", 1)[1]
    if clean_response.endswith("```"):
        clean_response = clean_response.rsplit("\n", 1)[0]

    data = json.loads(clean_response)

    with open(f"{company_name}_data.json", "w") as f:
        json.dump(data, f)
    print(f"Financial data saved to {company_name}_data.json")

# ── Print financial data ──────────────────────────────────
print("\nExtracted metrics:")
print(f"  Company: {data['company']}")
print(f"  Year: {data['year']}")
revenue = data['revenue_millions']
print(f"  Revenue: ${revenue:,}M" if revenue else "  Revenue: Not found")

growth = data['revenue_growth']
print(f"  Revenue Growth: {growth:.1%}" if growth else "  Revenue Growth: Not found")

margin = data['operating_margin']
print(f"  Operating Margin: {margin:.1%}" if margin else "  Operating Margin: Not found")

net_income = data['net_income_millions']
print(f"  Net Income: ${net_income:,}M" if net_income else "  Net Income: Not found")

capex = data['capex_millions']
print(f"  Capex: ${capex:,}M" if capex else "  Capex: Not found")

print(f"  Pending Acquisitions:")
for acq in data['pending_acquisitions']:
    print(f"    - {acq}")
print(f"  Key Growth Driver: {data['key_growth_driver']}")
print(f"  Management Guidance: {data['management_guidance']}")
print(f"\n  Top 3 Risks:")
for i, risk in enumerate(data['top_3_risks'], 1):
    print(f"    {i}. {risk}")

# ── Store results in SQLite database ───────────────────────────────────────
print("\n--- STORING IN DATABASE ---")

conn = sqlite3.connect("tenk_analyses.db")
cursor = conn.cursor()

cursor.execute("""
    CREATE TABLE IF NOT EXISTS companies (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        company TEXT,
        year INTEGER, 
        revenue_millions REAL,
        revenue_growth REAL,
        operating_margin REAL,
        net_income_millions REAL,
        capex_millions REAL,
        key_growth_driver TEXT,
        management_guidance TEXT,
        analysis_date TEXT DEFAULT (date('now')), 
        UNIQUE(company, year)
    )
""")

cursor.execute("""
    INSERT OR IGNORE INTO companies (
        company, year, revenue_millions, revenue_growth,
        operating_margin, net_income_millions, capex_millions,
        key_growth_driver, management_guidance
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
""", (
    data['company'],
    data['year'],
    data['revenue_millions'],
    data['revenue_growth'],
    data['operating_margin'],
    data['net_income_millions'],
    data['capex_millions'],
    data['key_growth_driver'],
    data['management_guidance']
))

conn.commit()
print(f"  Saved {data['company']} to database.")


print("\n--- DATABASE QUERY RESULTS ---")
print("All companies analyzed so far:\n")

query = """
    SELECT 
        company,
        year,
        revenue_millions,
        ROUND(revenue_growth * 100, 1) as revenue_growth_pct,
        ROUND(operating_margin * 100, 1) as operating_margin_pct,
        net_income_millions,
        capex_millions,
        analysis_date
    FROM companies
    ORDER BY revenue_growth DESC
"""

df = pd.read_sql_query(query, conn)
print(df.to_string(index=False))

conn.close()


# ── 3-Year Income Statement Projection ─────────────────────────────────────
print("\n--- 3-YEAR INCOME STATEMENT PROJECTION ---")

revenue = data['revenue_millions']
growth = data['revenue_growth']
margin_operating = data['operating_margin']
net_income = data['net_income_millions']

if not revenue or not net_income:
    print("\nCannot generate projection - key metrics not found in text")
    print("Try increasing the character limit or checking the URL")
    exit()

net_income_margin = net_income / revenue


def projected_margin_for_year(year, base_margin, annual_compression=0.01):
    """Operating margin anchored to the company's actual extracted margin,
    eroding by `annual_compression` (percentage points) per year after Year 1."""
    return max(0.0, base_margin - annual_compression * (year - 1))


for year in range(1, 4):
    projected_revenue = revenue * (1 + growth) ** year
    projected_margin = projected_margin_for_year(year, margin_operating)
    projected_operating_income = projected_revenue * projected_margin
    projected_net_income = projected_revenue * net_income_margin

    print(f"\n  Year {year}:")
    print(f"    Revenue:          ${projected_revenue:,.0f}M")
    print(f"    Operating Margin: {projected_margin:.1%}")
    print(f"    Operating Income: ${projected_operating_income:,.0f}M")
    print(f"    Net Income:       ${projected_net_income:,.0f}M")

# ── Export to Excel ─────────────────────────────────────────────────────────
print("\n--- EXPORTING TO EXCEL ---")

export_metrics = {
    "Metric": [
        "Company",
        "Fiscal Year",
        "Revenue ($M)",
        "Revenue Growth",
        "Operating Margin",
        "Net Income ($M)",
        "Capex ($M)",
        "Pending Acquisitions",
        "Key Growth Driver",
        "Management Guidance",
        "Risk 1",
        "Risk 2",
        "Risk 3"
    ],
    "Value": [
        data['company'],
        data['year'],
        f"${data['revenue_millions']:,.0f}",
        f"{data['revenue_growth']:.1%}",
        f"{data['operating_margin']:.1%}",
        f"${data['net_income_millions']:,.0f}",
        f"${data['capex_millions']:,.0f}",
        " | ".join(data['pending_acquisitions']),
        data['key_growth_driver'],
        data['management_guidance'],
        data['top_3_risks'][0],
        data['top_3_risks'][1],
        data['top_3_risks'][2]
    ]
}

export_projection = {
    "Year": ["Current", "Year 1", "Year 2", "Year 3"],
    "Revenue ($M)": [
        f"${data['revenue_millions']:,.0f}",
        f"${data['revenue_millions'] * (1 + data['revenue_growth']) ** 1:,.0f}",
        f"${data['revenue_millions'] * (1 + data['revenue_growth']) ** 2:,.0f}",
        f"${data['revenue_millions'] * (1 + data['revenue_growth']) ** 3:,.0f}"
    ],
    "Operating Margin": [
        f"{data['operating_margin']:.1%}",
        f"{projected_margin_for_year(1, margin_operating):.1%}",
        f"{projected_margin_for_year(2, margin_operating):.1%}",
        f"{projected_margin_for_year(3, margin_operating):.1%}"
    ],
    "Operating Income ($M)": [
        f"${data['revenue_millions'] * data['operating_margin']:,.0f}",
        f"${data['revenue_millions'] * (1 + data['revenue_growth']) ** 1 * projected_margin_for_year(1, margin_operating):,.0f}",
        f"${data['revenue_millions'] * (1 + data['revenue_growth']) ** 2 * projected_margin_for_year(2, margin_operating):,.0f}",
        f"${data['revenue_millions'] * (1 + data['revenue_growth']) ** 3 * projected_margin_for_year(3, margin_operating):,.0f}"
    ],
    "Net Income ($M)": [
        f"${data['net_income_millions']:,.0f}M",
        f"${data['revenue_millions'] * (1 + data['revenue_growth']) ** 1 * (data['net_income_millions'] / data['revenue_millions']):,.0f}",
        f"${data['revenue_millions'] * (1 + data['revenue_growth']) ** 2 * (data['net_income_millions'] / data['revenue_millions']):,.0f}",
        f"${data['revenue_millions'] * (1 + data['revenue_growth']) ** 3 * (data['net_income_millions'] / data['revenue_millions']):,.0f}"
    ]
}

df_metrics = pd.DataFrame(export_metrics)
df_projection = pd.DataFrame(export_projection)

excel_filename = f"{data['company'].replace(' ', '_')}_{data['year']}_analysis.xlsx"

with pd.ExcelWriter(excel_filename, engine='openpyxl') as writer:
    df_metrics.to_excel(writer, sheet_name='Key Metrics', index=False)
    df_projection.to_excel(writer, sheet_name='3-Year Projection', index=False)

print(f"  Exported to {excel_filename}")

# ── Corp Dev Analysis -  API or saved file ───────────────────────────────────────────────────────
USE_SAVED_ANALYSIS = False # change to True to skip API call and load from saved file

print("\n--- CORP DEV ANALYSIS ---")

if USE_SAVED_ANALYSIS:
    with open(f"{company_name}_analysis.txt", "r") as f:
        corp_dev_analysis = f.read()
    print("Loaded analysis from saved file - skipping analysis API call")

else:
    print("Sending to Claude API for corp dev analysis...")

    projection_summary = f"""
Current Year Financials:
- Revenue: ${data['revenue_millions']:,}M
- Revenue Growth: {data['revenue_growth']:.1%}
- Operating Margin: {data['operating_margin']:.1%}
- Net Income: ${data['net_income_millions']:,}M
- Capex: ${data['capex_millions']:,}M
- Pending Acquisitions: {', '.join(data['pending_acquisitions'])}

3-Year Projection (assuming {data['revenue_growth']:.1%} growth and operating margin eroding from {margin_operating:.1%} toward {projected_margin_for_year(3, margin_operating):.1%}):
- Year 1: Revenue ${revenue * (1 + growth) ** 1:,.0f}M | Operating Income ${revenue * (1 + growth) ** 1 * projected_margin_for_year(1, margin_operating):,.0f}M | Net Income ${revenue * (1 + growth) ** 1 * net_income_margin:,.0f}M
- Year 2: Revenue ${revenue * (1 + growth) ** 2:,.0f}M | Operating Income ${revenue * (1 + growth) ** 2 * projected_margin_for_year(2, margin_operating):,.0f}M | Net Income ${revenue * (1 + growth) ** 2 * net_income_margin:,.0f}M
- Year 3: Revenue ${revenue * (1 + growth) ** 3:,.0f}M | Operating Income ${revenue * (1 + growth) ** 3 * projected_margin_for_year(3, margin_operating):,.0f}M | Net Income ${revenue * (1 + growth) ** 3 * net_income_margin:,.0f}M

Key Risks: {', '.join(data['top_3_risks'])}
Key Growth Driver: {data['key_growth_driver']}
Management Guidance: {data['management_guidance']}
"""

    analysis_msg = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=4096,
        system="""You are a senior corporate development analyst at a large tech company.
You are reviewing a company's financial metrics and 3-year projection.
Provide a structured analysis with exactly these six sections:

1. QUALITY OF EARNINGS
Flag any non-recurring items that may distort the metrics.
Explain whether reported profits reflect the true recurring earning power of the business.

2. BUSINESS MOMENTUM
Which segments or drivers are accelerating and which are declining?
What does this tell you about where the business is heading in 3-5 years?

3. CAPITAL ALLOCATION
How is management deploying capital across capex, acquisitions, and other uses?
Is this a smart use of capital given the strategic direction?

4. PROJECTION ASSUMPTIONS AND RISKS
What are the key assumptions embedded in this projection?
What would cause the projection to be too optimistic or too conservative?

5. STRATEGIC POSITIONING
Based on these numbers is this company a potential acquisition target, an acquirer, or neither?
What strategic moves would you expect this company to make in the next 2-3 years?

6. KEY QUESTIONS TO INVESTIGATE
List exactly 3 questions a corp dev analyst should investigate further
that this financial data alone cannot answer.

Be specific and analytical. Reference the actual numbers in your analysis.
Write in plain English that a finance professional would find useful.""",
        messages=[{
            "role": "user",
            "content": f"Analyze these financials for {data['company']}:\n\n{projection_summary}"
        }]
    )

    corp_dev_analysis = analysis_msg.content[0].text

    with open(f"{company_name}_analysis.txt", "w") as f:
        f.write(corp_dev_analysis)
    print(f"Analysis saved to {company_name}_analysis.txt") 

print(corp_dev_analysis)

# ── Export Corp Dev Analysis to Word Doc ────────────────────────────────────
print("\n--- EXPORTING ANALYSIS TO WORD DOC ---")

doc = Document()

doc.add_heading(f"{data['company']} – Corp Dev Analysis", 0)
doc.add_paragraph(f"Fiscal Year: {data['year']}")
doc.add_paragraph(f"Analysis Date: {__import__('datetime').date.today()}")
doc.add_paragraph("")

doc.add_heading("Key Financial Metrics", 1)
doc.add_paragraph(f"Revenue: ${data['revenue_millions']:,.0f}M")
doc.add_paragraph(f"Revenue Growth: {data['revenue_growth']:.1%}")
doc.add_paragraph(f"Operating Margin: {data['operating_margin']:.1%}")
doc.add_paragraph(f"Net Income: ${data['net_income_millions']:,.0f}M")
doc.add_paragraph(f"Capex: ${data['capex_millions']:,.0f}M")
doc.add_paragraph("")

doc.add_heading("3-Year Income Statement Projection", 1)
net_income_margin = data['net_income_millions'] / data['revenue_millions']
for year in range(1, 4):
    proj_rev = data['revenue_millions'] * (1 + data['revenue_growth']) ** year
    proj_margin = projected_margin_for_year(year, margin_operating)
    proj_op = proj_rev * proj_margin
    proj_ni = proj_rev * net_income_margin
    doc.add_paragraph(
        f"Year {year}: Revenue ${proj_rev:,.0f}M | "
        f"Operating Margin {proj_margin:.1%} | "
        f"Operating Income ${proj_op:,.0f}M | "
        f"Net Income ${proj_ni:,.0f}M"
    )
doc.add_paragraph("")

doc.add_heading("Corp Dev Analysis", 1)

lines = corp_dev_analysis.split("\n")
i = 0
while i < len(lines):
    line = lines[i]

    # Detect start of a markdown table
    if line.startswith("|") and i + 1 < len(lines) and lines[i + 1].startswith("|---"):
        
        # Collect all table rows
        table_lines = []
        while i < len(lines) and lines[i].startswith("|"):
            table_lines.append(lines[i])
            i += 1

        # Remove the separator row (|---|---|)
        table_lines = [r for r in table_lines if not r.startswith("|---") and not all(c in "|-: " for c in r)]

        if not table_lines:
            continue

        # Parse each row into cells
        rows = []
        for row in table_lines:
            cells = [cell.strip() for cell in row.split("|")]
            cells = [c for c in cells if c != ""]
            rows.append(cells)

        if not rows:
            continue

        # Create Word table with header row
        num_cols = len(rows[0])
        table = doc.add_table(rows=len(rows), cols=num_cols)
        table.style = "Table Grid"

        for row_idx, row_data in enumerate(rows):
            for col_idx, cell_text in enumerate(row_data):
                cell = table.cell(row_idx, col_idx)
                # Remove markdown bold from cell text
                clean_text = cell_text.replace("**", "")
                cell.text = clean_text
                # Make header row bold
                if row_idx == 0:
                    for paragraph in cell.paragraphs:
                        for run in paragraph.runs:
                            run.bold = True

        doc.add_paragraph("")

    elif line.startswith("## "):
        doc.add_heading(line.replace("## ", ""), 2)
        i += 1
    elif line.startswith("# "):
        doc.add_heading(line.replace("# ", ""), 1)
        i += 1
    elif line.startswith("**") and line.endswith("**"):
        p = doc.add_paragraph()
        p.add_run(line.replace("**", "")).bold = True
        i += 1
    elif line.strip():
        doc.add_paragraph(line)
        i += 1
    else:
        i += 1

word_filename = f"{data['company'].replace(' ', '_')}_{data['year']}_analysis.docx"
doc.save(word_filename)
print(f"  Exported to {word_filename}")

# ── Interactive Q&A on the analysis ────────────────────────────────────────
print("\n--- INTERACTIVE Q&A ---")
print("Ask any question about this analysis. Type 'quit' to exit.\n")

conversation_history = [
    {
        "role": "assistant",
        "content": corp_dev_analysis
    }
]

while True:
    user_question = input("Your question: ")
    
    if user_question.lower() == "quit":
        print("Exiting Q&A.")
        break
    
    conversation_history.append({
        "role": "user",
        "content": user_question
    })
    
    followup_msg = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=1024,
        system="""You are a senior corporate development analyst who just completed 
a financial analysis. Answer follow-up questions about your analysis clearly 
and concisely. Reference the specific numbers and findings from your analysis. 
Explain your reasoning in plain English that a finance professional would find useful.
If asked why you said something, explain the specific logic and data behind it.""",
        messages=[
            {
                "role": "user",
                "content": f"Here is the full analysis I just completed:\n\n{corp_dev_analysis}\n\nPlease answer follow-up questions about this analysis."
            }
        ] + conversation_history
    )
    
    answer = followup_msg.content[0].text
    print(f"\nAnalyst: {answer}\n")
    
    conversation_history.append({
        "role": "assistant", 
        "content": answer
    })

print("\nDone. Analysis complete.")