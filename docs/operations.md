# عملیات روزمره

[فهرست مستندات](README.md) · [رفع اشکال](troubleshooting.md)

این دستورها برای مسیر و نام‌های پیش‌فرض کامپیوتر فعلی‌اند. همه را از ریشه مخزن اجرا کن:

```bash
cd /home/ali/argus-edge-updating-flow/local-cicd-lab
```

## بررسی سریع بدون تغییر وضعیت

```bash
curl --fail http://127.0.0.1:5000/v2/
curl --fail http://127.0.0.1:8000/health
curl --fail http://127.0.0.1:8000/version
.venv/bin/python -m argus --status
docker --context default compose -f infra/compose.yaml ps
gh run list --limit 5
gh api repos/AliAkbariAlashti/local-cicd-lab/actions/runners \
  --jq '{runners:[.runners[]|{name,status,busy}]}'
```

برای تطبیق انتشار با commit محلی پس از موفقیت CI:

```bash
.venv/bin/python scripts/verify_release.py \
  --sha "$(git rev-parse HEAD)" --message 'Hello from version 2'
```

اگر greeting تغییر کرده، پیام مورد انتظار را به همان مقدار تغییر بده. اگر checkout محلی با head منتشرشده فرق دارد، SHA نسخه مورد نظر را صریحاً بده.

## شروع پس از خاموش شدن کامپیوتر یا توقف lab

1. موتور Docker را با روش معمول میزبان روشن کن و دسترسی `docker --context default info` را تأیید کن.
2. رجیستری را شروع کن:

```bash
docker --context default compose -f infra/compose.yaml up -d
curl --fail --retry 5 --retry-all-errors --retry-delay 1 http://127.0.0.1:5000/v2/
```

3. اگر runner در GitHub آنلاین است، listener دیگری اجرا نکن. برای runner نصب‌شده و متوقف، در ترمینال جداگانه:

```bash
cd /home/ali/actions-runner-local-cicd-lab
./run.sh
```

4. از ریشه مخزن، اگر Argus فعال نیست، در ترمینال دیگر `.venv/bin/python -m argus` را اجرا کن. برای فرایند detached همراه با فایل‌های لاگ/PID مورد استفاده این lab:

```bash
mkdir -p .argus
nohup .venv/bin/python -m argus > .argus/agent.log 2>&1 &
echo $! > .argus/agent.pid
```

قفل عامل جلوی نمونه دوم با همان state file را می‌گیرد. کانتینر برنامه restart policy برابر `unless-stopped` دارد؛ Argus با وجود state معتبر و تصاویر در دسترس، نبود کانتینر را با نسخه سالم ثبت‌شده reconcile می‌کند. روشن بودن برنامه به‌تنهایی به معنی روشن بودن runner یا عامل نیست.

## لاگ‌ها و فایل‌های محلی

| مورد | مسیر/دستور |
|---|---|
| لاگ Argus detached | `tail -f .argus/agent.log` |
| state عامل | `.venv/bin/python -m argus --status` |
| لاگ برنامه | `docker --context default logs --tail 100 lab-fastapi-demo` |
| لاگ رجیستری | `docker --context default compose -f infra/compose.yaml logs --tail 100 registry` |
| لاگ runner شروع‌شده هنگام پذیرش | `/home/ali/actions-runner-local-cicd-lab/runner-console.log` |
| PID runner پذیرش | `/home/ali/actions-runner-local-cicd-lab/runner.pid` |
| لاگ هر Actions run | `gh run view RUN_ID --log` با ID واقعی |

فرمان foreground برای runner، لاگ را در همان ترمینال نشان می‌دهد و فایل PID پذیرش را به‌روز نمی‌کند. اگر runner را با روش دیگری شروع کرده‌ای، PID قدیمی را معتبر فرض نکن. همین قاعده برای Argus foreground هم برقرار است. state، محیط مجازی، لاگ‌ها و credentialهای runner در Git قرار نمی‌گیرند.

## توقف Argus برای اجرای one-shot یا demo

در اجرای foreground، Ctrl-C بزن. برای فرایند detached، ابتدا هویت PID را بررسی کن:

```bash
ps -p "$(cat .argus/agent.pid)" -o pid,args
readlink -f "/proc/$(cat .argus/agent.pid)/cwd"
```

فقط اگر دستور مربوط به `python -m argus` همین پروژه و cwd برابر ریشه این مخزن است:

```bash
kill -TERM "$(cat .argus/agent.pid)"
```

پیام `graceful shutdown complete` پایان توقف را نشان می‌دهد. توقف خود عامل، برنامه سالم را متوقف نمی‌کند. سپس در صورت نیاز `--once` یا demo را اجرا و بعد فقط یک polling agent را دوباره شروع کن.

## توقف lab با حفظ داده

این بخش فرایندها و کانتینر برنامه را متوقف می‌کند؛ برای توقف عمدی lab اجرا کن. ابتدا Argus را طبق بخش قبل متوقف کن تا کانتینر حذف‌شده را دوباره بازیابی نکند.

برای runner foreground از Ctrl-C استفاده کن. برای runner detached پذیرش، PID و cwd را بررسی و فقط در صورت مطابقت با نصب همین lab، SIGTERM بفرست:

```bash
ps -p "$(cat /home/ali/actions-runner-local-cicd-lab/runner.pid)" -o pid,args
readlink -f "/proc/$(cat /home/ali/actions-runner-local-cicd-lab/runner.pid)/cwd"
# پس از تأیید هویت:
kill -TERM "$(cat /home/ali/actions-runner-local-cicd-lab/runner.pid)"
```

اگر کانتینر برنامه وجود دارد، مالکیت آن را کنترل کن؛ هر `test` باید موفق شود و در صورت شکست ادامه نده:

```bash
(
  set -e
  test "$(docker --context default inspect lab-fastapi-demo \
    --format '{{ index .Config.Labels "io.local-cicd-lab.owner" }}')" = argus
  test "$(docker --context default inspect lab-fastapi-demo \
    --format '{{ index .Config.Labels "io.local-cicd-lab.instance" }}')" = lab-fastapi-demo
  docker --context default stop lab-fastapi-demo
  docker --context default rm lab-fastapi-demo
  docker --context default compose -f infra/compose.yaml down
)
```

volume رجیستری، تصاویر و `.argus/` باقی می‌مانند. با راه‌اندازی دوباره رجیستری و عامل، state حفظ‌شده برای بازیابی نسخه شناخته‌شده استفاده می‌شود.

## حذف اختیاری داده lab

فقط پس از تصمیم صریح به از دست دادن تاریخچه رجیستری و state، و پس از توقف فرایندهای بالا، از ریشه همین مخزن اجرا کن:

```bash
docker --context default compose -f infra/compose.yaml down --volumes
```

برای شروع کاملاً تازه، `.argus/` همین پروژه را هم پس از نگهداری شواهد مورد نیاز حذف کن. نگه داشتن state قدیمی در حالی که volume و تصویرهای ارجاع‌شده را از دست داده‌ای می‌تواند بازیابی را ناموفق کند. تصاویر lab را فقط با reference دقیق و پس از بررسی عدم استفاده حذف کن. عملیات prune سراسری در این پروژه لازم نیست.

برای حذف ثبت runner، از صفحه همان runner در GitHub و دستور removal نمایش‌داده‌شده استفاده کن؛ توکن removal هم باید محلی وارد شود.

## بازگرداندن سرویس‌های قبلی PC

پس از آزاد شدن پورت‌های ۵۰۰۰ و ۸۰۰۰ و توقف اجزای lab که از آن‌ها استفاده می‌کنند:

```bash
systemctl --user start bnpl-mlflow.service bnpl-api.service
```

این دو سرویس هنگام راه‌اندازی اولیه با اجازه مالک متوقف شدند. در کار روزمره lab، سرویس نامرتبط دیگری نیاز به تغییر ندارد.
