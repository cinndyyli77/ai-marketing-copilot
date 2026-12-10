# AI Marketing Copilot API - Group 3
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Install dependencies first so code changes do not re-run pip
COPY requirements.txt .
RUN pip install -r requirements.txt

# Application code: API (Member C), data analysis (Member A), GenAI planner (Member B)
COPY app ./app
COPY data_analysis ./data_analysis
COPY genai_planner ./genai_planner

# Run as a non-root user
RUN useradd --create-home appuser && chown -R appuser /app
USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health', timeout=4)"

# The Groq key is NOT in the image. Pass it at run time: docker run --env-file .env ...
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
