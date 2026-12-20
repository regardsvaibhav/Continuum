FROM public.ecr.aws/lambda/python:3.12
ENV HF_HOME=/opt/models HF_HUB_DISABLE_XET=1 HF_HUB_DISABLE_TELEMETRY=1 OMP_NUM_THREADS=3
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch==2.9.1+cpu && \
    pip install --no-cache-dir "chronos-forecasting[text]==3.0.0"
COPY weights.py .
RUN python weights.py
ENV HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false HF_HUB_DISABLE_PROGRESS_BARS=1 TRANSFORMERS_NO_ADVISORY_WARNINGS=1
COPY inference.py .
CMD ["inference.handler"]
