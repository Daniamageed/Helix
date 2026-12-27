# The API and the worker use this one image. SERVICE=api (default) or SERVICE=worker picks which one starts.
FROM python:3.14-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY alembic.ini *.py ./
COPY migrations ./migrations
USER nobody
CMD ["python", "start.py"]
