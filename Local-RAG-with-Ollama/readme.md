# Sky Transport Solutions - Local RAG Chatbot

A specialized Retrieval Augmented Generation (RAG) chatbot for Sky Transport Solutions that answers questions about trucking compliance services, DOT regulations, IFTA filing, IRP registration, and more.

## Features

- **Local Processing**: 100% local - all data and models run on your machine
- **Company-Specific Knowledge**: Trained on Sky Transport Solutions website content
- **Ollama Integration**: Uses Ollama for local LLM inference (no API keys needed)
- **Vector Search**: Uses ChromaDB for efficient knowledge retrieval
- **Streamlit Interface**: User-friendly web interface for the chatbot

## Prerequisites

- Python 3.11+
- Ollama installed and running (https://ollama.com)
- Required Ollama models:
  - Chat model: `phi3:mini` (or any other Ollama model)
  - Embedding model: `mxbai-embed-large`

## Installation

### 1. Pull Required Ollama Models

```bash
ollama pull phi3:mini
ollama pull mxbai-embed-large
```

### 2. Create a Virtual Environment

```bash
python -m venv rag
```

### 3. Activate the Virtual Environment

**Windows:**
```bash
rag\Scripts\Activate.ps1
```

**Mac/Linux:**
```bash
source rag/bin/activate
```

### 4. Install Dependencies

```bash
pip install -r requirements.txt
```

### 5. Configure Environment Variables

Create a `.env` file in the project root with:

```env
# Ollama Models
EMBEDDING_MODEL=mxbai-embed-large
CHAT_MODEL=ollama/phi3:mini
MODEL_PROVIDER=ollama

# ChromaDB Configuration
COLLECTION_NAME=rag_collection
DATABASE_LOCATION=./chroma_db

# Data Storage
DATASET_STORAGE_FOLDER=./data/
```

## Usage

### Step 1: Scrape Website Content

Scrape the Sky Transport Solutions website to build the knowledge base:

```bash
python 1_scraping_website.py
```

This will:
- Crawl all pages on skytransportsolutions.com
- Extract text content from each page
- Save data to `./data/data.txt` in JSON format

**Note**: The script includes rate limiting to be respectful to the website. Scraping may take a few minutes depending on the number of pages.

### Step 2: Process and Embed Data

Chunk, embed, and store the scraped content in ChromaDB:

```bash
python 2_chunking_embedding_ingestion.py
```

This will:
- Load the scraped data
- Split content into chunks
- Generate embeddings using Ollama
- Store in ChromaDB vector database

### Step 3: Launch the Chatbot

Start the Streamlit chatbot interface:

```bash
streamlit run 3_chatbot.py
```

The chatbot will open in your browser. You can ask questions about:
- DOT and MC Authority compliance
- IFTA filing and reporting
- IRP registration
- Driver Qualification Files
- DOT safety audits
- CARB compliance
- Drug and alcohol testing
- And more!

## Troubleshooting

### Ollama Models Not Found
Make sure Ollama is running and models are pulled:
```bash
ollama list
```

### Import Errors
Activate your virtual environment and ensure all dependencies are installed:
```bash
pip install -r requirements.txt
```

### Empty Responses
Make sure you've completed Step 1 and Step 2 before running the chatbot.

### Database Issues
If you encounter ChromaDB errors, delete the database folder and re-run Step 2:
```bash
rm -rf ./chroma_db
python 2_chunking_embedding_ingestion.py
```

## Architecture

- **Scraper** (`1_scraping_website.py`): Web scraping using BeautifulSoup
- **Processor** (`2_chunking_embedding_ingestion.py`): Text chunking and embedding
- **Chatbot** (`3_chatbot.py`): Streamlit interface with LangChain agents

## Model Configuration

Default models (can be changed in `.env`):
- Chat: `phi3:mini` - Fast, efficient for CPU
- Embeddings: `mxbai-embed-large` - High-quality embeddings

To use different models, update `.env` and pull the models with Ollama.

## Contact Information

For questions about Sky Transport Solutions services:
- Phone: (800) 498-9820
- Email: info@skytransportsolutions.com
- Website: https://skytransportsolutions.com

## License

This chatbot is built for Sky Transport Solutions internal use.
