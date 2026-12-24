# راه‌اندازی محلی

[فهرست مستندات](README.md) · [مرحله بعد: GitHub Actions](github-actions.md)

## محیط تأییدشده

این نسخه روی `ali-ml`، Ubuntu 25.10، معماری x86_64 و Bash اعتبارسنجی شده است. پیاده‌سازی قفل عامل از Linux `flock` استفاده می‌کند.

| ابزار | نسخه مشاهده‌شده در راه‌اندازی اولیه |
|---|---|
| Python میزبان | 3.12.13، نصب‌شده با uv |
| Python تصویر | 3.12.14، تصویر پایه pin‌شده با digest |
| Docker Engine | 29.5.3 |
| Docker Compose | v5.1.4 |
| FastAPI / Uvicorn | 0.168.4 / 0.58.0 |
| pytest / httpx | 9.2.0 / 0.29.0 |

نسخه‌های دقیق وابستگی‌های مستقیم در `requirements*.in` و تمام وابستگی‌ها و hashها در `requirements*.txt` ثبت شده‌اند. digest تصاویر در Dockerfile و Compose منبع حقیقت است.

## ۱. مسیر پروژه و پیش‌نیازها

روی کامپیوتر فعلی، مخزن در این مسیر است:

```bash
cd /home/ali/argus-edge-updating-flow/local-cicd-lab
git status --short --branch
```

برای checkout تازه در مسیر دلخواه:

```bash
git clone https://github.com/AliAkbariAlashti/local-cicd-lab.git
cd local-cicd-lab
```

دستورهای باقی سند را از ریشه همان مخزن اجرا کن. پیش از نصب ابزار جدید روی میزبان، نصب را آگاهانه انجام بده؛ این دستورات وضعیت ابزارها و پورت‌ها را نشان می‌دهند:

```bash
uname -a
python3 --version
uv --version
git --version
gh --version
docker --context default version
docker --context default compose version
docker context inspect default
ss -ltnp '( sport = :5000 or sport = :8000 )'
```

Docker باید با حساب عادی فعلی قابل استفاده باشد. رجیستری و برنامه به پورت‌های ۵۰۰۰ و ۸۰۰۰ نیاز دارند. در راه‌اندازی اولیه، با اجازه مالک دو سرویس `bnpl-mlflow.service` و `bnpl-api.service` متوقف شدند. در صورت تداخل تازه، ابتدا مالک پورت را شناسایی کن؛ روش بررسی در [رفع اشکال](troubleshooting.md) آمده است.

## ۲. محیط Python و تست محلی

اگر Python 3.12 نصب نیست، `uv python install 3.12` آن را در محیط کاربر نصب می‌کند. سپس:

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python --require-hashes -r requirements-dev.txt
.venv/bin/python -m pytest -q
```

Argus از کتابخانه استاندارد Python استفاده می‌کند. وابستگی‌های نصب‌شده برای FastAPI، اجرای برنامه و تست‌ها هستند. در اعتبارسنجی اولیه ۴۷ تست موفق بودند؛ تعداد آینده را از خروجی همان اجرا بخوان. هشدار فعلی Starlette درباره httpx در [گزارش](validation.md) ثبت شده است.

برای تغییر آگاهانه نسخه وابستگی‌ها، ابتدا فایل‌های `.in` را ویرایش، سپس lockها را بازتولید و بررسی کن:

```bash
uv pip compile --python .venv/bin/python --generate-hashes -o requirements.txt requirements.in
uv pip compile --python .venv/bin/python --generate-hashes -o requirements-dev.txt requirements-dev.in
uv pip install --python .venv/bin/python --require-hashes -r requirements-dev.txt
.venv/bin/python -m pytest -q
```

فایل‌های ورودی و lockهای تغییرکرده را با هم review و commit کن؛ CI و Docker build همین lockها را مصرف می‌کنند.

## ۳. رجیستری

```bash
docker --context default compose -f infra/compose.yaml config --quiet
docker --context default compose -f infra/compose.yaml up -d
curl --fail --retry 5 --retry-all-errors --retry-delay 1 http://127.0.0.1:5000/v2/
```

پاسخ مورد انتظار HTTP 200 با بدنه `{}` است. Compose فقط سرویس رجیستری را تعریف می‌کند. volume واقعی پروژه `local-cicd-lab_registry-data` است و با restart یا `compose down` معمولی حفظ می‌شود. HTTP بدون احراز هویت برای همین آدرس loopback استفاده شده است.

تمام دستورات CI و Argus، context برابر `default` را صریحاً انتخاب می‌کنند. در محیط تأییدشده endpoint موتور `unix:///var/run/docker.sock` است. در صورت خطای شبکه، ابتدا موتور و context را بررسی کن؛ دستورهای تشخیصی در [رفع اشکال](troubleshooting.md) هستند.

## ۴. تنظیمات اختیاری Argus

برای استفاده از مقادیر پیش‌فرض، فایل `.env` لازم نیست. برای تنظیمات محلی:

```bash
cp .env.example .env
# فایل .env را با مقادیر دلخواهِ مجاز ویرایش کن.
set -a
source .env
set +a
```

Argus فایل `.env` را خودکار بارگذاری نمی‌کند؛ محیط export‌شده یا flagهای CLI را می‌خواند. `.env` در Git نادیده گرفته می‌شود. جدول کامل و محدودیت‌ها در [راهنمای عامل](argus-agent.md) آمده است.

## ۵. اتصال بخش‌ها

برای جریان GitHub، runner را طبق [راهنمای CI](github-actions.md) آنلاین کن و یک Argus طبق [عملیات](operations.md) اجرا کن. Argus تا زمانی که `candidate` موجود نباشد، برنامه‌ای مستقر نمی‌کند. اولین push موفق، تصویر را منتشر می‌کند و polling عامل آن را دریافت می‌کند.

برای اجرای صرفاً توسعه‌ای FastAPI، در حالی که پورت ۸۰۰۰ آزاد است:

```bash
APP_VERSION=dev .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

این فرایند توسعه‌ای پورت استقرار Argus را اشغال می‌کند؛ پیش از استفاده از استقرار مدیریت‌شده، آن را با Ctrl-C متوقف کن.
