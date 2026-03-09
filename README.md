# XLikes Agent

This project automates the process of collecting, processing, and organizing your liked content from X (Twitter) into a structured Knowledge Base.

## Features

- **Ingestion**: Fetches liked tweets via Twitter API (or uses mock data for testing).
- **Extraction**: Fetches and extracts content from linked URLs (HTML, PDF).
- **Analysis**: Uses LLM (via LM Studio) to classify content, generate summaries, and extract key takeaways.
  - Coarse classification: `paper`, `article` (X Article), `long_blog`, `blog`, `thread`, `comment`, etc.
  - Fine AI taxonomy (for `paper/article/long_blog/blog`): e.g. `LLM`, `RAG`, `Agent`, `MLOps`, `Evaluation`.
- **Knowledge Base**: Generates a Markdown-based knowledge base with:
  - Individual item files
  - Tag index
  - Weekly digests

## Prerequisites

1.  **Python 3.8+**
2.  **LM Studio** running locally (compatible with OpenAI API).
    - Start LM Studio server on `http://127.0.0.1:1234`.
    - Load a model (e.g., Mistral, Llama 3).
3.  **Twitter API Bearer Token** (Optional, for real data).

## Installation

1.  Clone the repository.
2.  Set up the environment:
    ```bash
    # Create virtual environment
    python3 -m venv xlike
    source xlike/bin/activate
    
    # Install dependencies
    pip install -r requirements.txt
    
    # Install Playwright browsers
    playwright install
    ```
3.  Configure environment:
    ```bash
    cp .env.example .env
    # Edit .env with your configuration
    ```

## Usage

You can use the helper script `start.sh` to automatically activate the environment and run the script.

### Run with Mock Data (Default)
This will generate 5 mock items to test the pipeline.
```bash
./start.sh --mock --limit 5
```

### Run with Real Twitter Data
Ensure `TWITTER_BEARER_TOKEN` is set in `.env` for API mode, or `TWITTER_USERNAME`/`PASSWORD` for Browser mode.

**API Mode (Fast, but limited metadata):**
```bash
./start.sh --api --limit 10
```

**Browser Mode (Recommended for full classification):**
Uses Playwright to login and scrape likes, handling threads/blogs classification.
```bash
./start.sh --browser --limit 10
# Run in visible mode to debug login
./start.sh --browser --visible --limit 10
```

### Options
- `--limit N`: Number of items to process.
- `--all`: Try to fetch all likes in the date range.
- `--since YYYY-MM-DD`: Inclusive start date filter.
- `--until YYYY-MM-DD`: Inclusive end date filter.
- `--headless`: Run browser in headless mode (default: True).
- `--no-headless`: Run browser in visible mode.

### Example: Jan 1 to Mar 9
```bash
./start.sh --browser --all --since 2026-01-01 --until 2026-03-09 --visible
```

## Project Structure

- `src/agents`: LLM agents for classification and summarization.
- `src/browser`: Browser automation (Playwright) and HTTP fetching.
- `src/ingest`: Data ingestion (Twitter API, Mock).
- `src/knowledge_base`: Markdown generation logic.
- `src/parser`: Content extraction (Readability, PyPDF).
- `data/`: Raw data storage (optional).
- `output/`: Generated Knowledge Base.

## Output

Check the `output/` directory for the generated Markdown files.
- `output/items/`: Individual Markdown files for each liked item.
- `output/tags/`: Index files for each tag.
- `output/weekly/`: Weekly digest files.
