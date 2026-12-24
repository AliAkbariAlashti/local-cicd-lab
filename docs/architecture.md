# معماری و فلو استقرار

[فهرست مستندات](README.md)

GitHub کد و وضعیت workflow را نگه می‌دارد. تست‌ها، Docker build، رجیستری، Argus و برنامه روی کامپیوتر توسعه اجرا می‌شوند. دستورات Docker همگی موتور محلیِ context برابر `default` را استفاده می‌کنند.

```mermaid
flowchart LR
    Developer[Developer PC] -->|git push main| GitHub[GitHub Actions]
    GitHub -->|job| Runner[Local self-hosted runner]
    Runner -->|test / build / push| Registry[Registry 127.0.0.1:5000]
    Argus[Python Argus agent] -->|poll manifest digest| Registry
    Registry -->|immutable image| Argus
    Argus -->|validate / replace / rollback| App[FastAPI 127.0.0.1:8000]
```

## فلو قدم‌به‌قدم

1. در `app/main.py` کد را تغییر می‌دهی و انتظار تست مربوط را در `tests/test_app.py` به‌روز می‌کنی.
2. تغییر را commit می‌کنی. Git یک SHA کامل ۴۰ کاراکتری به commit می‌دهد.
3. با push روی `main`، workflow مخزن فعال می‌شود و job به runner محلی با label برابر `local-cicd-lab` می‌رسد.
4. runner دقیقاً commit محرک را checkout می‌کند، وابستگی‌ها را از فایل‌های hash-locked نصب می‌کند و تست‌های برنامه، Argus و انتشار را اجرا می‌کند. شکست تست، مرحله انتشار را متوقف می‌کند.
5. پس از تأیید Docker و رجیستری، تصویر با `APP_VERSION=<full-git-sha>` ساخته و با تگ همان SHA منتشر می‌شود. در اجرای مجدد، تصویر SHA موجود طبق قواعد [CI](github-actions.md) استفاده می‌شود.
6. CI بررسی می‌کند این SHA هنوز head شاخه `main` است. سپس همان تصویر را زیر تگ `candidate` منتشر می‌کند و SHA، reference و digest را در summary می‌نویسد.
7. Argus وضعیت واقعی Docker و state/journal خود را بررسی می‌کند و digest مربوط به `candidate` را از رجیستری می‌خواند. فاصله عادی polling برابر ۱۰ ثانیه است.
8. اگر digest فعلی سالم و برابر candidate باشد، کانتینر دست‌نخورده می‌ماند. برای digest جدید، Argus تصویر را با `IMAGE@sha256:…` دریافت می‌کند.
9. تصویر در یک کانتینر موقت روی پورت تصادفیِ loopback اجرا می‌شود. Argus سلامت و نسخه را بررسی می‌کند؛ در این مرحله نسخه قبلی همچنان سرویس می‌دهد.
10. پس از اعتبارسنجی، Argus journal را ذخیره می‌کند، کانتینر قبلیِ متعلق به lab را جایگزین می‌کند و دوباره روی پورت ثابت ۸۰۰۰ سلامت و نسخه را می‌سنجد.
11. موفقیت باعث ثبت digest فعال و قبلی در state می‌شود. شکست پس از تعویض، بازیابی digest سالم قبلی و بررسی واقعی سلامت آن را فعال می‌کند.

جزئیات قطع رجیستری، تصویر ردشده و بازیابی پس از توقف فرایند در [راهنمای Argus](argus-agent.md) آمده است.

## سه هویت متفاوت نسخه

| هویت | کاربرد | نمونه نمایشی |
|---|---|---|
| Git SHA | شناسایی نسخه کد؛ مقدار `/version` | یک SHA کامل ۴۰ کاراکتری |
| تگ SHA | نام انتشار تصویر همان commit | `fastapi-demo:<full-sha>` |
| تگ `candidate` | کانال قابل تغییر برای معرفی نسخه به Argus | `fastapi-demo:candidate` |
| manifest digest | هویت تغییرناپذیر تصویر و مبنای مقایسه/دریافت Argus | `sha256:` به‌علاوه ۶۴ رقم hex |

تگ `candidate` همیشه همین نام را دارد؛ مقدار digest پشت آن تغییر می‌کند. مقایسه digest است که آپدیت را تشخیص می‌دهد. با هر commit جدید، حتی یک تغییر صرفاً مستنداتی، workflow فعلی دوباره اجرا می‌شود و `APP_VERSION` جدید می‌تواند موجب جایگزینی کانتینر شود.

## مسئولیت اجزا و فایل‌ها

| جزء | فایل اصلی | مسئولیت |
|---|---|---|
| FastAPI | [app/main.py](../app/main.py) | پاسخ HTTP و ارائه نسخه build |
| تصویر برنامه | [Dockerfile](../Dockerfile) | وابستگی‌های قفل‌شده، Python 3.12 و کاربر غیر root |
| رجیستری | [infra/compose.yaml](../infra/compose.yaml) | ذخیره تصاویر و manifestها در volume پایدار |
| CI | [ci.yml](../.github/workflows/ci.yml) و [ci_publish.py](../scripts/ci_publish.py) | تست، ساخت، انتشار SHA و promotion کانال |
| CD | [argus/agent.py](../argus/agent.py) | دریافت digest، بررسی سلامت، استقرار و rollback |
| تنظیمات عامل | [argus/config.py](../argus/config.py) | تنظیمات محدود محلی و اعتبارسنجی ورودی |

## API برنامه

| درخواست | پاسخ سالم | کاربرد |
|---|---|---|
| `GET /` | `{"message":"Hello from version 2","version":"<full-git-sha>"}` | دیدن پیام و نسخه |
| `GET /health` | HTTP 200 و `{"status":"ok"}` | بررسی پاسخ‌گویی سرویس |
| `GET /version` | HTTP 200 و `{"version":"<full-git-sha>"}` | تطبیق نسخه با تصویر و commit |
| `GET /docs` | Swagger UI | مرور تعاملی API |

در توسعه دستی، نسخه پیش‌فرض `dev` است. `APP_VERSION` هنگام ساخته‌شدن نمونه برنامه خوانده می‌شود؛ تغییر محیطِ فرایند موجود نسخه آن را عوض نمی‌کند. Argus برای انتشار مدیریت‌شده فقط SHA کامل معتبر را می‌پذیرد.

داخل کانتینر، Uvicorn روی `0.0.0.0:8000` گوش می‌دهد؛ پورت میزبان فقط روی `127.0.0.1` منتشر می‌شود. برنامه با UID/GID برابر `10001:10001` اجرا می‌شود. سرویس فعلی وابستگی به دیتابیس ندارد؛ health check همین سرویس کوچک را می‌سنجد.
