# راهنمای مستندات Local CI/CD Lab

این پروژه نشان می‌دهد چطور یک `git push` به ساخت تصویر Docker و استقرار خودکار FastAPI روی همین کامپیوتر تبدیل می‌شود. راهنماها بر اساس پیاده‌سازی فعلی نوشته شده‌اند؛ دستورهای Bash را از ریشه مخزن اجرا کن:

```bash
cd /home/ali/argus-edge-updating-flow/local-cicd-lab
```

## از کجا شروع کنم؟

| هدف | سند |
|---|---|
| فهمیدن کل فلو، نقش اجزا و API برنامه | [معماری و فلو](architecture.md) |
| آماده‌سازی Python، Docker و رجیستری | [راه‌اندازی محلی](local-setup.md) |
| اتصال runner، انتشار نسخه و مشاهده Actions | [GitHub Actions و انتشار](github-actions.md) |
| فهمیدن polling، تنظیمات، state و rollback | [عامل Argus](argus-agent.md) |
| روشن/خاموش کردن، لاگ‌ها و نگهداری روزمره | [عملیات روزمره](operations.md) |
| تشخیص خطاهای رایج | [رفع اشکال](troubleshooting.md) |
| اجرای تست‌ها و تکرار آزمایش‌های پذیرش | [تست و اعتبارسنجی](testing.md) |
| دیدن نتایج واقعاً اجراشده و لینک CIها | [گزارش اعتبارسنجی](validation.md) |
| خواندن مشخصات اولیه پروژه | [مشخصات اولیه](specification.md) |

برای اولین مطالعه، معماری → راه‌اندازی محلی → GitHub Actions → Argus را بخوان. برای استفاده روزمره، صفحه عملیات کافی است.

## آدرس‌ها و نام‌های ثابت

| مورد | مقدار پیش‌فرض |
|---|---|
| مخزن | [AliAkbariAlashti/local-cicd-lab](https://github.com/AliAkbariAlashti/local-cicd-lab) |
| برنامه | `http://127.0.0.1:8000` |
| Swagger UI | `http://127.0.0.1:8000/docs` |
| رجیستری | `http://127.0.0.1:5000` |
| تصویر | `127.0.0.1:5000/lab/fastapi-demo` |
| کانتینر برنامه | `lab-fastapi-demo` |
| Docker context | `default`، موتور محلی |
| runner | `ali-ml-local-cicd-lab` با label برابر `local-cicd-lab` |
| وضعیت Argus | `.argus/state.json`، خارج از Git |

پوشه `docs/` شامل فایل‌های Markdown پروژه است. مسیر HTTP برنامه یعنی `/docs` همان Swagger UI است؛ فایل‌های این پوشه از آن مسیر سرو نمی‌شوند.

## محدوده و تصمیم ثبت‌شده

این یک lab تک‌میزبانه روی Linux/Bash است. CI تست، ساخت و انتشار را انجام می‌دهد؛ Argus مستقل از CI استقرار و rollback را انجام می‌دهد. تعویض کانتینر ممکن است چند ثانیه وقفه داشته باشد. داده رجیستری در volume و وضعیت عامل در فایل محلی نگهداری می‌شوند.

مشخصات اولیه مخزن خصوصی می‌خواست؛ مالک در زمان اجرا صریحاً مخزن **عمومی** درخواست کرد. workflow فقط push روی `main` و اجرای دستی روی `main` را می‌پذیرد. دسترسی نوشتن کد workflow را فقط به افراد مورد اعتماد بده؛ runner با حساب دارای دسترسی Docker اجرا می‌شود.
