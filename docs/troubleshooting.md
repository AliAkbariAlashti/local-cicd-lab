# رفع اشکال

[فهرست مستندات](README.md) · [عملیات](operations.md)

از ریشه مخزن شروع کن. ابتدا مشخص کن مشکل در کدام مرحله است: **push → job → publish → discovery → candidate health → stable health**. موفق بودن هر مرحله، موفقیت مرحله بعدی را تضمین نمی‌کند.

## خطاهای رایج

| نشانه | بررسی اول | اقدام متناسب |
|---|---|---|
| Actions روی queued مانده | وضعیت runner و labels | runner همان مخزن را با حساب دارای Docker access آنلاین کن؛ labels باید شامل `Linux`, `X64`, `local-cicd-lab` باشند |
| تنظیمات runner در مرورگر 404 است | حساب واردشده در مرورگر | با مالک مخزن وارد شو و Settings → Actions → Runners را باز کن |
| runner می‌گوید session دیگری فعال است | listener فعلی و وضعیت GitHub | از اجرای نمونه دوم خودداری کن؛ PID و cwd نمونه موجود را شناسایی کن |
| Python 3.12 در CI پیدا نمی‌شود | `uv python find --no-python-downloads 3.12` با حساب runner | نصب Python میزبان را طبق راهنمای setup تکمیل کن؛ job آن را خودکار دانلود نمی‌کند |
| تست CI شکست خورده | مرحله tests و لاگ همان run | خطا را اصلاح و commit جدید منتشر کن؛ candidate نسخه سالم باید حفظ شده باشد |
| `/v2/` به جای 200، 404 می‌دهد | مالک پورت ۵۰۰۰ و Compose | ممکن است سرویس دیگری مثل MLflow روی پورت باشد؛ هویت سرویس را بررسی کن |
| CI موفق است ولی `/version` قدیمی است | لاگ Argus، candidate digest و state | مستقل بودن CD را در نظر بگیر؛ polling، ردشدن digest یا خطای سلامت را بررسی کن |
| `another Argus instance` | polling agent موجود | `--status` مجاز است؛ برای `--once` ابتدا عامل فعال همین پروژه را ملایم متوقف کن |
| `no-op: unchanged healthy digest` | digest و سلامت فعلی | رفتار عادی است؛ ID و StartedAt باید ثابت بمانند |
| `no-op: rejected digest` | `last_failed_digest` و خطای validation | علت را رفع کن و فقط با توقف polling، `--once --retry` اجرا کن؛ یا انتشار اصلاح‌شده بساز |
| `pull_failed` | رجیستری، Docker و دسترسی image | polling با backoff دوباره تلاش می‌کند؛ کانتینر سالم فعلی حفظ می‌شود |
| `unmanaged name/port conflict` | نام کانتینر، labels و مالک پورت | سرویس نامرتبط را خودکار حذف نکن؛ تداخل را آگاهانه حل کن |
| `recovery_failed` | journal، تصویر قبلی و لاگ rollback | state و تصاویر قبلی را حفظ کن؛ علت Docker/پورت/health را رفع و بازیابی را دوباره بررسی کن |

## شواهدی که اول بخوان

```bash
.venv/bin/python -m argus --status
tail -n 100 .argus/agent.log
docker --context default logs --tail 100 lab-fastapi-demo
docker --context default compose -f infra/compose.yaml logs --tail 50 registry
gh run list --limit 5
```

برای CI ناموفق، ID واقعی را جایگزین کن:

```bash
gh run view RUN_ID --log-failed
```

لاگ‌ها را پیش از اشتراک مرور و هر credential را حذف کن. فایل‌های `.credentials*`، token ثبت runner و داده احراز هویت را برای رفع اشکال به چت یا Git نفرست.

## تشخیص پورت و موتور اشتباه

```bash
ss -ltnp '( sport = :5000 or sport = :8000 )'
docker context show
docker context inspect default
docker --context default info
docker --context default ps -a --filter name=lab-fastapi-demo
curl --fail http://127.0.0.1:5000/v2/
```

عامل و CI صریحاً context برابر `default` دارند. عوض کردن context فعال shell الزاماً مسیر آن‌ها را تغییر نمی‌دهد. اگر موتور دیگری انتخاب شده یا دسترسی loopback آن متفاوت است، همان engine/network را تشخیص بده. برای این lab تغییر عمومی TLS یا انتشار رجیستری روی LAN لازم نیست.

بعد از توقف سرویس قبلی، اتصال‌های بسته‌شده ممکن است در TIME_WAIT دیده شوند. چک پورت Argus با `SO_REUSEADDR` این وضعیت را از listener فعال تفکیک می‌کند؛ regression test آن در مجموعه تست موجود است.

## مقایسه candidate و انتشار فعال

```bash
curl --fail -I \
  -H 'Accept: application/vnd.oci.image.manifest.v1+json, application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.v2+json, application/vnd.docker.distribution.manifest.list.v2+json' \
  http://127.0.0.1:5000/v2/lab/fastapi-demo/manifests/candidate
docker --context default inspect lab-fastapi-demo \
  --format '{{.Id}} {{.Config.Image}} {{.State.StartedAt}}'
curl --fail http://127.0.0.1:8000/version
```

header برابر `Docker-Content-Digest` را با image reference کانتینر و `active_digest` خروجی status مقایسه کن. برای تأیید کامل و منتظر ماندن تا استقرار، از `scripts/verify_release.py` طبق [راهنمای تست](testing.md) استفاده کن.

نبود manifest تگ candidate یک حالت بدون استقرار است. قطع رجیستری باعث افزایش فاصله polling تا سقف ۳۰۰ ثانیه می‌شود؛ بعد از برگشت رجیستری، مشاهده دوباره ممکن است تا چرخه بعدی زمان ببرد.

## بازیابی گیرکرده

1. آخرین خطای `ROLLBACK FAILED` و journal را با `--status` بخوان.
2. بررسی کن digest قبلی محلی موجود است یا رجیستری می‌تواند آن را برگرداند. `docker --context default image ls --digests` فقط موجودی را نشان می‌دهد.
3. مالکیت کانتینر، آزاد بودن پورت و خطای برنامه را بررسی کن. اگر کانتینر ناسالم مدیریت‌شده وجود دارد، لاگ آن را قبل از تغییر حفظ کن.
4. علت را رفع کن. عامل فعال در چرخه بعدی بازیابی را تلاش می‌کند؛ برای بررسی one-shot، ابتدا همان عامل را طبق [عملیات](operations.md) متوقف کن و `--once` اجرا کن.
5. سلامت، نسخه و state نهایی را دوباره تطبیق بده. موفقیت rollback باید با پاسخ واقعی API تأیید شود.

حذف journal/state یا تصویر قبلی می‌تواند اطلاعات لازم برای بازیابی را از بین ببرد. اگر انتشار قبلی وجود نداشته باشد، عامل شکست اولیه را گزارش می‌کند؛ وعده بازیابی نسخه‌ای که در دسترس نیست نمی‌دهد.
