# GitHub Actions و انتشار نسخه

[فهرست مستندات](README.md) · [فلو کامل](architecture.md)

## runner چه کار می‌کند؟

GitHub job را زمان‌بندی می‌کند و runner محلی دستورات آن را روی کامپیوتر اجرا می‌کند. این انتخاب دسترسی به رجیستری `127.0.0.1:5000` و موتور Docker محلی را فراهم می‌کند.

| تنظیم | مقدار فعلی |
|---|---|
| مخزن | `AliAkbariAlashti/local-cicd-lab`، عمومی با درخواست مالک |
| workflow | [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) |
| نام runner | `ali-ml-local-cicd-lab` |
| labels لازم | `self-hosted`, `Linux`, `X64`, `local-cicd-lab` |
| محل نصب روی این PC | `/home/ali/actions-runner-local-cicd-lab` |
| نسخه نصب اولیه | 2.339.1، با checksum تأییدشده |
| trigger | push روی `main`، یا manual dispatch با انتخاب `main` |
| مجوز job | `contents: read` |
| timeout / shell | ۲۰ دقیقه / Bash |

workflow محرک PR ندارد. فقط افراد مورد اعتماد باید دسترسی تغییر workflow یا push داشته باشند؛ کد job به حساب کاربر و Docker این کامپیوتر دسترسی دارد.

## ثبت runner از ابتدا

روی PC فعلی نصب و ثبت قبلاً انجام شده‌اند. برای شروع روزمره به [عملیات](operations.md) برو. مراحل زیر برای نصب/ثبت مجدد هستند:

1. در مرورگر با حساب مالک مخزن وارد GitHub شو. مسیر **Settings → Actions → Runners → New self-hosted runner** را باز کن و **Linux / x64** را انتخاب کن. اگر تنظیمات 404 می‌دهد، حساب واردشده را بررسی کن.
2. پوشه نصب را خارج از مخزن بساز. برای نصب تازه، URL دانلود، نسخه، checksum و دستور استخراج نمایش‌داده‌شده توسط GitHub را استفاده کن. فایل‌های نصب و credentialهای runner باید بیرون از Git بمانند.
3. پس از نصب، با حساب `ali` که به Docker دسترسی دارد، ثبت را اجرا کن:

```bash
cd /home/ali/actions-runner-local-cicd-lab
./config.sh --url https://github.com/AliAkbariAlashti/local-cicd-lab \
  --name ali-ml-local-cicd-lab --labels local-cicd-lab --work _work
```

4. در prompt مربوط به registration token، مقدار نشان‌داده‌شده در بخش Configure گیت‌هاب را **همان‌جا در ترمینال محلی** وارد کن. توکن را داخل دستور، چت، مستندات یا فایل پروژه قرار نده. اگر runner group پرسیده شد، `Default` را انتخاب کن.
5. پس از پیام موفقیت، `./run.sh` را اجرا کن. در GitHub وضعیت باید **Idle/Online** و label سفارشی باید موجود باشد. برای هر نصب فقط یک listener اجرا کن.

job مسیر `~/.local/bin` را به PATH اضافه می‌کند و Python را با `uv python find --no-python-downloads 3.12` پیدا می‌کند. Python باید از قبل نصب باشد. runner نصب‌شده برای lab یک فرایند کاربر است؛ سرویس سیستمی برای آن نصب نشده است.

## مراحل هر job

1. Checkout همان `github.sha` با revision pin‌شده اکشن checkout انجام می‌شود.
2. Python 3.12 انتخاب و محیط `.venv-ci` در checkout runner ساخته می‌شود.
3. `requirements-dev.txt` با `--require-hashes` نصب و همه تست‌ها اجرا می‌شوند. هر failure مانع اجرای گام انتشار است.
4. [اسکریپت انتشار](../scripts/ci_publish.py) بررسی می‌کند checkout همان SHA محرک و branch برابر `main` باشد. دسترسی Docker و پاسخ `/v2/` رجیستری هم بررسی می‌شوند.
5. در نبود تگ SHA، تصویر با `APP_VERSION=<full-sha>` ساخته و push می‌شود. در صورت وجود تگ، همان digest دریافت و نسخه embedded آن کنترل می‌شود؛ reuse در summary گزارش می‌شود.
6. قبل از promotion، head واقعی `origin/main` با `git ls-remote` خوانده می‌شود. شکست شبکه/احراز هویت، خروجی نامعتبر یا نبود head، job را ناموفق می‌کند. برای commit قدیمی، promotion انجام نمی‌شود؛ تصویر SHA ممکن است قبلاً منتشر شده باشد.
7. همان تصویر با تگ `candidate` push و برابری digest آن با انتشار SHA بررسی می‌شود.
8. summary شامل SHA کامل، image reference و candidate digest است. Argus مستقل از job، candidate را در polling بعدی کشف می‌کند.

یک concurrency group اجرای jobهای انتشار را سری می‌کند. `cancel-in-progress` خاموش است. ممکن است push جدید درست بعد از بررسی main برسد؛ اجرای بعدیِ سری‌شده نسخه جدیدتر را promote می‌کند.

## انتشار تغییر بعدی

مثلاً برای تغییر greeting، `app/main.py` و انتظار آن در `tests/test_app.py` را با هم ویرایش کن. سپس:

```bash
cd /home/ali/argus-edge-updating-flow/local-cicd-lab
.venv/bin/python -m pytest -q
git diff --check
git diff -- app/main.py tests/test_app.py
git add app/main.py tests/test_app.py
git commit -m "Update greeting"
git push origin main
gh run list --limit 5
```

ID اجرای مربوط به همان SHA را از خروجی انتخاب و جای `RUN_ID` قرار بده:

```bash
gh run watch RUN_ID --exit-status
```

پس از موفقیت CI، با پیام مورد انتظار فعلی بررسی کن:

```bash
.venv/bin/python scripts/verify_release.py \
  --sha "$(git rev-parse HEAD)" --message 'Hello from version 2'
```

اگر greeting را عوض کرده‌ای، `--message` را هم عوض کن. موفقیت CI به معنی انتشار است؛ این بررسی جداگانه، استقرار همان SHA و digest را روی برنامه تأیید می‌کند. مستندات هم در workflow فعلی path filter ندارند؛ push تغییر Markdown نیز انتشار جدید ایجاد می‌کند.

## اجرای مجدد و تگ SHA

اجرای مجدد از تصویر SHA موجود استفاده می‌کند و آن را دوباره build/overwrite نمی‌کند. اگر نسخه embedded تصویر با SHA مورد انتظار متفاوت باشد، conflict گزارش و promotion متوقف می‌شود. اگر تگ SHA وسط build ایجاد شود نیز اسکریپت از overwrite خودداری می‌کند. تگ‌های SHA را با دستور دستی بازنویسی نکن.

اگر push به login نیاز داشت، ورود GitHub CLI را در ترمینال خودت با `gh auth login` انجام بده؛ رمز و token را در چت نفرست. وضعیت jobهای ناموفق و مراحل رفع اشکال در [این راهنما](troubleshooting.md) آمده‌اند.

مرجع نصب: [راهنمای رسمی runner در GitHub](https://docs.github.com/en/actions/how-tos/manage-runners/self-hosted-runners/add-runners).
