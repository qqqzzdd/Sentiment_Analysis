# AGENTS.md - Development Guidelines for Sentiment Analysis Project

This document provides comprehensive guidelines for software engineering tasks in this sentiment analysis project. Follow these conventions to maintain code quality and consistency.

## Project Overview

This is a full-stack sentiment analysis application for Chinese bond market news:
- **Backend**: Python/FastAPI with SQLite database, FAISS vector search, and DeepSeek AI integration
- **Frontend**: TypeScript/Vite with Chart.js for visualizations
- **Data Processing**: News sentiment analysis, yield curve analysis, similarity search, factor analysis

## Build, Lint, and Test Commands

### Backend (Python/FastAPI)

```bash
# Development server (from project root)
uvicorn main:app --reload

# Production server
uvicorn main:app --host 0.0.0.0 --port 8000

# Database operations
python backend/yield/yield_pipeline.py  # Initialize/process yield database

# Linting and formatting
ruff check .                    # Lint Python code
ruff check . --fix             # Auto-fix linting issues
ruff format .                  # Format Python code

# Type checking (if mypy configured)
mypy backend/                  # Type check backend code
```

### Frontend (TypeScript/Vite)

```bash
# Development
cd frontend
npm run dev                    # Start dev server on http://localhost:5173

# Build
npm run build                  # Production build
npm run preview               # Preview production build

# Type checking
npx tsc --noEmit              # Type check TypeScript
```

### Testing

```bash
# Run specific module tests
python backend/analysis/analyzer_runner.py     # Test analysis runner
python backend/factor_candidate_pool.py        # Test factor candidate pool
python backend/analysis/generate_report.py     # Test report generation
python backend/pipline.py                       # Test data pipeline
python backend/spider.py                        # Test web scraping
python backend/yield/yield_pipeline.py          # Test yield processing

# Run all tests (if pytest configured)
pytest                        # Run test suite
pytest tests/ -v             # Verbose test output
pytest tests/test_file.py    # Run specific test file
pytest tests/test_file.py::test_function  # Run specific test function

# Coverage (if coverage configured)
pytest --cov=backend/         # Generate coverage report
```

### Full Stack Development

```bash
# Start both services (Windows PowerShell)
./start.ps1                    # Launches backend + frontend concurrently

# Manual startup
# Terminal 1: uvicorn main:app --reload
# Terminal 2: cd frontend && npm run dev
```

### Data Processing Commands

```bash
# Process and initialize yield curve data
python backend/yield/yield_pipeline.py

# Run data pipeline for news processing
python backend/pipline.py

# Run web scraping for news collection
python backend/spider.py

# Generate analysis reports
python backend/analysis/generate_report.py
```

## Code Style Guidelines

### Python Backend

#### Imports
```python
# Standard library imports first
import json
import sqlite3
from pathlib import Path
from typing import Dict, List, Optional

# Third-party imports
import pandas as pd
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

# Local imports (use absolute imports)
from backend.config import DB_PATH, ANALYSIS_MODEL_PRIORITY
from backend.vector_store import get_faiss_store
```

#### Naming Conventions
- **Functions**: `snake_case` (e.g., `analyze_bond_yield`, `get_news_by_id`)
- **Classes**: `PascalCase` (e.g., `ChatRequest`, `SimilarPeriodsRequest`)
- **Constants**: `UPPER_SNAKE_CASE` (e.g., `MODEL_NAME`, `DEEPSEEK_API_KEY`)
- **Variables**: `snake_case` (e.g., `news_id`, `yield_data`)
- **Files**: `snake_case.py` (e.g., `vector_store.py`, `yield_db.py`)

#### Type Hints
```python
from typing import Dict, List, Optional, Tuple

def get_news_by_id(news_id: int) -> Optional[Dict]:
    """Function with proper type hints."""

def process_data(data: List[Dict[str, str]]) -> Tuple[bool, str]:
    """Return tuple with status and message."""
```

#### Error Handling
```python
try:
    result = risky_operation()
except ValueError as e:
    logger.error(f"Invalid value: {e}")
    return {"error": f"Validation failed: {str(e)}"}
except Exception as e:
    logger.error(f"Unexpected error: {e}")
    return {"error": "Internal server error"}
```

#### Database Operations
```python
def get_db():
    """Get database connection with proper context management."""
    return sqlite3.connect(DB_PATH)

def query_news(news_id: int):
    conn = get_db()
    try:
        cur = conn.cursor()
        cur.execute("SELECT * FROM news WHERE id = ?", (news_id,))
        return cur.fetchone()
    finally:
        conn.close()
```

#### Docstrings
```python
def analyze_bond_yield(news_id: int, period: str = "10年") -> dict:
    """
    Analyze news impact on bond yields.

    Args:
        news_id: News article ID
        period: Bond maturity period (e.g., "10年")

    Returns:
        Analysis result dictionary with direction, horizon, factors, etc.
    """
```

#### Type Hints
```python
from typing import Dict, List, Optional, Tuple

def get_news_by_id(news_id: int) -> Optional[Dict]:
    """Function with proper type hints."""

def process_data(data: List[Dict[str, str]]) -> Tuple[bool, str]:
    """Return tuple with status and message."""
```

#### Error Handling
```python
try:
    result = risky_operation()
except ValueError as e:
    logger.error(f"Invalid value: {e}")
    return {"error": f"Validation failed: {str(e)}"}
except Exception as e:
    logger.error(f"Unexpected error: {e}")
    return {"error": "Internal server error"}
```

#### Database Operations
```python
def get_db():
    """Get database connection with proper context management."""
    return sqlite3.connect(DB_PATH)

def query_news(news_id: int):
    conn = get_db()
    try:
        cur = conn.cursor()
        cur.execute("SELECT * FROM news WHERE id = ?", (news_id,))
        return cur.fetchone()
    finally:
        conn.close()
```

#### Docstrings
```python
def analyze_bond_yield(news_id: int, period: str = "10年") -> dict:
    """
    Analyze news impact on bond yields.

    Args:
        news_id: News article ID
        period: Bond maturity period (e.g., "10年")

    Returns:
        Analysis result dictionary with direction, horizon, factors, etc.
    """
```

### TypeScript Frontend

#### Imports
```typescript
// Standard imports
import { ref, computed } from 'vue'
import { defineStore } from 'pinia'

// Local imports
import type { NewsItem, Factor } from './types'
import { api } from './api'
```

#### Naming Conventions
- **Variables/Functions**: `camelCase` (e.g., `fetchNews`, `newsData`)
- **Components**: `PascalCase` (e.g., `NewsCard`, `YieldChart`)
- **Types/Interfaces**: `PascalCase` (e.g., `NewsItem`, `Factor`)
- **Files**: `camelCase.ts` (e.g., `api.ts`, `types.ts`)

#### Type Definitions
```typescript
// Interface definitions
export interface NewsItem {
  id: number
  title: string
  content: string
  direction?: 'positive' | 'negative' | 'neutral'
  factors?: Factor[]
}

// Type aliases
export type YieldPoint = {
  date: string
  value: number
}

// Union types
export type Direction = 'positive' | 'negative' | 'neutral'
```

#### Error Handling
```typescript
async function fetchNews(newsId: number): Promise<NewsItem> {
  try {
    const response = await api.get(`/api/news/${newsId}`)
    return response.data
  } catch (error) {
    console.error('Failed to fetch news:', error)
    throw new Error('Unable to load news data')
  }
}
```

#### Async/Await Patterns
```typescript
// API calls with proper error handling
const fetchNewsData = async (date: string) => {
  loading.value = true
  try {
    const response = await api.get(`/api/news?date=${date}`)
    newsData.value = response.data
  } catch (error) {
    console.error('API Error:', error)
    // Handle error appropriately
  } finally {
    loading.value = false
  }
}
```

#### Naming Conventions
- **Variables/Functions**: `camelCase` (e.g., `fetchNews`, `newsData`)
- **Components**: `PascalCase` (e.g., `NewsCard`, `YieldChart`)
- **Types/Interfaces**: `PascalCase` (e.g., `NewsItem`, `Factor`)
- **Files**: `camelCase.ts` (e.g., `api.ts`, `types.ts`)

#### Type Definitions
```typescript
// Interface definitions
export interface NewsItem {
  id: number
  title: string
  content: string
  direction?: 'positive' | 'negative' | 'neutral'
  factors?: Factor[]
}

// Type aliases
export type YieldPoint = {
  date: string
  value: number
}

// Union types
export type Direction = 'positive' | 'negative' | 'neutral'
```

#### Error Handling
```typescript
async function fetchNews(newsId: number): Promise<NewsItem> {
  try {
    const response = await api.get(`/api/news/${newsId}`)
    return response.data
  } catch (error) {
    console.error('Failed to fetch news:', error)
    throw new Error('Unable to load news data')
  }
}
```

#### Async/Await Patterns
```typescript
// API calls with proper error handling
const fetchNewsData = async (date: string) => {
  loading.value = true
  try {
    const response = await api.get(`/api/news?date=${date}`)
    newsData.value = response.data
  } catch (error) {
    console.error('API Error:', error)
    // Handle error appropriately
  } finally {
    loading.value = false
  }
}
```

### General Code Quality

#### Security
- **Never commit secrets**: API keys, passwords, tokens
- **Validate inputs**: Use Pydantic models for API inputs
- **Sanitize data**: Escape user inputs in database queries
- **HTTPS only**: All external API calls use HTTPS

#### Performance
- **Lazy loading**: Import heavy modules only when needed
- **Caching**: Cache expensive computations (FAISS store singleton)
- **Database optimization**: Use indexes, avoid N+1 queries
- **Memory management**: Close database connections properly

#### Logging
```python
import logging

logger = logging.getLogger(__name__)

def process_data(data):
    logger.info(f"Processing {len(data)} items")
    try:
        # processing logic
        logger.debug("Processing completed successfully")
    except Exception as e:
        logger.error(f"Processing failed: {e}")
        raise
```

### Database Schema Conventions

#### Table Naming
- `snake_case` (e.g., `news`, `analysis`, `news_factor`)

#### Column Naming
- `snake_case` (e.g., `news_id`, `publish_date`, `direction`)

#### Relationships
- Foreign keys: `parent_table_id` (e.g., `news_id` in analysis table)
- Junction tables: `table1_table2` (e.g., `news_factor`)

### API Design

#### REST Endpoints
- `GET /api/news` - List news
- `GET /api/news/{id}` - Get specific news
- `POST /api/chat` - Chat with AI assistant
- `GET /api/yields` - Get yield data

#### Response Format
```json
{
  "data": [...],
  "error": null,
  "meta": {
    "count": 10,
    "page": 1
  }
}
```

#### File Organization

```
sentiment/
├── backend/
│   ├── __init__.py
│   ├── config.py          # Configuration constants
│   ├── analyzer.py        # Core analysis logic
│   ├── vector_store.py    # FAISS vector operations
│   ├── yield_db.py        # Database operations
│   └── ...
├── frontend/
│   ├── src/
│   │   ├── api.ts         # API client
│   │   ├── types.ts       # Type definitions
│   │   ├── components/    # Vue components
│   │   └── ...
│   ├── package.json
│   └── tsconfig.json
├── data/                  # Data files (not committed)
├── main.py               # FastAPI application
├── requirements.txt      # Python dependencies
└── test_*.py            # Test files
```

### Development Workflow

1. **Code Changes**:
   - Run linters: `ruff check . && ruff format .`
   - Type check: `npx tsc --noEmit` (frontend)
   - Test changes: `python test_analyze.py`

2. **Database Changes**:
   - Update schema in SQL files
   - Test migrations thoroughly
   - Update type hints if needed

3. **API Changes**:
   - Update Pydantic models
   - Update TypeScript interfaces
   - Test endpoints with various inputs

4. **Before Commit**:
   - Run full test suite
   - Check for linting errors
   - Ensure no secrets are committed
   - Update documentation if needed

### Common Patterns

#### Singleton Pattern (FAISS Store)
```python
def get_faiss_store():
    """Singleton pattern for FAISS store."""
    if not hasattr(get_faiss_store, '_store'):
        get_faiss_store._store = FaissStore()
    return get_faiss_store._store
```

#### Factory Pattern (Model Selection)
```python
def get_analyzer(model_name: str):
    """Factory for different analysis models."""
    if model_name == "deepseek":
        return DeepSeekAnalyzer()
    elif model_name == "default":
        return DefaultAnalyzer()
    else:
        raise ValueError(f"Unknown model: {model_name}")
```

#### Dependency Injection (Database)
```python
def analyze_news(news_id: int, db_connection=None):
    """Allow dependency injection for testing."""
    conn = db_connection or get_db()
    # ... analysis logic
```

This document should be updated as the project evolves and new conventions are established.</content>
<parameter name="filePath">C:\Project\Python\Sentiment\AGENTS.md