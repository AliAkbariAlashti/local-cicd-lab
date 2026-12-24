# تست و اعتبارسنجی

[فهرست مستندات](README.md) · [نتایج اجراهای ثبت‌شده](validation.md)

موفقیت unit test، انتشار image و استقرار واقعی سه مشاهده جداگانه‌اند. نتیجه یک بررسی اجرا‌نشده را `NOT RUN` یا در صورت نیاز به دسترسی/راه‌اندازی `BLOCKED` ثبت کن. گزارش موجود، تست‌های mock و آزمایش واقعی Docker را مشخص کرده است.

## تست‌های واحد

```bash
.venv/bin/python -m pytest -q
```

| فایل | رفتارهای مهم تحت پوشش |
|---|---|
| [test_app.py](../tests/test_app.py) | ریشه، health، version، Swagger و نسخه پیش‌فرض/embedded |
| [test_agent.py](../tests/test_agent.py) | parsing، no-op، rejection، retry موقت pull، rollback، journal، reconciliation، قفل، CLI و پورت واقعی/TIME_WAIT |
| [test_ci.py](../tests/test_ci.py) | reuse تگ SHA، conflict و جلوگیری از promotion برای main قدیمی/نامعتبر/غیرقابل دسترس |

مجموعه پایه هنگام ثبت گزارش ۴۷ تست داشت. بیشتر تست‌های عامل Docker/HTTP را mock می‌کنند؛ تست conflict و TIME_WAIT از سوکت واقعی loopback استفاده می‌کند. unit testها runner، رجیستری یا برنامه مستقر را برای اجرای خود لازم ندارند.

## بررسی انتشار واقعی؛ بدون تغییر candidate

پس از موفقیت Actions، در حالی که Argus polling فعال است:

```bash
.venv/bin/python scripts/verify_release.py \
  --sha "$(git rev-parse HEAD)" --message 'Hello from version 2'
```

اسکریپت تا ۱۲۰ ثانیه منتظر نسخه مورد انتظار می‌ماند و این موارد را تطبیق می‌دهد: پیام و SHA پاسخ، سلامت، state ذخیره‌شده، digest فعال Docker، تگ SHA، تگ candidate و کاربر غیر root تصویر. `--message` را مطابق greeting نسخه هدف انتخاب کن. با `--output .argus/check.json` می‌توان خروجی JSON را محلی حفظ کرد.

برای no-op، قبل و بعد از حداقل دو فاصله polling، ID و StartedAt را با این دستور مقایسه کن:

```bash
docker --context default inspect lab-fastapi-demo \
  --format '{{.Id}} {{.State.StartedAt}}'
```

## انتشار دستی برای آزمایش محلی

مسیر روزمره انتشار، [push و CI](github-actions.md) است. برای تکرار فاز دستی lab، polling و jobهای انتشار را متوقف کن، یک commit جدید با working tree تمیز داشته باش و تست‌هایش را اجرا کن. تصویر همان SHA باید هنوز در رجیستری موجود نباشد. این دستورها وضعیت candidate و برنامه را تغییر می‌دهند؛ subshell در اولین خطا متوقف می‌شود:

```bash
(
  set -euo pipefail
  test -z "$(git status --porcelain)"
  .venv/bin/python -m pytest -q
  curl --fail http://127.0.0.1:5000/v2/
  LAB_SHA=$(git rev-parse HEAD)
  LAB_IMAGE=127.0.0.1:5000/lab/fastapi-demo
  LAB_HTTP_STATUS=$(curl --silent --show-error --head -o /dev/null -w '%{http_code}' \
    -H 'Accept: application/vnd.oci.image.manifest.v1+json, application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.v2+json, application/vnd.docker.distribution.manifest.list.v2+json' \
    "http://127.0.0.1:5000/v2/lab/fastapi-demo/manifests/$LAB_SHA")
  test "$LAB_HTTP_STATUS" = 404
  docker --context default build --provenance=false --sbom=false \
    --build-arg APP_VERSION="$LAB_SHA" -t "$LAB_IMAGE:$LAB_SHA" .
  docker --context default push "$LAB_IMAGE:$LAB_SHA"
  docker --context default tag "$LAB_IMAGE:$LAB_SHA" "$LAB_IMAGE:candidate"
  docker --context default push "$LAB_IMAGE:candidate"
  .venv/bin/python -m argus --once
)
```

اگر بررسی HTTP برابر 404 نبود، ادامه نده؛ ممکن است SHA از قبل منتشر شده باشد یا رجیستری خطا داشته باشد. تگ موجود را بازنویسی نکن. بعد از اجرای موفق، `verify_release.py` را با SHA و greeting همان commit اجرا کن و polling را دوباره شروع کن.

## آزمایش‌هایی که وضعیت lab را تغییر می‌دهند

این آزمایش‌ها را وقتی اجرا کن که job انتشار دیگری فعال نیست. پیش از شروع، برنامه سالم و candidate/نسخه مورد انتظار را ثبت کن. آزمایش rollback شامل وقفه تعویض است.

### قطع و بازگشت رجیستری

شرط اجرا: عامل polling فعال است و لاگ خود را در `.argus/agent.log` می‌نویسد؛ رجیستری و برنامه سالم‌اند. فاصله polling کوتاه و پیش‌فرض ۱۰ ثانیه با مهلت‌های اسکریپت سازگارند. اگر عامل در backoff طولانی است، ابتدا تا بازگشت وضعیت عادی منتظر بمان.

```bash
.venv/bin/python scripts/verify_outage.py
```

اسکریپت فقط رجیستری همین Compose را stop و دوباره up می‌کند، هنگام قطع سلامت برنامه را می‌سنجد، ثابت بودن ID/StartedAt و ماندگاری manifest را کنترل می‌کند و بازگشت polling را از لاگ تأیید می‌کند. در بخش `finally` برای روشن کردن رجیستری تلاش می‌کند. خروجی در `.argus/outage.json` هم ثبت می‌شود.

### رد کردن تصویر ناسالم

شرط اجرا: polling را طبق [عملیات](operations.md) متوقف کن و برنامه سالم فعلی را نگه دار. اسکریپت خودش قفل عامل را می‌گیرد:

```bash
.venv/bin/python scripts/local_demo.py bad-candidate
```

یک fixture واقعی با فرمان sleep ساخته و زیر تگ demo منتشر می‌شود؛ سپس candidate به آن اشاره می‌کند. Argus باید آن را روی پورت موقت رد کند و ID کانتینر سالم ثابت بماند. اسکریپت در پایان برای بازگرداندن candidate به digest سالم تلاش می‌کند. تگ‌های SHA موجود بازنویسی نمی‌شوند.

### rollback پس از تعویض

با همان پیش‌شرط‌ها و در حالی که polling متوقف است:

```bash
.venv/bin/python scripts/local_demo.py rollback
```

کانتینرها و جایگزینی Docker واقعی‌اند. خطای سلامت روی پورت ثابت **یک بار و به‌صورت قطعی در adapter آزمایشی تزریق می‌شود**؛ این آزمایش نشانه خرابی خودبه‌خودی تصویر نیست. digest قبلی باید واقعاً بازگردد و `/health` و `/version` آن تأیید شوند. خروجی `failure_injection: true` نوع آزمایش را مشخص می‌کند.

پس از هر demo، رجیستری و candidate سالم را بررسی و فقط یک polling agent را دوباره شروع کن. اگر اسکریپت ناموفق شد، خروجی، state و journal را بررسی کن؛ بازگردانی candidate در `finally` نیز ممکن است در زمان خرابی Docker/رجیستری ناموفق شود.

### جلوگیری از انتشار با تست خراب

این آزمایش شامل commit/push عمداً ناموفق است و تاریخچه CI قرمز ایجاد می‌کند؛ برای تکرار آن انتشارش را آگاهانه انجام بده:

1. digest candidate و ID برنامه سالم را ثبت کن.
2. یک تست موقت با `assert False` اضافه و آن commit را روی `main` منتشر کن.
3. شکست مرحله tests و skipped بودن مرحله publish را در Actions بررسی کن. تگ SHA آن commit باید موجود نباشد و candidate/کانتینر قبلی ثابت بمانند.
4. تست موقت را در commit بعدی حذف و push کن.
5. موفقیت CI و استقرار SHA جدید را با `verify_release.py` تأیید کن.

نمونه واقعاً اجراشده و لینک هر run در [گزارش اعتبارسنجی](validation.md) ثبت شده است. این کار جزو نیاز روزمره انتشار نیست.
