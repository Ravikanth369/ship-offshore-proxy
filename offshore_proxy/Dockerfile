FROM python:3.11-slim
WORKDIR /app
COPY main.py .
RUN pip install --no-cache-dir requests
EXPOSE 9999
CMD ["python", "main.py"]
