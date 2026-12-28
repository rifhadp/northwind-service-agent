FROM python:3.12-slim
WORKDIR /app
COPY v2/requirements.txt v2/requirements.txt
RUN pip install --no-cache-dir -r v2/requirements.txt
# the agent reads the shared policies/ and data/ folders from the repo root
COPY policies policies
COPY data data
COPY v2 v2
WORKDIR /app/v2
EXPOSE 8501
CMD ["streamlit", "run", "app/ui.py", "--server.address=0.0.0.0", "--server.port=8501"]
