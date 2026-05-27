# SEC 10-K Analyzer

An AI-powered corporate development tool that pulls a company's 10-K filing directly from SEC EDGAR, extracts key financial metrics using Claude, and produces a full corp dev analysis with projections and exports.

## What It Does

1. **Fetches the 10-K** — pulls the filing HTML from SEC EDGAR and isolates the MD&A section (Item 7)
2. **Extracts financial metrics** — sends the MD&A to Claude, which returns structured JSON: revenue, margins, net income, capex, pending acquisitions, top risks, and management guidance
3. **Stores results in SQLite** — saves every company analyzed to a local database so you can compare across filings
4. **Builds a 3-year income statement projection** — applies the company's own growth rate with graduated margin compression
5. **Runs a 6-section corp dev analysis** — Claude produces a structured memo covering quality of earnings, business momentum, capital allocation, projection risks, strategic positioning, and key diligence questions
6. **Exports to Excel and Word** — key metrics + 3-year projection in `.xlsx`; full analysis formatted as a `.docx` memo
7. **Interactive Q&A** — ask follow-up questions about the analysis in the terminal; Claude answers with reference to the specific numbers

## Sample Output

```
MD&A section extracted: 78,432 characters

Extracted metrics:
  Company: eBay Inc.
  Year: 2025
  Revenue: $10,315M
  Revenue Growth: 2.0%
  Operating Margin: 20.8%
  Net Income: $2,579M
  Capex: $248M

--- 3-YEAR INCOME STATEMENT PROJECTION ---
  Year 1: Revenue $10,521M | Operating Margin 32.0% | Operating Income $3,367M
  Year 2: Revenue $10,732M | Operating Margin 31.0% | Operating Income $3,327M
  Year 3: Revenue $10,946M | Operating Margin 29.0% | Operating Income $3,174M

Exported to eBay_Inc._2025_analysis.xlsx
Exported to eBay_Inc._2025_analysis.docx
```

## How to Run

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Set your API key

```bash
export ANTHROPIC_API_KEY="sk-ant-..."
```

### 3. Point it at a 10-K

Open `analyzer.py` and update these two lines at the top:

```python
url = "https://www.sec.gov/Archives/edgar/data/..."   # SEC EDGAR filing URL
company_name = "eBay"                                  # used for output filenames
```

To find a URL: go to [SEC EDGAR](https://www.sec.gov/cgi-bin/browse-edgar), search by company name, click the most recent 10-K, and copy the `.htm` filing link.

### 4. Run

```bash
python analyzer.py
```

## Technologies

| Tool | Purpose |
|---|---|
| [Anthropic Claude](https://www.anthropic.com) | Financial extraction + corp dev analysis |
| [SEC EDGAR](https://www.sec.gov/edgar) | 10-K filing source |
| BeautifulSoup | HTML parsing and MD&A extraction |
| pandas + SQLite | Data storage and comparison across companies |
| openpyxl | Excel export |
| python-docx | Word document export |

## Configuration

Two flags at the top of `analyzer.py` let you skip API calls and reuse saved outputs:

```python
USE_SAVED_DATA = False      # True = load from <company>_data.json (skip extraction call)
USE_SAVED_ANALYSIS = False  # True = load from <company>_analysis.txt (skip analysis call)
```
