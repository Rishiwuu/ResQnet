FROM python:3.11-slim

WORKDIR /work
COPY requirements.txt /work/requirements.txt
RUN pip install --no-cache-dir -r /work/requirements.txt
COPY migrate.py /work/migrate.py
ENTRYPOINT ["python", "/work/migrate.py"]
