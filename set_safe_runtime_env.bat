@echo off
rem Safe defaults for Torch + PaddleOCR on Windows demo laptops.
set KMP_DUPLICATE_LIB_OK=TRUE
set OMP_NUM_THREADS=1
set MKL_NUM_THREADS=1
set OPENBLAS_NUM_THREADS=1
set PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK=True
rem Avoid Paddle 3.x CPU oneDNN/PIR paths where supported.
set FLAGS_use_mkldnn=0
set FLAGS_enable_pir_api=0
